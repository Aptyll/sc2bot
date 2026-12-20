(function () {
  "use strict";

  const data = window.ANNOTATIONS || [];
  const editMode = new URLSearchParams(location.search).has("edit");

  function el(tag, attrs, text) {
    const node = document.createElement(tag);
    for (const [k, v] of Object.entries(attrs || {})) node.setAttribute(k, v);
    if (text != null) node.textContent = text;
    return node;
  }

  function render(item) {
    const race = item.race || "any";
    const card = el("article", { class: "card", id: item.id, "data-race": race });
    card.style.setProperty("--race", `var(--${race})`);

    const shot = el("div", { class: "shot" });
    const img = el("img", { src: item.image, alt: item.title, loading: "lazy" });
    shot.appendChild(img);

    for (const b of item.boxes || []) {
      const box = el("div", { class: "box" });
      Object.assign(box.style, { left: b.x + "%", top: b.y + "%", width: b.w + "%", height: b.h + "%" });
      if (b.label) box.appendChild(el("span", {}, b.label));
      shot.appendChild(box);
    }

    const body = el("div", { class: "body" });
    body.appendChild(el("h3", {}, item.title));
    const tags = el("div", { class: "tags" });
    tags.appendChild(el("span", { class: "tag race" }, race));
    if (item.status) tags.appendChild(el("span", { class: "tag" }, item.status));
    body.appendChild(tags);
    if (item.summary) body.appendChild(el("p", {}, item.summary));

    const notes = el("ol", { class: "notes" });
    (item.markers || []).forEach((m, i) => {
      const label = m.label || String(i + 1);
      const dot = el("button", { class: "marker", type: "button", "aria-label": `Note ${label}` }, label);
      Object.assign(dot.style, { left: m.x + "%", top: m.y + "%" });
      shot.appendChild(dot);

      const li = el("li");
      li.appendChild(el("b", {}, label));
      li.appendChild(el("span", {}, m.note || ""));
      notes.appendChild(li);

      const toggle = (on) => { dot.classList.toggle("active", on); li.classList.toggle("active", on); };
      for (const n of [dot, li]) {
        n.addEventListener("mouseenter", () => toggle(true));
        n.addEventListener("mouseleave", () => toggle(false));
      }
    });
    if (notes.children.length) body.appendChild(notes);

    if (item.details && item.details.length) {
      const ul = el("ul", { class: "details" });
      for (const d of item.details) ul.appendChild(el("li", {}, d));
      body.appendChild(ul);
    }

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

    card.append(shot, body);
    return card;
  }

  document.querySelectorAll(".cards").forEach((container) => {
    const items = data.filter((d) => d.section === container.dataset.section);
    if (!items.length) {
      container.appendChild(el("p", { class: "empty" }, "Nothing here yet. Add an entry in data/annotations.js."));
      return;
    }
    items.forEach((item) => container.appendChild(render(item)));
  });

  document.querySelectorAll(".filters button").forEach((btn) => {
    btn.addEventListener("click", () => {
      document.querySelectorAll(".filters button").forEach((b) => b.classList.toggle("on", b === btn));
      const race = btn.dataset.race;
      document.querySelectorAll(".card").forEach((card) => {
        const r = card.dataset.race;
        card.hidden = !(race === "all" || r === race || r === "any");
      });
    });
  });
})();
