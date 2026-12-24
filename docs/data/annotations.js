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
    text: "Probes normally brake before they arrive. An extra order just short of the target keeps them at full speed.",
    stat: "+10.6%",
    statLabel: "minerals per probe, 16 probes",
    caveat: "Trails are red where a probe is slow, blue where it is fast."
  },
  {
    id: "scout",
    clip: "scout",
    title: "Hallucinated scout",
    text: "A sentry makes a fake phoenix. It flies in, sees ravagers, and backs out when shot at.",
    stat: "65%",
    statLabel: "of the time from 7:00 to 9:00 had a scout up, middle result of 7 ladder games",
    caveat: "Against Blizzard's AI it was 100%. On the ladder it ranged from 8% to 100%.",
    source: 5222119
  },
  {
    id: "wall",
    clip: "wall",
    title: "Building at the choke",
    text: "The bot finds the narrowest way into its second base, then puts a gateway and batteries behind it.",
    stat: "15 maps",
    statLabel: "planned correctly, 24 starting spots",
    caveat: "It is a partial wall. The army needs a way out.",
    source: 5222096
  },
  {
    id: "wall-maps",
    image: "images/natural-walls.png",
    title: "Same rule, eight maps",
    text: "Nothing here is written by hand for a map. Point at or tap a number.",
    markers: [
      { x: 17.5, y: 18, note: "Gateways and forge across the choke, with a gap for our army" },
      { x: 14.8, y: 23.5, note: "Shield battery between the wall and the nexus" },
      { x: 68, y: 60, note: "Very narrow choke: only a pylon and a battery" }
    ]
  },
  {
    id: "hold",
    clip: "hold-early",
    title: "Holding at a battery",
    text: "The army waits inside the circle, where the shield battery can heal it.",
    stat: "13 for 2",
    statLabel: "units killed and lost in 7 seconds",
    source: 5222096
  },
  {
    id: "guard",
    clip: "guard",
    title: "Phoenix guards",
    text: "Two real phoenixes circle the mineral lines and chase whatever flies in.",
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
    caveat: "Bulwark still won this match. Fixing this is open work.",
    source: 5222096
  },
  {
    id: "finish",
    clip: "finish",
    title: "Finishing",
    text: "Far ahead, the army stops retreating and clears every base. One hidden building would keep the game going.",
    source: 5222096
  }
];
