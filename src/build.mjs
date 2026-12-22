// Builds the static site from content/ into dist/.
//   node src/build.mjs            -> clean URLs for real hosting (/dove-campaign/)
//   node src/build.mjs --preview  -> relative links to index.html files, no
//                                    third-party embeds (works inside a sandboxed preview)
// No dependencies: plain Node 18+.
import fs from "node:fs";
import path from "node:path";
import { fileURLToPath } from "node:url";

const ROOT = path.dirname(path.dirname(fileURLToPath(import.meta.url)));
const PREVIEW = process.argv.includes("--preview");
const OUT = path.join(ROOT, PREVIEW ? "dist-preview" : "dist");

const readJSON = (p) => JSON.parse(fs.readFileSync(path.join(ROOT, p), "utf8"));
const site = readJSON("content/site.json");
const { projects } = readJSON("content/projects.json");
const pages = fs
  .readdirSync(path.join(ROOT, "content/pages"))
  .filter((f) => f.endsWith(".json"))
  .map((f) => readJSON(`content/pages/${f}`));

const esc = (s = "") =>
  String(s).replace(/[&<>"']/g, (c) => ({ "&": "&amp;", "<": "&lt;", ">": "&gt;", '"': "&quot;", "'": "&#39;" })[c]);

// Sizes in the content are design pixels on a 1024px-wide canvas. On narrower
// screens the canvas scales, so px values become multiples of --u.
const scalePx = (css) =>
  css.replace(/(font-size|line-height|letter-spacing|padding-top):\s*(-?[\d.]+)px/g, (_, k, n) => `${k}:calc(${n} * var(--u))`);
const styleToCss = (obj = {}) =>
  scalePx(
    Object.entries(obj)
      .filter(([k]) => k !== "font-family")
      .map(([k, v]) => `${k}:${v}`)
      .join(";")
  );

function makeLinker(slug) {
  const depth = slug === "home" ? 0 : 1;
  const up = depth ? "../" : "./";
  return (href) => {
    if (!href || !href.startsWith("/")) return href;
    if (!PREVIEW) return href;
    const [p, hash] = href.split("#");
    const clean = p.replace(/^\/|\/$/g, "");
    const target = clean ? `${up}${clean}/index.html` : `${up}index.html`;
    return hash ? `${target}#${hash}` : target;
  };
}

function renderBlock(b, link, ord = 0) {
  const align = b.x + b.w / 2 < 340 ? "start" : b.x + b.w / 2 > 684 ? "end" : "center";
  const pos = `--x:${b.x};--y:${b.y};--w:${b.w};--h:${b.h};--a:${align};--o:${ord};--r:${b.rotate || 0}deg;z-index:${b.z ?? 1}`;
  const cls = ["b", `b-${b.type}`, b.rock && "rock", b.hover && "grow"].filter(Boolean).join(" ");
  const fixLinks = (html) =>
    html.replace(/href="([^"]*)"/g, (_, h) => `href="${esc(link(h.replace(/&amp;/g, "&")))}"`).replace(/src="(\/[^"]*)"/g, (_, s) => `src="${link(s)}"`);

  if (b.type === "text") {
    return `<div class="${cls}" style="${pos};${styleToCss(b.style)}">${scalePx(fixLinks(b.html))}</div>`;
  }
  if (b.type === "image") {
    const src = PREVIEW ? b.src.replace(/^\//, linkRoot(link)) : b.src;
    const img = `<img src="${esc(src)}" alt="${esc(b.alt || "")}" width="${Math.round(b.w)}" height="${Math.round(b.h)}" loading="lazy" decoding="async">`;
    if (b.rock) return `<button type="button" class="${cls}" style="${pos}" aria-label="Move the rock to see what is under it">${img}</button>`;
    if (b.link) return `<a class="${cls}" style="${pos}" href="${esc(link(b.link))}">${img}</a>`;
    return `<div class="${cls}" style="${pos}">${img}</div>`;
  }
  if (b.type === "shape") {
    const css = [b.fill && `background:${b.fill}`, b.border && `border:${b.border}`, b.radius && `border-radius:${b.radius}px`].filter(Boolean).join(";");
    return `<div class="${cls}" style="${pos};${css}" aria-hidden="true"></div>`;
  }
  if (b.type === "video") {
    if (b.provider === "youtube") {
      const url = `https://www.youtube.com/watch?v=${encodeURIComponent(b.id)}`;
      if (PREVIEW) {
        return `<a class="${cls} yt-card" style="${pos}" href="${url}" target="_blank" rel="noopener"><span class="play" aria-hidden="true"></span><span>${esc(b.title || "Watch on YouTube")}</span></a>`;
      }
      return `<div class="${cls}" style="${pos}"><button type="button" class="yt" data-id="${esc(b.id)}" aria-label="Play ${esc(b.title || "video")}"><img src="https://i.ytimg.com/vi/${esc(b.id)}/hqdefault.jpg" alt="" loading="lazy"><span class="play" aria-hidden="true"></span></button></div>`;
    }
    if (b.src) {
      return `<div class="${cls}" style="${pos}"><video src="${esc(link(b.src))}" controls playsinline preload="metadata"></video></div>`;
    }
    // No video file yet: show nothing on the live site. Add the file to
    // public/video/ and set "src" on the block to make it appear.
    return "";
  }
  return "";
}

const linkRoot = (link) => link("/").replace(/index\.html$/, "");

// Phone reading order: blocks go top to bottom, but a caption or a linked
// label follows the picture it belongs to.
function phoneOrder(blocks) {
  const pics = blocks.filter((b) => b.type === "image" || b.type === "video");
  const parent = new Map();
  for (const t of blocks.filter((b) => b.type === "text")) {
    const linkMatch = t.html.match(/href="([^"]+)"/);
    let p = linkMatch && pics.find((i) => i.link === linkMatch[1]);
    if (!p) {
      p = pics.find((i) => {
        const gap = t.y - (i.y + i.h);
        const overlapX = Math.min(t.x + t.w, i.x + i.w) - Math.max(t.x, i.x);
        return gap >= -12 && gap <= 30 && overlapX > 40 && t.h <= 40;
      });
    }
    if (p) parent.set(t, p);
  }
  const roots = blocks.filter((b) => !parent.has(b)).sort((a, b) => a.y - b.y || a.x - b.x);
  const order = new Map();
  let n = 0;
  for (const r of roots) {
    order.set(r, 2 * n++ + 1);
    for (const [c, p] of parent) if (p === r) order.set(c, 2 * n++ + 1);
  }
  return order;
}

function renderPage(page) {
  const order = phoneOrder(page.blocks);
  const link = makeLinker(page.slug);
  const project = projects.find((p) => p.page === page.slug);
  const title = project ? `${project.client} | ${site.name}` : site.title;
  const description = project ? project.hook : site.description;
  const anchors = Object.entries(site.anchors?.[page.slug] || {})
    .map(([id, y]) => {
      const next = page.blocks.filter((b) => b.y >= y).sort((a, b) => order.get(a) - order.get(b))[0];
      const o = next ? order.get(next) - 1 : 0;
      return `<span class="anchor" id="${esc(id)}" style="--y:${y};--o:${o}"></span>`;
    })
    .join("");
  const nav = site.header.links
    .map((l) => `<a href="${esc(link(l.href))}">${esc(l.label)}</a>`)
    .join('<span class="dot" aria-hidden="true">•</span>');
  const root = linkRoot(link);
  return `<!DOCTYPE html>
<html lang="en">
<head>
<meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>${esc(title)}</title>
<meta name="claude:search" content="A brand strategist's portfolio website with a collage layout of campaign case studies, logos, photos and clickable rocks that reveal research quotes. Monospace type on white, like a designer's scrapbook.">
<meta name="description" content="${esc(description)}">
<meta property="og:title" content="${esc(title)}">
<meta property="og:description" content="${esc(description)}">
<link rel="preconnect" href="https://fonts.googleapis.com">
<link rel="preconnect" href="https://fonts.gstatic.com" crossorigin>
<link rel="stylesheet" href="${esc(site.font.stylesheet)}">
<link rel="stylesheet" href="${root}style.css">
<style>:root{--font:"${site.font.family}",ui-monospace,monospace;--ink:${site.colors.ink};--accent:${site.colors.accent};--bg:${page.background || site.colors.background};--rule:${site.colors.rule}}</style>
</head>
<body>
<header class="top">
  <a class="brand" href="${esc(link("/"))}">${esc(site.header.brand)}</a>
  <nav aria-label="Main">${nav}</nav>
</header>
<main class="canvas" style="--W:${page.width};--H:${page.height}">
${anchors}
${page.blocks.map((b) => renderBlock(b, link, order.get(b))).join("\n")}
</main>
<script src="${root}site.js" defer></script>
</body>
</html>
`;
}

// ---- write output
fs.rmSync(OUT, { recursive: true, force: true });
fs.mkdirSync(OUT, { recursive: true });
fs.cpSync(path.join(ROOT, "public"), OUT, { recursive: true });
fs.copyFileSync(path.join(ROOT, "src/style.css"), path.join(OUT, "style.css"));
fs.copyFileSync(path.join(ROOT, "src/site.js"), path.join(OUT, "site.js"));
for (const page of pages) {
  const dir = page.slug === "home" ? OUT : path.join(OUT, page.slug);
  fs.mkdirSync(dir, { recursive: true });
  fs.writeFileSync(path.join(dir, "index.html"), renderPage(page));
}
console.log(`Built ${pages.length} pages into ${path.relative(ROOT, OUT)}/`);
