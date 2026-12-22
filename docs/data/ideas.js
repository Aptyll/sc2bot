// The ideas page is built from this list. Add new ideas at the top with verdict "new" and one line on the plan.
//
// verdict:  "works"    measured, and it helped
//           "mixed"    in the bot, but it does not do its job well enough yet
//           "testing"  being worked on, or in the bot and not measured
//           "new"      not tried yet
//           "dropped"  tried or calculated, not worth it
// picture:  clip: "name" (media/name.mp4 + images/name.jpg), or image: "images/name.jpg",
//           (whole: true shows a wide image uncropped),
//           or bars: [[label, value, unit], ...] for a small bar chart. The last bar is highlighted.
// result:   one short sentence with the number that decided it.

window.IDEAS = [
  { title: "Extra Nexus at the second base for more probes", verdict: "dropped",
    bars: [["Minerals by 10:00, chrono only", 25444, ""], ["With the extra Nexus too", 25121, ""]],
    result: "It never earned back its 400 minerals: we hit the probe limit about a minute after it finishes." },
  { title: "Chrono boost on probes for longer", verdict: "works",
    bars: [["Probes at 6:00, before", 51, ""], ["Chrono until we have enough", 56, ""]],
    result: "Ahead in 8 of 9 test pairs, with no smaller army." },
  { title: "Punish greedy opponents at 10 minutes", verdict: "testing", clip: "finish",
    result: "In the bot. We kill 2.5 for every 1 lost, up from 1.5, but wins barely moved in 9 test games." },
  { title: "Split the army across the outer bases", verdict: "new", image: "images/t-420.jpg",
    result: "Guard the two outermost bases, with one or two stalkers scouting the middle." },
  { title: "Fight wide, with flanks and blink-ins", verdict: "new", image: "images/t-745.jpg",
    result: "Open into an arc before the fight instead of queueing in the ramp." },
  { title: "More unit types", verdict: "new", image: "images/hold-early.jpg",
    result: "Blink stalkers first, then storms, archons and immortals, picked by what scouting finds." },
  { title: "A compact main base", verdict: "new", image: "images/t-385.jpg",
    result: "Tight buildings that never block a path." },
  { title: "Learn its own timings", verdict: "new", image: "images/t-560.jpg",
    result: "Set timings such as the fifth base from past games, not by hand." },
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
