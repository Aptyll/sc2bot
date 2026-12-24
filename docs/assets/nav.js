// Everything the pages share: the navbar, the "Skip to content" link, the link to the next page and the
// page list in the footer. All of it comes from one list.
// To add a page: add an entry here and include this script on the new page
// (<header id="site-nav"></header>, <main>, <footer> and <script src="assets/nav.js"></script>).
(function () {
  "use strict";

  // In reading order. "about" is the line on the link to the next page.
  const pages = [
    { href: "strategy.html", label: "Strategy", about: "The plan, followed through one real match" },
    { href: "notebook.html", label: "Notebook", about: "Clips from real matches, with what the bot sees drawn on top" },
    { href: "ideas.html", label: "Ideas", about: "Every theory we tried, and what happened" },
    { href: "results.html", label: "Results", about: "Its wins, its losses and what is still unproven" },
    { href: "download.html", label: "Play", about: "Download the bot and play it on your own PC" }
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
      host.before(link("#" + main.id, "Skip to content", "skip"));
    }
    const bar = document.createElement("div");
    bar.className = "navbar wrap";
    const brand = link("index.html", "", "brand");
    brand.innerHTML = '<svg viewBox="0 0 32 32" width="22" height="22" aria-hidden="true"><path d="M4 4h6v4h3V4h6v4h3V4h6v13c0 6-5 9-12 12C9 26 4 23 4 17z" fill="currentColor"/></svg>Bulwark <span>a StarCraft II bot</span>';
    const list = document.createElement("nav");
    list.setAttribute("aria-label", "Pages");
    for (const p of pages) if (p.label !== "Play") list.appendChild(link(p.href, p.label));
    list.append(link(repo, "GitHub", "ext"), link("download.html", "Play it", "go"));
    bar.append(brand, list);
    host.classList.add("site-nav");
    host.appendChild(bar);
  }

  const next = pages[pages.findIndex((p) => p.href === here) + 1];
  if (main && next) {
    const a = link(next.href, "", "next");
    for (const [tag, text] of [["span", "Next"], ["b", next.label], ["span", next.about]]) {
      const part = document.createElement(tag);
      part.textContent = text;
      a.append(part, " ");
    }
    main.appendChild(a);
  }

  const foot = document.querySelector("body > footer .wrap");
  if (foot) {
    const list = document.createElement("nav");
    list.setAttribute("aria-label", "All pages");
    list.appendChild(link("index.html", "Home"));
    for (const p of pages) list.appendChild(link(p.href, p.label));
    foot.prepend(list);
  }
})();
