// The download page: the date of the newest version, the copy button for phones, and links into closed answers.
(function () {
  "use strict";

  // GitHub knows the newest release. Without an answer, no date is shown.
  fetch("https://api.github.com/repos/Aptyll/sc2bot/releases/latest")
    .then((r) => (r.ok ? r.json() : Promise.reject(r.status)))
    .then((release) => {
      const day = new Date(release.published_at).toLocaleDateString("en-US", { month: "short", day: "numeric" });
      document.getElementById("newest").textContent = `, updated ${day}`;
    })
    .catch(() => {});

  const copy = document.getElementById("copy");
  copy.addEventListener("click", () => {
    const url = location.href.split("#")[0];
    navigator.clipboard.writeText(url).then(() => { copy.textContent = "Link copied"; }, () => { copy.textContent = url; });
  });

  function openAnswer() {
    const answer = location.hash && document.getElementById(location.hash.slice(1));
    if (answer && answer.tagName === "DETAILS") { answer.open = true; answer.scrollIntoView(); }
  }
  addEventListener("hashchange", openAnswer);
  openAnswer();
})();
