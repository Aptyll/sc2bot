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
//   section   "tricks" | "strategies" (a section with no entries is hidden)
//   race      "terran" | "protoss" | "zerg" | "any"
//   status    "in bot" | "measured"
//   markers   numbered dots: { x, y, label, note }
//   boxes     highlighted regions: { x, y, w, h, label }
//
// Only add things the bot really does. Ideas go in research/strategies/ideas.md.

window.ANNOTATIONS = [
  {
    id: "speed-mining",
    section: "tricks",
    race: "protoss",
    status: "measured",
    title: "Speed mining",
    summary:
      "A probe left alone slows down before it reaches the minerals. The bot tells each one to run to a point right at the patch, then queues the mining order, so it arrives at full speed.",
    image: "images/speed-mining.jpg",
    markers: [
      { x: 41, y: 69, label: "1", note: "Run to the near edge of the patch, then mine." },
      { x: 48, y: 28, label: "2", note: "Same trick on the way back to the nexus. The green markers are the bot's orders." }
    ],
    boxes: [],
    details: [
      "10.6% more minerals per probe with 16 probes, measured on two maps.",
      "The first version, pictured here, was 8% slower than normal mining because it cancelled its own orders."
    ]
  },
  {
    id: "natural-wall",
    section: "strategies",
    race: "protoss",
    status: "in bot",
    title: "A wall on any map",
    summary:
      "At the start of the game the bot finds the narrowest line an enemy must cross to reach its second base, and plans buildings along it. Nothing is written per map.",
    image: "images/natural-walls.png",
    markers: [
      { x: 17.5, y: 18, label: "1", note: "Gateways and the forge stand across the choke, with a gap so our army can get out." },
      { x: 14.8, y: 23.5, label: "2", note: "A shield battery sits between the wall and the nexus, where it can heal the defenders." },
      { x: 68, y: 60, label: "3", note: "When the choke is very narrow, only a pylon and a battery are placed." }
    ],
    boxes: [],
    details: ["Checked on 24 starting positions across 15 maps. None of the plans seals our own army in."]
  }
];
