// Game and bot words in plain English. One list, used twice:
//   words.html shows all of them, and assets/terms.js underlines them in the text of every page and explains them
//   on hover, focus or tap.
//
// word   the name as shown
// also   other forms to find in texts (plurals, short names). Upper and lower case don't matter...
// exact  ...unless this is true, for words that are also normal English
// auto   false: only on words.html, never underlined in texts
// img    optional square picture in docs/images/ (without .jpg)
// text   one or two short sentences for somebody who has never seen the game

window.GLOSSARY = [
  { group: "The basics", words: [
    { word: "Unit", auto: false, img: "u-stalker", text: "Anything that moves and takes orders: a worker, a soldier, a tank, an aircraft." },
    { word: "Race", auto: false, text: "The side you play. There are three, each with its own units and buildings: Protoss, Terran and Zerg." },
    { word: "Protoss", img: "u-zealot", text: "One of the three sides, and the one our bot plays. Aliens with few, strong, expensive units." },
    { word: "Terran", img: "u-marine", text: "One of the three sides. Humans with guns, tanks and transports." },
    { word: "Zerg", img: "u-zergling", text: "One of the three sides. Creatures that come cheap, fast and in swarms." },
    { word: "Fog of war", also: ["fog"], text: "You only see what is near your own units. The rest of the map is dark, for the bot too." },
    { word: "Supply", text: "How much army and how many workers you have. The limit is 200, so a full army can only get better, not bigger." },
    { word: "Upgrade", also: ["upgrades"], text: "Research that makes a kind of unit permanently better, such as sharper weapons." }
  ] },
  { group: "Money and buildings", words: [
    { word: "Minerals", also: ["mineral"], img: "w-minerals", text: "The blue crystals. They pay for everything." },
    { word: "Gas", img: "w-gas", text: "The second kind of money, needed for the better units. It comes from green vents." },
    { word: "Probe", also: ["probes"], img: "u-probe", text: "The Protoss worker. It carries minerals and gas home and starts buildings." },
    { word: "Drone", also: ["drones"], img: "u-drone", text: "The Zerg worker." },
    { word: "SCV", also: ["SCVs"], img: "u-scv", text: "The Terran worker." },
    { word: "Base", auto: false, img: "w-nexus", text: "A main building beside a field of minerals. More bases mean more money, and more places to defend." },
    { word: "Mineral line", also: ["mineral lines"], img: "w-minerals", text: "Where a base's workers go back and forth. Raids aim here, because dead workers earn nothing." },
    { word: "Nexus", also: ["nexuses"], img: "u-nexus", text: "The main building of a Protoss base. Workers are made here and bring their minerals here." },
    { word: "Hatchery", also: ["hatcheries"], img: "u-hatchery", text: "The main building of a Zerg base. It hatches all their units." },
    { word: "Pylon", also: ["pylons"], img: "w-pylon", text: "A crystal that powers the Protoss buildings around it and makes room for more units." },
    { word: "Gateway", also: ["gateways"], img: "u-gateway", text: "Makes the Protoss foot soldiers. Later it can send them straight to any pylon." },
    { word: "Cybernetics Core", also: ["cyber core"], img: "u-cybercore", text: "A Protoss building that unlocks stalkers and most of what comes later." },
    { word: "Forge", also: ["forges"], text: "The Protoss building that improves weapons and armor." },
    { word: "Spawning pool", text: "The building Zerg needs before it can make zerglings, its first soldiers." },
    { word: "Shield battery", also: ["shield batteries"], img: "u-battery", text: "A Protoss building that recharges the shields of units near it. Our bot no longer builds it." },
    { word: "Photon cannon", also: ["photon cannons", "cannon", "cannons"], img: "u-cannon", text: "A Protoss building that shoots. Strong, but it can't move. Our bot no longer builds it." },
    { word: "Chrono boost", also: ["chrono"], text: "A power of the nexus: one building works faster for a short time." }
  ] },
  { group: "Our bot's units", words: [
    { word: "Stalker", also: ["stalkers"], img: "u-stalker", text: "A four-legged shooter that hits ground and air. The core of our bot's army." },
    { word: "Zealot", also: ["zealots"], img: "u-zealot", text: "A swordsman that costs only minerals. It stands in front." },
    { word: "Adept", also: ["adepts"], img: "u-adept", text: "A light shooter that is great against workers and small units. It sends a shadow ahead and can jump to it." },
    { word: "Sentry", also: ["sentries"], img: "u-sentry", text: "A support unit. It makes fake units, and a bubble that weakens shots from afar." },
    { word: "Phoenix", also: ["phoenixes"], img: "u-phoenix", text: "A fast fighter aircraft." },
    { word: "Immortal", also: ["immortals"], img: "u-immortal", text: "A walking gun platform, made to break tanks and other armored units." },
    { word: "Colossus", also: ["colossi"], img: "u-colossus", text: "A tall walker whose beam burns a whole row of small units at once." },
    { word: "Archon", also: ["archons"], text: "A ball of energy made from two templar, Protoss mages. Its attack hits everything around the target." },
    { word: "Disruptor", also: ["disruptors"], text: "Rolls out a ball of energy that explodes seconds later. Whoever doesn't run is gone." },
    { word: "Observer", also: ["observers"], img: "u-observer", text: "A small invisible spy that also sees other invisible units." },
    { word: "Warp prism", img: "u-prism", text: "A flying transport. New soldiers can appear right below it, anywhere on the map." },
    { word: "Void Ray", also: ["void rays"], text: "An aircraft whose beam eats through armor." },
    { word: "Carrier", also: ["carriers"], text: "A huge ship that sends out small drones to fight for it." }
  ] },
  { group: "What it fights", words: [
    { word: "Zergling", also: ["zerglings"], img: "u-zergling", text: "A small, fast Zerg creature. Two for the price of one, and they come by the dozen." },
    { word: "Roach", also: ["roaches"], img: "u-roach", text: "A tough Zerg creature that spits acid." },
    { word: "Ravager", also: ["ravagers"], img: "u-ravager", text: "A Zerg creature that lobs acid from far away. An early sign of an attack." },
    { word: "Hydralisk", also: ["hydralisks"], img: "u-hydralisk", text: "A Zerg shooter that hits ground and air." },
    { word: "Queen", also: ["queens"], img: "u-queen", text: "A big Zerg creature that guards its base and helps it grow." },
    { word: "Marine", also: ["marines"], img: "u-marine", text: "The Terran foot soldier. Cheap, and deadly in a crowd." },
    { word: "Marauder", also: ["marauders"], img: "u-marauder", text: "A heavy Terran soldier with grenades, good against stalkers." },
    { word: "Siege tank", also: ["siege tanks", "tanks"], img: "u-siegetank", text: "A Terran tank that digs in and shells everything from very far away." },
    { word: "Medivac", also: ["medivacs"], text: "A Terran aircraft that heals soldiers and carries them behind your lines." }
  ] },
  { group: "Fighting and planning", words: [
    { word: "Rush", also: ["rushes"], text: "An all-out attack in the first minutes, before the other side has an army." },
    { word: "Scouting", also: ["scout", "scouts"], text: "Going to look what the opponent builds, to prepare for it in time." },
    { word: "Hallucination", also: ["hallucinated"], text: "A fake unit made by a sentry. It can't hurt anyone, but it sees like a real one." },
    { word: "Ramp", text: "A slope between low and high ground. An army squeezes through it a few at a time." },
    { word: "Choke", also: ["chokes"], text: "A narrow way into a base. Few defenders can hold it." },
    { word: "Blink", exact: true, text: "A short jump that stalkers learn. It gets them onto an enemy, or out of trouble." },
    { word: "Warp in", also: ["warp-in", "warp-ins"], text: "Protoss soldiers don't walk out of a building. They appear beside any pylon or warp prism." },
    { word: "Drop", auto: false, text: "Soldiers flown behind your army and unloaded among your workers." },
    { word: "Greedy", text: "Building many bases and few soldiers. It pays off, unless somebody attacks." },
    { word: "Flank", also: ["flanks"], text: "Attacking from the side, so that more of your units can shoot." },
    { word: "Micro", text: "Steering single units in a fight, for example pulling a hurt one back." },
    { word: "Macro", text: "Running the economy: workers, bases and a steady flow of new units." }
  ] },
  { group: "Bots and ranks", words: [
    { word: "Bot", auto: false, text: "A program that plays the game by itself. Ours sees the map as data and sends orders, with no human at the controls." },
    { word: "Blizzard's AI", also: ["built-in AI"], text: "The computer opponent that comes with the game. Its hardest level, CheatInsane, gets extra money." },
    { word: "AI Arena", text: "A website where bots play each other around the clock. Everyone can watch the matches." },
    { word: "Ladder", text: "The ranking. Every match against another bot moves you up or down." },
    { word: "Elo", exact: true, text: "A strength number, known from chess. It goes up with a win and down with a loss, more so if the result is a surprise." },
    { word: "Division", also: ["divisions"], text: "A group of about equally strong bots on the ladder. 1 is the top." },
    { word: "Masters", exact: true, text: "The second-highest league of human players, right below Grandmaster." },
    { word: "Replay", also: ["replays"], text: "A recording of a match that the game can play back from any angle." }
  ] }
];
