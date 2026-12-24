// Builds the notebook from data/annotations.js.
(function () {
  "use strict";

  const host = document.getElementById("entries");
  const editMode = new URLSearchParams(location.search).has("edit");

  function el(tag, attrs, text) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) node.setAttribute(k, v);
    if (text != null) node.textContent = text;
    return node;
  }

  function picture(item) {
    if (item.clip) return el("div", { class: "media", "data-clip": item.clip, "data-alt": `${item.title}. ${item.text}` });
    const shot = el("div", { class: "media free" });
    const img = el("img", { src: item.image, alt: `${item.title}. ${item.text}`, loading: "lazy" });
    shot.appendChild(img);
    for (const b of item.boxes || []) {
      const box = el("div", { class: "box" });
      Object.assign(box.style, { left: b.x + "%", top: b.y + "%", width: b.w + "%", height: b.h + "%" });
      if (b.label) box.appendChild(el("span", {}, b.label));
      shot.appendChild(box);
    }
    (item.markers || []).forEach((m, i) => {
      const dot = el("button", { class: "marker", type: "button", "aria-label": `${i + 1}: ${m.note}` }, String(i + 1));
      Object.assign(dot.style, { left: m.x + "%", top: m.y + "%" });
      window.showTip(dot, "", m.note);
      shot.appendChild(dot);
    });
    if (editMode) {
      img.style.cursor = "crosshair";
      img.addEventListener("click", (e) => {
        const r = img.getBoundingClientRect();
        const x = ((e.clientX - r.left) / r.width * 100).toFixed(1);
        const y = ((e.clientY - r.top) / r.height * 100).toFixed(1);
        const out = document.getElementById("coord");
        out.hidden = false;
        out.textContent = `${item.id}: { x: ${x}, y: ${y} }`;
        if (navigator.clipboard) navigator.clipboard.writeText(`x: ${x}, y: ${y}`).catch(() => {});
      });
    }
    return shot;
  }

  for (const item of window.ANNOTATIONS || []) {
    const row = el("section", { class: "entry", id: item.id });
    const side = el("div");
    side.append(el("h3", {}, item.title), el("p", {}, item.text));
    if (item.stat) side.append(el("div", { class: item.lost ? "num loss" : "num" }, item.stat), el("p", {}, item.statLabel || ""));
    if (item.caveat) side.append(el("p", { class: "caveat" }, item.caveat));
    if (item.source) {
      const p = el("p", { class: "caveat" });
      p.appendChild(el("a", { href: `https://aiarena.net/matches/${item.source}/` }, "Watch the match"));
      side.append(p);
    }
    row.append(picture(item), side);
    host.appendChild(row);
  }
  // The rows did not exist when the browser looked for the #anchor.
  if (location.hash) { const t = document.getElementById(location.hash.slice(1)); if (t) t.scrollIntoView(); }
})();
