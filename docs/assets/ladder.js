// Fills in ladder results from data/ladder.js (refresh it with: python tools/ladder_status.py --write).
//   <div data-ladder="stats">     games won, rank, record against the best bot, games against the friend
//   <div data-ladder="strip">     one bar per ranked match, oldest first: win up, loss down, a line where a day starts
//   <div data-ladder="rating">    the rating after each ranked match as a line, with the story's numbers on it
//   <span data-ladder="text">     "20 wins, 14 losses"
//   <div data-ladder="best">      our unranked test matches against the ten best bots
//   <p data-ladder="note">        date of the numbers, link to the live page
//   <tbody data-ladder="matches"> one row per match
(function () {
  "use strict";
  const d = window.LADDER;
  if (!d) return;

  // The ten best bots of the ladder on 2026-12-24, best first. We played each of them in unranked test matches.
  const best = ["Atlas", "Eris", "Deimos", "negativeZero", "Phobos", "Monoco", "BenBotBC", "ArgoBot", "Xena", "sharkbot"];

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
  const byDate = (a, b) => a.started.localeCompare(b.started);
  const ranked = played.filter((m) => m.ranked).sort(byDate);
  const against = (name) => played.filter((m) => !m.ranked && m.opponent === name).sort(byDate);
  const day = (iso) => `${+iso.slice(8, 10)} Dec`;

  each("stats", (box) => {
    const atlas = against("Atlas"), won = atlas.filter((m) => m.result === "WIN").length;
    for (const [value, label] of [
      [`${d.wins} of ${d.wins + d.losses + d.ties}`, "ranked games won against other bots"],
      [`${d.rank} of ${d.bots}`, "place in the bot league"],
      [`${won} of ${atlas.length}`, "test games won against the league's best bot, the last 3 in a row"],
      ["0", "recorded games against the friend so far"]
    ]) {
      const s = el("div", null, "stat");
      s.append(el("b", value), el("span", label));
      box.appendChild(s);
    }
  });

  each("text", (s) => { s.textContent = `${d.wins} wins, ${d.losses} losses` + (d.ties ? `, ${d.ties} tie${d.ties > 1 ? "s" : ""}` : ""); });

  each("strip", (box) => {
    let today = "";
    for (const m of ranked) {
      if (day(m.started) !== today) {
        if (today) box.appendChild(el("span", day(m.started), "day"));
        today = day(m.started);
      }
      const kind = m.result === "WIN" ? "win" : m.result === "LOSS" ? "loss" : "tie";
      const a = el("a", null, kind);
      a.href = `https://aiarena.net/matches/${m.id}/`;
      a.setAttribute("aria-label", `${word(m)} against ${m.opponent}, ${m.race}, ${m.length}`);
      window.showTip(a, `${word(m)} vs ${m.opponent}`, `${m.race}, ${map(m)}, ${m.length}`);
      box.appendChild(a);
    }
  });

  // Drawn at the width of its box, so the text stays readable on a phone.
  each("rating", (box) => {
    const steps = JSON.parse(box.dataset.steps);   // [[number, matches played by then], ...]
    const rating = [d.elo];
    for (const m of ranked.slice().reverse()) rating.unshift(rating[0] - m.change);
    const low = Math.floor(Math.min(...rating) / 50) * 50, high = Math.ceil((Math.max(...rating) + 10) / 50) * 50;
    const ns = "http://www.w3.org/2000/svg";
    let width = 0;
    const draw = () => {
      const w = box.clientWidth, h = w < 600 ? 230 : 300, left = 44, right = 14, top = 22, bottom = 28;
      if (!w || w === width) return;
      width = w;
      const x = (i) => left + (w - left - right) * i / (rating.length - 1);
      const y = (v) => top + (h - top - bottom) * (high - v) / (high - low);
      const svg = document.createElementNS(ns, "svg");
      svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
      svg.setAttribute("role", "img");
      svg.setAttribute("aria-label", box.dataset.alt);
      const add = (tag, attrs, text) => {
        const node = document.createElementNS(ns, tag);
        for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
        if (text != null) node.textContent = text;
        return svg.appendChild(node);
      };
      for (let v = low; v <= high; v += 50) {
        add("line", { class: "rule", x1: left, x2: w - right, y1: y(v), y2: y(v) });
        add("text", { x: left - 8, y: y(v) + 4, "text-anchor": "end" }, v);
      }
      let today = "";
      ranked.forEach((m, i) => {
        if (day(m.started) === today) return;
        today = day(m.started);
        add("text", { x: x(i), y: h - 6 }, today);
        if (i) add("line", { class: "rule", x1: x(i), x2: x(i), y1: top, y2: h - bottom });
      });
      add("path", { class: "area", d: `M${x(0)},${h - bottom}` + rating.map((v, i) => `L${x(i)},${y(v)}`).join("") + `V${h - bottom}Z` });
      add("path", { class: "line", d: "M" + rating.map((v, i) => `${x(i)},${y(v)}`).join("L") });
      for (const [n, i] of steps) {
        const cx = Math.min(Math.max(x(i), left), w - right), cy = y(rating[i]);
        add("circle", { class: "step", cx, cy, r: 12 });
        add("text", { class: "step", x: cx, y: cy + 5, "text-anchor": "middle" }, n);
      }
      box.replaceChildren(svg);
    };
    draw();
    addEventListener("resize", draw);
  });

  each("best", (box) => {
    best.forEach((name, i) => {
      const games = against(name), row = el("div");
      row.append(el("b", `${i + 1}`), el("span", name), el("small", (games[0] || {}).race));
      const marks = el("div", null, "marks");
      for (const m of games) {
        const a = el("a", null, m.result.toLowerCase());
        a.href = `https://aiarena.net/matches/${m.id}/`;
        a.setAttribute("aria-label", `${word(m)} against ${name}, ${m.length}`);
        window.showTip(a, `${word(m)} vs ${name}`, `${map(m)}, ${m.length}`);
        marks.appendChild(a);
      }
      row.appendChild(marks);
      box.appendChild(row);
    });
  });

  each("note", (p) => {
    const when = new Date(d.updated).toLocaleString("en-US", { dateStyle: "long", timeStyle: "short" });   // the reader's own time
    p.append(`As of ${when}. `);
    const a = el("a", "Today's numbers on AI Arena");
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
