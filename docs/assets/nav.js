// Everything the pages share: the navbar, the "Skip to content" link, the links to the parts of a long page and
// the link to the next page. The pages come from one list.
// To add a page: add an entry here and include this script on the new page
// (<header id="site-nav"></header>, <main> and <script src="assets/nav.js"></script>).
(function () {
  "use strict";

  // In reading order.
  const pages = [
    { href: "words.html", label: "The game" },
    { href: "strategy.html", label: "Strategy" },
    { href: "notebook.html", label: "Notebook" },
    { href: "ideas.html", label: "Ideas" },
    { href: "results.html", label: "Results" },
    { href: "download.html", label: "Play" }
  ];
  const repo = "https://github.com/Aptyll/sc2bot";

  const here = (location.pathname.split("/").pop() || "index").replace(/\.html$/, "") + ".html";

  function link(href, text, cls) {
    const a = document.createElement("a");
    a.href = href;
    a.textContent = text;
    if (cls) a.className = cls;
    if (href === here) a.setAttribute("aria-current", "page");
    return a;
  }

  const main = document.querySelector("main");
  const host = document.getElementById("site-nav");
  if (host) {
    if (main) {
      main.id = main.id || "content";
      main.tabIndex = -1;
      host.before(link(location.pathname + "#" + main.id, "Skip to content", "skip"));
    }
    const bar = document.createElement("div");
    bar.className = "navbar wrap";
    const brand = link("index.html", "Bulwark", "brand");
    const list = document.createElement("nav");
    list.setAttribute("aria-label", "Pages");
    for (const p of pages) if (p.label !== "Play") list.appendChild(link(p.href, p.label));
    list.append(link(repo, "GitHub", "ext"));
    bar.append(brand, list, link("download.html", "Play it", "go"));
    host.classList.add("site-nav");
    host.appendChild(bar);
  }

  const place = ["index.html", ...pages.map((p) => p.href)].indexOf(here);
  const next = pages[place];
  if (main && next) {
    const a = link(next.href, "", "next");
    for (const [tag, text] of [["span", "Next"], ["b", next.label]]) {
      const part = document.createElement(tag);
      part.textContent = text;
      a.append(part, " ");
    }
    main.appendChild(a);
  }

  // Long pages: links to the headings, under the introduction. Waits for the scripts that build the notebook.
  document.addEventListener("DOMContentLoaded", () => {
    const intro = document.querySelector("main > .intro");
    if (!intro || document.getElementById("jump")) return;
    const heads = [...document.querySelectorAll("main h2, main .entry h3")].filter((h) => !h.closest(".steps"));
    if (heads.length < 4) return;
    const list = document.createElement("nav");
    list.className = "parts";
    list.setAttribute("aria-label", "On this page");
    for (const h of heads) {
      const place = h.closest(".entry") || h;
      place.id = place.id || h.textContent.toLowerCase().replace(/[^a-z0-9]+/g, "-");
      list.appendChild(link("#" + place.id, h.textContent));
    }
    intro.appendChild(list);
    if (location.hash) { const t = document.getElementById(location.hash.slice(1)); if (t) t.scrollIntoView(); }
  });
})();
