// Silent looping clips. Put a clip on any page with:
//   <div class="media" data-clip="scout" data-alt="What it shows"></div>
// It uses media/scout.mp4 and the still images/scout.jpg. A clip loads and plays only while it is on
// screen. People who ask their system for less motion get the still and a play button.
(function () {
  "use strict";
  const calm = matchMedia("(prefers-reduced-motion: reduce)").matches;

  const watcher = new IntersectionObserver((entries) => {
    for (const e of entries) {
      const v = e.target;
      if (e.isIntersecting && !v.dataset.stopped) v.play().catch(() => {});
      else v.pause();
    }
  }, { threshold: 0.35 });

  // The stills load a screen before they come into view.
  const near = new IntersectionObserver((entries) => {
    for (const e of entries) if (e.isIntersecting) {
      near.unobserve(e.target);
      const still = `images/${e.target.dataset.clip}.jpg`;
      e.target.style.backgroundImage = `url(${still})`;     // shows while the clip is still loading
      e.target.querySelector("video").poster = still;
    }
  }, { rootMargin: "900px" });

  function mount(host) {
    const name = host.dataset.clip;
    const v = document.createElement("video");
    // Narrow places get the small version, a quarter of the size. A clip without one falls back to the big file.
    const small = host.clientWidth <= 480;
    if (small) v.addEventListener("error", () => { v.src = `media/${name}.mp4`; if (!v.dataset.stopped) v.play().catch(() => {}); }, { once: true });
    Object.assign(v, { src: `media/${small ? "small/" : ""}${name}.mp4`, muted: true, loop: true, playsInline: true, preload: "none" });
    v.setAttribute("aria-label", host.dataset.alt || name);
    host.prepend(v);
    near.observe(host);
    if (host.hasAttribute("data-controls")) { v.controls = true; if (!calm) watcher.observe(v); return; }

    const link = host.closest("a");           // a button inside a link is invalid: the clip just loops there
    if (calm) v.dataset.stopped = "1";
    if (!link) {
      const b = document.createElement("button");
      b.type = "button";
      const show = () => {
        b.className = "play" + (v.paused ? " paused" : "");
        b.setAttribute("aria-label", v.paused ? "Play clip" : "Pause clip");
      };
      const toggle = () => {
        if (v.paused) { delete v.dataset.stopped; v.play().catch(() => {}); }
        else { v.dataset.stopped = "1"; v.pause(); }
      };
      b.addEventListener("click", toggle);
      v.addEventListener("click", toggle);
      v.addEventListener("play", show);
      v.addEventListener("pause", show);
      show();
      host.appendChild(b);
    }
    watcher.observe(v);
  }

  window.mountClips = (root) => root.querySelectorAll("[data-clip]").forEach(mount);
  window.mountClips(document);
})();
