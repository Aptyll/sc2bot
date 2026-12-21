// Fills in ladder results from data/ladder.js (refresh it with: python tools/ladder_status.py --write).
//   <div data-ladder="stats">    record, Elo, rank
//   <p data-ladder="note">       date of the numbers, link to the live page
//   <tbody data-ladder="matches"> one row per match
(function () {
  "use strict";
  const d = window.LADDER;
  if (!d) return;

  function el(tag, text, cls) {
    const node = document.createElement(tag);
    if (text != null) node.textContent = text;
    if (cls) node.className = cls;
    return node;
  }
  const each = (name, fn) => document.querySelectorAll(`[data-ladder="${name}"]`).forEach(fn);

  each("stats", (box) => {
    const record = `${d.wins}-${d.losses}` + (d.ties ? `-${d.ties}` : "");
    for (const [value, label] of [
      [record, d.ties ? "wins, losses, ties" : "wins and losses"],
      [String(d.elo), "Elo (bots start at 1600)"],
      [`${d.rank} of ${d.bots}`, "rank by Elo"],
      [`${d.division} of ${d.divisions}`, "division (1 is the top)"]
    ]) {
      const s = el("div", null, "stat");
      s.append(el("b", value), el("span", label));
      box.appendChild(s);
    }
  });

  each("note", (p) => {
    p.append(`Ranked games in ${d.season}, as of ${d.updated}. `);
    const a = el("a", "See the live page");
    a.href = d.botUrl;
    p.append(a, ".");
  });

  each("matches", (body) => {
    for (const m of d.matches) {
      const tr = el("tr");
      const result = m.result.charAt(0) + m.result.slice(1).toLowerCase();
      const cells = [m.started.slice(0, 10), m.opponent, m.race, m.map.replace(/AIE.*$/, ""), m.length,
        m.ranked ? result : `${result} (unranked)`];
      for (const c of cells) tr.appendChild(el("td", c));
      body.appendChild(tr);
    }
  });
})();
