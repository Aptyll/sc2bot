// Explains game words where they appear. Add this line before </body>, after the scripts that build the page:
//   <script src="assets/terms.js"></script>
// It finds the words of data/glossary.js in the text of <main>, gives the first use of each a dotted underline, and
// shows what it means on hover, focus or tap. Links, buttons, headings (but for unit names) and code are left alone, and so is everything
// inside an element with data-no-terms. In notebook rows and idea cards it starts anew, because people jump between them.
(function () {
  "use strict";
  const SKIP = "a, button, tbody, h1, h2, h3:not(.units h3), code, pre, summary, time, script, style, .tip, [data-no-terms]";
  const FRESH = ".entry, .idea";

  function run() {
    const find = new Map(), names = [];
    for (const g of window.GLOSSARY) for (const w of g.words) {
      if (w.auto === false) continue;
      for (const name of [w.word, ...(w.also || [])]) {
        find.set(name.toLowerCase(), { w, name });
        names.push(name.replace(/[.*+?^${}()|[\]\\]/g, "\\$&"));
      }
    }
    names.sort((a, b) => b.length - a.length);      // "mineral line" before "mineral"
    const pattern = new RegExp(`(?<![\\w-])(?:${names.join("|")})(?![\\w-])`, "gi");

    const bubble = document.createElement("div");
    bubble.className = "word-tip";
    bubble.id = "word-tip";
    bubble.setAttribute("role", "tooltip");
    bubble.hidden = true;
    document.body.appendChild(bubble);
    let open = null;

    function hide() {
      if (open) open.removeAttribute("aria-describedby");
      open = null;
      bubble.hidden = true;
    }
    function show(el, w) {
      if (open === el) return;
      hide();
      bubble.textContent = "";
      if (w.img) {
        const img = document.createElement("img");
        img.alt = "";
        img.onerror = () => img.remove();
        img.src = `images/${w.img}.jpg`;
        bubble.append(img);
      }
      const box = document.createElement("div"), b = document.createElement("b");
      b.textContent = w.word;
      box.append(b, w.text);
      bubble.append(box);
      bubble.hidden = false;
      open = el;
      el.setAttribute("aria-describedby", bubble.id);
      const r = el.getBoundingClientRect(), t = bubble.getBoundingClientRect();
      const bar = document.getElementById("site-nav"), top = bar ? bar.getBoundingClientRect().bottom : 0;
      bubble.style.left = Math.max(8, Math.min(document.documentElement.clientWidth - t.width - 8, r.left + r.width / 2 - t.width / 2)) + "px";
      bubble.style.top = (r.top - t.height - 8 > top ? r.top - t.height - 8 : r.bottom + 8) + "px";
    }

    function mark(text, seen) {
      const s = text.data, out = document.createDocumentFragment();
      let from = 0, hits = 0;
      for (const m of s.matchAll(pattern)) {
        const { w, name } = find.get(m[0].toLowerCase());
        if (seen.has(w) || (w.exact && m[0] !== name)) continue;
        seen.add(w);
        const b = document.createElement("span");   // a real button is a box: a comma after it could start the next line
        b.setAttribute("role", "button");
        b.tabIndex = 0;
        b.className = "term";
        b.textContent = m[0];
        b.addEventListener("mouseenter", () => show(b, w));
        b.addEventListener("focus", () => show(b, w));
        b.addEventListener("click", () => show(b, w));
        b.addEventListener("mouseleave", hide);
        b.addEventListener("blur", hide);
        out.append(s.slice(from, m.index), b);
        from = m.index + m[0].length;
        hits++;
      }
      if (hits) { out.append(s.slice(from)); text.replaceWith(out); }
    }

    const main = document.querySelector("main"), page = new Set(), rows = new Map(), texts = [];
    const walk = document.createTreeWalker(main, NodeFilter.SHOW_TEXT);
    while (walk.nextNode()) if (!walk.currentNode.parentElement.closest(SKIP)) texts.push(walk.currentNode);
    for (const t of texts) {
      const row = t.parentElement.closest(FRESH);
      if (row && !rows.has(row)) rows.set(row, new Set());
      mark(t, row ? rows.get(row) : page);
    }
    addEventListener("scroll", hide, { passive: true });
    addEventListener("keydown", (e) => { if (e.key === "Escape") hide(); });
    document.addEventListener("click", (e) => { if (open && !e.target.closest(".term")) hide(); });
  }

  if (window.GLOSSARY) return run();
  const s = document.createElement("script");
  s.src = "data/glossary.js";
  s.onload = run;
  document.head.appendChild(s);
})();
