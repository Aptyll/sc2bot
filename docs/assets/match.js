// Draws the match in data/match.js: both armies over time, and the numbered pictures under it.
//   <div class="chart" data-match="chart"></div>
//   <ol class="reel" data-match="steps"></ol>
(function () {
  "use strict";
  const m = window.MATCH;
  if (!m) return;
  const ns = "http://www.w3.org/2000/svg";
  const clock = (s) => `${Math.floor(s / 60)}:${String(Math.round(s % 60)).padStart(2, "0")}`;
  const near = (t) => m.army.reduce((a, b) => (Math.abs(b[0] - t) < Math.abs(a[0] - t) ? b : a));

  document.querySelectorAll('[data-match="steps"]').forEach((list) => {
    m.steps.forEach((s, i) => {
      const li = document.createElement("li"), media = document.createElement("div"), img = document.createElement("img");
      li.id = `step-${i + 1}`;
      media.className = "media";
      Object.assign(img, { loading: "lazy", width: 800, height: 450, alt: `${s.title}, ${clock(s.at)} into the match`, src: `images/${s.img}.jpg` });
      const n = document.createElement("b"), time = document.createElement("time"), h = document.createElement("h3");
      n.className = "no"; n.textContent = i + 1;
      time.textContent = clock(s.at);
      h.textContent = s.title;
      media.append(img, time);
      h.prepend(n);
      li.append(media, h);
      list.appendChild(li);
    });
  });

  // Drawn at the width of its box, so the text stays readable on a phone.
  document.querySelectorAll('[data-match="chart"]').forEach((box) => {
    let width = 0;
    const draw = () => {
      const w = box.clientWidth, h = w < 600 ? 260 : 340, left = 48, right = w < 600 ? 14 : 92, top = 30, bottom = 28;
      if (!w || w === width) return;
      width = w;
      const end = m.army[m.army.length - 1][0], high = 12000;
      const x = (t) => left + (w - left - right) * t / end, y = (v) => top + (h - top - bottom) * (high - v) / high;
      const svg = document.createElementNS(ns, "svg");
      const add = (tag, attrs, text) => {
        const node = document.createElementNS(ns, tag);
        for (const [k, v] of Object.entries(attrs)) node.setAttribute(k, v);
        if (text != null) node.textContent = text;
        return svg.appendChild(node);
      };
      svg.setAttribute("viewBox", `0 0 ${w} ${h}`);
      svg.setAttribute("role", "group");
      svg.setAttribute("aria-label", box.dataset.alt || "Both armies over time");
      for (let v = 0; v <= high; v += 4000) {
        add("line", { class: "rule", x1: left, x2: w - right, y1: y(v), y2: y(v) });
        add("text", { x: left - 8, y: y(v) + 4, "text-anchor": "end" }, v.toLocaleString("en-US"));
      }
      for (let t = 0; t <= end; t += w < 600 ? 240 : 120) add("text", { x: x(t), y: h - 6, "text-anchor": t ? "middle" : "start" }, clock(t));
      const line = (k, cls) => add("path", { class: "line " + cls, d: "M" + m.army.map((r) => `${x(r[0]).toFixed(1)},${y(r[k]).toFixed(1)}`).join("L") });
      line(2, "them");
      line(1, "us");
      if (w >= 600) {
        const last = m.army[m.army.length - 1];
        add("text", { class: "name", x: w - right + 10, y: y(last[1]) + 4 }, "Bulwark");
        add("text", { class: "name", x: w - right + 10, y: y(last[2]) + 4 }, m.them);
      }
      const cross = add("line", { class: "cross", y1: top, y2: h - bottom, visibility: "hidden" });

      // Numbers that would touch move up.
      let before = null;
      m.steps.forEach((s, i) => {
        const cx = Math.max(x(s.at), left + 4);
        let cy = Math.min(y(near(s.at)[1]) - 20, h - bottom - 16);
        if (before && cx - before[0] < 25 && Math.abs(cy - before[1]) < 25) cy = before[1] - 26;
        if (cy < 13) cy = before[1] + 26;
        before = [cx, cy];
        const a = add("a", { href: `#step-${i + 1}`, "aria-label": `Picture ${i + 1}: ${s.title}` });
        for (const node of [add("circle", { class: "step", cx, cy, r: 12 }), add("text", { class: "step", x: cx, y: cy + 5, "text-anchor": "middle" }, i + 1)]) a.appendChild(node);
      });

      const read = document.createElement("div");
      read.className = "read";
      const say = (r) => { read.innerHTML = `<span><i class="us"></i>Bulwark <b>${r[1].toLocaleString("en-US")}</b></span><span><i class="them"></i>${m.them} <b>${r[2].toLocaleString("en-US")}</b></span><span>at <b>${clock(r[0])}</b></span>`; };
      const rest = () => { cross.setAttribute("visibility", "hidden"); say(near(m.steps[7].at)); };
      svg.addEventListener("pointermove", (e) => {
        const r = svg.getBoundingClientRect(), t = ((e.clientX - r.left) * w / r.width - left) / (w - left - right) * end;
        const row = near(Math.max(0, Math.min(end, t)));
        cross.setAttribute("x1", x(row[0])); cross.setAttribute("x2", x(row[0]));
        cross.setAttribute("visibility", "visible");
        say(row);
      });
      svg.addEventListener("pointerleave", rest);
      rest();
      box.replaceChildren(read, svg);
    };
    draw();
    addEventListener("resize", draw);
  });
})();
