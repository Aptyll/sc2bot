"""Practice Zerg opponents that copy the build orders of ladder games, to compare two versions of the bot.

    python tools/zerg_lab.py --versions new=. old=/path/to/main --seeds 1 2 --out replays/zerg
    python tools/zerg_lab.py --versions new=. --styles roach_flood --maps TorchesAIE_v4 --out replays/one
    python tools/zerg_lab.py --summary replays/zerg/old.jsonl replays/zerg/new.jsonl

The built-in AI attacks in one or two shapes and never floods. These copy the timings, worker counts and army mixes of
Zerg bots from our ladder games (hatcheries, tech, drones and supply per minute were read from the replays), keep
attacking in waves and retreat when a wave is beaten. They answer three or more flyers with hydralisks and spore
crawlers. They are simple: attack-move, no burrow, no drops, no surrounds, so they need help to hit as hard as the 2,000 Elo bots they
copy: every wave gets 40% free units (--bonus). With that, main of 2026-12-24 loses to the copy of Enyo like it did
on the ladder; without it, it wins easily.

Every version plays the same style, map and seed. A game ends when a side is dead or at --time-limit; then "ahead"
compares what both sides have left (army plus 50 per worker). Copy a version to its own folder before a long batch, so
that edits don't leak into running games. Each game runs two clients: 3 at once is the most for 4 cores and 16 GB.
"""

from __future__ import annotations

import argparse
import itertools
import json
import math
import os
import random
import subprocess
import sys
from collections import Counter
from concurrent.futures import ThreadPoolExecutor
from dataclasses import dataclass, field, replace
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
LADDER_MAPS = ["MagannathaAIE_v2", "UltraloveAIE_v2", "LeyLinesAIE_v3", "TorchesAIE_v4", "PersephoneAIE_v4",
               "IncorporealAIE_v4", "PylonAIE_v4"]


@dataclass
class Style:
    build: list = field(default_factory=list)    # (second, structure): hatcheries, extractors, tech
    drones: list = field(default_factory=list)   # (second, drones wanted), straight lines in between
    lings: list = field(default_factory=list)    # (second, zerglings to have out no matter what)
    mix: list = field(default_factory=list)      # (from second, {unit: share of army value})
    upgrades: list = field(default_factory=list)  # (second, upgrade)
    queens: list = field(default_factory=lambda: [(0, 2), (200, 3), (330, 4), (390, 5), (500, 6)])   # (from second, queens)
    waves: list = field(default_factory=list)    # (from second, army value that starts an attack)
    army_from: float = 270                       # before this only the zerglings in `lings`
    react: bool = True                           # answers air units with hydralisks and spore crawlers
    nydus: float = 0                             # from this second on the army comes out of a nydus worm in our main
    harass: int = 0                              # from this many mutalisks on they fly from mineral line to mineral line
    spines: list = field(default_factory=list)   # (from second, spine crawlers in front of each of their two outer bases)
    spores: list = field(default_factory=list)   # (from second, spore crawlers at each base)
    lurkers: int = 0                             # so many hydralisks become lurkers that dig in there too
    lords: int = 0                               # nobody leaves home before there are this many brood lords
    lookout: bool = False                        # it sees our attack leave: from then on every larva becomes army, not only once we are there
    raids: int = 0                               # so many groups of 12 zerglings run into other bases while their army attacks or ours is away
    careful: bool = False                        # attacks the base with the fewest of ours, only if that looks won, and leaves before a fight it would lose
    hosts: int = 0                               # so many swarm hosts that shell the base with the fewest of ours every 43 seconds and are gone before we come
    salvos: list = field(default_factory=list)   # (from second, hosts): the same from nowhere, by the debug interface: the hosts appear, shoot and are gone
    tunnel: float = 0                            # from this second on the hosts come out of a nydus worm near one of our bases, shoot and go back in


STYLES = {
    # Enyo (losses 5223695, 5226966): 3 hatcheries by 2:46, roach warren 2:57, 200 supply at 8:00-9:00, floods from 6:50.
    "roach_flood": Style(
        build=[(47, "HATCHERY"), (56, "EXTRACTOR"), (62, "SPAWNINGPOOL"), (164, "HATCHERY"), (176, "ROACHWARREN"), (199, "EXTRACTOR"),
               (210, "EVOLUTIONCHAMBER"), (265, "EVOLUTIONCHAMBER"), (261, "EXTRACTOR"), (294, "EXTRACTOR"), (312, "HATCHERY"), (339, "EXTRACTOR"), (355, "EXTRACTOR"), (380, "LAIR"), (395, "HATCHERY"),
               (525, "HATCHERY"), (540, "HYDRALISKDEN"), (560, "EXTRACTOR")],
        drones=[(0, 13), (120, 20), (150, 22), (180, 28), (210, 34), (240, 41), (300, 56), (360, 65), (480, 73), (600, 78)],
        lings=[(110, 4), (240, 8), (330, 14)],
        mix=[(0, {"ZERGLING": 1}), (270, {"ROACH": 0.62, "ZERGLING": 0.30, "RAVAGER": 0.08}), (600, {"ROACH": 0.5, "ZERGLING": 0.3, "RAVAGER": 0.1, "HYDRALISK": 0.1})],
        upgrades=[(120, "ZERGLINGMOVEMENTSPEED"), (330, "ZERGMISSILEWEAPONSLEVEL1"), (420, "ZERGMELEEWEAPONSLEVEL1"), (450, "ZERGGROUNDARMORSLEVEL1"),
                  (430, "GLIALRECONSTITUTION"), (560, "ZERGMISSILEWEAPONSLEVEL2")],
        waves=[(405, 1600), (500, 3000), (600, 4000)], army_from=285),
    # LiquidZ (loss 5224640): one-base roach tech into a roach, hydralisk and zergling push at 7:35.
    "roach_hydra": Style(
        build=[(51, "HATCHERY"), (60, "EXTRACTOR"), (62, "SPAWNINGPOOL"), (111, "ROACHWARREN"), (115, "EVOLUTIONCHAMBER"), (150, "EXTRACTOR"), (175, "LAIR"), (232, "HYDRALISKDEN"),
               (250, "EXTRACTOR"), (300, "EXTRACTOR"), (330, "HATCHERY"), (400, "EXTRACTOR"), (480, "HATCHERY"), (500, "EXTRACTOR")],
        drones=[(0, 13), (120, 18), (180, 24), (240, 37), (300, 45), (420, 50), (480, 60), (600, 75)],
        lings=[(110, 4), (240, 8)],
        mix=[(0, {"ZERGLING": 1}), (200, {"ROACH": 0.55, "ZERGLING": 0.45}), (300, {"ROACH": 0.42, "HYDRALISK": 0.36, "ZERGLING": 0.22})],
        upgrades=[(130, "ZERGLINGMOVEMENTSPEED"), (230, "ZERGMISSILEWEAPONSLEVEL1"), (360, "EVOLVEGROOVEDSPINES"), (390, "ZERGMISSILEWEAPONSLEVEL2"), (430, "GLIALRECONSTITUTION")],
        waves=[(445, 3500), (600, 4500)]),
    # WITHOUTNUMBER (loss 5227912): 12 pool, then a normal economy, zerglings and hydralisks from 9:20.
    "pool_macro": Style(
        build=[(18, "SPAWNINGPOOL"), (114, "HATCHERY"), (150, "EXTRACTOR"), (254, "HATCHERY"), (261, "EVOLUTIONCHAMBER"), (276, "EVOLUTIONCHAMBER"), (286, "ROACHWARREN"), (300, "EXTRACTOR"),
               (330, "EXTRACTOR"), (345, "LAIR"), (426, "HYDRALISKDEN"), (440, "EXTRACTOR"), (450, "EXTRACTOR"), (480, "HATCHERY"), (520, "EXTRACTOR")],
        drones=[(0, 12), (1, 12), (60, 13), (120, 15), (180, 18), (240, 26), (300, 32), (360, 45), (420, 56), (480, 65), (600, 75)],
        lings=[(60, 8), (240, 12), (330, 20)],
        mix=[(0, {"ZERGLING": 1}), (300, {"ZERGLING": 0.6, "ROACH": 0.4}), (450, {"ZERGLING": 0.35, "HYDRALISK": 0.45, "ROACH": 0.2})],
        upgrades=[(170, "ZERGLINGMOVEMENTSPEED"), (300, "ZERGMELEEWEAPONSLEVEL1"), (310, "ZERGMISSILEWEAPONSLEVEL1"), (470, "EVOLVEGROOVEDSPINES"), (500, "EVOLVEMUSCULARAUGMENTS")],
        waves=[(65, 200), (110, 1e9), (555, 4200)]),
    # WITHOUTNUMBER again (win 5231083): the same start, but its six zerglings stayed at home until 4:00.
    "pool_home": Style(
        build=[(18, "SPAWNINGPOOL"), (115, "HATCHERY"), (150, "EXTRACTOR"), (247, "HATCHERY"), (251, "HYDRALISKDEN"), (285, "EXTRACTOR"), (287, "EVOLUTIONCHAMBER"),
               (305, "EVOLUTIONCHAMBER"), (376, "ROACHWARREN"), (403, "EXTRACTOR"), (430, "LAIR"), (450, "EXTRACTOR"), (480, "HATCHERY"), (520, "EXTRACTOR")],
        drones=[(0, 12), (1, 12), (60, 16), (120, 17), (165, 19), (180, 24), (210, 29), (240, 32), (300, 40), (360, 45), (420, 56), (480, 65), (600, 75)],
        lings=[(60, 6), (240, 8), (270, 20), (330, 26)],
        mix=[(0, {"ZERGLING": 1}), (300, {"ZERGLING": 0.6, "HYDRALISK": 0.4}), (400, {"ZERGLING": 0.35, "HYDRALISK": 0.45, "ROACH": 0.2})],
        upgrades=[(170, "ZERGLINGMOVEMENTSPEED"), (300, "ZERGMELEEWEAPONSLEVEL1"), (470, "EVOLVEGROOVEDSPINES"), (500, "EVOLVEMUSCULARAUGMENTS")],
        waves=[(1, 1e9), (400, 2500), (555, 4200)]),
    # Murmur, sludgement2 (wins): 3 hatcheries by 1:40, zerglings and many hydralisks, 200 supply at 9:00.
    "ling_hydra": Style(
        build=[(45, "HATCHERY"), (62, "SPAWNINGPOOL"), (70, "EXTRACTOR"), (97, "HATCHERY"), (230, "EVOLUTIONCHAMBER"), (240, "EXTRACTOR"), (260, "LAIR"), (270, "ROACHWARREN"), (300, "EXTRACTOR"),
               (331, "HYDRALISKDEN"), (340, "EXTRACTOR"), (360, "HATCHERY"), (400, "EXTRACTOR"), (430, "EXTRACTOR"), (500, "EXTRACTOR")],
        drones=[(0, 13), (120, 21), (180, 30), (240, 42), (300, 52), (360, 62), (480, 76), (600, 82)],
        lings=[(110, 4), (240, 10), (300, 20)],
        mix=[(0, {"ZERGLING": 1}), (360, {"ZERGLING": 0.35, "HYDRALISK": 0.6, "ROACH": 0.05})],
        upgrades=[(120, "ZERGLINGMOVEMENTSPEED"), (300, "ZERGMISSILEWEAPONSLEVEL1"), (400, "EVOLVEGROOVEDSPINES"), (440, "EVOLVEMUSCULARAUGMENTS"), (480, "ZERGMISSILEWEAPONSLEVEL2")],
        queens=[(0, 2), (170, 3), (240, 4), (300, 6), (400, 8)], waves=[(540, 5000)]),
    # Roach-Timing-V0 (wins): two bases, nothing but roaches, attacks from 6:00.
    "roach_timing": Style(
        build=[(48, "HATCHERY"), (56, "EXTRACTOR"), (64, "SPAWNINGPOOL"), (150, "ROACHWARREN"), (180, "EXTRACTOR"), (215, "EXTRACTOR"), (240, "EXTRACTOR"), (260, "EVOLUTIONCHAMBER"), (300, "LAIR"),
               (480, "HATCHERY"), (600, "HYDRALISKDEN")],
        drones=[(0, 13), (120, 19), (180, 26), (240, 37), (300, 44), (420, 48), (540, 65)],
        lings=[(110, 4), (200, 6)],
        mix=[(0, {"ZERGLING": 1}), (200, {"ROACH": 0.95, "ZERGLING": 0.05})],
        upgrades=[(300, "ZERGMISSILEWEAPONSLEVEL1"), (370, "GLIALRECONSTITUTION"), (480, "ZERGMISSILEWEAPONSLEVEL2")],
        queens=[(0, 2), (200, 3), (400, 4)], waves=[(360, 3000), (520, 3500)]),
    # What a human would try first against a bot: roaches and ravagers from two bases at our door before 4:30, and nothing held back.
    "ravager_allin": Style(
        build=[(47, "HATCHERY"), (54, "EXTRACTOR"), (62, "SPAWNINGPOOL"), (126, "ROACHWARREN"), (138, "EXTRACTOR"), (165, "EXTRACTOR"), (360, "HATCHERY"), (390, "LAIR")],
        drones=[(0, 13), (120, 20), (150, 25), (180, 29), (330, 31), (450, 50)],
        lings=[(110, 4), (195, 8)],
        mix=[(0, {"ZERGLING": 1}), (165, {"ROACH": 0.42, "RAVAGER": 0.38, "ZERGLING": 0.2})],
        upgrades=[(330, "GLIALRECONSTITUTION")],
        queens=[(0, 2), (330, 3)], waves=[(210, 1200), (330, 2200)], army_from=168),
    # Roaches and zerglings out of a nydus worm in the main at about 5:00, and out of the next one when that dies.
    "nydus": Style(
        build=[(47, "HATCHERY"), (54, "EXTRACTOR"), (62, "SPAWNINGPOOL"), (150, "EXTRACTOR"), (170, "ROACHWARREN"), (190, "LAIR"), (205, "EXTRACTOR"), (250, "NYDUSNETWORK"), (420, "HATCHERY")],
        drones=[(0, 13), (120, 20), (150, 26), (200, 33), (300, 37), (450, 50)],
        lings=[(110, 4), (240, 8)],
        mix=[(0, {"ZERGLING": 1}), (228, {"ROACH": 0.7, "ZERGLING": 0.3})],
        upgrades=[(360, "GLIALRECONSTITUTION")],
        queens=[(0, 2), (240, 3), (330, 4)], waves=[(285, 1000), (420, 2200)], army_from=230, nydus=285),
    # A good human: three bases by 2:20, 70 drones at 6:00, only defends until the supply is full, then comes with everything.
    "macro_max": Style(
        build=[(47, "HATCHERY"), (56, "EXTRACTOR"), (62, "SPAWNINGPOOL"), (140, "HATCHERY"), (215, "EXTRACTOR"), (235, "ROACHWARREN"), (240, "EVOLUTIONCHAMBER"), (250, "EVOLUTIONCHAMBER"),
               (252, "EXTRACTOR"), (270, "LAIR"), (280, "EXTRACTOR"), (320, "EXTRACTOR"), (345, "HYDRALISKDEN"), (360, "HATCHERY"), (380, "EXTRACTOR"), (420, "EXTRACTOR"), (540, "HATCHERY"), (560, "EXTRACTOR")],
        drones=[(0, 13), (120, 22), (150, 28), (180, 34), (240, 48), (300, 60), (360, 70), (420, 75), (600, 80)],
        lings=[(110, 6), (240, 12), (300, 20)],
        mix=[(0, {"ZERGLING": 1}), (300, {"ROACH": 0.8, "ZERGLING": 0.2}), (400, {"ROACH": 0.5, "HYDRALISK": 0.45, "RAVAGER": 0.05})],
        upgrades=[(120, "ZERGLINGMOVEMENTSPEED"), (290, "ZERGMISSILEWEAPONSLEVEL1"), (300, "ZERGGROUNDARMORSLEVEL1"), (360, "GLIALRECONSTITUTION"), (420, "EVOLVEGROOVEDSPINES"),
                  (470, "EVOLVEMUSCULARAUGMENTS"), (480, "ZERGMISSILEWEAPONSLEVEL2"), (490, "ZERGGROUNDARMORSLEVEL2")],
        queens=[(0, 2), (170, 4), (240, 5), (300, 6)], waves=[(500, 7500), (690, 7500)], army_from=300),
    # Mutalisks behind zerglings (top bots Eris and Atlas mix them in; our phoenix guards are meant for these).
    "muta_ling": Style(
        build=[(48, "HATCHERY"), (62, "SPAWNINGPOOL"), (66, "EXTRACTOR"), (150, "HATCHERY"), (200, "EVOLUTIONCHAMBER"), (210, "EXTRACTOR"), (225, "LAIR"), (240, "EXTRACTOR"), (285, "SPIRE"), (290, "EXTRACTOR"),
               (300, "EXTRACTOR"), (330, "EXTRACTOR"), (420, "HATCHERY"), (440, "ROACHWARREN")],
        drones=[(0, 13), (120, 20), (180, 28), (240, 40), (300, 52), (420, 66), (540, 76)],
        lings=[(110, 6), (240, 16), (330, 24)],
        mix=[(0, {"ZERGLING": 1}), (390, {"MUTALISK": 0.6, "ZERGLING": 0.4}), (520, {"MUTALISK": 0.35, "ZERGLING": 0.35, "ROACH": 0.3})],
        upgrades=[(110, "ZERGLINGMOVEMENTSPEED"), (260, "ZERGMELEEWEAPONSLEVEL1"), (430, "ZERGMELEEWEAPONSLEVEL2"), (440, "ZERGFLYERWEAPONSLEVEL1")],
        waves=[(400, 2200), (560, 3500)]),
    # Mutalisks as a good human flies them: from mineral line to mineral line, away as soon as enough stalkers are there, home to heal. The
    # rest of the army defends and comes at 9:20.
    "muta_harass": Style(
        build=[(47, "HATCHERY"), (56, "EXTRACTOR"), (62, "SPAWNINGPOOL"), (140, "HATCHERY"), (190, "EXTRACTOR"), (205, "LAIR"), (210, "EVOLUTIONCHAMBER"), (225, "EXTRACTOR"), (235, "EXTRACTOR"), (264, "SPIRE"),
               (290, "EXTRACTOR"), (300, "EXTRACTOR"), (360, "HATCHERY"), (400, "ROACHWARREN"), (430, "EXTRACTOR"), (440, "EXTRACTOR"), (480, "HYDRALISKDEN")],
        drones=[(0, 13), (120, 22), (150, 28), (180, 34), (240, 46), (300, 56), (360, 66), (420, 72), (600, 80)],
        lings=[(110, 6), (240, 16), (330, 30)],
        mix=[(0, {"ZERGLING": 1}), (335, {"MUTALISK": 0.85, "ZERGLING": 0.15}), (500, {"MUTALISK": 0.4, "ROACH": 0.35, "ZERGLING": 0.25})],
        upgrades=[(120, "ZERGLINGMOVEMENTSPEED"), (300, "ZERGMELEEWEAPONSLEVEL1"), (400, "ZERGFLYERWEAPONSLEVEL1")],
        queens=[(0, 2), (170, 4), (300, 6)], waves=[(560, 5000)], harass=8),
    # Atlas, the best bot of the ladder in December 2026, from three of its wins over Protoss bots (5036769, 5227932, 5036243): 90 drones at
    # 6:00 behind 20 zerglings and 6 queens, eight hatcheries by about 7:30, then 50 to 85 more zerglings a minute with a few flyers.
    "atlas": Style(
        build=[(42, "HATCHERY"), (63, "EXTRACTOR"), (66, "SPAWNINGPOOL"), (130, "HATCHERY"), (262, "HATCHERY"), (276, "EXTRACTOR"), (283, "LAIR"), (290, "EXTRACTOR"),
               (294, "EVOLUTIONCHAMBER"), (304, "HATCHERY"), (315, "SPIRE"), (320, "EVOLUTIONCHAMBER"), (330, "INFESTATIONPIT"), (338, "EXTRACTOR"), (345, "EXTRACTOR"),
               (350, "EXTRACTOR"), (356, "HATCHERY"), (368, "HATCHERY"), (379, "HATCHERY"), (420, "HYDRALISKDEN"), (475, "HIVE")],
        drones=[(0, 13), (60, 17), (120, 23), (180, 32), (240, 45), (300, 67), (360, 89), (420, 100)],
        lings=[(110, 2), (240, 12), (300, 17), (360, 23), (410, 34)],
        mix=[(0, {"ZERGLING": 1}), (410, {"ZERGLING": 0.7, "MUTALISK": 0.3}), (540, {"ZERGLING": 0.55, "HYDRALISK": 0.25, "MUTALISK": 0.2})],
        upgrades=[(125, "ZERGLINGMOVEMENTSPEED"), (297, "ZERGMELEEWEAPONSLEVEL1"), (325, "ZERGGROUNDARMORSLEVEL1"), (500, "ZERGLINGATTACKSPEED"),
                  (510, "ZERGMELEEWEAPONSLEVEL2"), (520, "ZERGGROUNDARMORSLEVEL2")],
        queens=[(0, 2), (200, 3), (225, 5), (280, 6), (340, 7)], waves=[(465, 3200)], army_from=410, lookout=True),
    # What a good human tries once attacks don't work: never leaves home, spine crawlers, spore crawlers and lurkers in front of the
    # outer bases, hive as soon as possible and then an army of brood lords.
    "turtle": Style(
        build=[(47, "HATCHERY"), (56, "EXTRACTOR"), (62, "SPAWNINGPOOL"), (140, "HATCHERY"), (190, "EXTRACTOR"), (215, "EVOLUTIONCHAMBER"), (225, "ROACHWARREN"), (245, "EXTRACTOR"), (255, "LAIR"),
               (270, "EXTRACTOR"), (290, "EXTRACTOR"), (330, "HYDRALISKDEN"), (345, "HATCHERY"), (365, "EXTRACTOR"), (375, "LURKERDENMP"), (395, "EXTRACTOR"), (425, "EXTRACTOR"), (430, "INFESTATIONPIT"),
               (470, "SPIRE"), (490, "HIVE"), (590, "GREATERSPIRE")],
        drones=[(0, 13), (120, 22), (150, 28), (180, 34), (240, 48), (300, 60), (360, 70), (420, 75), (600, 78)],
        lings=[(110, 6), (240, 12), (300, 16)],
        mix=[(0, {"ZERGLING": 1}), (285, {"ROACH": 0.8, "ZERGLING": 0.2}), (375, {"HYDRALISK": 0.75, "ROACH": 0.25}), (560, {"CORRUPTOR": 0.7, "HYDRALISK": 0.3})],
        upgrades=[(120, "ZERGLINGMOVEMENTSPEED"), (290, "ZERGMISSILEWEAPONSLEVEL1"), (420, "EVOLVEGROOVEDSPINES"), (470, "EVOLVEMUSCULARAUGMENTS"), (480, "ZERGMISSILEWEAPONSLEVEL2"),
                  (560, "ZERGFLYERARMORSLEVEL1")],
        queens=[(0, 2), (170, 4), (240, 5), (300, 6), (420, 8)], waves=[(0, 1e9)], army_from=285,
        spines=[(300, 1), (390, 3), (480, 5), (600, 7)], spores=[(330, 1), (540, 2), (660, 3)], lurkers=10, lords=8),
}
# The good human once more, but everywhere at once: groups of 12 zerglings run into other bases while its army attacks, or as soon as ours has left.
STYLES["pincer"] = replace(STYLES["macro_max"], lings=[(110, 6), (240, 12), (300, 24), (400, 36), (480, 48)], raids=3, lookout=True)
# And it never takes a bad fight away from home: its army goes where ours isn't, and leaves again when ours comes.
STYLES["patient"] = replace(STYLES["pincer"], waves=[(420, 2500)], careful=True)
# Swarm hosts, a well known way to beat Protoss: they send locusts at the emptiest base from 20 away, every 43 seconds, and are never there
# when somebody comes to look. The rest of the army stays home until it is big.
STYLES["hosts"] = Style(
    build=[(47, "HATCHERY"), (54, "EXTRACTOR"), (62, "SPAWNINGPOOL"), (140, "HATCHERY"), (165, "EXTRACTOR"), (185, "LAIR"), (200, "EXTRACTOR"), (225, "ROACHWARREN"), (246, "INFESTATIONPIT"),
           (250, "EXTRACTOR"), (270, "EVOLUTIONCHAMBER"), (290, "EXTRACTOR"), (345, "HYDRALISKDEN"), (360, "HATCHERY"), (400, "EXTRACTOR"), (450, "EXTRACTOR")],
    drones=[(0, 13), (120, 22), (150, 28), (180, 34), (240, 46), (300, 55), (360, 64), (420, 70), (600, 78)],
    lings=[(110, 6), (240, 12), (300, 16)],
    mix=[(0, {"ZERGLING": 1}), (300, {"ROACH": 0.8, "ZERGLING": 0.2}), (400, {"ROACH": 0.5, "HYDRALISK": 0.45, "RAVAGER": 0.05})],
    upgrades=[(120, "ZERGLINGMOVEMENTSPEED"), (290, "ZERGMISSILEWEAPONSLEVEL1"), (370, "GLIALRECONSTITUTION"), (430, "EVOLVEGROOVEDSPINES"), (480, "ZERGMISSILEWEAPONSLEVEL2")],
    queens=[(0, 2), (170, 4), (240, 5), (300, 6)], waves=[(500, 6000)], army_from=330, hosts=12)
# The cheese that people share online (spawningtool.com build 203756, "1 Base Swarmhost" by Railgan, July 2026): one base, lair at 2:26,
# infestation pit 3:28, nydus network 3:34, hosts from 4:09, a worm near one of our bases from 4:34 and the first locusts at about 4:50.
STYLES["worm_hosts"] = Style(
    build=[(35, "EXTRACTOR"), (62, "SPAWNINGPOOL"), (80, "EXTRACTOR"), (143, "LAIR"), (205, "INFESTATIONPIT"), (212, "NYDUSNETWORK"), (340, "HATCHERY"), (450, "HYDRALISKDEN"), (460, "EXTRACTOR")],
    drones=[(0, 13), (60, 16), (120, 20), (180, 23), (330, 24), (450, 38), (600, 50)],
    lings=[(100, 4), (210, 8), (300, 14), (360, 24)],
    mix=[(0, {"ZERGLING": 1}), (480, {"HYDRALISK": 0.7, "ZERGLING": 0.3})],
    upgrades=[(166, "ZERGLINGMOVEMENTSPEED"), (480, "EVOLVEGROOVEDSPINES")],
    queens=[(0, 1), (360, 2)], waves=[(288, 200)], army_from=300, hosts=14, tunnel=265)
# The same from two bases, half a minute later and with a flood of zerglings around it ("two base swarm host", r/allthingszerg, 2025).
STYLES["worm_hosts2"] = Style(
    build=[(47, "HATCHERY"), (56, "EXTRACTOR"), (62, "SPAWNINGPOOL"), (150, "LAIR"), (155, "EXTRACTOR"), (165, "EXTRACTOR"), (175, "EXTRACTOR"), (210, "INFESTATIONPIT"), (215, "HATCHERY"),
           (250, "NYDUSNETWORK"), (450, "HYDRALISKDEN"), (520, "EXTRACTOR")],
    drones=[(0, 13), (120, 22), (150, 28), (180, 34), (240, 40), (330, 44), (450, 55), (600, 66)],
    lings=[(110, 6), (240, 10), (285, 24), (330, 40), (400, 60)],
    mix=[(0, {"ZERGLING": 1}), (480, {"HYDRALISK": 0.6, "ZERGLING": 0.4})],
    upgrades=[(110, "ZERGLINGMOVEMENTSPEED"), (300, "ZERGMELEEWEAPONSLEVEL1"), (480, "EVOLVEGROOVEDSPINES")],
    queens=[(0, 2), (170, 4)], waves=[(300, 500), (420, 1200)], army_from=290, hosts=16, tunnel=285)
# Only the locusts, as an exam for the defence: a salvo every 43 seconds, whatever we do. Prints what each of them cost us.
STYLES["salvos"] = replace(STYLES["macro_max"], waves=[(0, 1e9)], salvos=[(360, 8), (480, 12), (600, 16)])
# The one-base cheese once more, played without a mistake: nobody ever finds the worm.
STYLES["worm_salvos"] = replace(STYLES["worm_hosts"], hosts=0, tunnel=0, salvos=[(288, 5), (330, 6), (373, 8), (416, 9), (459, 11), (502, 13)])
# The army of roach_hydra stays home until 8:20 and then comes out of worms in our main, while ours stands at the outer bases.
STYLES["nydus_late"] = replace(STYLES["roach_hydra"], build=sorted([*STYLES["roach_hydra"].build, (430, "NYDUSNETWORK")]), waves=[(640, 4500)], nydus=500)
EARLY_DRONES = [(0, 14), (20, 15), (45, 17), (90, 19), (120, 20)]   # every normal opening; a pool before 0:30 has its own numbers
COST = {"ZERGLING": 25, "BANELING": 50, "ROACH": 100, "RAVAGER": 200, "HYDRALISK": 150, "MUTALISK": 200, "CORRUPTOR": 250, "LURKERMP": 300,
        "LURKERMPBURROWED": 300, "BROODLORD": 550, "SWARMHOSTMP": 175}


BUILD_TIME = {"HATCHERY": 71, "EXTRACTOR": 21, "SPAWNINGPOOL": 46, "ROACHWARREN": 39, "BANELINGNEST": 43, "HYDRALISKDEN": 29, "LURKERDENMP": 57, "EVOLUTIONCHAMBER": 25, "SPIRE": 71,
              "INFESTATIONPIT": 36, "NYDUSNETWORK": 36, "ULTRALISKCAVERN": 46}
RESEARCH_TIME = {"ZERGLINGMOVEMENTSPEED": 79, "GLIALRECONSTITUTION": 79, "CENTRIFICALHOOKS": 71, "EVOLVEGROOVEDSPINES": 50, "EVOLVEMUSCULARAUGMENTS": 64, "ZERGLINGATTACKSPEED": 93, "OVERLORDSPEED": 43}


EARLY = 210          # until then six zerglings are an attack


def copied(path: str, key: str) -> tuple[Style, dict]:
    """The game of a person whose recording begins with `key`, written down by observe.py: buildings, drones, queens and upgrades as a
    style, the fighters with their time of birth, and the attacks: when the army was near a building of the Protoss, and which part."""
    with open(path) as f:
        g = next(d for d in map(json.loads, f) if d["f"].split("/")[-1].startswith(key))
    begun = [(b[0] - b[4] * BUILD_TIME.get(b[1], 0), b[1]) for b in g["build"] if b[1] in BUILD_TIME and b[0] > 0]
    seen = {"LAIR": None, "HIVE": None}
    for r in g["rows"]:
        for n in seen:
            if seen[n] is None and (r["u"].get(n) or r["u"].get(n + "*")):
                seen[n] = r["t"]
    if seen["LAIR"]:
        begun.append((seen["LAIR"] - 57, "LAIR"))
    if seen["HIVE"]:
        begun.append((seen["HIVE"] - 71, "HIVE"))
    queens, most = [(0, 0)], 0
    for r in g["rows"]:
        if r["u"].get("QUEEN", 0) > most:
            most = r["u"]["QUEEN"]
            queens.append((max(0, r["t"] - 38), most))
    ups = [(max(0, t - RESEARCH_TIME.get(n, 114 if n.endswith("LEVEL1") else 136 if n.endswith("LEVEL2") else 157 if n.endswith("LEVEL3") else 79)), n) for n, t in g["ups"].items()]
    style = Style(build=sorted((round(t), n) for t, n in begun), drones=[(r["t"], r["w"]) for r in g["rows"]], queens=queens, upgrades=sorted(ups), react=False, army_from=1e9)
    born = []
    for steps, _ in g["life"]:
        born += [(t, kind, steps[i - 1][0] if i else None) for i, (kind, t) in enumerate(steps)]
    g["born"] = sorted((b for b in born if b[1] in COST), key=lambda b: b[0])
    attacks: list[dict] = []
    for r in g["rows"]:
        near = {}
        for k, n in r["near"].items():
            k = k.replace("BURROWED", "")
            near[k] = near.get(k, 0) + n
        size = sum(COST.get(k, 0) * n for k, n in near.items())
        if size >= (150 if r["t"] < EARLY else 250):
            if not attacks or r["t"] - attacks[-1]["end"] > 25:
                attacks.append({"at": r["t"], "end": r["t"], "size": 0, "share": {}})
            now = attacks[-1]
            now["end"] = r["t"]
            if size > now["size"]:
                now["size"] = size
                now["share"] = {k: min(1.0, n / max(1, r["u"].get(k, 0) + r["u"].get(k + "BURROWED", 0))) for k, n in near.items()}
    g["attacks"] = attacks
    return style, g


def between(points: list, t: float) -> float:
    """Value at time t on the straight lines through `points`."""
    before = [p for p in points if p[0] <= t]
    after = [p for p in points if p[0] > t]
    if not before or not after:
        return (before[-1] if before else after[0])[1] if points else 0
    (t0, a), (t1, b) = before[-1], after[0]
    return a + (b - a) * (t - t0) / (t1 - t0)


def latest(points: list, t: float, default):
    """The last entry whose time has come."""
    return next((v for when, v in reversed(points) if when <= t), default)


# ------------------------------------------------------------------ one game --
def play(style_name: str, map_name: str, seed: int, limit: int, bot_dir: str, replay: str | None, bonus: float = 0.0, human: str | None = None) -> dict:
    sys.path.insert(0, bot_dir)
    from sc2 import maps
    from sc2.bot_ai import BotAI
    from sc2.data import Race
    from sc2.ids.ability_id import AbilityId
    from sc2.ids.unit_typeid import UnitTypeId as U
    from sc2.ids.upgrade_id import UpgradeId
    from sc2.main import run_game
    from sc2.player import Bot
    from sc2.position import Point2

    from bot.main import BulwarkBot

    style, game = copied(human, style_name) if human else (STYLES[style_name], {})
    army_types = {U[n] for n in COST}
    halls = {U.HATCHERY, U.LAIR, U.HIVE}
    MORPHED = {"HIVE": (U.LAIR, (200, 150), AbilityId.UPGRADETOHIVE_HIVE), "GREATERSPIRE": (U.SPIRE, (100, 150), AbilityId.UPGRADETOGREATERSPIRE_GREATERSPIRE)}
    air = {U.VOIDRAY, U.TEMPEST, U.CARRIER, U.PHOENIX, U.ORACLE, U.MOTHERSHIP}
    theirs = {"army": 0.0, "drones": 0, "supply": 0, "halls": 0, "bank": [0, 0], "larva": 0, "units": {}, "waves": [], "coming": False, "ours_at": [], "natural": None, "gate": None}

    class Flock:
        """Mutalisks that kill probes and never stay for a fight they don't win. They know what they saw in the last 12 seconds."""

        SHOOTS_UP = {U.STALKER: 1.0, U.SENTRY: 0.4, U.PHOENIX: 1.0, U.ARCHON: 3.0, U.VOIDRAY: 1.0, U.CARRIER: 3.0, U.PHOTONCANNON: 1.3, U.TEMPEST: 1.0, U.HIGHTEMPLAR: 1.5}

        def __init__(self, bot: BotAI):
            self.bot = bot
            self.seen: dict[int, tuple[float, Point2, float]] = {}
            self.way: list[Point2] = []
            self.goal: Point2 | None = None
            self.out = self.healing = False
            self.came_at = self.hits = 0
            self.visited: dict[Point2, float] = {}

        def danger(self, at: Point2, reach: float = 9.5) -> float:
            return sum(w for _, p, w in self.seen.values() if p.distance_to(at) < reach)

        def lines(self) -> list[Point2]:
            """A point behind the mineral line of each of their bases, where walking units come last."""
            out = []
            for n in self.bot.enemy_structures(U.NEXUS):
                patches = self.bot.mineral_field.closer_than(10, n.position)
                if n.build_progress > 0.99 and patches:
                    out.append(n.position.towards(patches.center, 9))
            return out

        def route(self, a: Point2, b: Point2) -> list[Point2]:
            """Straight, or over one or two corners of the map if stalkers are on the way."""
            area = self.bot.game_info.playable_area
            corners = [Point2((x, y)) for x in (area.x + 2, area.x + area.width / 2, area.x + area.width - 2)
                       for y in (area.y + 2, area.y + area.height / 2, area.y + area.height - 2)]
            def cost(points: list[Point2]) -> float:
                total = 0.0
                for p, q in zip(points, points[1:]):
                    long = p.distance_to(q)
                    total += long + sum(6 * self.danger(p.towards(q, d), 9) for d in range(4, int(long) - 7, 4))
                return total
            ways = [[a, b]] + [[a, c, b] for c in corners] + [[a, c, d, b] for c in corners for d in corners if c != d]
            return min(ways, key=cost)[1:]

        def fly(self) -> None:
            bot = self.bot
            mutas = bot.units(U.MUTALISK)
            now = bot.time
            for e in bot.enemy_units | bot.enemy_structures(U.PHOTONCANNON):
                if e.type_id in self.SHOOTS_UP and not e.is_hallucination:
                    self.seen[e.tag] = (now, e.position, self.SHOOTS_UP[e.type_id])
            self.seen = {t: v for t, v in self.seen.items() if now - v[0] < 12}
            home = bot.start_location
            if not mutas or not self.out and mutas.amount < style.harass:
                self.out = False
                for m in mutas:
                    if m.distance_to(home) > 8:
                        m.move(home)
                return
            self.out = True
            center = mutas.center
            fit = sum(m.health_percentage for m in mutas) / mutas.amount
            self.healing = fit < (0.9 if self.healing else 0.45)
            if self.healing:
                self.goal = None
                for m in mutas:
                    if m.distance_to(home) > 6 and bot.state.game_loop % 16 < 4:
                        m.move(home)
                return
            strong = 0.33 * mutas.amount
            here = self.danger(center)
            lines = self.lines()
            if not lines:
                for m in mutas:
                    m.attack(bot.enemy_structures.closest_to(center).position if bot.enemy_structures else bot.enemy_start_locations[0])
                return
            arrived = self.goal is not None and not self.way
            if self.goal is None or here > strong or arrived and not bot.enemy_units(U.PROBE).closer_than(11, center) and now - self.came_at > 2:
                if self.goal is not None and arrived:
                    self.visited[self.goal] = now
                old = self.goal
                choices = [p for p in lines if p != old] or lines
                if self.goal is None or arrived or here > strong and not getattr(self, "fled", False):
                    self.goal = min(choices, key=lambda p: 20 * self.danger(p, 12) + center.distance_to(p) * 0.5 - min(60, now - self.visited.get(p, 0)))
                    self.way = self.route(center, self.goal)
                    self.fled = here > strong
                    self.hits += 1
                    print(f"MUTAS {bot.time:.0f} s: {mutas.amount} at {center.rounded}, {here:.1f} against them, on to {self.goal.rounded}", flush=True)
            if self.way:
                if center.distance_to(self.way[0]) < 4:
                    self.way.pop(0)
                    if not self.way:
                        self.came_at, self.fled = now, False
                if self.way:
                    spread = max(m.distance_to(center) for m in mutas) > 9 and here == 0
                    for m in mutas:
                        m.move(center if spread and m.distance_to(center) > 6 else self.way[0])
                    return
            alone = [e for e in bot.enemy_units if e.type_id in self.SHOOTS_UP and e.distance_to(center) < 8]
            probes = sorted(bot.enemy_units(U.PROBE).closer_than(11, center), key=lambda w: w.distance_to(center))
            targets = [[e, (e.health + e.shield) / 8] for e in alone] + [[w, (w.health + w.shield) / 8.5] for w in probes]
            for m in mutas:
                if m.weapon_cooldown > 6:
                    continue
                t = next((t for t in targets if t[1] > 0), None)
                if t is None:
                    m.move(self.goal)
                    continue
                t[1] -= 1
                m.attack(t[0])

    class Raiders:
        """Groups of 12 zerglings that run into mineral lines where nobody stands: timed with the attack of their army, as soon as ours has
        left home, and every 40 seconds when a base stands empty. They kill probes until more than three units are there, then run on to the
        next base. They always know where our units are, like somebody with an overlord or a zergling at every corner."""

        WORTH = {U.ZEALOT: 100, U.ADEPT: 125, U.STALKER: 175, U.SENTRY: 75, U.IMMORTAL: 375, U.COLOSSUS: 500, U.ARCHON: 400, U.CARRIER: 600,
                 U.VOIDRAY: 300, U.HIGHTEMPLAR: 150, U.DARKTEMPLAR: 250, U.PHOTONCANNON: 150}

        def __init__(self, bot: BotAI):
            self.bot = bot
            self.groups: list[dict] = []
            self.visited: dict[Point2, float] = {}
            self.away_since: float | None = None
            self.last = 0.0

        @property
        def tags(self) -> set[int]:
            return {t for g in self.groups for t in g["tags"]}

        def danger(self, at: Point2, reach: float) -> float:
            return sum(self.WORTH.get(kind, 0) for kind, p in theirs["ours_at"] if p.distance_to(at) < reach)

        def lines(self) -> dict[Point2, Point2]:
            """The middle of the mineral line of each of their bases that works, and the nexus."""
            out = {}
            for n in self.bot.enemy_structures(U.NEXUS):
                patches = self.bot.mineral_field.closer_than(10, n.position)
                if n.build_progress > 0.99 and patches:
                    out[n.position.towards(patches.center, 5)] = n.position
            return out

        def route(self, a: Point2, b: Point2) -> list[Point2]:
            """Straight, or over one or two base spots that lead around their army."""
            def cost(points: list[Point2]) -> float:
                total = 0.0
                for p, q in zip(points, points[1:]):
                    long = p.distance_to(q)
                    total += long + sum(0.1 * self.danger(p.towards(q, d), 12) for d in range(4, int(long) - 9, 5))
                return total
            spots = [e for e in self.bot.expansion_locations_list if 15 < e.distance_to(b) < 60 and e.distance_to(self.bot.enemy_start_locations[0]) > 30]
            ways = [[a, b]] + [[a, c, b] for c in spots] + [[a, c, d, b] for c in spots for d in spots if c != d]
            return min(ways, key=cost)[1:]

        def pick(self, at: Point2, last: Point2 | None, taken: list[Point2], front: Point2 | None) -> Point2 | None:
            now = self.bot.time
            lines = [p for p, nexus in self.lines().items() if p != last and nexus != front] or list(self.lines())
            if not lines:
                return None
            return min(lines, key=lambda p: 0.1 * self.danger(p, 12) + 0.4 * at.distance_to(p) + 100 * (p in taken) - min(40, now - self.visited.get(p, 0)))

        def run(self) -> None:
            bot, now = self.bot, self.bot.time
            lings = bot.units(U.ZERGLING)
            for g in self.groups:
                g["tags"] &= lings.tags
                if len(g["tags"]) < 3:
                    print(f"RAID {now:.0f} s: group {g['n']} is dead after {now - g['from']:.0f} s", flush=True)
            self.groups = [g for g in self.groups if len(g["tags"]) >= 3]
            # Our army is gone: now. Theirs attacks: so that both arrive together.
            self.away_since = None if not theirs["coming"] else self.away_since or now
            away = self.away_since is not None and now - self.away_since > 6
            front = bot.enemy_structures(U.NEXUS).closest_to(bot.townhalls.closest_to(bot.enemy_start_locations[0])).position if bot.enemy_structures(U.NEXUS) else None
            main = bot.units.tags_in(bot.group) if bot.attacking else None
            free = lings.tags_not_in(self.tags)
            if free.amount >= 12 and len(self.groups) < style.raids and front is not None and self.lines():
                mine = free.closest_n_units(free.center, 12)
                goal = self.pick(mine.center, None, [g["goal"] for g in self.groups], None if away else front)
                together = main and 1.3 * mine.center.distance_to(goal) / 6.5 >= 1.2 * main.center.distance_to(front) / 3.6
                empty = now > 390 and now - self.last > 40 and self.danger(goal, 15) < 200
                if away or together or empty:
                    self.last = now
                    n = max((g["n"] for g in self.groups), default=0) + 1
                    self.groups.append({"n": n, "tags": set(mine.tags), "goal": goal, "way": self.route(mine.center, goal), "came": now, "from": now, "killed": 0})
                    print(f"RAID {now:.0f} s: group {n} runs to {goal.rounded}, {'our army is away' if away else 'with the attack' if together else 'nobody there'}", flush=True)
            for g in self.groups:
                us = lings.tags_in(g["tags"])
                center = us.center
                if g["way"]:
                    if center.distance_to(g["way"][0]) < 5 or us.closer_than(4, g["way"][0]).amount > 5:
                        g["way"].pop(0)
                        g["came"] = now
                    else:
                        late = us.furthest_to(center).distance_to(center) > 9 and center.distance_to(g["goal"]) > 25 and not self.danger(center, 11)
                        for z in us:
                            z.move(center if late and z.distance_to(g["way"][0]) < center.distance_to(g["way"][0]) - 4 else g["way"][0])
                        continue
                    if g["way"]:
                        continue
                probes = bot.enemy_units(U.PROBE).closer_than(12, center)
                if self.danger(center, 9) > 550 or not probes and now - g["came"] > 1.5:
                    self.visited[g["goal"]] = now
                    goal = self.pick(center, g["goal"], [o["goal"] for o in self.groups if o is not g], front if main else None)
                    if goal is not None:
                        print(f"RAID {now:.0f} s: group {g['n']}, {us.amount} left, {self.danger(center, 9):.0f} against it, {probes.amount} probes in reach, on to {goal.rounded}", flush=True)
                        g["goal"], g["way"], g["came"] = goal, self.route(center, goal), now
                    continue
                left = [[w, (w.health + w.shield) / 5] for w in probes]
                for z in us:
                    if z.weapon_cooldown > 4 and z.is_attacking:
                        continue
                    open_ones = [w for w in left if w[1] > 0]
                    if open_ones:
                        w = min(open_ones, key=lambda w: w[0].distance_to(z))
                        w[1] -= 2
                        z.attack(w[0])
                    else:
                        z.move(g["goal"])

    class Hosts:
        """Swarm hosts: walk to a place 20 away from the base with the fewest of ours, let their locusts out, go away again. Locusts live 18
        seconds and there are new ones every 43. They go for the nexus, or for us if we stand there."""

        AWAY, COOLDOWN = 20.0, 43.0

        def __init__(self, bot: BotAI):
            self.bot = bot
            self.ready_at: dict[int, float] = {}
            self.goal: Point2 | None = None
            self.spot: Point2 | None = None
            self.salvos = 0
            self.lost = 0
            self.next = 0.0
            self.cast_at: float | None = None
            self.hit: dict[Point2, float] = {}
            self.worm: Point2 | None = None
            self.stood = False
            self.worms = 0
            self.next_worm = self.ordered_at = self.looked_at = 0.0
            self.salvo_at: float | None = None

        def danger(self, at: Point2, reach: float) -> float:
            return self.bot.raiders.danger(at, reach)

        def places(self, base: Point2, ways: tuple = (18, 20, 22)) -> list[Point2]:
            """Ground this far from a base where hosts can stand."""
            out = []
            for k in range(24):
                for far in ways:
                    p = Point2((base.x + far * math.cos(k * math.pi / 12), base.y + far * math.sin(k * math.pi / 12)))
                    if self.bot.game_info.playable_area.x < p.x < self.bot.game_info.playable_area.right and self.bot.game_info.playable_area.y < p.y < self.bot.game_info.playable_area.top \
                            and self.bot.in_pathing_grid(p):
                        out.append(p)
            return out

        async def choose(self, center: Point2) -> None:
            bot = self.bot
            home = bot.townhalls.closest_to(bot.enemy_start_locations[0]).position
            best = None
            for n in bot.enemy_structures(U.NEXUS):
                spots = [p for p in self.places(n.position) if self.danger(p, 15) < 200]
                if not spots:
                    continue
                walks = await bot.client.query_pathings([[center, p] for p in spots])
                near = [(d, p) for d, p in zip(walks, spots) if d > 0]
                if not near:
                    continue
                d, p = min(near, key=lambda x: x[0] + 0.02 * self.danger(x[1], 24))
                cost = d + 0.02 * self.danger(n.position, 16) + 0.3 * n.position.distance_to(home)
                if best is None or cost < best[0]:
                    best = (cost, n.position, p)
            self.goal, self.spot = (best[1], best[2]) if best else (None, None)

        async def from_nowhere(self) -> None:
            bot, now = self.bot, self.bot.time
            hosts = bot.units(U.SWARMHOSTMP)
            if hosts and self.cast_at is not None and now > self.cast_at + 1.2:
                await bot.client.debug_kill_unit(hosts.tags)
            elif hosts and self.cast_at is None and self.goal is not None:
                for h in hosts:
                    h(AbilityId.EFFECT_SPAWNLOCUSTS, h.position.towards(self.goal, 5))
                self.cast_at = now
            elif not hosts and now >= max(self.next, style.salvos[0][0]) and bot.enemy_structures(U.NEXUS):
                bases = [n.position for n in bot.enemy_structures(U.NEXUS) if n.build_progress > 0.99]
                base = min(bases, key=lambda b: self.danger(b, 20) - 5 * (now - self.hit.get(b, 0)), default=None)
                spots = [p for p in self.places(base, (22, 24, 26)) if self.danger(p, 12) < 1] if base else []
                walks = await bot.client.query_pathings([[p, base.towards(p, 4)] for p in spots]) if spots else []
                near = [(d, p) for d, p in zip(walks, spots) if 0 < d < 36]
                self.next = now + (self.COOLDOWN if near else 3)
                if near:
                    d, spot = min(near, key=lambda x: x[0] - 0.4 * x[1].distance_to(bot.enemy_start_locations[0]))
                    n = latest(style.salvos, now, 0)
                    self.goal, self.cast_at, self.hit[base] = base, None, now
                    self.salvos += 1
                    theirs["salvo"] = (now, base, self.salvos, n)
                    await bot.client.debug_create_unit([[U.SWARMHOSTMP, n, spot, bot.player_id]])
                    print(f"SALVO {self.salvos} at {now:.0f} s: {n} hosts at {spot.rounded}, {d:.0f} on foot from the base at {base.rounded}, {self.danger(base, 16):.0f} of ours there", flush=True)

        async def through_worm(self, iteration: int) -> None:
            """Out of a nydus worm near one of our bases, locusts out, back in, every 43 seconds. When the worm dies the next one goes up
            somewhere else."""
            bot, now = self.bot, self.bot.time
            net = next(iter(bot.structures(U.NYDUSNETWORK).ready), None)
            if net is None:
                return
            hosts, inside = bot.units(U.SWARMHOSTMP), len(net.passengers)
            worm = next(iter(bot.structures(U.NYDUSCANAL)), None)
            if worm is None and self.worm is not None and now > self.ordered_at + 1.5:
                print(f"WORM #{self.worms} gone at {now:.0f} s, {hosts.amount} hosts outside, {inside} inside" if self.stood else f"WORM order refused at {now:.0f} s", flush=True)
                if not self.stood:
                    self.worms -= 1
                self.next_worm, self.worm, self.stood = now + (3 if self.stood else 1), None, False
            elif worm is not None:
                self.stood = True
            for h in hosts:
                far = worm is None or h.distance_to(worm) > 12
                if self.ready_at.get(h.tag, 0) <= now and self.goal is not None and (not far or self.danger(h.position, 9) > 0) and bot.townhalls.closest_distance_to(h) > 35:
                    h(AbilityId.EFFECT_SPAWNLOCUSTS, h.position.towards(self.goal, 5))
                    self.ready_at[h.tag] = now + self.COOLDOWN
                    if not self.salvo_at or now > self.salvo_at + 20:
                        self.salvo_at = now
                        self.salvos += 1
                        print(f"HOSTS {now:.0f} s: salvo {self.salvos}, {hosts.amount} out and {inside} in the worm at {h.position.rounded} on the base at {self.goal.rounded}, {self.danger(self.goal, 16):.0f} of ours there", flush=True)
                    if worm is not None and worm.is_ready:
                        h.smart(worm, queue=True)
                elif h.is_idle or iteration % 12 == 0 and not h.is_using_ability(AbilityId.EFFECT_SPAWNLOCUSTS):
                    if worm is not None and worm.is_ready and not far:
                        h.smart(worm)
                    elif h.distance_to(net) < 60 or not far:
                        h.smart(net)
                    else:
                        h.move(net.position)
            if iteration % 4:
                return
            total = hosts.amount + inside
            if self.worm is None and now >= max(style.tunnel, self.next_worm) and total >= 3 and bot.minerals >= 75 and bot.vespene >= 75 and self.worms < 12:
                bases = [n.position for n in bot.enemy_structures(U.NEXUS) if n.build_progress > 0.99] or [bot.enemy_start_locations[0]]
                base = min(bases, key=lambda b: self.danger(b, 20) - 5 * (now - self.hit.get(b, 0)))
                hall = min(bot.expansion_locations_list, key=base.distance_to)
                spots = [p for p in self.places(hall, (17, 20, 23)) if self.danger(p, 12) < 1 and not bot.enemy_structures.closer_than(10, p)]
                random.shuffle(spots)
                seen = [p for p in spots if bot.is_visible(p)]
                if not seen:                          # an overlord or a zergling gives the sight
                    if spots and now > self.looked_at + 1:
                        self.looked_at = now
                        await bot.client.debug_create_unit([[U.OVERLORD, 1, spots[0], bot.player_id]])
                    return
                free = await bot.can_place(AbilityId.BUILD_NYDUSWORM, seen)
                spot = next((c for c, ok in zip(seen, free) if ok), None)
                if spot is None and now > self.looked_at + 5:
                    self.looked_at = now
                    print(f"WORM {now:.0f} s: no room, {len(spots)} places, {len(seen)} in sight, bank {bot.minerals}/{bot.vespene}", flush=True)
                    await bot.client.debug_create_unit([[U.OVERLORD, 1, spots[0], bot.player_id]])
                if spot is not None:
                    net(AbilityId.BUILD_NYDUSWORM, spot)
                    self.goal, self.hit[base] = base, now
                    self.worms, self.worm, self.stood, self.ordered_at = self.worms + 1, spot, False, now
                    print(f"WORM #{self.worms} at {now:.0f} s at {spot.rounded}, {spot.distance_to(base):.0f} from the base at {base.rounded}, {total} hosts", flush=True)
            elif worm is not None and worm.is_ready and inside and (self.salvo_at is None or now >= self.salvo_at + self.COOLDOWN - 1):
                worm(AbilityId.UNLOADALL_NYDUSWORM)

        async def run(self, iteration: int) -> None:
            bot, now = self.bot, self.bot.time
            hosts = bot.units(U.SWARMHOSTMP)
            for u in bot.units(U.LOCUSTMPFLYING):
                foe = bot.enemy_units.filter(lambda e: not e.is_flying and e.type_id != U.OBSERVER)
                goal = self.goal or bot.enemy_start_locations[0]
                at = foe.closest_to(u).position if foe and foe.closest_distance_to(u) < 7 else goal
                if u.distance_to(at) < 6.5:
                    u(AbilityId.EFFECT_LOCUSTSWOOP, at)
                elif not u.is_moving:
                    u.move(at)
            for u in bot.units(U.LOCUSTMP):
                near = bot.enemy_units.filter(lambda e: not e.is_flying and e.type_id != U.OBSERVER).closer_than(6, u)
                nexus = bot.enemy_structures(U.NEXUS)
                if not near and nexus and u.is_idle:
                    u.attack(nexus.closest_to(u))
                elif u.is_idle:
                    u.attack(near.closest_to(u).position if near else self.goal or bot.enemy_start_locations[0])
            if style.salvos:
                await self.from_nowhere()
                return
            if style.tunnel:
                await self.through_worm(iteration)
                return
            if not hosts or iteration % 4:
                return
            for tag in [t for t in self.ready_at if hosts.find_by_tag(t) is None]:
                del self.ready_at[tag]
                self.lost += 1
                print(f"HOST lost at {now:.0f} s, {hosts.amount} left", flush=True)
            for h in hosts:
                self.ready_at.setdefault(h.tag, now)
            center = hosts.center
            home = bot.townhalls.closest_to(bot.enemy_start_locations[0]).position.towards(bot.start_location, 3)
            body = min(hosts, key=lambda h: sum(h.distance_to(o) for o in hosts)).position
            loaded = [h for h in hosts if self.ready_at[h.tag] <= now + 9]
            hunted = self.danger(body, 13) > 300
            if hosts.amount < min(style.hosts, 6) and not self.salvos or len(loaded) < 0.6 * hosts.amount or hunted:
                if hunted and loaded and self.ready_at[loaded[0].tag] <= now:       # caught: locusts first, then run
                    for h in loaded:
                        if self.ready_at[h.tag] <= now:
                            self.goal = body
                            h(AbilityId.EFFECT_SPAWNLOCUSTS, h.position.towards(bot.enemy_start_locations[0], 5))
                            self.ready_at[h.tag] = now + self.COOLDOWN
                    print(f"HOSTS {now:.0f} s: caught at {body.rounded} by {self.danger(body, 13):.0f}", flush=True)
                    return
                for h in hosts:
                    if self.danger(h.position, 22) > 300 or not self.salvos or h.distance_to(home) > 60:
                        if h.distance_to(home) > 6:
                            h.move(home)
                    elif h.is_moving:
                        h.stop()
                self.spot = None
                return
            if self.spot is None or self.danger(self.spot, 14) > 300 or iteration % 40 == 0:
                await self.choose(body)
            if self.spot is None:
                for h in hosts:
                    h.move(home)
                return
            there = [h for h in loaded if h.distance_to(self.spot) < 5 or h.distance_to(self.goal) < self.AWAY + 1]
            if len(there) >= 0.8 * len(loaded) and all(self.ready_at[h.tag] <= now for h in there):
                for h in there:
                    h(AbilityId.EFFECT_SPAWNLOCUSTS, h.position.towards(self.goal, 5))
                    self.ready_at[h.tag] = now + self.COOLDOWN
                    h.move(home, queue=True)
                self.salvos += 1
                print(f"HOSTS {now:.0f} s: salvo {self.salvos}, {len(there)} of {hosts.amount} at {self.spot.rounded} on the base at {self.goal.rounded}, {self.danger(self.goal, 16):.0f} of ours there", flush=True)
                return
            for h in loaded:
                if h not in there and (not h.is_moving or iteration % 20 == 0):
                    h.move(self.spot)

    class Foe(BotAI):
        async def on_start(self) -> None:
            self.client.game_step = 4
            self.attacking = False
            self.wave_value = 0.0
            self.group: set[int] = set()
            self.cooldown_until = 0.0
            self.reserve = [0, 0]
            self.air_seen = 0
            self.next_help = 0.0
            self.bile_ready: dict[int, float] = {}
            self.free_units: list = []
            self.worm_at: Point2 | None = None
            self.next_worm = style.nydus
            self.worms = 0
            self.worm_seen = self.helped = False
            self.flock = Flock(self)
            self.raiders = Raiders(self)
            self.salvos = Hosts(self)
            self.goal: Point2 | None = None         # the base a careful army goes for
            self.watchers: dict[int, str] = {}      # overlords above their bases
            self.sent_watchers = 0
            self.ordered_at = 0.0
            self.next_crawler = 0.0

        async def on_step(self, iteration: int) -> None:
            if iteration % 5 == 0:
                self.report()
            if not self.townhalls:
                for u in self.units.idle:
                    u.attack(self.enemy_start_locations[0])
                return
            self.air_seen = max(self.air_seen, self.enemy_units.of_type(air).filter(lambda e: not e.is_hallucination).amount)
            await self.catch_up()
            self.reserve = [100, 100] if 0 < style.nydus < self.time + 10 and self.worms < 4 and self.worm_at is None else [0, 0]
            if 0 < style.tunnel < self.time + 5 and self.salvos.worm is None and self.salvos.worms < 12:
                self.reserve = [75, 75]
            await self.buildings()
            self.queens()
            self.larvae()
            self.research_()
            if iteration % 6 == 0:
                self.mine()
            if iteration == 0:
                patches = Counter()
                for w in self.workers:
                    m = min(self.mineral_field.closer_than(10, self.start_location), key=lambda x: (patches[x.tag] >= 2, patches[x.tag] + x.distance_to(self.start_location) / 9))
                    patches[m.tag] += 1
                    w.gather(m)
            for w in self.workers.idle:
                w.gather(self.mineral_field.closest_to(self.townhalls.ready.closest_to(w) if self.townhalls.ready else w))
            self.watch()
            if style.spines or style.spores:
                await self.crawlers()
            if style.lurkers:
                self.dig_in()
            if style.lords:
                self.brood()
            if style.harass:
                self.flock.fly()
            if style.raids:
                self.raiders.run()
            if style.hosts or style.salvos:
                await self.salvos.run(iteration)
            if not await self.nydus(iteration):
                self.fight(iteration)
            if self.free_units:
                await self.client.debug_create_unit(self.free_units)
                self.free_units = []

        def watch(self) -> None:
            """The first two overlords fly to their natural and their main and stay there, like those of every Zerg we met."""
            overlords = self.units(U.OVERLORD)
            for tag in [t for t in self.watchers if overlords.find_by_tag(t) is None]:
                print(f"OVERLORD above their {self.watchers.pop(tag)} shot at {self.time:.0f} s", flush=True)
            home = self.enemy_start_locations[0]
            for i, name in enumerate(("natural", "main")):
                if self.sent_watchers == i and overlords.tags_not_in(self.watchers):
                    natural = sorted(self.expansion_locations_list, key=home.distance_to)[1]
                    o = overlords.tags_not_in(self.watchers).closest_to(home)
                    o.move(natural.towards(home, 4) if name == "natural" else home.towards(natural, 5))
                    self.watchers[o.tag] = name
                    self.sent_watchers += 1
                    break

        def value(self, units) -> float:
            return sum(COST.get(u.type_id.name, 0) for u in units)

        def report(self) -> None:
            army = self.units.of_type(army_types)
            theirs.update(army=self.value(army), drones=self.supply_workers, supply=self.supply_used, halls=self.townhalls.ready.amount,
                          bank=[self.minerals, self.vespene], larva=self.larva.amount, units=dict(Counter(u.type_id.name for u in army)))

        def afford(self, t) -> bool:
            c = self.calculate_cost(t)
            return self.minerals - self.reserve[0] >= c.minerals and self.vespene - self.reserve[1] >= c.vespene

        async def catch_up(self) -> None:
            """Our simple mining is slower than what ladder bots do. A few free drones keep the growth on the ladder's curve."""
            t = self.time
            if 90 < t < 330 and t >= self.next_help and theirs.get("helped", 0) < 20:
                self.next_help = t + 8
                short = between(style.drones, t + 5) - self.supply_workers
                if short >= 1.5:
                    await self.client.debug_create_unit([[U.DRONE, min(2, int(short)), self.townhalls.ready.random.position, self.player_id]])
                    theirs["helped"] = theirs.get("helped", 0) + min(2, int(short))

        async def buildings(self) -> None:
            t = self.time
            due = Counter({"HATCHERY": 1})
            plan = list(style.build)
            if style.react and self.air_seen >= 3:
                plan += [(t, n) for n in ("LAIR", "HYDRALISKDEN") if n not in [x for w, x in plan if w <= t]]
            for when, name in plan:
                if when > t:
                    # Save up in time: real bots have the money when the building is due.
                    ahead = 12 if name == "HATCHERY" else 5
                    if when - t < ahead and name in ("HATCHERY", "SPAWNINGPOOL", "ROACHWARREN"):
                        cost = self.calculate_cost(U[name])
                        self.reserve[0] += cost.minerals * (1 - (when - t) / ahead)
                    continue
                due[name] += 1
                kind = U[name]
                if name == "HATCHERY":
                    have = self.townhalls.amount + self.already_pending(U.HATCHERY) - self.townhalls.not_ready.amount
                elif name == "LAIR":
                    have = self.structures({U.LAIR, U.HIVE}).amount + self.already_pending(U.LAIR)
                    if any(o.ability.id == AbilityId.UPGRADETOLAIR_LAIR for h in self.townhalls for o in h.orders):
                        have += 1
                elif name in MORPHED:
                    was, cost, order = MORPHED[name]
                    have = self.structures(kind).amount + sum(o.ability.id == order for h in self.structures(was) for o in h.orders)
                    ready = self.structures(was).ready.idle
                    if have < due[name] and ready and self.structures(U.INFESTATIONPIT).ready and (name == "HIVE" or self.structures(U.HIVE).ready):
                        if self.minerals >= cost[0] and self.vespene >= cost[1]:
                            ready.first(order)
                        self.reserve[0] += cost[0]
                        self.reserve[1] += cost[1]
                    continue
                else:
                    have = self.structures(kind).amount + self.already_pending(kind) - self.structures(kind).not_ready.amount
                    if name == "SPIRE":
                        have += self.structures(U.GREATERSPIRE).amount
                if have >= due[name]:
                    continue
                theirs["next"] = name
                if name in ("LAIR", "ROACHWARREN", "EVOLUTIONCHAMBER") and not self.structures(U.SPAWNINGPOOL).ready:
                    continue
                if name == "LURKERDENMP" and not self.structures(U.HYDRALISKDEN).ready:
                    continue
                if name in ("HYDRALISKDEN", "SPIRE", "NYDUSNETWORK", "LURKERDENMP", "INFESTATIONPIT") and not self.structures({U.LAIR, U.HIVE}).ready:
                    continue
                cost = self.calculate_cost(kind if name != "LAIR" else U.LAIR)
                need = (150, 100) if name == "LAIR" else (cost.minerals, cost.vespene)
                if self.minerals < need[0] or self.vespene < need[1]:
                    self.reserve[0] += need[0]
                    self.reserve[1] += need[1]
                    return
                home = self.start_location
                if name == "HATCHERY":
                    await self.expand_now()
                elif name == "LAIR":
                    main = self.townhalls(U.HATCHERY).ready
                    if main:
                        main.closest_to(home)(AbilityId.UPGRADETOLAIR_LAIR)
                elif name == "EXTRACTOR":
                    for hall in self.townhalls.ready:
                        free = [g for g in self.vespene_geyser.closer_than(10, hall) if not self.gas_buildings.closer_than(1, g)]
                        w = self.select_build_worker(hall)
                        if free and w is not None:
                            w.build_gas(free[0])
                            break
                else:
                    await self.build(kind, near=home.towards(self.game_info.map_center, 7), max_distance=14, placement_step=1)
                return
            if style.react and self.air_seen >= 3 and self.structures(U.SPAWNINGPOOL).ready:
                for hall in self.townhalls.ready:
                    if not self.structures(U.SPORECRAWLER).closer_than(10, hall) and self.already_pending(U.SPORECRAWLER) < 2 and self.afford(U.SPORECRAWLER):
                        await self.build(U.SPORECRAWLER, near=hall.position.towards(self.mineral_field.closest_to(hall), 5), max_distance=6, placement_step=1)
                        return

        def outer(self) -> list:
            """Their two bases closest to us."""
            return sorted(self.townhalls.ready, key=lambda h: h.distance_to(self.enemy_start_locations[0]))[:2]

        async def crawlers(self) -> None:
            t = self.time
            if t < self.next_crawler or not self.structures(U.SPAWNINGPOOL).ready or self.supply_workers < 25:
                return
            for hall in self.townhalls.ready:
                patches = self.mineral_field.closer_than(10, hall)
                for kind, want, spot in ((U.SPORECRAWLER, latest(style.spores, t, 0), hall.position.towards(patches.center, 5) if patches else hall.position),
                                         (U.SPINECRAWLER, latest(style.spines, t, 0) if hall in self.outer() else 0, hall.position.towards(self.enemy_start_locations[0], 8))):
                    if self.structures(kind).closer_than(14, hall).amount < want and self.minerals - self.reserve[0] >= 100:
                        self.next_crawler = t + 2.5
                        await self.build(kind, near=spot, max_distance=7, placement_step=1)
                        return

        def dig_in(self) -> None:
            """Lurkers go to their places in front of the outer bases and burrow there for good."""
            lurkers = self.units({U.LURKERMP, U.LURKERMPBURROWED})
            hydras = self.units(U.HYDRALISK)
            if self.structures(U.LURKERDENMP).ready and lurkers.amount + self.units(U.LURKERMPEGG).amount < style.lurkers and hydras.amount > 3 \
                    and self.minerals - self.reserve[0] >= 50 and self.vespene - self.reserve[1] >= 100:
                hydras.closest_to(self.townhalls.closest_to(self.enemy_start_locations[0]))(AbilityId.MORPH_LURKER)
            enemy = self.enemy_start_locations[0]
            places = []
            for k in range(-2, 3):
                for hall in self.outer():
                    front = hall.position.towards(enemy, 10)
                    side = Point2((-(front.y - hall.position.y), front.x - hall.position.x)) * 0.32
                    places.append(Point2((front.x + side.x * k, front.y + side.y * k)))
            free = [p for p in places if self.in_pathing_grid(p)]
            for u in sorted(lurkers, key=lambda x: x.tag):
                if not free:
                    break
                p = min(free, key=u.distance_to)
                free.remove(p)
                if u.type_id == U.LURKERMP:
                    if u.distance_to(p) > 2.5:
                        if u.is_idle:
                            u.move(p)
                    else:
                        u(AbilityId.BURROWDOWN_LURKER)
                elif u.distance_to(p) > 12:
                    u(AbilityId.BURROWUP_LURKER)

        def brood(self) -> None:
            corruptors, lords = self.units(U.CORRUPTOR), self.units(U.BROODLORD).amount + self.units(U.BROODLORDCOCOON).amount
            if self.structures(U.GREATERSPIRE).ready and corruptors and lords < style.lords + 4 and (corruptors.amount > 4 or lords < 4) \
                    and self.minerals >= 150 and self.vespene >= 150:
                corruptors.random(AbilityId.MORPHTOBROODLORD_BROODLORD)

        def queens(self) -> None:
            queens = self.units(U.QUEEN)
            if self.structures(U.SPAWNINGPOOL).ready and queens.amount + self.already_pending(U.QUEEN) < latest(style.queens, self.time, 0):
                for hall in self.townhalls.ready.idle:
                    if self.afford(U.QUEEN):
                        hall.train(U.QUEEN)
                        break
            free = list(queens)
            for hall in self.townhalls.ready:
                if not free:
                    break
                q = min(free, key=lambda x: x.distance_to(hall))
                free.remove(q)
                if q.energy >= 25 and q.is_idle:
                    q(AbilityId.EFFECT_INJECTLARVA, hall)

        def mine(self) -> None:
            """Fill the mineral lines, and the extractors while gas is short."""
            t = self.time
            cap = 100 if t < 200 else 200 if t < 330 else 500
            per_gas = 3 if self.vespene < cap or self.already_pending_upgrade(UpgradeId.ZERGLINGMOVEMENTSPEED) == 0 and t < 180 else 0 if t < 330 else 2
            halls = self.townhalls.ready
            if not halls:
                return
            busy = Counter(w.order_target for w in self.workers if w.orders)
            miners = [w for w in self.workers if w.is_gathering and not w.is_carrying_resource and w.order_target not in self.gas_buildings.tags]
            for g in self.gas_buildings.ready:
                if halls.closest_distance_to(g) > 12 or not g.vespene_contents:
                    continue
                here = [w for w in self.workers if w.order_target == g.tag or w.is_carrying_vespene and w.distance_to(g) < 9]
                if len(here) < per_gas and miners:
                    w = min(miners, key=lambda x: x.distance_to(g))
                    if w.distance_to(g) < 20:
                        miners.remove(w)
                        w.gather(g)
                elif len(here) > per_gas:
                    w = next((x for x in here if not x.is_carrying_vespene), None)
                    if w is not None:
                        w.gather(self.mineral_field.closest_to(halls.closest_to(w)))
            # One move per call from the fullest base to the emptiest.
            lines = [(h, self.mineral_field.closer_than(10, h)) for h in halls]
            count = {h.tag: sum(1 for w in miners if h.distance_to(w) < 11) - 2 * m.amount for h, m in lines}
            for _ in range(3):
                if len(lines) < 2:
                    break
                full, empty = max(lines, key=lambda x: count[x[0].tag]), min(lines, key=lambda x: count[x[0].tag])
                if count[full[0].tag] <= count[empty[0].tag] + 1 or count[full[0].tag] <= -3 or not empty[1]:
                    break
                near = [w for w in miners if full[0].distance_to(w) < 11]
                if not near:
                    break
                w = near[0]
                miners.remove(w)
                w.gather(min(empty[1], key=lambda m: busy[m.tag]))
                count[full[0].tag] -= 1
                count[empty[0].tag] += 1

        def larvae(self) -> None:
            t = self.time
            larva = list(self.larva)
            pending = self.already_pending(U.OVERLORD)
            margin = 2 if t < 100 else 3 + 0.09 * self.supply_used + 2 * self.townhalls.amount
            while larva and self.supply_cap + 8 * pending < 200 and self.supply_left + 8 * pending < margin and pending < 6:
                if not self.can_afford(U.OVERLORD):
                    self.reserve[0] += 100
                    break
                larva.pop().train(U.OVERLORD)
                pending += 1
            pool = bool(self.structures(U.SPAWNINGPOOL).ready)
            lings = self.units(U.ZERGLING).amount + 2 * self.already_pending(U.ZERGLING)
            drones = self.supply_workers + self.already_pending(U.DRONE)
            hosts = self.units(U.SWARMHOSTMP).amount + self.already_pending(U.SWARMHOSTMP)
            if style.tunnel:
                hosts += sum(len(n.passengers) for n in self.structures(U.NYDUSNETWORK))
            wanted = max(between(style.drones, t), between(EARLY_DRONES, t) if t < style.drones[1][0] else 0)
            attacked = (self.enemy_units.exclude_type({U.PROBE, U.OBSERVER}).filter(lambda e: self.townhalls.closest_distance_to(e) < 22).amount >= 6
                        or style.lookout and theirs["coming"])
            mix = dict(latest(style.mix, t, {"ZERGLING": 1}))
            if style.react and self.air_seen >= 3 and self.structures(U.HYDRALISKDEN).ready:
                mix["HYDRALISK"] = max(1.0, mix.get("HYDRALISK", 0))
            army = Counter({n: self.units(U[n]).amount + self.already_pending(U[n]) for n in mix})
            if "ZERGLING" in army:
                army["ZERGLING"] += self.already_pending(U.ZERGLING)
            total = sum(mix.values())
            for one in larva:
                if self.supply_left < 1:
                    return
                if pool and lings < latest(style.lings, t, 0) and self.afford(U.ZERGLING):
                    one.train(U.ZERGLING)
                    lings += 2
                elif hosts < style.hosts and self.structures(U.INFESTATIONPIT).ready and self.supply_left >= 3 and self.afford(U.SWARMHOSTMP):
                    one.train(U.SWARMHOSTMP)
                    hosts += 1
                elif drones < wanted and not attacked:
                    if not self.afford(U.DRONE):
                        return
                    one.train(U.DRONE)
                    drones += 1
                elif pool and (t >= style.army_from or attacked):
                    worth = sum(COST[n] * k for n, k in army.items()) + 1
                    order = sorted((n for n in mix if n != "RAVAGER"), key=lambda n: COST[n] * army[n] / worth - mix[n] / total)
                    for n in order:
                        if self.tech_requirement_progress(U[n]) < 1 or self.supply_left < (1 if n == "ZERGLING" else 2):
                            continue
                        if self.afford(U[n]):
                            one.train(U[n])
                            army[n] += 2 if n == "ZERGLING" else 1
                            break
                        if self.vespene - self.reserve[1] >= self.calculate_cost(U[n]).vespene:
                            return      # only minerals are missing: save for it instead of making more zerglings
            if "RAVAGER" in mix and self.structures(U.ROACHWARREN).ready:
                worth = sum(COST[n] * k for n, k in army.items()) + 1
                roaches = self.units(U.ROACH)
                if roaches.amount > 6 and 200 * (army["RAVAGER"] + 1) / worth < mix["RAVAGER"] / total and self.vespene > 150 and self.minerals > 50:
                    roaches.random(AbilityId.MORPHTORAVAGER_RAVAGER)

        def research_(self) -> None:
            for when, name in style.upgrades:
                up = UpgradeId[name]
                if when <= self.time and not self.already_pending_upgrade(up):
                    if self.can_afford(up):
                        self.research(up)

        def fight(self, iteration: int) -> None:
            if iteration % 3:
                return
            t = self.time
            army = self.units.of_type(army_types)
            if style.harass:
                army = army.exclude_type(U.MUTALISK)
            if style.lurkers:
                army = army.exclude_type({U.LURKERMP, U.LURKERMPBURROWED})
            if style.hosts or style.salvos:
                army = army.exclude_type(U.SWARMHOSTMP)
            if style.raids:
                army = army.tags_not_in(self.raiders.tags)
                if t > 300:      # the zerglings at home wait for their run
                    army = army.exclude_type(U.ZERGLING) if not self.enemy_units.closer_than(24, self.townhalls.closest_to(self.enemy_start_locations[0])) else army
            if not army:
                self.attacking = False
                return
            enemies = self.enemy_units.exclude_type({U.OBSERVER, U.PROBE, U.INTERCEPTOR})
            front = self.townhalls.closest_to(self.enemy_start_locations[0])
            rally = front.position.towards(self.enemy_start_locations[0], 7)
            for r in self.units(U.RAVAGER):
                close = (enemies | self.enemy_structures).closer_than(9, r)
                if close and t >= self.bile_ready.get(r.tag, 0):
                    r(AbilityId.EFFECT_CORROSIVEBILE, close.closest_to(r).position)
                    self.bile_ready[r.tag] = t + 7.5
            raiders = enemies.filter(lambda e: self.townhalls.closest_distance_to(e) < 24)
            if not self.attacking:
                worth = self.value(army)
                ready = self.units(U.BROODLORD).amount >= style.lords if style.lords else worth >= latest(style.waves, t, 1e9) or self.supply_used >= 194 and t > 420
                if style.careful and ready:
                    self.goal, guards = self.weakest_base()
                    ready = self.goal is not None and worth > guards * (0.8 if self.supply_used >= 194 else 1.0)
                if t >= self.cooldown_until and ready:
                    self.attacking, self.wave_value = True, worth
                    self.group = set(army.tags)
                    theirs["waves"].append((round(t), round(worth)))
                    self.free_units = [[k, round(bonus * n), rally, self.player_id]
                                       for k, n in Counter(u.type_id for u in army).items() if round(bonus * n)]
            group = army.tags_in(self.group) if self.attacking else army.tags_in(set())
            waiting = army.tags_not_in(self.group) if self.attacking else army
            if self.attacking:
                if waiting and self.value(waiting) >= 600:       # reinforcements go in packs
                    self.group |= set(waiting.tags)
                    self.wave_value += self.value(waiting)
                    group, waiting = army, army.tags_in(set())
                here = self.value(group)
                body = group.closer_than(16, group.center) if group else group
                foes = enemies.closer_than(14, group.center) if group else enemies
                beaten = here < 0.3 * self.wave_value and foes.amount >= 5
                if style.careful and group:
                    # A person looks at both armies before the fight and walks away from a bad one, also in the middle of it.
                    against = self.raiders.danger(group.center, 18)
                    beaten |= against > 1.15 * here and self.townhalls.closest_distance_to(group.center) > 25
                if not group or beaten:
                    if style.careful:
                        print(f"ARMY {t:.0f} s: goes home, {here:.0f} left", flush=True)
                    self.attacking = False
                    self.group = set()
                    self.cooldown_until = t + (12 if style.careful else 25)
                else:
                    bases = self.enemy_structures(U.NEXUS)
                    target = bases.closest_to(self.goal if style.careful and self.goal else rally).position if bases else self.enemy_start_locations[0]
                    if not bases and group.closest_distance_to(target) < 6 and self.enemy_structures:
                        target = self.enemy_structures.closest_to(group.center).position
                    spread = body.amount < 0.6 * group.amount and not foes
                    lords = group(U.BROODLORD)
                    for u in group:
                        if lords and u.type_id != U.BROODLORD and u.distance_to(lords.center) > 5 and not enemies.closer_than(11, u):
                            u.move(lords.center.towards(target, 3))   # everybody stays with the slow ones
                        elif spread and u.distance_to(target) < group.center.distance_to(target) - 6:
                            u.move(group.center)                  # the fast ones wait for the rest
                        elif u.is_idle or u.is_moving or iteration % 30 == 0:
                            u.attack(target)
            for u in waiting:
                if raiders:
                    near = raiders.closest_to(u)
                    if u.is_idle or u.is_moving or iteration % 9 == 0:
                        u.attack(near.position)
                elif u.distance_to(rally) > 9 and (u.is_idle or iteration % 30 == 0):
                    u.move(rally)

        def weakest_base(self) -> tuple[Point2 | None, float]:
            """Their base with the smallest army around it, and what that army is worth."""
            home = self.townhalls.closest_to(self.enemy_start_locations[0]).position
            bases = [n.position for n in self.enemy_structures(U.NEXUS)]
            best = min(bases, key=lambda b: self.raiders.danger(b, 25) + 10 * b.distance_to(home), default=None)
            return best, self.raiders.danger(best, 25) if best else 0.0

        async def nydus(self, iteration: int) -> bool:
            """Everyone into the network and out of a worm in their main, up to four worms. True while this gives the orders."""
            nets = self.structures(U.NYDUSNETWORK).ready
            worm = next(iter(self.structures(U.NYDUSCANAL)), None)
            army = self.units.of_type(army_types)
            home = self.enemy_start_locations[0]
            out = army.filter(lambda u: u.distance_to(home) < 32)
            if not style.nydus or not nets or self.time < style.nydus:
                return False
            net = nets.first
            if self.worms >= 4 and not worm and not out:
                if net.cargo_used:
                    net(AbilityId.UNLOADALL_NYDASNETWORK)
                return False
            if worm is None and self.worm_at is not None:
                if not self.worm_seen and self.time > self.ordered_at + 1.5:
                    print(f"WORM order refused at {self.time:.0f} s", flush=True)
                    self.worms, self.worm_at, self.next_worm = self.worms - 1, None, self.time + 1
                elif self.worm_seen:
                    print(f"WORM #{self.worms} gone at {self.time:.0f} s, {out.amount} units in their base", flush=True)
                    self.worm_at, self.next_worm = None, self.time + 15
            elif worm is not None and not self.worm_seen:
                self.worm_seen = True
                print(f"WORM #{self.worms} started at {self.time:.0f} s", flush=True)
            if iteration % 4:
                return True
            if worm is None and self.worm_at is None and self.time >= self.next_worm and self.worms < 4:
                rich = self.minerals >= 100 and self.vespene >= 100     # a worm is 75 of each
                height = self.get_terrain_height(home)
                cells = [Point2((home.x + dx, home.y + dy)) for dx in range(-21, 22, 3) for dy in range(-21, 22, 3)]
                cells = [c for c in cells if 11 < c.distance_to(home) < 22 and self.in_pathing_grid(c) and abs(self.get_terrain_height(c) - height) <= 6]
                random.shuffle(cells)
                seen = [c for c in cells if self.is_visible(c)]
                if not seen:                                # an overlord that floated in over the edge of the main
                    if cells and rich:
                        await self.client.debug_create_unit([[U.OVERLORD, 2, cells[0], self.player_id]])
                    return True
                free = await self.can_place(AbilityId.BUILD_NYDUSWORM, seen)
                spot = next((c for c, ok in zip(seen, free) if ok), None)
                if spot is not None and rich:
                    net(AbilityId.BUILD_NYDUSWORM, spot)
                    self.worms, self.worm_at, self.worm_seen, self.ordered_at = self.worms + 1, spot, False, self.time
                    inside = self.value(army) - self.value(out)
                    print(f"WORM #{self.worms} at {self.time:.0f} s at {spot.rounded}, {spot.distance_to(home):.0f} from their nexus, {inside:.0f} army", flush=True)
                    if not self.helped:
                        self.helped = True
                        self.free_units = [[k, round(bonus * n), net.position.towards(self.start_location, 4), self.player_id]
                                           for k, n in Counter(u.type_id for u in army).items() if round(bonus * n)]
            if worm is not None and worm.is_ready:
                worm(AbilityId.UNLOADALL_NYDUSWORM)
            raiders = self.enemy_units.filter(lambda e: e.can_attack_ground and self.townhalls.closest_distance_to(e) < 24)
            for u in army:
                if u in out:
                    if u.is_idle:
                        u.attack(home)
                elif raiders.amount >= 3:
                    u.attack(raiders.closest_to(u).position)
                elif self.worm_at is not None:
                    u.smart(net)
            return True

    class Copy(Foe):
        """What a person had in a recorded game, at the time they had it, and their attacks when they made them. Buildings, queens and
        upgrades are paid for, drones and fighters appear. It never does better than attack-move, so `bonus` can give it more units."""

        async def on_start(self) -> None:
            await super().on_start()
            self.i = 0
            self.credit = 0.0
            self.killed = 0                      # drones that we killed
            self.next_drone = 0.0
            self.plan = [dict(a) for a in game["attacks"]]
            self.act: dict | None = None
            self.packs: list[set[int]] = []      # who left home together; a pack waits for its own, not for the ones that come after it
            self.closed, self.wall = False, None     # no way into our natural, and the first building of the wall
            self.next_look = self.said = 0.0
            self.next_room = 5.0

        async def on_unit_destroyed(self, tag: int) -> None:
            u = self._all_units_previous_map.get(tag)
            if u is not None and u.type_id == U.DRONE and u.is_mine and any(p.distance_to(u.position) < 12 for _, p in theirs["ours_at"]):
                self.killed += 1

        async def find_wall(self) -> None:
            """Is our natural closed completely (bot/gate.py)? Units with an attack order then stand behind the closest cliff for good.
            A person goes to the wall and takes it down."""
            self.closed, self.wall = False, None
            group = self.units.tags_in(self.group).filter(lambda u: not u.is_flying) if self.act else None
            nexuses = self.enemy_structures(U.NEXUS)
            if not group or theirs["gate"] is None or any(n.distance_to(theirs["natural"]) > 5 for n in nexuses):
                return                               # another base of ours can be reached

            def ring(center: Point2, radius: float) -> list[Point2]:
                return [center + Point2((radius * math.cos(k * math.pi / 4), radius * math.sin(k * math.pi / 4))) for k in range(8)]

            first = group.closest_to(theirs["gate"])
            if any(await self.client.query_pathings([[first, p] for p in ring(theirs["natural"], 4.5)])):
                return
            self.closed = True
            parts = self.enemy_structures.of_type({U.PYLON, U.GATEWAY, U.WARPGATE}).closer_than(10, theirs["gate"])
            spots = [(b, p) for b in parts for p in ring(b.position, b.footprint_radius + 0.9)]
            ways = await self.client.query_pathings([[first, p] for _, p in spots]) if spots else []
            self.wall = min(((d, b.tag, b) for d, (b, _) in zip(ways, spots) if d > 0), default=(0, 0, None))[2]
            if self.time > self.said + 10:
                self.said = self.time
                print(f"WALL {self.time:.0f} s: no way in, {len(group)} go for {self.wall.name if self.wall else 'the entrance'}", flush=True)

        async def catch_up(self) -> None:
            """Drones and fighters appear when the person had them, fewer once we have killed drones."""
            t, halls = self.time, self.townhalls.ready
            if not halls:
                return
            await self.room()
            if t >= self.next_look:
                self.next_look = t + 1.5
                await self.find_wall()
            person = between(style.drones, t)
            if t >= self.next_drone and t > 3:
                self.next_drone = t + 1
                short = int(person - self.killed - self.supply_workers)
                if short > 0:
                    hall = min(halls, key=lambda h: self.workers.closer_than(10, h).amount - 2 * self.mineral_field.closer_than(10, h).amount)
                    await self.client.debug_create_unit([[U.DRONE, min(3, short), hall.position.towards(self.game_info.map_center, 4), self.player_id]])
            share = min(1.0, self.supply_workers / max(12.0, person - 3))
            new: Counter = Counter()
            while self.i < len(game["born"]) and game["born"][self.i][0] <= t:
                _, kind, was = game["born"][self.i]
                self.i += 1
                if was:
                    old = self.units(U[was])
                    if old:
                        one = old.closest_to(halls.closest_to(self.enemy_start_locations[0]))
                        await self.client.debug_kill_unit(one)
                        await self.client.debug_create_unit([[U[kind], 1, one.position, self.player_id]])
                    continue
                self.credit += share * (1 + bonus)
                n = int(self.credit)
                self.credit -= n
                new[kind] += n
            if new.total():
                near = halls.closest_to(self.enemy_start_locations[0]).position
                at = random.choice([near, halls.random.position]).towards(self.game_info.map_center, 5)
                await self.client.debug_create_unit([[U[k], n, at, self.player_id] for k, n in new.items() if n])

        def larvae(self) -> None:
            pass

        async def room(self) -> None:
            """Overlords for all that appears from nothing. Without them a copy had 53 of 26 supply at 4:20, and none of its queens hatched."""
            if self.time >= self.next_room and self.supply_left < 10 and self.supply_cap < 200:
                self.next_room = self.time + 0.5
                spot = self.start_location.towards(self.game_info.map_center, -5)
                await self.client.debug_create_unit([[U.OVERLORD, 1 + max(0, -self.supply_left) // 8, spot, self.player_id]])

        def fight(self, iteration: int) -> None:
            if iteration % 3:
                return
            t = self.time
            army = self.units.of_type(army_types)
            home = self.townhalls.closest_to(self.enemy_start_locations[0]).position
            rally = home.towards(self.enemy_start_locations[0], 7)
            enemies = self.enemy_units.exclude_type({U.OBSERVER, U.PROBE, U.INTERCEPTOR})
            raiders = enemies.filter(lambda e: self.townhalls.closest_distance_to(e) < 24)
            for r in self.units(U.RAVAGER):
                close = (enemies | self.enemy_structures).closer_than(9, r)
                if close and t >= self.bile_ready.get(r.tag, 0):
                    r(AbilityId.EFFECT_CORROSIVEBILE, close.closest_to(r).position)
                    self.bile_ready[r.tag] = t + 7.5
            nexuses = self.enemy_structures(U.NEXUS)
            way = home.distance_to(nexuses.closest_to(home).position if nexuses else self.enemy_start_locations[0])
            while self.plan and t > self.plan[0]["end"]:
                self.plan.pop(0)
            if self.act is None and self.plan and t >= self.plan[0]["at"] - way / 4.0:
                act = self.plan[0]
                group: list = []
                for kind, share in act["share"].items():
                    those = sorted(army(U[kind]) if kind in U.__members__ else [], key=lambda u: u.distance_to(rally))
                    group += those[:math.ceil(share * len(those))]
                worth = self.value(group)
                if worth >= (100 if t < EARLY else 250):
                    self.plan.pop(0)
                    self.act, self.group, self.wave_value = act, {u.tag for u in group}, worth
                    self.packs = [set(self.group)]
                    theirs["waves"].append((round(t), round(worth)))
                    self.goal = self.weakest_base()[0] if set(act["share"]) <= {"ZERGLING", "MUTALISK"} else None
                    print(f"ATTACK {t:.0f} s: {worth:.0f} of {self.value(army):.0f} leave, in the recording {act['size']} arrived at {act['at']:.0f} s and stayed until {act['end']:.0f} s: "
                          f"{dict(Counter(u.type_id.name for u in group))}", flush=True)
            group = army.tags_in(self.group) if self.act else army.tags_in(set())
            waiting = army.tags_not_in(self.group) if self.act else army
            if self.act:
                late = [u for u in waiting if self.act["share"].get(u.type_id.name, 0) >= 0.5]
                if self.value(late) >= (100 if t < EARLY else 300) and t < self.act["end"] - 10:
                    self.group |= {u.tag for u in late}
                    self.packs.append({u.tag for u in late})
                    self.wave_value += self.value(late)
                here = self.value(group)
                against = self.raiders.danger(group.center, 18) if group else 0
                over = t > self.act["end"] + 6 and against > 0.8 * here
                if not group or here < 0.2 * self.wave_value or over:
                    print(f"ATTACK over at {t:.0f} s, {here:.0f} of {self.wave_value:.0f} left", flush=True)
                    self.act, self.group = None, set()
                else:
                    bases = nexuses or self.enemy_structures
                    target = bases.closest_to(self.goal or home).position if bases else self.enemy_start_locations[0]
                    for pack in (group.tags_in(p) for p in self.packs):
                        middle = pack.center if pack else home
                        spread = pack.closer_than(16, middle).amount < 0.6 * pack.amount and not enemies.closer_than(14, middle)
                        for u in pack:
                            if self.closed and not u.is_flying:
                                biting = enemies.filter(lambda e: not e.is_flying and u.target_in_range(e, 0.3))
                                aim = biting.closest_to(u) if biting else self.wall
                                if aim is None:
                                    u.move(theirs["gate"])
                                elif u.order_target != aim.tag:
                                    u.attack(aim)
                            elif spread and u.distance_to(target) < middle.distance_to(target) - 6:
                                u.move(middle)
                            elif u.is_idle or u.is_moving or iteration % 30 == 0:
                                u.attack(target)
            for u in waiting:
                if raiders.amount >= 3 or raiders and u.distance_to(raiders.closest_to(u)) < 14:
                    if u.is_idle or u.is_moving or iteration % 9 == 0:
                        u.attack(raiders.closest_to(u).position)
                elif u.distance_to(rally) > 9 and (u.is_idle or iteration % 30 == 0):
                    u.move(rally)

    class Reporter(BulwarkBot):
        lines: list = []
        salvo: dict | None = None
        salvos: list = []
        final: dict = {}
        ended = False
        next_line = 60.0
        next_eyes = 0.0

        async def on_step(self, iteration: int) -> None:
            await super().on_step(iteration)
            s = self.state.score
            army = self.army.units() | self.units({U.VOIDRAY, U.TEMPEST, U.CARRIER, U.PHOENIX}).filter(lambda u: not u.is_hallucination)
            now = {"t": round(self.time), "probes": self.workers.amount, "army": round(self.army.value(army)), "supply": self.supply_used,
                   "nexus": self.townhalls.ready.amount, "gates": round(self.macro.count(U.GATEWAY)), "bank": [self.minerals, self.vespene],
                   "killed": round(s.killed_minerals_army + s.killed_vespene_army), "lost": round(s.lost_minerals_army + s.lost_vespene_army),
                   "killed_eco": round(s.killed_minerals_economy), "probes_lost": self.probes_lost, "units": dict(Counter(u.type_id.name for u in army)),
                   "interceptors": self.units(U.INTERCEPTOR).amount,
                   "z_army": round(theirs["army"]), "z_drones": theirs["drones"], "z_supply": theirs["supply"], "z_halls": theirs["halls"], "z_bank": theirs["bank"], "z_larva": theirs["larva"], "z_helped": theirs.get("helped", 0), "z_next": theirs.get("next"), "z_units": theirs["units"]}
            Reporter.final = now
            theirs["coming"] = self.army.strike.attacking
            theirs["ours_at"] = [(u.type_id, u.position) for u in self.units if not u.is_hallucination]
            theirs["natural"] = self.natural
            gate = getattr(self, "gate", None)
            theirs["gate"] = Point2(gate.plan.narrow.middle) if gate is not None and gate.plan else None
            if self.time >= self.next_line:
                self.next_line += 30
                Reporter.lines.append(now)
                print("LINE", json.dumps(now), flush=True)
            if human and 170 <= self.time < 330 and self.time >= self.next_eyes:
                self.next_eyes = self.time + 10
                known = self.scouting.snapshot()
                real = {k: v for k, v in theirs["units"].items() if k in ("ZERGLING", "BANELING", "ROACH", "RAVAGER")}
                print(f"EYES {self.time:.0f} s: they have {real}, we know of { {k.name: v for k, v in known.units.items() if k.name in real or k.name == 'ZERGLING'} }, "
                      f"{known.bases} bases, {known.lings_away} zerglings on their way, read {self.scouting.read.summary()}", flush=True)
            self.salvo_report(now)
            dead = self.workers.amount <= 3 and now["army"] < 1000
            won = theirs["drones"] <= 5 and theirs["army"] < 1000 and self.time > 240
            if self.time >= limit or dead or won:
                Reporter.ended = True
                await self.client.leave()

        def salvo_report(self, now: dict) -> None:
            """What a salvo of locusts cost us in the 24 seconds after it was fired."""
            fired = theirs.get("salvo")
            if fired and (self.salvo is None or self.salvo["n"] != fired[2]):
                self.salvo = {"n": fired[2], "at": fired[0], "base": fired[1], "hosts": fired[3], "probes": now["probes_lost"], "army": now["lost"], "low": 1.0, "most": 0,
                              "buildings": {b.tag: b.type_id.name for b in self.structures}, "there": 0, "done": False}
            s = self.salvo
            if not s or s["done"]:
                return
            nexus = self.townhalls.closer_than(2, s["base"])
            s["low"] = min(s["low"], nexus.first.health_percentage * 0.5 + nexus.first.shield_percentage * 0.5 if nexus else 0.0)
            locusts = self.enemy_units({U.LOCUSTMP, U.LOCUSTMPFLYING}).closer_than(20, s["base"])
            s["most"] = max(s["most"], locusts.amount)
            if locusts:
                s["there"] = max(s["there"], round(self.army.value(self.army.units().closer_than(14, locusts.center))))
            if self.time >= s["at"] + 24:
                s["done"] = True
                gone = [name for tag, name in s["buildings"].items() if tag not in self.structures.tags]
                row = {"n": s["n"], "t": round(s["at"]), "hosts": s["hosts"], "seen": s["most"], "ours_there": s["there"], "nexus_left": round(s["low"], 2),
                       "probes": now["probes_lost"] - s["probes"], "army_lost": now["lost"] - s["army"], "buildings": gone}
                Reporter.salvos.append(row)
                print("COST", json.dumps(row), flush=True)

    try:
        run_game(maps.get(map_name), [Bot(Race.Protoss, Reporter()), Bot(Race.Zerg, Copy() if human else Foe())], realtime=False,
                 random_seed=seed, game_time_limit=limit + 20, save_replay_as=replay)
    except AssertionError:
        if not Reporter.ended:      # when we leave, python-sc2 sometimes misses the other side's result. Our numbers are complete.
            raise
    f = Reporter.final
    ours, them = f["army"] + 50 * f["probes"], f["z_army"] + 50 * f["z_drones"]
    if f["probes"] <= 8 or not f["nexus"] or ours < 0.4 * them:
        result = "lost"
    elif f["z_drones"] <= 8 or them < 0.4 * ours:
        result = "won"
    else:
        result = "open"
    return {"style": style_name, "map": map_name, "seed": seed, "result": result, "ahead": ours - them, **f, "waves": theirs["waves"], "salvos": Reporter.salvos, "lines": Reporter.lines}


# -------------------------------------------------------------------- batches --
def batch(args) -> None:
    styles = list(STYLES) if args.styles == ["all"] else args.styles
    maps = LADDER_MAPS if args.maps == ["ladder"] else args.maps
    versions = dict(v.split("=", 1) for v in args.versions)
    out = Path(args.out).resolve()
    env = dict(os.environ, PYTHONHASHSEED="0", **dict(kv.split("=", 1) for kv in args.env))
    done = set()
    for v in versions:
        (out / v).mkdir(parents=True, exist_ok=True)
        if (out / f"{v}.jsonl").exists():
            done |= {(v, r["style"], r["map"], r["seed"]) for r in map(json.loads, (out / f"{v}.jsonl").read_text().splitlines())}

    def one(job) -> None:
        seed, style, map_name, version = job
        if (version, style, map_name, seed) in done:
            return
        name, folder = f"{style}-{map_name}-{seed}", str(Path(versions[version]).resolve())
        log_file = out / version / f"{name}.log"
        cmd = [sys.executable, str(Path(__file__).resolve()), "--one", style, map_name, str(seed), "--bot-dir", folder,
               "--time-limit", str(args.time_limit), "--bonus", str(args.bonus), "--replay", str(log_file.with_suffix(".SC2Replay"))]
        with open(log_file, "w") as log:
            try:
                subprocess.run(cmd, stdout=log, stderr=subprocess.STDOUT, env=env, cwd=folder, timeout=2400)
            except subprocess.TimeoutExpired:
                pass
        rows = [line[7:] for line in log_file.read_text().splitlines() if line.startswith("RESULT ")]
        if not rows:
            print(f"{version:<6} {name}: no result, see {log_file}", flush=True)
            return
        with open(out / f"{version}.jsonl", "a") as f:
            f.write(rows[-1] + "\n")
        r = json.loads(rows[-1])
        print(f"{version:<6} {r['result']:<5} {name}  {r['t'] // 60}:{r['t'] % 60:02d} probes {r['probes']} v {r['z_drones']}, army {r['army']}"
              f" v {r['z_army']}, killed {r['killed']} lost {r['lost']}, waves {r['waves']}", flush=True)

    # One map per style and seed, all versions of a game next to each other, so a batch can be stopped at any time.
    jobs = [(s, st, maps[(i + 2 * j) % len(maps)], v) for j, s in enumerate(args.seeds) for i, st in enumerate(styles) for v in versions]
    if args.every_map:
        jobs = list(itertools.product(args.seeds, styles, maps, versions))
    with ThreadPoolExecutor(args.parallel) as pool:
        list(pool.map(one, jobs))
    if len(versions) > 1:
        summary([str(out / f"{v}.jsonl") for v in versions])


def summary(paths: list[str]) -> None:
    tables = [{(r["style"], r["map"], r["seed"]): r for r in map(json.loads, Path(p).read_text().splitlines())} for p in paths]
    common = set(tables[0]).intersection(*tables[1:])
    print(f"{len(common)} games in all files: {', '.join(Path(p).stem for p in paths)}")
    print("won-open-lost, army killed per army lost, probes lost, average lead at the end (army + workers)")
    for style in [s for s in STYLES if any(k[0] == s for k in common)] + ["all"]:
        keys = [k for k in common if style in (k[0], "all")]
        cells = []
        for t in tables:
            rows = [t[k] for k in keys]
            res = Counter(r["result"] for r in rows)
            cells.append(f"{res['won']:>2}-{res['open']}-{res['lost']:<2} {sum(r['killed'] for r in rows) / max(1, sum(r['lost'] for r in rows)):>5.2f}"
                         f" {sum(r['probes_lost'] for r in rows) / len(rows):>5.1f} {sum(r['ahead'] for r in rows) / len(rows):>7.0f}")
        print(f"  {style:<13} " + "   |   ".join(cells))


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--styles", nargs="+", default=["all"], choices=["all", *STYLES])
    ap.add_argument("--maps", nargs="+", default=["ladder"], help="map names, or 'ladder' for the season's 7")
    ap.add_argument("--seeds", nargs="+", type=int, default=[1])
    ap.add_argument("--every-map", action="store_true", help="every map for every style and seed instead of one")
    ap.add_argument("--parallel", type=int, default=3)
    ap.add_argument("--time-limit", type=int, default=840)
    ap.add_argument("--bonus", type=float, default=0.4, help="free units per wave, as a share of the wave")
    ap.add_argument("--versions", nargs="+", default=[f"now={ROOT}"], metavar="NAME=FOLDER", help="the Bulwark versions to compare")
    ap.add_argument("--env", nargs="*", default=[], metavar="NAME=VALUE", help="switches for the bot")
    ap.add_argument("--out", default="replays/zerg", help="folder for results, logs and replays")
    ap.add_argument("--summary", nargs="+", metavar="FILE")
    ap.add_argument("--one", nargs=3, metavar=("STYLE", "MAP", "SEED"), help="play a single game in this process (used by the batch)")
    ap.add_argument("--bot-dir", default=str(ROOT), help="with --one: folder of the version")
    ap.add_argument("--replay", help="with --one: where to save it")
    ap.add_argument("--human", metavar="FILE", help="with --one: STYLE is the name of a recorded game in this file, and the opponent is a copy of its Zerg")
    args = ap.parse_args()
    if args.summary:
        summary(args.summary)
    elif args.one:
        import logging
        logging.basicConfig(level=logging.INFO, format="%(message)s")
        print("RESULT " + json.dumps(play(args.one[0], args.one[1], int(args.one[2]), args.time_limit, args.bot_dir, args.replay, args.bonus, args.human)))
    else:
        batch(args)
    return 0


if __name__ == "__main__":
    sys.exit(main())
