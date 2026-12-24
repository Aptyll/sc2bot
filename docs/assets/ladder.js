// Fills in ladder results from data/ladder.js (refresh it with: python tools/ladder_status.py --write).
//   <div data-ladder="stats">     record, Elo, rank, speed mining gain
//   <div data-ladder="strip">     one bar per ranked match, oldest first: win up, loss down
//   <span data-ladder="text">     "20 wins, 14 losses"
//   <p data-ladder="note">        date of the numbers, link to the live page
//   <tbody data-ladder="matches"> one row per match
(function () {
  "use strict";
  const d = window.LADDER;
  if (!d) return;

  // Bot versions worth marking on the strip: when it went live on the ladder.
  const changes = [{ at: "2026-12-21T19:12:51Z", title: "New version", text: "Wall, constant scouting, second forge" }];

  function el(tag, text, cls) {
    const node = document.createElement(tag);
    if (text != null) node.textContent = text;
    if (cls) node.className = cls;
    return node;
  }
  const each = (name, fn) => document.querySelectorAll(`[data-ladder="${name}"]`).forEach(fn);
  const map = (m) => m.map.replace(/(\d+)?AIE.*$/, "").replace(/([a-z])([A-Z])/g, "$1 $2");
  const word = (m) => m.result.charAt(0) + m.result.slice(1).toLowerCase();
  const played = d.matches.filter((m) => m.result !== "NONE");

  each("stats", (box) => {
    for (const [value, label] of [
      [`${d.wins}-${d.losses}` + (d.ties ? `-${d.ties}` : ""), "ladder wins and losses"],
      [String(d.elo), "Elo, from a start of 1600"],
      [`${d.rank} of ${d.bots}`, "rank among bots"],
      ["+10.6%", "minerals per probe"]
    ]) {
      const s = el("div", null, "stat");
      s.append(el("b", value), el("span", label));
      box.appendChild(s);
    }
  });

  each("text", (s) => { s.textContent = `${d.wins} wins, ${d.losses} losses`; });

  each("strip", (box) => {
    const ranked = played.filter((m) => m.ranked).sort((a, b) => a.started.localeCompare(b.started));
    const pending = changes.slice();
    for (const m of ranked) {
      while (pending.length && Date.parse(m.started) > Date.parse(pending[0].at)) {
        const c = pending.shift(), mark = el("span", null, "change");
        mark.title = `${c.title}: ${c.text}`;
        box.appendChild(mark);
      }
      const kind = m.result === "WIN" ? "win" : m.result === "LOSS" ? "loss" : "tie";
      const a = el("a", null, kind);
      a.href = `https://aiarena.net/matches/${m.id}/`;
      a.setAttribute("aria-label", `${word(m)} against ${m.opponent}, ${m.race}, ${m.length}`);
      window.showTip(a, `${word(m)} vs ${m.opponent}`, `${m.race}, ${map(m)}, ${m.length}`);
      box.appendChild(a);
    }
  });

  each("note", (p) => {
    p.append(`As of ${d.updated}. `);
    const a = el("a", "Live page");
    a.href = d.botUrl;
    p.append(a);
  });

  each("matches", (body) => {
    for (const m of played) {
      const tr = el("tr");
      for (const c of [m.started.slice(0, 10), m.opponent, m.race, map(m), m.length,
        m.ranked ? word(m) : `${word(m)} (unranked)`]) tr.appendChild(el("td", c));
      tr.lastChild.className = m.result.toLowerCase();
      body.appendChild(tr);
    }
  });
})();
