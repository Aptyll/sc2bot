// Builds the word list of words.html from data/glossary.js.
(function () {
  "use strict";
  const host = document.getElementById("words");
  function el(tag, cls, text) {
    const node = document.createElement(tag);
    if (cls) node.className = cls;
    if (text != null) node.textContent = text;
    return node;
  }
  for (const g of window.GLOSSARY) {
    const id = g.group.toLowerCase().replace(/[^a-z]+/g, "-");
    const box = el("details");
    box.id = id;
    box.append(el("summary", "", g.group));
    const list = el("ul", "words");
    for (const w of g.words) {
      const row = el("li");
      if (w.img) {
        const img = el("img");
        img.alt = "";
        img.loading = "lazy";
        img.onerror = () => img.remove();
        img.src = `images/${w.img}.jpg`;
        row.append(img);
      }
      const text = el("div");
      text.append(el("b", "", w.word), el("p", "", w.text));
      row.append(text);
      list.append(row);
    }
    box.append(list);
    host.append(box);
  }
  if (location.hash) { const t = document.getElementById(location.hash.slice(1)); if (t) { t.open = true; t.scrollIntoView(); } }
})();
