# Site

Static site for GitHub Pages. No build step.

## Pages

| File | Page |
| --- | --- |
| `index.html` | Home |
| `strategy.html` | Strategy: our design thought process (edit the HTML directly) |
| `notebook.html` | Notebook: annotated screenshots from `data/annotations.js` |
| `download.html` | Download / Play (placeholder) |

The navbar is built by `assets/nav.js` from one list. To add a page, add it there and put
`<header id="site-nav"></header>` and `<script src="assets/nav.js"></script>` in the new page.

## Turn it on

GitHub repo → Settings → Pages → Source: "Deploy from a branch", Branch: `main`, Folder: `/docs`.
The site will be at https://aptyll.github.io/sc2bot/.

## Add an annotated screenshot

1. Drop the image in `docs/images/` (1920x1080 PNG/JPG works well).
2. Add an entry to `docs/data/annotations.js` (copy an existing one).
3. To find marker positions, open the site with `?edit` on the end of the URL
   (e.g. `notebook.html?edit`) and click the image. The coordinates show bottom-right and are copied.

## Preview locally

Just open `docs/index.html` in a browser. No server needed.
