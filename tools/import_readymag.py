#!/usr/bin/env python3
"""Import a published Readymag site into this portfolio's content format.

Usage:
    python3 tools/import_readymag.py https://bryceandrewpeterson.com

What it does:
  1. Downloads the site's homepage and reads the project data Readymag embeds in it.
  2. Downloads the widget list of every page from Readymag's public viewer API.
  3. Converts text, pictures, shapes and videos into simple "blocks" and writes
     one JSON file per page to content/pages/.
  4. Downloads every picture (already cropped, as WebP) into public/img/.

The output is plain JSON that a person (or Claude) can edit by hand.
Only the Python standard library is used.
"""
import hashlib
import html
import json
import os
import re
import sys
import urllib.request

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PAGES_DIR = os.path.join(ROOT, "content", "pages")
IMG_DIR = os.path.join(ROOT, "public", "img")
UA = {"User-Agent": "portfolio-importer/1.0"}


def get(url, binary=False):
    req = urllib.request.Request(url, headers=UA)
    with urllib.request.urlopen(req, timeout=60) as r:
        data = r.read()
    return data if binary else data.decode("utf-8")


def color(v):
    """Readymag colours are RRGGBB + opacity (0-100, as hex digits)."""
    if not v:
        return None
    v = v.lstrip("#")
    rgb, op = v[:6], v[6:]
    if op and op.lower() not in ("64", "ff"):
        a = int(op, 16) / 100
        r, g, b = (int(rgb[i:i + 2], 16) for i in (0, 2, 4))
        return f"rgba({r},{g},{b},{a:.2f})"
    return "#" + rgb.lower()


# ---------------------------------------------------------------- text ----
CSS_KEYS = {
    "COLOR": "color", "FONT_SIZE": "font-size", "FONT_WEIGHT": "font-weight",
    "FONT_STYLE": "font-style", "FONT_FAMILY": "font-family",
    "LETTER_SPACING": "letter-spacing", "TRANSFORM": "text-transform",
}


def style_value(key, val):
    if key == "COLOR":
        return color(val)
    if key in ("FONT_SIZE",):
        return f"{val}px"
    if key == "LETTER_SPACING":
        return None if str(val) in ("0", "0.0") else f"{val}px"
    if key == "FONT_FAMILY":
        return None  # one font family per site, set in site.json
    if key == "BOLD":
        return None
    return str(val)


def text_block(w, text_styles, page_slugs):
    styles_by_key = {s["key"]: s for s in w.get("styles", [])}
    meta_by_key = {m["key"]: m.get("data", {}) for m in w.get("blocksMeta", [])}
    entity_map = w.get("entityMap", {}) or {}
    paras = []
    base = None
    for blk in w.get("blocks", []):
        txt = blk["text"]
        n = len(txt)
        meta = meta_by_key.get(blk["key"], {})
        ts = text_styles.get(meta.get("textStyle"), {})
        tag = ts.get("tag", "p")
        # per-character css
        chars = [dict() for _ in range(n)]
        bold = [False] * n
        ins = styles_by_key.get(blk["key"], {}).get("inlineStyles", {})
        keys, values = ins.get("keys", []), ins.get("values", [])
        for rng in ins.get("styles", []):
            for pair in rng["styles"]:
                ki, vi = (int(x) for x in pair.split(";"))
                k = keys[ki]
                v = values[vi]
                for i in range(rng["offset"], min(n, rng["offset"] + rng["length"])):
                    if k == "BOLD":
                        bold[i] = True
                    elif k in CSS_KEYS:
                        sv = style_value(k, v)
                        if sv is not None:
                            chars[i][CSS_KEYS[k]] = sv
        # links
        link_at = [None] * n
        for er in blk.get("entityRanges", []):
            ent = entity_map.get(str(er["key"])) or entity_map.get(er["key"])
            if not ent or ent.get("type") != "LINK":
                continue
            d = ent["data"]
            href = None
            if d.get("type") == "URL":
                href = d["url"]
                if not re.match(r"^(https?:|mailto:|tel:)", href):
                    href = "https://" + href
            elif d.get("type") == "Page":
                href = page_slugs.get(d.get("pageId"), "/")
            elif d.get("type") == "Anchor":
                href = page_slugs.get(d.get("pageId"), "/") + "#y" + str(d.get("anchorPosition", 0))
            if href:
                for i in range(er["offset"], min(n, er["offset"] + er["length"])):
                    link_at[i] = (href, d.get("target", "_self"))
        align = (meta.get("align") or ts.get("cssProperties", {}).get("textAlign") or "left").replace("align-", "")
        css = ts.get("cssProperties", {})
        defaults = {"color": color(css.get("color")), "font-size": f"{css['fontSize']}px" if css.get("fontSize") else None,
                    "font-weight": str(css["fontWeight"]) if css.get("fontWeight") else None,
                    "text-transform": css.get("textTransform")}
        for c in chars:
            for k, v in defaults.items():
                if v and k not in c:
                    c[k] = v
        # block-level style = most common char style
        if n:
            counts = {}
            for c in chars:
                k = json.dumps(c, sort_keys=True)
                counts[k] = counts.get(k, 0) + 1
            pstyle = json.loads(max(counts, key=counts.get))
        else:
            pstyle = {}
        lh = meta.get("lineHeight")
        if base is None:
            base = dict(pstyle)
            base["text-align"] = align
            if lh:
                base["line-height"] = f"{lh}px"
            pt = (meta.get("paddings") or {}).get("top", css.get("paddingTop"))
            if pt:
                base["padding-top"] = f"{pt}px"
        # build html runs
        out = []
        i = 0
        while i < n:
            j = i
            while j < n and chars[j] == chars[i] and bold[j] == bold[i] and link_at[j] == link_at[i]:
                j += 1
            seg = html.escape(txt[i:j])
            diff = {k: v for k, v in chars[i].items() if base.get(k) != v}
            if diff:
                seg = '<span style="%s">%s</span>' % (";".join(f"{k}:{v}" for k, v in diff.items()), seg)
            if bold[i] and chars[i].get("font-weight") in (None, "400", "normal"):
                seg = f"<strong>{seg}</strong>"
            if link_at[i]:
                href, target = link_at[i]
                extra = ' target="_blank" rel="noopener"' if target == "_blank" else ""
                seg = f'<a href="{html.escape(href)}"{extra}>{seg}</a>'
            out.append(seg)
            i = j
        pdiff = {}
        if align != base.get("text-align"):
            pdiff["text-align"] = align
        for k in ("color", "font-size", "font-weight", "text-transform"):
            if pstyle.get(k) != base.get(k) and k in pstyle:
                pdiff[k] = pstyle[k]
        attr = (' style="%s"' % ";".join(f"{k}:{v}" for k, v in pdiff.items())) if pdiff else ""
        paras.append(f"<p{attr}>{''.join(out) or '&nbsp;'}</p>")
    return {"type": "text", "style": base or {}, "html": "\n".join(paras)}


# ------------------------------------------------------------- images ----
def save_picture(w):
    pic = w.get("picture") or {}
    src = pic.get("lambdaUrl") or pic.get("url")
    if not src:
        return None
    if pic.get("type") == "svg" or src.lower().split("?")[0].endswith(".svg"):
        name = os.path.basename(src.split("?")[0])
        path = os.path.join(IMG_DIR, name)
        if not os.path.exists(path):
            with open(path, "wb") as f:
                f.write(get(pic.get("url") or src, binary=True))
        return "/img/" + name
    width = int(min(2000, max(64, round(w["w"] * 2))))
    q = f"?w={width}&e=webp"
    if pic.get("type") == "png":
        q += "&nll=true"
    if all(k in w for k in ("cropX", "cropY", "cropW", "cropH")):
        if (w["cropX"], w["cropY"], w["cropW"], w["cropH"]) != (0, 0, w.get("originalW"), w.get("originalH")):
            q += "&cX=%d&cY=%d&cW=%d&cH=%d" % (w["cropX"], w["cropY"], w["cropW"], w["cropH"])
    name = os.path.splitext(os.path.basename(src))[0].replace("image-", "")[:8]
    name = name + "-" + hashlib.sha1(q.encode()).hexdigest()[:6] + ".webp"
    path = os.path.join(IMG_DIR, name)
    if not os.path.exists(path):
        try:
            with open(path, "wb") as f:
                f.write(get(src + q, binary=True))
        except Exception as e:  # keep going; report at the end
            print("  ! image failed:", src, e)
            return None
    return "/img/" + name


# --------------------------------------------------------------- main ----
def main(site):
    site = site.rstrip("/")
    os.makedirs(PAGES_DIR, exist_ok=True)
    os.makedirs(IMG_DIR, exist_ok=True)
    home = get(site + "/")
    i = home.find("window.ServerData = ") + len("window.ServerData = ")
    server, _ = json.JSONDecoder().raw_decode(home[i:])
    mag = server["mags"]["mag"]
    width = mag.get("desktopWidth", 1024)
    text_styles = {}
    for group in mag.get("textStyles", {}).values():
        for s in group:
            text_styles[s["name"]] = s
    pages = [p for p in mag["pages"] if not p.get("hidden")]
    page_slugs = {}
    for p in pages:
        uri = p.get("uri") or ""
        page_slugs[p["_id"]] = "/" if p.get("num") == 1 else f"/{uri}/"
    summary = []
    for p in pages:
        slug = "home" if p.get("num") == 1 else p.get("uri") or str(p["num_id"])
        widgets = json.loads(get(f"{site}/api/viewer/project/{mag['num_id']}/widgets?pageId={p['_id']}"))
        if len(widgets) <= 2:
            print("skip (empty page):", slug)
            continue
        blocks, bg = [], "#ffffff"
        for w in widgets:
            t = w["type"]
            if t == "background":
                bg = color(w.get("color")) or bg
                continue
            if w.get("hidden") or w.get("fixed_position") not in (None, ""):
                continue  # header/menu widgets: the site header replaces them
            x, y, ww, hh = w.get("x", 0), w.get("y", 0), w.get("w", 0), w.get("h", 0)
            if x + ww <= 0 or x >= width or y + hh <= 0:
                continue  # off-canvas (hidden mobile menu etc.)
            b = {"x": round(x, 1), "y": round(y, 1), "w": round(ww, 1), "h": round(hh, 1), "z": w.get("z", 1)}
            if w.get("angle"):
                b["rotate"] = w["angle"]
            anims = w.get("animation") or []
            if any(a["type"] == "click" and not a.get("trigger") and any(s.get("use_opacity") and s.get("opacity") == 0 for s in a["steps"]) for a in anims):
                b["rock"] = True  # click to reveal what is underneath
            if any(a["type"] == "hover" for a in anims):
                b["hover"] = True
            if w.get("clickLink"):
                b["link"] = page_slugs.get(w["clickLink"], w["clickLink"])
            if t == "text":
                b.update(text_block(w, text_styles, page_slugs))
            elif t == "picture":
                src = save_picture(w)
                if not src:
                    continue
                b.update({"type": "image", "src": src, "alt": w.get("name") or ""})
            elif t == "shape":
                b.update({"type": "shape", "fill": color(w.get("bg_color")) if w.get("bg_opacity", 1) else None,
                          "border": f"{w.get('borders', 0)}px solid {color(w.get('color'))}" if w.get("borders") else None,
                          "radius": w.get("radius", 0)})
            elif t == "video":
                if w.get("provider_name") == "YouTube":
                    b.update({"type": "video", "provider": "youtube", "id": w.get("video_id"), "title": w.get("title", "")})
                else:
                    b.update({"type": "video", "provider": "file", "src": None,
                              "note": "Uploaded video: add the file to public/video/ and set src"})
            else:
                print("  ? unsupported widget type", t, "on", slug)
                continue
            blocks.append({k: v for k, v in [("type", b.pop("type"))] + list(b.items()) if v not in (None, False)})
        blocks.sort(key=lambda b: (b["y"], b["x"]))
        page = {"slug": slug, "title": p.get("title") or slug, "width": width,
                "height": p.get("height", 1344), "background": bg, "blocks": blocks}
        with open(os.path.join(PAGES_DIR, slug + ".json"), "w") as f:
            json.dump(page, f, indent=2, ensure_ascii=False)
        summary.append((slug, len(blocks)))
        print(f"wrote {slug}.json ({len(blocks)} blocks)")
    return summary


if __name__ == "__main__":
    main(sys.argv[1] if len(sys.argv) > 1 else "https://bryceandrewpeterson.com")
