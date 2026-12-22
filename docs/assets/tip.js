// One shared tooltip: showTip(element, "Title", "Second line") on hover and keyboard focus.
(function () {
  "use strict";
  const tip = document.createElement("div");
  tip.className = "tip";
  tip.setAttribute("role", "tooltip");
  tip.hidden = true;
  document.body.appendChild(tip);

  function place(el) {
    const r = el.getBoundingClientRect(), t = tip.getBoundingClientRect();
    const x = Math.max(8, Math.min(innerWidth - t.width - 8, r.left + r.width / 2 - t.width / 2));
    const y = r.top - t.height - 8 > 60 ? r.top - t.height - 8 : r.bottom + 8;
    tip.style.left = x + "px";
    tip.style.top = y + "px";
  }
  window.showTip = function (el, title, text) {
    const on = () => {
      tip.textContent = "";
      if (title) { const b = document.createElement("b"); b.textContent = title; tip.appendChild(b); }
      if (text) tip.append(text);
      tip.hidden = false;
      place(el);
    };
    const off = () => { tip.hidden = true; };
    for (const e of ["mouseenter", "focus", "click"]) el.addEventListener(e, on);
    for (const e of ["mouseleave", "blur"]) el.addEventListener(e, off);
  };
  addEventListener("scroll", () => { tip.hidden = true; }, { passive: true });
})();
