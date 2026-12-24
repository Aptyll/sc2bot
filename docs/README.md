# Site

Static site for GitHub Pages. No build step.

## Pages

| File | Page |
| --- | --- |
| `index.html` | The story with the rating chart, how it plays, a full game, how it was made |
| `results.html` | Ladder record, the ten best bots, what a loss looks like, what is unproven |
| `ideas.html` | Theories about the game and what happened, from `data/ideas.js` |
| `strategy.html` | The plan, as one real match from `data/match.js`. Update it when the design changes |
| `notebook.html` | Annotated clips and pictures from `data/annotations.js` |
| `words.html` | StarCraft II in a minute, and every game word, from `data/glossary.js` |
| `download.html` | Download and play |

`project.html` only redirects old links to `results.html`.

Style: show it, then say it in a few words. Noah asked twice for less text: anything longer goes behind a tap (`data/glossary.js`). A picture or clip first, one number, and any caveat that changes how to read it. If a picture, number or heading already says it, leave the sentence out.

Ladder numbers come from `data/ladder.js`. Refresh them with `python tools/ladder_status.py --write`.

`assets/nav.js` builds the navbar, the link to the next page and, on pages with four or more
headings, the row of links to them. To add a page, add it to the list there and put
`<header id="site-nav"></header>` and `<script src="assets/nav.js"></script>` in the new page.

Every page's `<head>` has the tags for link previews. Change `og:title` together with `<title>`. The preview picture is
`images/preview.jpg`, made from `assets/preview.html`. `404.html` shows for wrong addresses.

## Colors

The site is graphite: everything you read or press is grey or white, and gold and coral appear only in charts, maps and results.
All colors are variables at the top of `assets/style.css`. Use those, not new hex values.

| Variable | Use |
| --- | --- |
| `--bg`, `--raise`, `--raise-2` | Page ground, a card on it, a hover or a panel inside a card |
| `--text`, `--muted` | Main text, secondary text. Both are easy to read on all three grounds |
| `--line`, `--line-2` | Dividers, the border of a button or other control |
| `--us` | Gold, only in data: Bulwark and its wins. Text on gold is `--on-us` |
| `--them` | Coral, only in data: the enemy and our losses |
| `--info` | White marks that explain a picture |
| `--neutral` | The "before" bar beside a gold one |
| `--screen`, `--shade` | Behind footage, labels on top of footage |

Drawings and charts on footage use the same meanings, so a color says the same thing on every page.

## Publishing

GitHub Pages serves the `docs/` folder of `main` at https://aptyll.github.io/sc2bot/. A merge to `main` is live within a few minutes.

## Add an annotated screenshot

1. Drop the image in `docs/images/` (1920x1080 PNG/JPG works well).
2. Add an entry to `docs/data/annotations.js` (copy an existing one).
3. To find marker positions, open the site with `?edit` on the end of the URL
   (e.g. `notebook.html?edit`) and click the image. The coordinates show bottom-right and are copied.

## Explain a word

Every game word is explained in `docs/data/glossary.js`. `assets/terms.js` underlines it wherever it appears in the text of a page
(not in links, headings or tables) and shows the explanation. A new page needs `<script src="assets/terms.js"></script>` as its
last script. Write for somebody who has never seen the game: workers and soldiers, not probes and gateway units.

## Add an idea

Add an entry at the top of `docs/data/ideas.js`. The comment there explains the verdicts and pictures.

## Add a clip

1. Save the video as `docs/media/<name>.mp4` (H.264, 1280x720, no sound, under about 2 MB).
2. Save a still from it as `docs/images/<name>.jpg`.
3. Make the small version for phones and cards (without it they load the big one):
   `ffmpeg -i docs/media/<name>.mp4 -vf scale=768:-2 -crf 28 -an -movflags +faststart docs/media/small/<name>.mp4`
4. Use `clip: "<name>"` in a data file, or `<div class="media" data-clip="<name>" data-alt="What it shows"></div>` in a page.

Clips play only while on screen, and stay still for people who ask their system for less motion. Their stills load just before they come
into view, so scroll through the page before you take a full-page screenshot.

## Preview locally

Just open `docs/index.html` in a browser. No server needed.
