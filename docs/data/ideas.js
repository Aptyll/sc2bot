// The ideas page is built from this list. Add new ideas at the top with verdict "testing" and no result yet.
//
// verdict:  "works"    measured, and it helped
//           "mixed"    in the bot, but it does not do its job well enough yet
//           "testing"  being worked on, or in the bot and not measured
//           "dropped"  tried or calculated, not worth it
// picture:  clip: "name" (media/name.mp4 + images/name.jpg), or image: "images/name.jpg",
//           (whole: true shows a wide image uncropped),
//           or bars: [[label, value, unit], ...] for a small bar chart. The last bar is highlighted.
// result:   one short sentence with the number that decided it.

window.IDEAS = [
  { title: "Learn from where units die", verdict: "testing", image: "images/deaths.png", whole: true,
    result: "In three losses, 166 of 219 units died next to our own bases." },
  { title: "Speed mining", verdict: "works", clip: "mining-compare",
    result: "10.6% more minerals per probe." },
  { title: "Trade at home, win on economy", verdict: "mixed", clip: "hold-early",
    result: "Holds well at a battery. Still loses to armies twice its size." },
  { title: "Fake phoenix always scouting", verdict: "mixed", clip: "scout",
    result: "Up 100% of the time in tests, 8% to 100% on the ladder." },
  { title: "Real phoenixes against drops", verdict: "testing", clip: "guard",
    result: "They caught a medivac at 14:12. How much they save is not measured." },
  { title: "A wall that works on any map", verdict: "testing", clip: "wall",
    result: "Plans correctly on 15 maps. Its effect on wins is unknown." },
  { title: "Spread the army out", verdict: "mixed", clip: "clump",
    result: "Spreads while waiting, then packs together in fights." },
  { title: "Cyber core first, fewer zealots", verdict: "testing", image: "images/t-90.jpg",
    result: "Core starts at 1:27 in ladder games. Its effect alone is not measured." },
  { title: "Carry probes by warp prism", verdict: "mixed", image: "images/u-prism.jpg",
    result: "Built, but made no trips in 7 ladder games. It parks in the main base." },
  { title: "Two probes harass from the start", verdict: "dropped",
    bars: [["Enemy income, no harass", 2856, ""], ["With harass and a blocked base", 2211, ""]],
    result: "Slowed Protoss by 12% to 23%, but killed 0 or 1 workers. Not worth the attention." },
  { title: "Cannon at their second base", verdict: "dropped",
    bars: [["Shortest our pylon survived there", 40, "s"], ["Longest", 75, "s"]],
    result: "Never landed. The pylon died before a forge was ready." },
  { title: "Kill the spawning pool before queens", verdict: "dropped",
    bars: [["Pool gains while building", 19.6, "hp/s"], ["Two probes deal", 7.5, "hp/s"]],
    result: "The pool grows faster than two probes can hurt it." }
];
