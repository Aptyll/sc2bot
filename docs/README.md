# Site

Static site for GitHub Pages. No build step.

## Pages

| File | Page |
| --- | --- |
| `index.html` | Home |
| `project.html` | What was built, results, lessons, what is unproven |
| `strategy.html` | Design reasoning and decision log. Update it when the design changes |
| `notebook.html` | Annotated pictures from `data/annotations.js` |
| `download.html` | Download and play |

Ladder numbers come from `data/ladder.js`. Refresh them with `python tools/ladder_status.py --write`.

The navbar is built by `assets/nav.js` from one list. To add a page, add it there and put
`<header id="site-nav"></header>` and `<script src="assets/nav.js"></script>` in the new page.

## Publishing

GitHub Pages serves the `docs/` folder of `main` at https://aptyll.github.io/sc2bot/. A merge to `main` is live within a few minutes.

## Add an annotated screenshot

1. Drop the image in `docs/images/` (1920x1080 PNG/JPG works well).
2. Add an entry to `docs/data/annotations.js` (copy an existing one).
3. To find marker positions, open the site with `?edit` on the end of the URL
   (e.g. `notebook.html?edit`) and click the image. The coordinates show bottom-right and are copied.

## Preview locally

Just open `docs/index.html` in a browser. No server needed.
