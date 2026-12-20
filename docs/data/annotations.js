// Every annotated image on the site lives here.
//
// To add one:
//   1. Put the screenshot in docs/images/ (PNG or JPG, ideally 1920x1080).
//   2. Copy an entry below and change it.
//   3. Marker and box positions are percentages of the image (0-100), so they stay
//      in place at any screen size. Open the site with ?edit in the URL and click
//      the image to read off coordinates.
//
// Fields:
//   id        unique, used in links (#speed-mining)
//   section   "tricks" | "strategies" | "races" | "gallery"
//   race      "terran" | "protoss" | "zerg" | "any"
//   status    "idea" | "prototyped" | "in bot" | "measured"
//   markers   numbered dots: { x, y, label, note }
//   boxes     highlighted regions: { x, y, w, h, label }

window.ANNOTATIONS = [
  {
    id: "speed-mining",
    section: "tricks",
    race: "any",
    status: "idea",
    title: "Speed mining",
    summary:
      "Workers move to a spot next to the mineral patch instead of pathing straight to it, skipping the slow-down at the end of each trip.",
    image: "images/placeholder.svg",
    markers: [
      { x: 30, y: 40, label: "1", note: "Move command to a point just in front of the patch." },
      { x: 45, y: 55, label: "2", note: "Gather issued when the worker is within range: no deceleration." },
      { x: 62, y: 62, label: "3", note: "Same trick on the way back to the townhall." }
    ],
    boxes: [{ x: 20, y: 30, w: 50, h: 40, label: "Mineral line" }],
    details: [
      "Expected gain: a few percent more income per worker. Measure it ourselves.",
      "See research/bot-advantages.md."
    ]
  },
  {
    id: "perfect-injects",
    section: "tricks",
    race: "zerg",
    status: "idea",
    title: "Perfect injects and creep",
    summary: "Every queen injects the moment it has energy, and every creep tumor spreads again on cooldown.",
    image: "images/placeholder.svg",
    markers: [
      { x: 40, y: 45, label: "1", note: "Queen injects at 25 energy, every time." },
      { x: 70, y: 35, label: "2", note: "Tumor re-spreads toward the enemy." }
    ],
    boxes: [],
    details: ["Humans miss injects in every fight. The bot never will."]
  },
  {
    id: "stutter-step",
    section: "tricks",
    race: "any",
    status: "idea",
    title: "Stutter step and focus fire",
    summary: "Ranged units move during their weapon cooldown and spread shots so nothing is wasted on overkill.",
    image: "images/placeholder.svg",
    markers: [{ x: 50, y: 50, label: "1", note: "Shoot, step back, shoot." }],
    boxes: [],
    details: []
  },
  {
    id: "timing-attack",
    section: "strategies",
    race: "any",
    status: "idea",
    title: "Safe opener into a perfect timing attack",
    summary: "Standard opening, then one strong push executed with perfect production and micro.",
    image: "images/placeholder.svg",
    markers: [
      { x: 25, y: 70, label: "1", note: "Rally point outside the natural." },
      { x: 75, y: 30, label: "2", note: "Attack target: enemy third or natural." }
    ],
    boxes: [],
    details: ["See research/strategies/ideas.md #1."]
  },
  {
    id: "multi-prong",
    section: "strategies",
    race: "any",
    status: "idea",
    title: "Multi-prong harass",
    summary: "Small squads hit two or three bases at once while the main army holds.",
    image: "images/placeholder.svg",
    markers: [
      { x: 20, y: 25, label: "A", note: "Drop / prism at the main mineral line." },
      { x: 80, y: 70, label: "B", note: "Run-by at the third." }
    ],
    boxes: [],
    details: ["See research/strategies/ideas.md #2."]
  },
  {
    id: "race-detect",
    section: "races",
    race: "any",
    status: "idea",
    title: "Detecting a Random opponent's race",
    summary: "The first enemy unit or building we see tells us the race; the build branches from there.",
    image: "images/placeholder.svg",
    markers: [{ x: 55, y: 45, label: "1", note: "Their scouting worker reveals the race for free." }],
    boxes: [],
    details: ["See research/vs-random.md."]
  }
];
