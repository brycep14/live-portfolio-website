# Bryce Peterson portfolio

A coded rebuild of bryceandrewpeterson.com (originally made in Readymag).
Plain HTML, CSS and a little JavaScript. No frameworks, no dependencies.

## How it's organised

| Folder | What's in it |
| --- | --- |
| `content/site.json` | Name, header links, colours, font, section anchors |
| `content/projects.json` | One entry per project, with candidate **results** for the resume |
| `content/pages/*.json` | Each page as a list of blocks (text, image, video, shape) with positions |
| `public/img/` | All images, cropped and saved as WebP |
| `src/` | The builder (`build.mjs`), styles and the small script |
| `tools/import_readymag.py` | Pulls a published Readymag site into this format |

Pages are collages: every block has `x`, `y`, `w`, `h` in pixels on a 1024px-wide
canvas, exactly like the Readymag original. On tablets the canvas scales down; on
phones the blocks stack in reading order and captions stay with their pictures.

Block options: `"rock": true` makes a picture roll away on click (the "no stone
unturned" game), `"link"` makes it go to a page, `"hover": true` adds a small grow.

## Results and resume

`content/projects.json` holds results found in each project as resume bullets.
Each one starts as `"suggested"`. Mark the ones you like `"picked"` and they can
feed the resume and the project pages.

## Commands

```
npm run build          # builds dist/ for real hosting (clean URLs)
npm run dev            # builds and serves at http://localhost:4321
npm run build:preview  # builds dist-preview/ with plain relative links
npm run import         # re-imports from the live Readymag site (overwrites content/pages)
```

## Editing

Use Portfolio Studio ([edit-portfolio-website](https://github.com/brycep14/edit-portfolio-website))
to move things around, edit text and add pages visually. It saves straight into
`content/` in this repo, and the site rebuilds by itself.

## Hosting (Netlify, free)

`netlify.toml` already holds the settings (build command `node src/build.mjs`, publish folder `dist`).

1. Sign in at netlify.com with GitHub, choose **Add new site → Import an existing project**, and pick this repo.
2. Check the site on its `*.netlify.app` address.
3. In Netlify: **Domain management → Add a domain** → `bryceandrewpeterson.com`.
4. In Porkbun's DNS for the domain, swap the records pointing to Readymag for the ones Netlify lists
   (an ALIAS record for the bare domain and a CNAME for `www`).
5. Once the new site loads on your domain with HTTPS, cancel Readymag.

Any static host works: Cloudflare Pages and Vercel use the same build command and folder.

## Known gaps

- The NSAC page's uploaded video ("You won NSAC district?") could not be downloaded from
  Readymag. Put the file in `public/video/` and set `"src": "/video/<name>.mp4"` on the
  video block in `content/pages/nsac-campaign.json`.
- Images have no alt text yet.
