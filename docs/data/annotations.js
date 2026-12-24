// The notebook page is built from this list, top to bottom.
//
// To add a clip:   put name.mp4 in docs/media/ and a still name.jpg in docs/images/, then set clip: "name".
// To add an image: put it in docs/images/ (PNG or JPG, ideally 1920x1080) and set image: "images/name.jpg".
//
// Fields:
//   id        unique, used in links (notebook.html#scout)
//   title     a few words
//   text      one sentence: what you are looking at
//   stat      optional number to show large, with statLabel under it
//   lost      optional: true shows the number in the color of a loss
//   caveat    optional: what this does not show, or what still goes wrong
//   source    optional AI Arena match id, linked as "Watch the match"
//   markers   images only, numbered dots: { x, y, note }. The note shows on hover, focus or tap.
//   boxes     images only, highlighted regions: { x, y, w, h, label }
// Positions are percentages of the image (0-100). Open notebook.html?edit and click an image to read them off.
//
// Only add things the bot really does. Ideas go in data/ideas.js.

window.ANNOTATIONS = [
  {
    id: "mining",
    clip: "mining-compare",
    title: "Speed mining",
    text: "No braking before the crystals. Red trails are slow, blue ones fast.",
    stat: "+10.6%",
    statLabel: "minerals per worker"
  },
  {
    id: "atlas",
    clip: "atlas-jump",
    title: "Hunting the best bot's workers",
    text: "16 adepts jump among the workers of Atlas, the best bot of the league.",
    stat: "35 to 14",
    statLabel: "enemy workers alive, 14 seconds apart",
    caveat: "A test match, outside the ranking.",
    source: 5231613
  },
  {
    id: "atlas-map",
    clip: "atlas-map",
    title: "The same win from above",
    text: "Small dots are workers, crosses are deaths.",
    stat: "50 to 5",
    statLabel: "enemy workers alive, 5:06 to 6:24",
    source: 5231613
  },
  {
    id: "scout",
    clip: "scout",
    title: "The fake scout",
    text: "A sentry makes a phoenix that isn't real. It only looks.",
    stat: "65%",
    statLabel: "of the time one was up, 7:00 to 9:00",
    caveat: "Middle of 7 ladder games. It should be 100%.",
    source: 5222119
  },
  {
    id: "ramp",
    image: "images/ramp.jpg",
    title: "Waiting below the ramp",
    text: "They come down a few at a time. All of ours can shoot.",
    stat: "20 for 1",
    statLabel: "killed and lost in 8 seconds",
    source: 5230096
  },
  {
    id: "blink",
    image: "images/blink.jpg",
    title: "Jumping onto the tanks",
    text: "Tanks can't hit what stands right beside them.",
    stat: "26 for 8",
    statLabel: "killed and lost in 18 seconds",
    source: 5230503
  },
  {
    id: "wall",
    clip: "wall",
    title: "Building at the choke",
    text: "It finds the narrowest way in and makes it narrower.",
    stat: "15 maps",
    statLabel: "planned correctly",
    source: 5230096
  },
  {
    id: "wall-maps",
    image: "images/natural-walls.png",
    title: "Same rule, eight maps",
    text: "Yellow is the way in, orange our buildings.",
    markers: [
      { x: 17.5, y: 18, note: "A gap stays open for our own army" },
      { x: 68, y: 60, note: "So narrow that a pylon is enough" }
    ]
  },
  {
    id: "hold",
    clip: "hold-early",
    title: "Holding the second base",
    text: "Zealots in front, stalkers shoot from behind.",
    stat: "24 for 0",
    statLabel: "killed and lost in 6 seconds",
    source: 5231586
  },
  {
    id: "guard",
    clip: "guard",
    title: "Phoenix guards",
    text: "Two phoenixes chase whatever flies to our workers.",
    source: 5224578
  },
  {
    id: "clump",
    clip: "clump",
    title: "How it loses a fight",
    text: "Ours are stuck in a ramp, so few can shoot.",
    stat: "1 for 6",
    lost: true,
    statLabel: "killed and lost in 6 seconds",
    caveat: "Still not solved.",
    source: 5222096
  },
  {
    id: "finish",
    clip: "finish",
    title: "Finishing",
    text: "The match ends when their last building falls.",
    source: 5222096
  }
];
