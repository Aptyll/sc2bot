// Builds the ideas page from data/ideas.js.
(function () {
  "use strict";
  const LABEL = { works: "Works", mixed: "Works partly", testing: "Not measured", new: "Not tried yet", dropped: "Dropped" };
  const ideas = window.IDEAS || [];
  const grid = document.getElementById("ideas");
  const bar = document.getElementById("filters");

  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  }

  function picture(i) {
    if (i.bars) {
      const box = el("div", "bars");
      const max = Math.max(...i.bars.map((b) => b[1]));
      i.bars.forEach(([label, value, unit], k) => {
        const row = el("div", k === i.bars.length - 1 ? "hot" : "", label);
        const fill = el("i");
        fill.style.setProperty("--v", value / max * 100);
        row.append(el("b", "", value.toLocaleString("en-US") + (unit ? " " + unit : "")), fill);
        box.appendChild(row);
      });
      return box;
    }
    const m = el("div", i.whole ? "media whole" : "media");
    if (i.clip) { m.dataset.clip = i.clip; m.dataset.alt = i.title; }
    else { const img = el("img"); img.src = i.image; img.alt = ""; img.loading = "lazy"; m.appendChild(img); }
    return m;
  }

  const cards = ideas.map((i) => {
    const card = el("article", "idea");
    card.append(picture(i), el("div", "verdict " + i.verdict, LABEL[i.verdict]), el("h3", "", i.title), el("p", "", i.result));
    grid.appendChild(card);
    return card;
  });

  for (const key of ["all", ...Object.keys(LABEL)]) {
    const n = key === "all" ? ideas.length : ideas.filter((i) => i.verdict === key).length;
    if (!n) continue;
    const b = el("button", "", `${key === "all" ? "All" : LABEL[key]} ${n}`);
    b.type = "button";
    b.setAttribute("aria-pressed", String(key === "all"));
    b.addEventListener("click", () => {
      bar.querySelectorAll("button").forEach((o) => o.setAttribute("aria-pressed", String(o === b)));
      cards.forEach((c, k) => { c.hidden = key !== "all" && ideas[k].verdict !== key; });
    });
    bar.appendChild(b);
  }
})();
