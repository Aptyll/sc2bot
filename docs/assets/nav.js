// The site-wide navbar. One list, used by every page.
// To add a page: add an entry here and include this script on the new page
// (<header id="site-nav"></header> plus <script src="assets/nav.js"></script>).
(function () {
  "use strict";

  const links = [
    { href: "index.html", label: "Home" },
    { href: "notebook.html", label: "Notebook" },
    { href: "strategy.html", label: "Strategy" },
    { href: "ideas.html", label: "Ideas" },
    { href: "results.html", label: "Results" },
    { href: "download.html", label: "Play" }
  ];
  const repo = "https://github.com/Aptyll/sc2bot";

  const here = location.pathname.split("/").pop() || "index.html";
  const host = document.getElementById("site-nav");
  if (!host) return;

  const bar = document.createElement("div");
  bar.className = "navbar wrap";

  const brand = document.createElement("a");
  brand.className = "brand";
  brand.href = "index.html";
  brand.textContent = "Bulwark";
  bar.appendChild(brand);

  const list = document.createElement("nav");
  list.setAttribute("aria-label", "Site");
  for (const l of links) {
    const a = document.createElement("a");
    a.href = l.href;
    a.textContent = l.label;
    if (l.href === here) a.setAttribute("aria-current", "page");
    list.appendChild(a);
  }
  const gh = document.createElement("a");
  gh.href = repo;
  gh.textContent = "GitHub";
  gh.className = "ext";
  list.appendChild(gh);
  bar.appendChild(list);

  host.classList.add("site-nav");
  host.appendChild(bar);
})();
