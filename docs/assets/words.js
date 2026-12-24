// Builds the word list of words.html from data/glossary.js.
(function () {
  "use strict";
  const host = document.getElementById("words"), jump = document.getElementById("jump");
  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  }
  for (const g of window.GLOSSARY) {
    const id = g.group.toLowerCase().replace(/[^a-z]+/g, "-");
    const link = el("a", "", g.group);
    link.href = "#" + id;
    jump.append(link);
    const h = el("h2", "", g.group);
    h.id = id;
    const list = el("dl", "words");
    for (const w of g.words) {
      const row = el("div");
      if (w.img) {
        const img = el("img");
        img.alt = "";
        img.loading = "lazy";
        img.onerror = () => img.remove();
        img.src = `images/${w.img}.jpg`;
        row.append(img);
      }
      const text = el("div");
      text.append(el("dt", "", w.word), el("dd", "", w.text));
      row.append(text);
      list.append(row);
    }
    host.append(h, list);
  }
  if (location.hash) { const t = document.getElementById(location.hash.slice(1)); if (t) t.scrollIntoView(); }
})();
