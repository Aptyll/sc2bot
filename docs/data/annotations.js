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
    text: "Workers normally brake before they arrive. An extra order just short of the target keeps them at full speed.",
    stat: "+10.6%",
    statLabel: "minerals per worker, with 16 workers",
    caveat: "Trails are red where a worker is slow, blue where it is fast."
  },
  {
    id: "atlas",
    clip: "atlas-jump",
    title: "Hunting the best bot's workers",
    text: "An adept can send a ghost of itself ahead, called a shade, and then jump to where it stands. All of them do it at once and land among the workers of Atlas, the best bot of the league.",
    stat: "35 to 14",
    statLabel: "enemy workers alive, 14 seconds apart",
    caveat: "Third win over Atlas, on 24 December. Test games: they don't count for the rating.",
    source: 5231613
  },
  {
    id: "atlas-map",
    clip: "atlas-map",
    title: "The same win from above",
    text: "Small dots are workers, big dots are soldiers, squares are buildings, crosses are deaths. Watch the red line: without workers there is no money, and without money no army.",
    stat: "50 to 5",
    statLabel: "enemy workers alive, from 5:06 to 6:24",
    caveat: "The whole match in half a minute, slower while the attack runs.",
    source: 5231613
  },
  {
    id: "scout",
    clip: "scout",
    title: "The fake scout",
    text: "A sentry makes a phoenix that isn't real. It can't shoot, but it sees. It flies in, spots ravagers, and backs out when shot at.",
    stat: "65%",
    statLabel: "of the time from 7:00 to 9:00 one was in the air, middle result of 7 ladder games up to 22 December",
    caveat: "It should be always. The worst game had 8%, the best 100%.",
    source: 5222119
  },
  {
    id: "ramp",
    image: "images/ramp.jpg",
    title: "Waiting below the ramp",
    text: "Enyo's army has to come down a narrow ramp a few at a time. Our stalkers stand below, where all of them can shoot.",
    stat: "20 for 1",
    statLabel: "units killed and lost in 8 seconds",
    caveat: "Enyo had beaten us before.",
    source: 5230096
  },
  {
    id: "blink",
    image: "images/blink.jpg",
    title: "Jumping onto the tanks",
    text: "Siege tanks hit hard from far away, but not what stands right beside them. So our stalkers use Blink, a short jump, to land next to them.",
    stat: "26 for 8",
    statLabel: "units killed and lost in 18 seconds",
    source: 5230503
  },
  {
    id: "wall",
    clip: "wall",
    title: "Building at the choke",
    text: "The bot finds the narrowest way into its second base, called a choke (yellow), and makes it narrower with a gateway and a pylon.",
    stat: "15 maps",
    statLabel: "planned correctly, from 24 starting spots",
    caveat: "Filmed in the win over Enyo on 24 December. A gap stays open on purpose: our own army has to get out.",
    source: 5230096
  },
  {
    id: "wall-maps",
    image: "images/natural-walls.png",
    title: "Same rule, eight maps",
    text: "The second base seen from above, planned by the bot alone. White is its main building, yellow the narrow way in, orange the buildings that close it. Point at or tap a number.",
    markers: [
      { x: 17.5, y: 18, note: "Buildings across the choke, with a gap for our own army" },
      { x: 14.8, y: 23.5, note: "A shield battery between the wall and the main building of the base. No longer built" },
      { x: 68, y: 60, note: "Here the way in is so narrow that a pylon is enough" }
    ]
  },
  {
    id: "hold",
    clip: "hold-early",
    title: "Holding the second base",
    text: "Zerglings are cheap and fast, but they have to get close. Zealots step in front, and the stalkers behind them shoot.",
    stat: "24 for 0",
    statLabel: "units killed and lost in 6 seconds",
    caveat: "Against Eris, the second best bot of the league, on 24 December. Bulwark won.",
    source: 5231586
  },
  {
    id: "guard",
    clip: "guard",
    title: "Phoenix guards",
    text: "Two real phoenixes circle our workers and chase transports that try to unload soldiers there.",
    caveat: "Against Zerg they are only built once flyers are seen.",
    source: 5224578
  },
  {
    id: "clump",
    clip: "clump",
    title: "How it loses a fight",
    text: "Our stalkers are packed into a ramp, so few can shoot. The hydralisks stand in an arc and all can.",
    stat: "1 for 6",
    lost: true,
    statLabel: "units killed and lost in 6 seconds",
    caveat: "Bulwark still won this match. Its attacks now wait for the slower units, but they still arrive too narrow.",
    source: 5222096
  },
  {
    id: "finish",
    clip: "finish",
    title: "Finishing",
    text: "Far ahead, the army stops retreating and clears every base. A match only ends when the last building is gone, so one hidden building would keep it going.",
    source: 5222096
  }
];
