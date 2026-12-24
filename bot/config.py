"""Tunable numbers in one place.

Numbers marked UNVERIFIED come from memory or community bots and have not been
checked against the current patch or measured in our own games yet. Check them
on Liquipedia / in a replay before trusting them, then remove the mark.
"""

import os

from sc2.ids.unit_typeid import UnitTypeId as U

def _flag(name: str, default: bool) -> bool:
    """A switch that tools/batch.py --env can flip, to compare variants (NAME=0 or NAME=1)."""
    return os.environ.get(name, "1" if default else "0") == "1"


def _number(name: str, default: float) -> float:
    """The same for a number, to try several values with one copy of the code."""
    return float(os.environ.get(name, default))


# Game loops until the orders we gave show. Between two bots it is 2, one look of ours, and with a human in the game 2 to 4
# (measured in the 4.10 client). At normal speed nothing new is ordered before that (main.BulwarkBot._spend).
ORDERS_SHOW_AFTER = 6

# A unit that got several orders in one look follows the last one, also when it is already doing that (bot/orders.py).
LAST_ORDER_COUNTS = _flag("BULWARK_LAST_ORDER", True)

# Errors in the army's step before its newest parts are off for the rest of the game. A single one costs one look, 0.09 s.
ARMY_ERRORS = 3
# The army's step is made of parts that run on their own (bot/parts.py). One with units of its own that fails that often...
PART_REST = 20.0                  # ...rests for so many seconds, and its units join the army again
PLAIN_ATTACK_SUPPLY = 100         # when even the rest of the step fails: from this army supply on everyone attacks, before that they defend

# ---------------------------------------------------------------- economy ---

# Speed mining. A worker is told to MOVE to a point just in front of its patch
# (or just in front of the nexus when carrying), then the real gather/return is
# queued. This skips the slow decelerate/re-path that the default harvest order
# does near the target. Values follow the approach used by Ares-SC2 / sharpy.
MINERAL_MINING_OFFSET = 1.325     # how far in front of the patch centre to stop (community value; measure)
NEXUS_RETURN_OFFSET = 3.125       # nexus radius 2.75 + probe radius 0.375
# Only intervene in this distance window. Further out the normal path is fine,
# closer in the worker is already braking and a new order would cost time.
GATHER_WINDOW = (0.75, 2.0)
RETURN_WINDOW = (0.75, 2.0)

WORKERS_PER_PATCH = 2             # 3rd worker on a patch gives much less
WORKERS_PER_GAS = 3
# More gas, only in games with mid-game tech: stalkers alone did no better with the extra gas (research/mid-game-units.md).
REFILL_GAS_FROM = 330              # from here mineral probes move to geysers that are short (before, new probes fill them)
NEXUS_SECONDS = 71.4
GAS_AHEAD = _number("BULWARK_GAS_AHEAD", 28)     # assimilators (21 s, and the probe has to walk) start this long before the nexus of their base
GAS_AHEAD_FROM = 360               # is done, from this second on. With those of the third base done early 240 to 390 gas lay unused from 5:40
                                   # to 6:20, and it cost 200 minerals. 0 for GAS_AHEAD: after the nexus
MORE_GAS_FROM = 540                # from here extra geysers are taken while minerals pile up and gas is short...
MORE_GAS_MINERALS = 800            # ...with at least this many minerals banked
MAX_GASES = 12
MAX_WORKERS = 70                  # 80 left only ~108 army supply when maxed
REPAIR_BASE_SPOTS = _flag("BULWARK_REPAIR_SPOTS", True)   # bot/base_spots.py
BASE_BLOCKED_PATIENCE = 10.0      # seconds an enemy unit may stand on the next base spot before we take another one
BASE_SPOT_TRIES = 3               # this many probes sent to build a nexus on one spot...
BASE_SPOT_WINDOW = 90.0           # ...within this many seconds: something we can't see blocks it, or kills them...
BASE_SPOT_PAUSE = 60.0            # ...so leave the spot alone for this long
NATURAL_ONLY_UNTIL = 180          # until then the first expansion goes to the natural or nowhere
# An enemy building or worker on the spot of our second nexus: probes clear it (bot/unblock.py).
UNBLOCK = _flag("BULWARK_UNBLOCK", True)
UNBLOCK_UNTIL = 300               # later on the army does it (bot/rush.py)
UNBLOCK_TEAM = 12                 # probes against a building, at most...
UNBLOCK_KEEP_MINING = 8           # ...and never so many that fewer than this mine
UNBLOCK_ON_WORKER = 3
UNBLOCK_WORKER_FROM = 55          # an enemy worker on the spot counts from here on...
UNBLOCK_WORKER_STAYS = 1.0        # ...once it stands there for this long
UNBLOCK_CLEAR = 10.0              # no armed enemy this close to the spot
UNBLOCK_CHASE = 7.0               # nobody runs after a worker further than this from the spot
UNBLOCK_UNITS = 15.0              # our units this close to the building help
UNBLOCK_WALK = 16.0               # seconds a probe doesn't mine for the way there and back...
UNBLOCK_NEXUS_SECOND = 10.0       # ...and what each second without the nexus costs, in seconds of one mining probe
UNBLOCK_LONGEST = 60.0            # a building that takes them longer than this stays for the army
UNBLOCK_SAVE = 25.0               # done within this many seconds: the money stays for the nexus
UNBLOCK_LINGER = 4.0              # they stay this long after a worker stepped aside
UNBLOCK_NEXUS_FIRST = 25.0        # for this long after that the nexus comes before the Cybernetics Core
# Probes inside an assimilator are invisible to the bot: with 8 gases the cap of 70 really gave 77-78 probes.
COUNT_ALL_PROBES = _flag("BULWARK_COUNT_ALL_PROBES", True)
# New bases when the old ones run dry. Before, that needed 66 probes, so after losing some we mined out and starved.
REPLACE_DRY_BASES = _flag("BULWARK_REPLACE_BASES", True)
PATCH_NEARLY_DRY = 300            # minerals; two probes empty this in about the time a new nexus takes
# Buildings at other bases than the main stand beside the way out of the base, not in it (bot/front.py).
CLEAR_FRONT = _flag("BULWARK_CLEAR_FRONT", True)
CLEAR_FRONT_BUILDING = 8.0        # from the middle of a gateway to the walk from that base's nexus towards the enemy
CLEAR_FRONT_PYLON = 5.0
CLEAR_FRONT_RICH = 5.0            # nothing fits and this much is banked: a gateway may stand this close to it
CLEAR_FRONT_BANK = _number("BULWARK_CLEAR_FRONT_BANK", 800)       # 99999: never
# Money piles up at full supply. More gateways turn it back into an army faster after a big fight.
BANK_GATEWAYS = _flag("BULWARK_BANK_GATEWAYS", True)
BANK_GATEWAYS_FROM = 1000         # minerals banked before adding any...
BANK_PER_GATEWAY = 400            # ...and one more for each of these
BANK_GATEWAYS_MAX = 20
BANK_GATEWAYS_PYLON = 1200        # with this much banked a gateway that fits nowhere gets a new pylon at one of our bases:
                                  # with the main full it stayed at 12 for five minutes, on 8,000 to 20,000 minerals...
BANK_GATEWAYS_PYLON_ALWAYS = 2500 # ...below 180 supply from here on: ten gateways can't spend it as fast as it comes in
# And more gas, against every race: after the fight gas is what runs out first. While this many minerals are banked
# and less than half as much gas, mineral probes fill up geysers that are short of one; from MORE_GAS_MINERALS on we also
# take extra geysers.
BANK_GAS = _flag("BULWARK_BANK_GAS", True)
BANK_GAS_REFILL = 400
# A warpgate that waits for money counts as idle, so units come before more buildings. The game only lists units we can
# pay for, and we took a gate without an affordable unit for one that is cooling down. In a quiet game that is less than
# one gate at any time; it matters when money is short.
COUNT_POOR_GATES = _flag("BULWARK_POOR_GATES", True)
# The army stops buying while we save for a nexus. So does everything else (probes from this many on, phoenixes,
# upgrades): they ate the savings, and no unit was started for 22 s on average before each nexus from 6:40 to 10:00.
ALL_WAIT_FOR_NEXUS = _flag("BULWARK_ALL_WAIT", True)
PROBES_BEFORE_NEXUS = 50
KEEP_SAVING = _flag("BULWARK_KEEP_SAVING", True)   # also in the half second after a pylon was ordered (Macro._go_on_saving)
# While our army is being beaten (bot/combat.py Beating): units first, no nexus, tech, upgrades, gas or phoenixes.
# In three ladder losses only 15 to 37% of our minerals went into units while the army died.
UNITS_FIRST = _flag("BULWARK_UNITS_FIRST", True)
# But not on one base, once our army beats what is left of an early rush with ease: then the second base comes first.
SECOND_BASE_FIRST = _flag("BULWARK_SECOND_BASE_FIRST", True)
UNITS_FIRST_BANK = 500            # with more than this banked every gateway is busy anyway
UNITS_FIRST_AT_MOST = 90.0        # seconds: a probe pays for itself in 70, so a longer war needs the economy too...
LOSING_PAUSE = 30.0               # ...and it is a new one after this long without a lost fight
NEXUS_WHILE_LOSING = 1500         # a nexus is a whole round of warp-ins: only with this much
# Tech, gateways and the third nexus wait for the probes that pay for them (Macro.plan_time). A quiet game has at least
# this many probes at these times; with fewer, it counts as earlier than it is, by PLAN_LAG seconds at most.
PLAN_BY_PROBES = _flag("BULWARK_PLAN_BY_PROBES", True)
PLAN_PROBES = ((0, 0), (120, 18), (180, 25), (240, 34), (300, 43), (360, 52), (420, 58))
PLAN_LAG = 150.0
# No third or fourth nexus, forge or stargate with less than this: about 60% of the army a quiet game has by then.
SMALL_ARMY_FIRST = _flag("BULWARK_SMALL_ARMY_FIRST", True)
SMALL_ARMY = ((240, 8), (300, 15), (360, 23), (420, 38))        # (seconds, army supply)
# Not more gateways than our minerals keep busy next to probes, pylons and tech. In our last 26 ladder games nothing was
# banked from 4:00 to 9:00 and every third gateway stood still for lack of money. After a timing attack read we had seven of
# them at 4:40 on an income for four.
GATES_BY_INCOME = _flag("BULWARK_GATES_BY_INCOME", True)
GATES_BY_INCOME_UNTIL = 9 * 60    # later on they are for warping in a new army quickly
GATES_ANYWAY, GATES_ANYWAY_THREAT = 4, 5     # the second with an attack on its way and two bases: ready in 53 s, they pay off
GATES_SHARE = 0.85                # of our mineral income, the rest is for pylons and tech. Minus, all per minute:
NEXUS_EATS = 250                  # a nexus that still makes probes: one every 12 s
ROBO_EATS = 350                   # a robotics facility
GATE_EATS = 310                   # and a gateway makes a stalker every 22.9 s or a zealot every 20 s
PROBES_NEARLY_DONE = 8            # a new gateway works in 53 s: by then the last probes are out
GATES_SPARE = 500                 # with this much banked and every gateway busy one more is welcome
# Money that would lie there while an early attack is expected. In a copy of a ladder game (v1) probes stopped from 4:05 to
# 4:50 with every gateway busy and up to 375 minerals banked, two of three probes left the gas, and then all gateways
# stood idle from 5:12 to 5:58 on up to 750 minerals: a sentry, Blink, a robotics facility and a stargate waited for gas.
SPARE_FOR_PROBES = _flag("BULWARK_SPARE_FOR_PROBES", True)   # units first, but what the gateways can't use buys probes, geysers
# Against a zergling flood (first ladder game of 2026-12-24, played again as a copy) both nexuses stood idle from 4:05 to 4:45
# on 230 to 530 minerals. Two of three probes had left the gas, and that lowered the number of probes we wanted to 40. They
# come back to the gas, and the third nexus needs more: with this much lying there, this many probes are made early. A
# nexus that stood still can't catch up before 8:00.
PROBES_FROM_BANK = _flag("BULWARK_PROBES_FROM_BANK", True)
PROBES_FROM_BANK_UNTIL = 390
PROBES_FROM_BANK_MINERALS = 250
PROBES_FROM_BANK_EXTRA = 10
NO_IDLE_GATES = _flag("BULWARK_NO_IDLE_GATES", True)         # a gateway that waits for gas makes a zealot...
NO_IDLE_GATES_BANK = 250          # ...once this much is banked beside what we save for
GAS_UNTIL_THEY_COME = _flag("BULWARK_GAS_UNTIL_THEY_COME", True)     # probes leave the gas when they are here, not when we read it
STARGATE_AFTER_ATTACK = 7 * 60    # no stargate for phoenixes before this while a timing attack is read
# No fourth nexus while their army is about as strong as ours. We bought it at 7:16 to 7:45, and in 14 of the 21 ladder games
# with armies that close a fight came within 45 s. It pays from about 10:00 on, when the main runs dry.
FOURTH_AFTER_FIGHT = _flag("BULWARK_FOURTH_AFTER_FIGHT", True)
FOURTH_LEAD = 1.3                 # our army is worth this many times theirs...
FOURTH_AT_LATEST = 9 * 60         # ...or it is this late...
FOURTH_BANK = 1000                # ...or there is money for units too
FOURTH_NEAR_FULL = 550            # ...or, against Terran near full supply, for the nexus and a stalker: zealots don't get it there
BEATEN_WINDOW = 20.0              # seconds: over this time...
BEATEN_SHARE = 0.2                # ...we lost this share of the army...
BEATEN_MIN_LOSS = 300             # ...at least this much, and more than we killed
BEATEN_SECONDS = 20.0             # how long that counts
BEATEN_SECONDS_WEAKER = 90.0      # and while the enemy army we remember is bigger than ours
# Between these two, also while the enemies seen in the last 40 s would beat our whole army. In our 63 ladder games a
# bigger enemy army meant a fight within a minute half of the time from 6:00 to 7:30, but only 17 to 27% before and after.
WEAKER_FROM, WEAKER_UNTIL = 6 * 60, 7.5 * 60
WEAKER_MIN_WORTH = 1000           # they are worth at least this much
WEAKER_RATIO = 1.0                # by damage and health, 1.0 is an even fight...
WEAKER_RATIO_ZERG = 0.6           # ...but this is one against Zerg: 23 stalkers rated 0.51 came out even with 128 zerglings
WEAKER_MEMORY = 40.0              # seconds
WEAKER_SECONDS = 10.0
# When only gas is missing, what costs none goes on: geysers, the next nexus, gateways, zealots. And nothing else takes the
# gas that Blink waits for. With two geysers everything stood still for 75 s: six idle warpgates, 970 minerals banked.
ONLY_GAS_WAITS = _flag("BULWARK_ONLY_GAS_WAITS", True)
BLINK_SPARE_MINERALS = 300        # with this much banked it is the gas that is missing
GAS_FOR_UNITS = (50, 200)         # units first, with less gas than this and at least these minerals: a geyser too
# The robotics facility's turn: supply for its next unit stays free, and from this supply on its money comes first.
ROOM_FOR_ROBO = _flag("BULWARK_ROOM_FOR_ROBO", True)
ROBO_FIRST_SUPPLY = 160
# Against Terran the gateways fill the supply before the units that win those fights are out: at 10:00 we were full with one
# to three of the six colossi we want, and as long as no army fights nothing changes. So from here on they leave room for
# this many units per robotics facility, also one still to be built, and for the phoenixes.
ROOM_FOR_PLAN = _flag("BULWARK_ROOM_FOR_PLAN", True)
ROOM_PER_ROBO = 2
PYLON_PER_BASE = _flag("BULWARK_PYLON_PER_BASE", True)    # one at every new base, for warping in there
PYLON_AT_PROGRESS = 0.75          # ordered when the nexus is this far along: a pylon takes 18 s, a nexus 71 s
CORE_BEFORE_GAS = _flag("BULWARK_CORE_BEFORE_GAS", True)  # the second geyser waits for the Cybernetics Core
# From here on a building there is no room for does not hold up the ones after it.
SKIP_FULL_FROM = 6 * 60 if _flag("BULWARK_SKIP_FULL", True) else 1e9
ANYWHERE_FROM = 150               # from here on a Cybernetics Core that has no tidy place goes to any with power...
ANYWHERE_AWAY = 9.5               # ...that is this far from enemies and their cannons
POWER_PYLONS = _flag("BULWARK_POWER_PYLONS", True)        # a pylon for buildings that lost their power
REPLACE_TECH = _flag("BULWARK_REPLACE_TECH", True)        # a dead Cybernetics Core or Twilight Council is built again
SHIELDS_LAST = _flag("BULWARK_SHIELDS_LAST", True)        # weapons 3 and armor 3 before shields 1
USE_THE_BAY = _flag("BULWARK_USE_THE_BAY", True)          # a Robotics Bay we paid for makes colossi, also with a storm plan
FAR_THIRD_PROBE = _flag("BULWARK_FAR_THIRD_PROBE", True)  # a third probe goes to the patch with the longest trip
# The probe for a new nexus leaves so that it arrives together with the 400 minerals.
WALK_AHEAD = _flag("BULWARK_WALK_AHEAD", True)
PROBE_SPEED = 3.94                # per second (Liquipedia, checked 2026-12-20)
WALK_DETOUR = 1.15                # the way on foot against the straight line
WALK_INCOME_SHARE = 0.7           # of our income ends up in the bank while we save: probes and pylons go on
# After losing many probes: minerals before gas, and new probes get a place in the supply before more gateway units.
FEW_PROBES_MINE = _flag("BULWARK_FEW_PROBES_MINE", True)
PROBES_PER_GEYSER = 7             # "few" is fewer than this for each geyser; a healthy base has 8 to 14
FEW_PROBES_MINERALS = 200
FEW_PROBES_GAS = (100, 300)       # one probe per geyser with this much gas banked, none with this much
ROOM_FOR_PROBES = _flag("BULWARK_ROOM_FOR_PROBES", True)
ROOM_FOR_PROBES_MISSING = 5
LAST_PROBES = 8                   # with fewer probes than this, the money for one more is never spent on anything else
# Pylons up to 200 supply and no further. We used to reach 212 to 236 by 9:00: up to 4 pylons, while the army was small.
SUPPLY_TO_THE_POINT = _flag("BULWARK_SUPPLY_POINT", True)
NEXUS_SUPPLY_SOON = 0.7           # a nexus this far along finishes before a pylon started now
SPARE_PYLONS_BANK = 1500
SUPPLY_WITH_SPARES = 232
# In that zergling flood we also stood at 54 of 54, 60 of 62 and 68 of 70 supply between 3:48 and 4:31, on 300 to 470
# minerals, because below 60 supply only one pylon at a time is allowed. With this much banked there is one more on its way.
PYLON_FROM_BANK = _flag("BULWARK_PYLON_FROM_BANK", True)
PYLON_BANK = 250
PYLON_BANK_TIME = 180             # before that the money is for the first nexus and the core
PYLONS_AT_ONCE = 6                # so many more while we have more units than supply: pylons or a nexus died
SKIP_SHUT_IN = _flag("BULWARK_SKIP_SHUT_IN", True)   # no building order where our own buildings leave no way in for the probe
SHUT_IN_CELLS = 40                # closed ground of up to this many cells is a hole, more is a part of the map
# The builder is the probe with the shortest walk. It used to be the closest one in a straight line: on every ladder map 1 to 10
# of about 30 building places in the main lie closer to a base below the cliff, and a probe from there takes 8 to 13 s longer.
BUILDERS_ON_FOOT = _flag("BULWARK_BUILDERS_ON_FOOT", True)
# The warp prism that moves probes to new bases (250 minerals) waits until that money is to spare. It used to be bought
# at 7:40, when 250 minerals are two of our 25 stalkers.
PRISM_FROM_BANK = _flag("BULWARK_PRISM_LATE", True)
PRISM_BANK = 600
# The prism flies with our attacks, and new units arrive in its field (bot/front_prism.py)
FRONT_PRISM = _flag("BULWARK_FRONT_PRISM", True)
FRONT_PRISM_FROM = 8 * 60 + 15    # from then on, with this much supply, one is built also without a bank: the first big attack leaves at 9:30...
FRONT_PRISM_SUPPLY = 150          # ...at full supply there is no room for it any more...
FRONT_PRISM_AFTER = 3             # ...and this many Colossi, Immortals and Disruptors come before it...
FRONT_PRISM_AFTER_PVP = 7         # ...against Protoss, where the first big attack leaves later and Immortals decide it
FRONT_PRISM_BEHIND = (8.0, 6.0, 10.0)   # cells behind the middle of the attack, best first
FRONT_PRISM_FIGHT = 18.0          # enemies, or the base we go for, this close to the middle of the attack: units are needed there...
FRONT_PRISM_WAIT = 5.0            # ...and the gateways wait for the prism, at most this many seconds...
FRONT_PRISM_LATE = 25.0           # ...but not for one that is further away than this
FRONT_PRISM_CLOSE = 12.0          # it opens when enemies are this close to the middle of the attack...
FRONT_PRISM_STANDS = 1.0          # ...or when that moves less than this many cells a second
FRONT_PRISM_LEAST = 3             # with fewer gateways, or money for fewer units, it doesn't open
FRONT_PRISM_KEEP = 16.0           # further than this from the attack it folds and follows
FRONT_PRISM_THERE = 2.0           # this close to its place it may open
FRONT_PRISM_SPARE = 2.0           # cells outside the reach of everything that shoots up
FRONT_PRISM_WALK = 18.0           # from its field to the middle of the attack on foot at most...
FRONT_PRISM_GROUND = 0.6          # ...for this share of the field
FRONT_PRISM_HURT = 0.5            # under fire it folds with less than this share of its shield...
FRONT_PRISM_REST = 0.3            # ...and flies home with less than this...
FRONT_PRISM_BACK = 0.8            # ...until it has this much again
FRONT_PRISM_LOOK = 1.0            # seconds between two looks for the best place
# With this much banked, dead probes and lost bases are replaced even while the army is being rebuilt.
REBUILD_ALL_BANK = _flag("BULWARK_REBUILD_ALL", True)
REBUILD_PROBES_FROM = 600
REBUILD_BASES_FROM = 1200
# A building that is about to die before it is finished is cancelled: 75% of the money comes back.
CANCEL_DYING = _flag("BULWARK_CANCEL_DYING", True)
CANCEL_SECONDS_LEFT = 1.0         # at the rate it lost health and shields...
CANCEL_WINDOW = 2.0               # ...over this many seconds: shots come in volleys
# And nothing new goes up where enemies stand, or where one was just shot down.
AVOID_HOT_SPOTS = _flag("BULWARK_AVOID_HOT_SPOTS", True)
HOT_SPOT_RADIUS = 11.0
HOT_SPOT_SECONDS = 25.0
HOT_SPOT_MIN_VALUE = 300          # resources of enemy units
EXTRA_WORKERS_AHEAD = 4           # keep building a few probes for the next base

# Chrono boost goes to the nexuses first while we still want more probes (False: only before 4:00).
# An extra nexus beside the natural for more probes was tried too and did not pay: research/early-game.md.
CHRONO_PROBES_FIRST = _flag("BULWARK_CHRONO_PROBES", True)

# Probes leave a mineral line that is being shot up and come back when it is over (bot/probe_safety.py). Costs are in
# minerals, times in seconds.
PROBE_SAFETY = _flag("BULWARK_PROBE_SAFETY", True)
RAID_CHECK_FRAMES = 4             # look for raiders this often (22.4 frames a second)
PROBE_WORTH = 100.0               # what a lost probe costs: 50 to replace it, and what it would have mined until then
PROBE_MINES = 0.93                # minerals per second
RAID_SECONDS = 20.0               # a raid nobody stops goes on about this long
HIDDEN_SECONDS = 40.0             # one by cloaked units we cannot detect: this long
RAID_MIN_RATE = 40.0              # raiders that kill less than this per second never stop a base (one reaper or zergling: 25)
RAID_WEAK_KILLS = 2               # unless they kill this many probes in RAID_EVIDENCE_SECONDS all the same
RAID_WIN_RATIO = 1.2              # our units there are this much stronger: the raid ends when they have won
RAID_HELP_DISTANCE = 45.0         # army units this close to the raiders will come and fight them
RAID_LEAD_SECONDS = 1.0           # leave this long before the raiders are in range...
RAID_LEAD_MAX = 5.0               # ...but not when they are further away than this
RAID_RATE = 2.2                   # raiders really kill RAID_RATE * (what their weapons could) ^ RAID_RATE_POWER, measured...
RAID_RATE_POWER = 0.6             # ...in recorded ladder games: 27 instead of 61, 68 instead of 203, 113 instead of 793
RAID_PRIOR_SECONDS = 4.0          # that guess counts as much as this long of watching these raiders
RAID_EVIDENCE_SECONDS = 6.0       # probes killed this recently say how fast it goes
RAID_FAR_REACH = 9.0              # raiders that reach this far count once a probe is hit: tanks mostly shoot at the army
RAID_GOES_ON = 0.5                # a raid that has lasted 20 s goes on for at least this share of it
FIGHT_DRAGS_ON = 2.0              # our army needs this much longer to win than the plain numbers say
RAID_MARGIN = 3.0                 # a closed line opens when nobody is within reach plus this...
QUIET_SECONDS = 3.0               # ...for this long
NEXUS_FALLS_IN = 8.0              # a nexus that will be gone this soon at the rate it is being shot: get out before that
HULL_SECONDS = 2.0                # measured over this long
LEAVE_MIN_CREW = 8                # a base with fewer probes is priced as if it had this many
RAIDED_RATE = 9.0                 # raiders that kill this much per second: nobody new goes there. 16 probes at a full base lose as much
THIRD_PROBE_MINES = 0.35          # the third probe on a patch earns this share of what the first two do, the fourth nothing
EXPOSED_SECONDS = 3.0             # raiders shoot this long before the probes are out of reach...
EXPOSED_FAST = 6.0                # ...and this long if they are as fast as a probe: hellions, oracles, zerglings
EXPOSED_ROAD = 4.0                # and this much longer if the way out leads past them
FOLLOW_HUNTERS = 0.4              # chance that hellions, banshees, oracles... come after probes that leave
FOLLOW_OTHERS = 0.15              # and the rest. Once we have seen what a unit type does, we go by that
FOLLOW_SECONDS = 25.0             # raiders at the next base this soon after the probes ran came after them
CHASE_KILLS = 0.5                 # those kill this share of what they would kill if the probes kept mining...
CHASE_KILLS_FAST = 1.0            # ...and all of it if they are as fast as a probe: two banshees did in a staged raid
LEAVE_MARGIN = 100.0              # leave only when it saves this much
REOPEN_SHARE = 0.7                # probes come back when it costs less than this share of what waiting costs
REOPEN_SECONDS = 1.5              # and only once it has looked safe for this long
REFILL_GAS_SECONDS = 60.0         # after they come back, this long to fill up the geysers they left
CROWD_SECONDS = 4.0               # one more probe per patch makes a base this much less attractive to run to
RAIDERS_ON_THE_WAY = 20.0         # the same for a road with raiders on it
GUARD_BONUS = 5.0                 # and this much more if our army stands there, with at least...
GUARD_UNITS = 3                   # ...this many units

# Nobody changes bases past raiders. Whoever has to go walks around them, or waits at a quiet spot (bot/safe_way.py).
SAFE_WAYS = _flag("BULWARK_SAFE_WAYS", True)
ROAD_MARGIN = 1.5                 # a road is under fire this much further from a raider than it can shoot...
ROAD_REACH_MAX = 9.0              # ...but no further than this: tanks have better things to shoot at
ROAD_MIN_RATE = 75.0              # raiders that would kill less than this per second don't block a road: one Banshee, two Zerglings
ROAD_FAR = 14.0                   # a probe further than this from the nexus it works for is on its way there
ROAD_MEMORY = 15.0                # raiders we lost sight of still count for this long: a fallen nexus sees nothing
WAY_SHARE = 0.6                   # raiders kill this share of what they could when probes pass. Fighting ones too: 5 busy
                                  # Marauders shot 7 passing probes in 4 seconds
WAY_EDGE = 3.0                    # they move: this much further out it is still dangerous...
WAY_EDGE_SHARE = 0.25             # ...by this share
WAY_LOOK = 12                     # cells: walk towards a point this far ahead
GHOST_AHEAD = 6                   # cells: a way starts like the one to a mineral field if after this many...
GHOST_OFF = 2.5                   # ...they are no further apart than this
GHOST_LOOK = 96                   # cells: how far ahead units look for a straight line
GHOST_BRAKE = 4                   # cells: on the last steps probes walk normally, or they would run past the end
HIDE_SECONDS = 25.0               # what waiting costs a probe, in seconds of work. Five on a patch: 17
HIDE_GAP = 10.0                   # raiders may turn on probes that wait less than this from where they can shoot...
HIDE_THREAT = 1.5                 # ...which costs what they kill in this many seconds, less and less with the distance
HIDE_FORWARD = 0.5                # a spot further from home than our outermost base costs this per second of walking
HIDE_SLACK = 1.0                  # a waiting probe moves on only if that saves more than this many seconds
HIDE_LONGEST = 25.0               # after this long it goes to work anywhere it can reach...
HIDE_RISK = 60.0                  # ...unless a group would lose this much on the way
BUILDER_MIN_RATE = 100.0          # no probe goes to build something past raiders that kill this much per second

# How probes fight (bot/probe_fight.py): through each other to the enemy, and out before the shot that kills them.
PROBE_FIGHT = _flag("BULWARK_PROBE_FIGHT", True)
PROBE_FIGHT_REACH = 0.2           # with less room than this between them a probe can hit
PROBE_FIGHT_LOOK = 16.0           # patches this close can lead a probe to an enemy
PROBE_FIGHT_HURT = 11.0           # a probe with less than this steps out, whoever they are...
PROBE_FIGHT_FRESH = 0.6           # ...and nobody does with more than this share of its hit points
PROBE_FIGHT_REST = 12.0           # seconds until it works again if the raiders stay
PROBE_BUNCH = PROBE_FIGHT and _flag("BULWARK_PROBE_BUNCH", True)    # against a swarm they bunch up at a patch, and nobody steps out
BUNCH_WORKERS = PROBE_BUNCH and _flag("BULWARK_BUNCH_WORKERS", True)     # the same when their workers attack ours
BUNCH_TOUCH = 1.5                 # they begin to hit when the first zergling is this close...
BUNCH_FIRST = 4                   # ...to this many probes...
BUNCH_NEAR = 5.0                  # ...or when one has been this close to a probe...
BUNCH_WAIT = 3.0                  # ...for this many seconds
BUNCH_BACK = 8.0                  # with more frames than this until the next hit they step back into the bunch
BUNCH_LEASH = 7.0                 # no zergling this close to their patch: they meet at the one closest to them
BUNCH_OVER = 2.0                  # seconds without a fight: the next one is a new one

# The probes of a base attack one or two raiders together where that is cheaper than mining on or leaving.
PROBES_STAND = _flag("BULWARK_PROBES_STAND", True)
STAND_MARGIN = 20.0               # only when it saves this much
STAND_KEEP = 1.3                  # once they fight, turning around gives free hits: go on until it costs this much more
STAND_MOST = 20                   # never more probes than this
STAND_GAP = 1.5                   # seconds until they reach the raiders
STAND_NEXT = 0.3 if PROBE_FIGHT else 1.0    # and from one to the next
STAND_THEORY = 0.7                # they kill this share of what their weapons could: one Adept killed 14 probes in 33 s
STAND_NOBODY_COMES = 30.0         # with no army near, raiders go on for this long
STAND_HITS = 0.9 if PROBE_FIGHT else 0.65   # they do this share of what their weapon could
STAND_ROOM = 14 if PROBE_FIGHT else 6       # this many have room around one raider
STAND_TAKES = 36.0 if PROBE_FIGHT else 40.0        # a probe is out of the fight after this much damage, on average...
STAND_TAKES_MELEE = 65.0 if PROBE_FIGHT else 40.0  # ...by raiders without a gun, which have to walk to the next one
STAND_KILLS = 0.85 if PROBE_FIGHT else 1.0         # this share of the damage by raiders with a gun ends in dead probes...
STAND_KILLS_MELEE = 0.19 if PROBE_FIGHT else 1.0   # ...and of that by Zerglings and Zealots, which hurt probes walk away from
STAND_LONGEST = 18.0              # a fight that takes longer than this is not worth starting, nor going on with...
STAND_LOOK = 4.0                  # ...as measured from the damage they did in this many seconds, once they have hit something...
STAND_REACH = 6.0                 # ...which must happen this soon. Else they give up...
STAND_PAUSE = 30.0                # ...and don't try again at that base for this long...
STAND_PAUSE_FAST = 60.0           # ...or this long if the raiders can outrun them...
STAND_CATCH = 0.95                # ...which is: they have a gun and are faster than this share of a probe's speed
STAND_WALK_BACK = 3.0             # seconds until they mine again
STAND_SWARM = _flag("BULWARK_STAND_SWARM", True)      # against a swarm nearly everyone fights to the end, or nobody (swarm_fight)
SWARM_FROM = 5                    # this many zerglings or zealots are one
SWARM_STRENGTH = 1.4              # what one fast zergling counts against one probe, bunched up (square law, 250 practice fights)
SWARM_PROBES = 2.5                # send this many for each of them, if there are
SWARM_WORTH = 25.0                # what a dead zergling is worth to us
SWARM_GUN = 1.5                   # a raider with a gun among them counts this much more
SWARM_SECONDS = 14.0              # such a fight takes about this long...
SWARM_LONGEST = 25.0              # ...and is given up if it would take longer than this at the speed they really die
SWARM_SEEN = 7.0                  # on their way here and only this much further off than raiders that are here: bunch up now...
SWARM_EARLY = 0.65                # ...if they are at most this many for each probe...
SWARM_WAIT = 4.0                  # ...and go back to work if they are not here after this many seconds
STAND_FROM = 14.0                 # from 6:00 on only probes this close to the nexus go: the others work at another base
STAND_BUSY = 10.0                 # an army unit with other enemies this close won't come to help the probes
STAND_ALL_WITHIN = 12.0           # enemies this close to the raiders join the fight

# --------------------------------------------------------------- prism ------

# Warp prism worker transfer. See bot/prism.py for the reasoning.
#   "ferry":    range-load probes, fly straight (over cliffs), drop at the patches.
#   "leapfrog": repeatedly drop and re-load from range on the way ("in and out").
PRISM_TRANSFER_MODE = "ferry"
PRISM_LOAD_RANGE = 5.0            # warp prism pickup range (Liquipedia, checked 2026-12-20)
PRISM_CAPACITY = 8                # probes take 1 cargo slot each
# Only use the prism when it saves at least this much ground distance.
PRISM_MIN_GROUND_DISTANCE = 40.0
PRISM_MIN_SAVING = 12.0

# --------------------------------------------------------------- scouting ---

# The probe scout (bot/early_scout.py). It leaves with the first pylon, or at this supply if there is none yet.
# Off switches for A/B tests.
EARLY_SCOUT = _flag("BULWARK_EARLY_SCOUT", True)     # bot/early_scout.py; off: the old scout circling their mineral line
HOLD_NATURAL = _flag("BULWARK_HOLD_NATURAL", True)   # our first nexus waits for the scout, and goes if production is hidden
MAIN_LOOKS = _flag("BULWARK_MAIN_LOOKS", True)       # hallucinated phoenixes look at the whole enemy main
EARLY_DETECTION = _flag("BULWARK_EARLY_DETECTION", True)   # robotics and observer first when banshees or dark templar show
PVT_EYES_FROM = _number("BULWARK_PVT_EYES_FROM", 160.0)    # against Terran from this second on without having seen any, also while Reapers raid us...
PVT_EYES_UNTIL = 6 * 60 + 30      # ...until here
PVT_EYES_ARMY = _number("BULWARK_PVT_EYES_ARMY", 4.0)      # with this much supply of units the facility comes before the next one. 99: never
PROBE_SCOUT_SUPPLY = 15
SCOUT_LOOK_LATE = 12.0            # a second look this late is dropped: the next one is about to come
SCOUT_LOOK_TIMEOUT = 9.0
SCOUT_BLOCKED_AFTER = 2.5             # no closer to the next stop for this long: run past the guard or skip the stop
SCOUT_RUN_SECONDS = 6.0               # how long it then ignores slow units
HIDDEN_FROM = 30                  # production this far from all of their bases is hidden there for an attack
SCOUT_COUNT_FROM = 172            # the count of their zerglings is about what we see from here on
SCOUT_HOME_ZERG = 250              # against a Zerg
LINGS_AWAY = 8                      # this many zerglings far from their bases before 4:30 are an attack
SCOUT_COUNT_AGAIN_UNTIL = 185     # sent before this it still gets there in time to count, later it only stands watch
SCOUT_REPLACE_UNTIL = 200         # a scout that dies before this against Zerg is replaced once, to stand watch
SCOUT_HOLD_DISTANCES = (24.0, 38.0, 52.0, 66.0)   # waiting spots, this far from their natural on the way to ours
SCOUT_MARGIN_SLOW = 2.0           # stay this far outside the range of units slower than a probe...
SCOUT_MARGIN_FAST = 6.5           # ...and of units that catch it
SCOUT_HOME_AT = 280               # back to mining from here...
SCOUT_HOME_AFTER_HALLUCINATION = 210  # ...or once a hallucinated phoenix has taken over
# Looking for hidden production on our half when their main looks too empty for the time.
SCOUT_PROXY_FROM = 70
SCOUT_PROXY_UNTIL = 170
SCOUT_PROXY_AGAIN = (150, 200)    # or a bit later, when one base still shows a single production building
SCOUT_PROXY_REACH = 50            # ground steps from our natural, on the ladder they stood 29 to 43 away...
SCOUT_PROXY_USUAL = (24, 46)      # ...so this ground comes first...
SCOUT_PROXY_DETOUR = (15, 35)     # ...if it is no more than 15 steps off the way between the naturals, then up to 35
SCOUT_PROXY_SECONDS = 60
HALLUCINATION_ENERGY = 75         # Liquipedia, no research needed (checked 2026-12-20)
GUARDIAN_SHIELD_ENERGY = 75
GUARDIAN_SHIELD_RADIUS = 4.5
GUARDIAN_SHIELD_MIN_RANGED = 3    # ranged enemies nearby before a shield is worth it
SHIELD_INTERCEPTORS = _flag("BULWARK_SHIELD_INTERCEPTORS", True)
GUARDIAN_SHIELD_AHEAD = _number("BULWARK_SHIELD_AHEAD", 3.5)   # cast it when they are this far from having us in range: it was 1.5,
                                  # and with stimmed marines the first shields were up 3 to 4 s after the first shots
SENTRY_FOLLOW_DISTANCE = 2.5      # sentries stand this far behind the middle of the stalkers
# Hallucinated phoenix rotation (bot/recon.py). Sentries cast as soon as one has the energy, staggered so
# the casts spread out instead of all firing together, aiming at one phoenix in the air at all times.
HALLUCINATION_FIRST_TIME = 3 * 60
HALLUCINATION_DURATION = 43.0     # measured in our games: 42.8 s (log line "hallucination lived")
# An enemy Phoenix can be a sentry's hallucination, and the game shows no difference. Until one is proven real it is no air force, no
# attack and no part of their army (bot/scouting.py). A fake one at 3:44 cost us 1:40 on the first robotics facility.
FAKE_PHOENIXES = _flag("BULWARK_FAKE_PHOENIXES", True)
FAKE_PHOENIXES_UP_TO = 2          # this many in sight at once can be two sentries' work, more are real
NOT_AFTER_SCOUTS = _flag("BULWARK_NOT_AFTER_SCOUTS", True)     # ...and nobody leaves his place for one that may be fake
SENTRY_ENERGY_REGEN = 0.7875      # energy per game second (standard caster regen)
HALLUCINATION_MIN_GAP = 8.0       # never two casts closer than this
# (game time, sentries wanted): 3 with energy by ~7:00 for the enemy-side scouts, then 2 more (Noah, 2026-12-22:
# vision instead of batteries and cannons) whose phoenixes watch the counterattack routes. The extra two only
# while the fighting army is healthy (see Army.sentries_scheduled): after a lost fight, stalkers come first.
SENTRY_SCHEDULE = [(150, 1), (270, 2), (345, 3), (420, 4), (500, 5)]
# The second one earlier when 200 gas lies unused, as in nearly every game from 3:10 to 4:20. The first scout is gone at 4:19 and
# the next came at 5:11: 50 s without a look at their army, just when early attacks set out.
SECOND_SENTRY = _flag("BULWARK_SECOND_SENTRY", True)
SECOND_SENTRY_FROM = 190
SECOND_SENTRY_GAS = 200
SCOUT_BEFORE_SHIELD_UNTIL = 330   # until then, with no attack in sight, all their energy goes into scouting
SCOUT_SENTRIES = 3                # sentries always kept for scouting; more only with a healthy army
WATCH_FROM_SENTRIES = 4           # with this many, a second hallucinated scout watches the counterattack routes
SCOUT_MAIN_LOOKS = 4              # places in the enemy main a scout visits, spread so that together they show all of it
SCOUT_MAIN_LOOK_SIGHT = 9.0
SCOUT_MAIN_WEIGHT = 1.5           # each of them, as much as a known base
SCOUT_TARGET_TIMEOUT = 18.0       # give up on a scouting target after this long and pick the next one
# Their army comes before the tour of bases when most of what we know of it has not been seen for this long.
# The first scout (3:35) keeps going for their main: it tells hidden production and early tech.
SCOUT_ARMY_FIRST = _flag("BULWARK_SCOUT_ARMY", True)
SCOUT_ARMY_FROM = 4 * 60 + 30
SCOUT_ARMY_EVERY = 30.0
SCOUT_ARMY_CLOSE = 7.0            # how close it flies: from the edge of its sight (10) it counts half of them
SCOUT_ARMY_SHARE = 0.25           # a group worth less than this share of all we know of is not where their army is
SCOUT_ARMY_TIMEOUT = 30.0         # it is a long way from our bases to their natural: up to 25 s
SCOUT_RETREAT_SECONDS = 2.5       # after taking fire, back out of range this long before going in again
SCOUT_CAREFUL_HP = 0.5            # below this share of hp+shields the scout no longer dips into fire

# Real phoenixes guarding our mineral lines and drop paths (bot/recon.py).
PHOENIX_GUARDS = 2
STARGATE_TIME = 5 * 60            # earlier (4:00) when air tech or a drop/harass unit has been seen
GUARD_ALERT_RADIUS = 28.0         # enemy air this close to one of our nexuses gets chased
ENEMY_UNIT_MEMORY_SECONDS = 60.0  # forget an unseen enemy unit after this long

# --------------------------------------------------------------- defense ----

SECOND_FORGE_TIME = 6 * 60        # 2nd forge: weapons and armor at the same time
# This many minerals banked after 8:00: one more forge, so shields don't wait for level 3.
THIRD_FORGE_BANK = 1000 if _flag("BULWARK_THIRD_FORGE", True) else 1e9

# Static defense (shield batteries, photon cannons). Off since 2026-12-22 (Noah: vision on the field instead of
# static defense; the money goes into sentries). BULWARK_STATIC_DEFENSE=1 turns it back on for A/B tests.
STATIC_DEFENSE = os.environ.get("BULWARK_STATIC_DEFENSE", "0") == "1"

# Static defense per base, as (cannons, batteries). The natural gets more
# because that is where early attacks land. Build reads add more on top.
STATIC_DEFENSE_MAIN = (0, 0)
STATIC_DEFENSE_NATURAL = (1, 2)
STATIC_DEFENSE_OTHER = (1, 1)
STATIC_DEFENSE_START_TIME = 2 * 60 + 10  # herO puts a battery at the natural ~2:15
DEFENSE_CLUSTER_DISTANCE = 5.5    # from nexus centre towards the enemy

# ---------------------------------------------------------------- army ------

THREAT_RADIUS = 20.0              # enemy units this close to our buildings are a threat
SHELL_REACH = 12.0                # Colossi, Tempests, Brood Lords and Ravagers this close to a building are shooting at it
ENGAGE_RATIO_AWAY = 1.15          # fight away from home only when this much stronger
EARLY_BEHIND = _number("BULWARK_EARLY_BEHIND", 30)     # ...than all that could be there by now, seen in the last so many seconds
                                  # (before JUDGE_FROM). 0: than those in sight
NOT_AFTER_FLYERS = _flag("BULWARK_NOT_AFTER_FLYERS", True)     # units that can't shoot up don't follow flyers (before JUDGE_FROM)
RETREAT_RATIO = 0.8               # leave a fight away from home below this ratio
ATTACK_SUPPLY = 185               # push out only when (nearly) maxed...
ATTACK_ARMY_RATIO = 2.0           # ...or with this big an army lead on known enemy units
RAID_FIRST = _flag("BULWARK_RAID_FIRST", True)    # not while a big raid is at our bases: that attack was called off in the
                                  # same second and the next one had to wait a minute (all nine in our test logs)
# Army preservation (bot/combat.py). Ratios are army sizes: 1.0 is an even fight, 2.0 is twice their army.
GATHER = _flag("BULWARK_GATHER", False)   # off: 18 full games each way showed no gain, see research/army-losses.md
OPEN_FIGHT_RATIO = 0.9            # go out and fight an attack away from our batteries above this...
OPEN_STAY_RATIO = 0.5             # ...and once fighting, only leave below this
HOME_FIGHT_RATIO = 0.75            # the same next to our batteries and cannons (they are counted in)
HOME_STAY_RATIO = 0.5
ATTACK_RETREAT_RATIO = 0.7        # an attack of ours turns around below this
STRONGPOINT_REACH = 11.0          # an enemy this close to where we gathered has come to us: fight
FALLBACK_MAX_DISTANCE = 40.0      # already in contact and further than this from help: fight on instead
BATTERY_SHIELDS_PER_ENERGY = 3.0
BATTERY_MAX_SHIELDS = 250.0       # what one battery restores in a ~10 s fight
PROBES_LEAVE_RATIO = 0.5          # below this, probes leave a base the enemy has reached
PROBE_FIGHT_RATIO = 1.3           # pull as many probes as it takes to be this much stronger than zerglings or zealots...
PROBE_PULL_RATIO = 0.8            # ...and none if all of them together don't reach this
PROBE_STAY_RATIO = 0.5
FIRST_LOOK_SECONDS = 4.0          # the first units we see are rarely all of them: gather this long before going out
NEXUS_GUARD_SUPPLY = 30 if GATHER else 0           # stand at a nexus under construction only with at least this much army
GATHER_FROM = 4 * 60 + 30         # before this, an army below GATHER_MIN_SUPPLY just defends: see Army.step()
GATHER_MIN_SUPPLY = 14
STANCE_MIN_SECONDS = 3.0          # keep a choice at least this long: turning around costs free hits
POINT_MIN_SECONDS = 8.0           # the same for which base we gather at
STRENGTH_SMOOTHING = 1.0          # seconds; sight and distances jump around, the balance of a fight doesn't
ENEMY_FIGHT_MEMORY = 20.0         # count enemy units that stepped out of sight this recently: they are still there
FIGHTERS_PER_SENTRY = 6           # one sentry per this many other army units
FAST_WARP = _flag("BULWARK_FAST_WARP", True)    # new units: the pylon they reach the army from first (bot/warpin.py)
FIGHTERS_FIRST = _flag("BULWARK_FIGHTERS_FIRST", True)    # attacked at home or rebuilding: at most one sentry per FIGHTERS_PER_SENTRY others
FIGHTERS_FIRST_SECONDS = 30.0     # ...until this long after the last enemies were at our bases
PACKS = _flag("BULWARK_PACKS", True)    # new units follow an attack in groups (regroup.Packs, Strike._reinforce)
ATTACK_PACK = 8                   # behind a whole-army attack: at least this many together
PACK_MAX_RAID = 300.0             # no pack leaves while more than this attacks our bases
PACK_JOIN_SECONDS = 40.0          # a pack that is not there by then no longer holds up the next one
# Regroup (bot/regroup.py): an army that would join a fight at home in parts meets first and goes in together.
REGROUP = _flag("BULWARK_REGROUP", True)
REGROUP_FROM = 5 * 60             # before this every unit helps at once (bot/early_positions.py)
REGROUP_GAIN = 400.0              # waiting must promise this much more (minerals and gas) than going now...
REGROUP_DOUBT = 40.0              # ...and this for every second of it: the further ahead, the less sure
REGROUP_BASE_COST = 25.0          # what they destroy per second while nobody fights them (30 ladder moments)
REGROUP_THEIR_GROWTH = 20.0       # what joins them per second (their armies grew by 27, some of that stays at home)
REGROUP_ARMY = 1500.0             # ...if they are worth this much, a smaller group gets fewer
REGROUP_LAW = 1.5                 # how much numbers count in a fight: 2 is the square law, 1 no advantage at all
REGROUP_FIGHT_SPEED = 0.05        # share of an army that an equal one kills in the first second
REGROUP_TOGETHER = 4.0            # units that arrive within this many seconds of each other fight as one group
REGROUP_MOST = 0.8                # the group is complete when this share of the units on their way has arrived
REGROUP_JOINED = 0.1              # only when this share of the army has joined may the wait get longer than first said...
REGROUP_LATE = 4.0                # ...else the group goes back this many seconds after it was meant to
REGROUP_PATIENCE = 90.0           # at the latest after this long the group goes back...
REGROUP_PAUSE = 25.0              # ...and nobody waits again for this long
REGROUP_STAND = 0.7               # they come to us: fight there together from this strength, below it move to another base
REGROUP_CONTACT = 9.0             # an enemy this close: too late to walk away, fight...
REGROUP_LEAVE = 14.0              # ...until they are this far off again
REGROUP_DISTANCE = 24.0           # gather at least this far from them (further is better, up to REGROUP_FAR)...
REGROUP_FAR = 45.0
REGROUP_MOVE_ON = 17.0            # ...and decide again when they get this close
REGROUP_EVACUATE = 22.0           # probes leave a base we don't hold when they are this close to it
REGROUP_COUNT_RADIUS = 40.0       # their army: all fighters seen in the last 40 s this close to where the main group is
WIDE_FRONT = _flag("BULWARK_WIDE_FRONT", True)  # against Terran a stalker with nobody in range goes for the one closest to itself

# Cliffs (bot/cliffs.py): their army is close, but a cliff is in between and the way round is long.
CLIFFS = _flag("BULWARK_CLIFFS", True)
CLIFF_FROM = 6 * 60
CLIFF_EVERY = 0.4                 # seconds between two looks
CLIFF_NEAR = 34.0                 # their units this close in a straight line, seen in the last...
CLIFF_MEMORY = 4.0                # ...seconds
CLIFF_MIN_UNITS = 8               # of ours that stand together
CLIFF_MIN_VALUE = 400             # of theirs
CLIFF_DETOUR = 1.35               # a cliff is in between when the walk is this many times the straight line...
CLIFF_EXTRA = 4.0                 # ...and this much more...
CLIFF_LEAST = 24.0                # ...and at least this long
CLIFF_SHARE = 0.8                 # for this share of our main group. If the front is through already, the rest follows it
CLIFF_SLACK = 0.85                # once it is, all four are this much lower
CLIFF_DOOR = 20.0                 # they are at a base when their walk to it is shorter than this
CLIFF_SECONDS = 25.0              # wait for them at a base at most this long
CLIFF_FORGET = 10.0               # after this long without one, the next is a new one
CLIFF_BEFORE_BASE = 4.0           # wait this far in front of the nexus, as they see it...
CLIFF_ROOM = 5.0                  # ...anywhere this close to that point
CLIFF_STEP = 14                   # going round: everybody walks to a point this far ahead of the main group...
CLIFF_VIA_SECONDS = 5.0           # ...chosen anew after this long at the latest
CLIFF_SAME = 16.0                 # a target this close to the middle of their group means that group
# Recall (bot/recall.py): a Nexus brings a group home at once.
RECALL = _flag("BULWARK_RECALL", True)
RECALL_FROM = 6 * 60
RECALL_KEEP_FROM = 7.5 * 60       # from here on the nexus nearest to the army keeps 50 energy for it...
RECALL_KEEP_ALL_FROM = 9 * 60     # ...and from here on every nexus
RECALL_MIN_UNITS = 8              # not for fewer
RECALL_MIN_GAIN = 5.0             # only if they are home this many seconds sooner than on foot
RECALL_CHASED = 0.25              # enemies near them worth this share of the group: they are being chased
RECALL_FULL = 18                  # stalkers that fit into one cast
RECALL_FULL_SHARE = 0.75          # cast at once when it takes this share of what could fit...
RECALL_BUNCH_SECONDS = 1.0        # ...else bunch up first, at most this long (twice as long when nobody chases them)
RECALL_TOGETHER = 0.6             # nobody chases them: only if it takes this share of the group...
RECALL_ALONG = 0.25               # a cast for a part of the group takes at most this share of others along
RECALL_ENOUGH = 1.2               # ...or if those at home are worth this many times the attack with the ones it takes
# Close in, fight or leave (bot/judge.py): a simulated fight decides. Scores are about log2(killed / lost).
JUDGE = _flag("BULWARK_JUDGE", True)
JUDGE_FROM = 6.5 * 60            # before that: bot/early_positions.py and the rush response. All fights tested are later than 7:00
JUDGE_SECONDS = 25.0              # how far ahead the simulation plays
JUDGE_EVERY = 1.0                 # seconds between two looks
JUDGE_CONTACT = 13.0              # the armies are this close: time to decide
JUDGE_RADIUS = 30.0               # everyone this close to the contact takes part (they walk there in the simulation)
JUDGE_REMEMBER = 120.0            # their units seen this recently count too, if they could have walked here since...
JUDGE_WALK = 3.5                  # ...at this speed...
JUDGE_WALK_SECONDS = 10.0         # ...for this long: an army we saw 90 away half a minute ago mostly stayed there
JUDGE_SHARE = 0.35                # ...if that is at least this share of the group; else only a few stragglers met them
JUDGE_TRIVIAL = 0.1               # enemies worth less than this share of ours, without siege units: nothing to decide
JUDGE_ENGAGED = 8.5               # the closest two units are this close: shooting, too late to gather first
JUDGE_GO = 0.0                    # take a fight from this score on...
JUDGE_STAY = -0.5                 # ...and once in it, leave only below this
JUDGE_GO_OUT = 0.4                # leave our bases to meet them only when clearly stronger: they come to us, and new units arrive at home
# ...and stronger than their whole army as we guess it, unless we saw it elsewhere: the first few of a push stand in front of our
# bases, the others come behind them in the dark. In three practice pushes we knew a third to a half of 5,400 to 6,250.
JUDGE_WHOLE_ARMY = _flag("BULWARK_JUDGE_WHOLE_ARMY", True)
JUDGE_GUESS = 0.9                 # our guess of their army is 1.1 times the real one (69 looks in practice games, 6:30 to 10:00)
JUDGE_ELSEWHERE = 30.0            # whoever we saw this many seconds ago...
JUDGE_SOON = 12.0                 # ...too far away to be here this many seconds from now is not coming
JUDGE_STAND_INS = 80              # a fight against more than about 100 takes too long to play out in numbers
JUDGE_CLOSE_IN = 0.4              # clearly stronger: everyone goes in, nobody steps back...
JUDGE_CLOSE_IN_KEEP = 0.4         # ...until the score is this much lower: changing back and forth is worse than either
JUDGE_DISTANCE = 0.6              # against short-ranged enemies (at least 40% of them) the bars to leave are this much lower
JUDGE_CLOSE_IN_SHORT = 0.6        # ...and the bar to go in this much higher: they come to us anyway
# The bar to go in is this much higher against Marines and Marauders (70% of them or more, with their Medivacs): a person walks them
# backwards between two shots, and with Stimpack nothing of ours keeps up. Staged fights against a push at 6:20, killed minus lost:
# +125 as the bot was, +1,170 when it never goes in. Against an enemy that only attack-moves both are the same (+1,450, +1,430).
JUDGE_CLOSE_IN_BIO = _number("BULWARK_CLOSE_IN_BIO", 1.0)      # 0: the old rule
# Nor does anybody go in on them during the first seconds of a fight at our bases. In 3 of 33 practice pushes our army went in on the 13 to 17 it
# knew of while as many again were a second behind: 1,150 to 1,650 more lost than killed in 25 s. Where it kept its distance from the start: +350.
JUDGE_FIRST_LOOK = _number("BULWARK_FIRST_LOOK", 4.0)
JUDGE_AWAY = 0.4                  # further than JUDGE_HOME from our bases a fight goes this much worse than its score...
JUDGE_HARD = 0.6                  # ...and against Immortals, tanks and the like (at least 30% of them) this much more
# Those two are from fights before PR 177, and against Protoss our attacks no longer go that much worse. 28 attacks at 6:30 to 9:40 played
# on for a minute: log2(killed / lost) was 1.6 on average, the score without the handicap said 1.7, and with it 0.7 to 0.9. Ten attacks
# that had gone home, played on both ways: staying was better in nine, by 2,000 (killed minus lost). With 0.4 and 0.6 it is as before.
PVP_JUDGE_AWAY = _number("BULWARK_PVP_AWAY", 0.2)
PVP_JUDGE_HARD = _number("BULWARK_PVP_HARD", 0.2)
CARRIER_IS_ONE = _flag("BULWARK_CARRIER_IS_ONE", True)  # Interceptors belong to their Carrier and are no enemies of their own
# Against Carriers (from 20% of what they have there) in or out, nothing in between: whoever steps back between two shots still has the
# Interceptors on him. 50 stalkers, 4 sentries and 3 archons against 14 Carriers with company: stepping back all of ours died for half
# of theirs, going in we killed everything and kept a third. The bar for fights far from home falls away as well.
JUDGE_FLEET = _flag("BULWARK_JUDGE_FLEET", True)
JUDGE_RICH = 0.5                  # both bars are this much lower at (nearly) full supply with money in the bank...
# ...and lower still when they can't replace what the fight costs, and we can: by log2(our bases / theirs), up to this much,
# as far as our bank and gateways bring it back within a minute. In 68 ladder games there were 21 trades that cost us 1,500 or
# more at full supply with 3,000 minerals banked. We were full again two minutes after 19 of them. The other two were in games
# we lost (Voltron, 5 bases against 9, and Blinkstep, 5 against 5). So never when what is left of them would then be stronger
# than us. Without this, attacks set out into a bigger army because of the bank (strike.lead_needed) and turned round when
# they met it: seven times from 10:45 to 17:29 in a copy of a ladder opponent, while 24,000 minerals piled up.
BANK_PAYS = _flag("BULWARK_BANK_PAYS", True)
BANK_PAYS_MOST = 1.5
BANK_PAYS_SECONDS = 30.0          # we count as full this long after we were: the fight itself takes us below
GATEWAY_VALUE_A_MINUTE = 450      # about three units
# Away from home, with far more than they have there: an even trade is good enough. The bar is this much above the score at
# which everybody dies on both sides, so it moves only from about 1.4 times their army on (at twice their army by 0.5).
JUDGE_LEAD = _flag("BULWARK_JUDGE_LEAD", True)
JUDGE_LEAD_MARGIN = 0.5
# Once we have gone in it goes down to this much below that score: turning round costs a quarter of the army by itself. Half way up
# the ramp to a Protoss main (5,775 against 3,525, 7:18) the forecast changed its mind. Five attacks that turned round there killed
# 750 and lost 1,250 each, 19 that went on killed 3,550 and lost 1,600. Real losses still end it (JUDGE_WRONG_...). 0: as before.
JUDGE_LEAD_IN = _number("BULWARK_JUDGE_LEAD_IN", 0.5)
JUDGE_MIN_SECONDS = 3.0           # keep a choice at least this long
JUDGE_LEAVE_SECONDS = 10.0
JUDGE_JOIN = _flag("BULWARK_JOIN", True)
JUDGE_JOIN_SHARE = 0.25           # at least this share of the group is still on its way: the head may wait for it...
JUDGE_JOIN_SECONDS = 8.0          # ...this long, once per attack or so
JUDGE_JOIN_PAUSE = 20.0
# When the rest has arrived the fight starts anew. Before, what the head lost on its own called off the fight of all: 1,050 for
# 350 in front of a practice Protoss at 6:36, and 26 of ours (4,000 against 2,575) went home right after they had joined up.
JUDGE_JOINED = _flag("BULWARK_JOINED", True)
JUDGE_JOIN_STEP = 15.0            # the head steps back this far
JUDGE_CHECK_SECONDS = 12.0        # a fight that over this long...
JUDGE_WRONG_SHARE = 0.2           # ...lost this share of the group...
JUDGE_WRONG_TRADE = 2.0           # ...and this many times what it killed is called off...
# ...unless the forecast is still good enough after we took off how badly it went so far (JUDGE_TREND). The first ones of a long column
# always lose more than they kill: 36 units (6,160) met 3,850 behind a narrow way at 6:59, lost 1,575 for 525 in six seconds and
# turned round. Played on from there, twice each: 5,400 killed for 650 lost when they stayed, 3,640 for 825 when they left. 0: whatever
# the forecast says.
JUDGE_WRONG_ASKS = _flag("BULWARK_WRONG_ASKS", True)
# ...and one that goes better than forecast is not called off so easily: this times log2(killed / lost) of the same seconds,
# less what the forecast had promised. Of 472 moments in ladder fights away from home it would have kept us in 8, which went
# on at 1.44 killed per lost.
JUDGE_TREND = _number("BULWARK_JUDGE_TREND", 0.8)
JUDGE_TREND_EXPECTED = 0.3        # log2(killed / lost) of the next seconds for each point of the forecast
JUDGE_TREND_SOME = 400.0          # one or two dead units say little
JUDGE_TREND_MOST = 1.2
JUDGE_TOGETHER = _flag("BULWARK_JUDGE_TOGETHER", True)     # other groups of ours in the same fight count, too...
JUDGE_BESIDE = 20.0               # ...when they met the enemy this close to where we did
# Out on the map everyone takes part in a fight that we have decided to take. Before, whoever had nobody within 12 walked on to the base we were
# going to: six Colossi passed by a fight of 31 against 59 on Thunderbird, 15 cells away, and died alone at the end (6,675 lost for 2,900).
TO_THE_FIGHT = _flag("BULWARK_TO_THE_FIGHT", True)
FORTS = _flag("BULWARK_FORTS", True)    # a Planetary Fortress, bunkers, cannons or spines are an enemy too, also alone...
FORT_REACH = 9.0                  # ...from this close to their edge
FORT_GAP = 1.5                    # clearly stronger, we walk up to this gap while we reload: three rows get into range
JUDGE_HOT_SECONDS = 90.0          # after leaving a fight, attack somewhere else for this long
JUDGE_HOT_RADIUS = 22.0
JUDGE_HOME = 20.0                 # a fight this close to one of our bases is defence: nobody leaves it for another base
JUDGE_CHASE = 35.0                # defending, we go this far from our bases after an enemy we beat
JUDGE_FORGET = 6.0                # no enemy near for this long: the fight is over
# Cloaked and burrowed enemies that nothing of ours detects count in the forecast of a fight: they shoot until the others are dead.
# Before, a strike went home as soon as one of them was near and half its shields were gone, also from a fight it was winning.
HIDDEN_COUNT = _flag("BULWARK_HIDDEN_COUNT", True)
HIDDEN_NEAR = 13.0                # those this close to the fight. With an observer this close they will be shown in a moment
WAY_HOME_KEEP = 3.0               # a group on its way home keeps its destination, until nobody asked for this long
CLOSE_IN_GAP = 3.0                # closing in, stalkers walk up to this gap while they reload...
# ...and so do Immortals. They stopped at the edge of their range and shut out those behind them: in a practice attack at 9:55
# only 4 of 10 Immortals could shoot, and 11 of 23 units.
IMMORTALS_CLOSE_IN = _flag("BULWARK_IMMORTALS_CLOSE_IN", True)
# Stalkers go for a Carrier or Brood Lord first and leave its Interceptors and Broodlings alone, archons too. They shot what was
# in range and stepped back from the Interceptors: in staged fights 4 Carriers killed 16 stalkers and none of them died, and one
# Carrier with 10 stalkers and 3 immortals cost us 3,275 for 2,788. With this it is 300 to 440, and 500 for all 3,475.
MAKERS_FIRST = _flag("BULWARK_MAKERS_FIRST", True)
# Our bases are attacked (bot/answer.py): the army meets their biggest group, a few units each raid.
ANSWER = _flag("BULWARK_ANSWER", True)
ANSWER_FROM = 6.5 * 60          # before that a handful of units stays together (bot/early_positions.py)...
ANSWER_EARLY_UNITS = _number("BULWARK_ANSWER_EARLY_UNITS", 7)     # ...but no more than a handful: from this many on also before. 0: never
ANSWER_EARLY_RAID = 0.15          # ...but only a tiny raid (3 of 50 or less): 9 stalkers against 16 zerglings lost one, all 15 of ours none
ANSWER_EARLY_WINS = 1.5           # then a squad is at least this much stronger than its raid...
ANSWER_SLOW = 15.0                # ...and zealots, still without Charge, catch nobody: taken last (counts as this much more distance)
ANSWER_LINK = 9.0                 # enemies this close to each other belong together
ANSWER_KEEP = 1.3                 # turn to another group only when it is worth this much more than the current one
ANSWER_TOUCHING = 1.0             # a group all of us already fight counts this much extra
ANSWER_CONTACT = 9.0              # an enemy this close to one of our units: it is in that fight
ANSWER_SQUAD = 1.6                # units sent to a raid are worth at least this many times the raid...
ANSWER_SQUAD_RICH = 2.5           # ...and this much when we can spare them: quicker and cheaper
ANSWER_RAID = 0.35                # a group that this share of the army beats comfortably never moves the whole army
ANSWER_RESERVE = 1.3              # what stays for the big group is worth this many times it...
ANSWER_BUSY = 15.0                # units already in the big fight are taken last (counts as this much more distance)
ANSWER_REMEMBER = 6.0             # their army went out of sight this many seconds ago or less: keep facing it
ANSWER_FADE = 3.0                 # an attacker still counts this long after we lost sight of it
ANSWER_BEHIND = 20.0              # units seen this many seconds ago...
ANSWER_NEAR = 30.0                # ...this close to a group count for it: it may be the front of their army
ANSWER_IN_SIGHT = 0.5             # no squad goes to a group of which we see less than this share...
ANSWER_BESIDE = 15.0              # ...that stands this close to the big one...
ANSWER_PAST = 25.0                # ...or this close to it on its far side
ANSWER_FRONTS = _flag("BULWARK_ANSWER_FRONTS", True)      # a few of them this close to the place where our army waits (WAIT_LATE), or
ANSWER_FRONT_NEAR = 28.0          # anywhere while we face a big group...
ANSWER_FRONT_HALL = 12.0          # ...but not this close to a nexus (these are after the probes)...
ANSWER_FRONT_BUILDING = 8.0       # ...or to another building of ours...
ANSWER_FRONT_SHARE = 0.5          # ...belong to an army if as much as this share of ours may be with them: no squad goes there
LOCUST_WORTH = _number("BULWARK_LOCUST_WORTH", 100)       # what a locust counts for the defence of our bases (bot/locusts.py). 0: nothing, the old rule
LOCUST_LEAD = 8.0                 # probes leave when they are this far from having them in range: three seconds
# We don't walk out of our bases to an even fight (JUDGE_GO_OUT). But once they are upon us it is on, and everybody fights: with
# the army's target still behind us, 32 of 42 units walked back to the base while the other 10 met the whole push.
UPON_US = _flag("BULWARK_UPON_US", True)
UPON_US_DISTANCE = 15.0           # they are upon us when an enemy is this close...
UPON_US_SHARE = 0.5               # ...to this share of the army...
UPON_US_SECONDS = 4.0             # ...or was this many seconds ago
UPON_US_EARLY = _flag("BULWARK_UPON_US_EARLY", True)      # also before JUDGE_FROM
# Strike (bot/strike.py): from the mid game on we attack their outer bases instead of waiting.
STRIKE_LEVEL = 2                  # 0 off, 1 one base per trip, 2 keep going with reinforcements
STRIKE_HOLD_MAXED = _flag("BULWARK_STRIKE_HOLD", True)   # with strikes on, no whole-army attack into a bigger army
STRIKE_FROM = 10 * 60             # Noah, 2026-12-22: first timing at 10 to 11 minutes
STRIKE_FROM_GREEDY = 8 * 60 + 30  # earlier when they clearly spend on bases instead of army
STRIKE_MIN_UNITS = 10
STRIKE_PACK = 6                   # reinforcements leave in packs of at least this many
STRIKE_HOME_MIN = 6               # army units that always stay home...
STRIKE_HOME_SHARE = 0.25          # ...or this share of the army, if that is more
STRIKE_ARMY_RATIO = 0.8           # don't leave if the army we saw in the last minute is bigger than this allows
STRIKE_LEAVE_RATIO = 0.85         # in contact and weaker than this: go home
STRIKE_LEAVE_RATIO_RICH = 0.65    # the same at (nearly) full supply with a bank to rebuild from
STRIKE_RICH_BANK = 1200
# Everyone goes or nobody (research/mid-game-strikes.md). 74 ladder attacks of ours from 7:00 to 16:00 left with at least 1.35
# times their army on the map: the 43 with nearly everyone destroyed 101 bases, the 31 with a part of the army 23. So the rule
# of the early attacks (EARLY_LEAD_RATIO, below) goes on after STRIKE_FROM, and while our guess of their army says that everyone
# would be too few, a part stays home too: the eleven parts that left all the same below full supply lost 37,100 for 23,950. At
# full supply a part still goes: we can't grow any more.
ALL_OR_NOBODY = _flag("BULWARK_ALL_OR_NOBODY", True)
STRIKE_TURN_RATIO = 1.4           # on the way home, turn on chasers we beat this clearly
STRIKE_LOSS_SHARE = 0.35          # lost this share of the group and less killed than lost: go home...
# ...unless what is left is winning. An attack with 5,575 against 3,075 on the spot, that had just killed 1,225 for 350, went home
# because of what it had lost before.
TRADE_LOOKS_AHEAD = _flag("BULWARK_TRADE_LOOKS_AHEAD", True)
STRIKE_HOME_RATIO = 0.75          # home is weaker than this against an attack: the strike comes back
STRIKE_RECALL_VALUE = 1000.0      # smaller attacks (a few lings, a drop) never recall it
STRIKE_INCOMING_SHARE = 0.4       # an approaching army worth this share of ours is met at home first
STRIKE_SPREAD = 9.0               # on the way, units this far ahead of the last ones wait
STRIKE_WAIT_MAX = 8.0             # ...but no longer than this: then go without the stragglers
STRIKE_INCOMING_RECALL = 1.5      # an army this much bigger than home's, on its way to us, calls the strike back
STRIKE_GATHER_SECONDS = 25.0      # the group may come from both outer bases (bot/posts.py): wait for all of it
STRIKE_PAUSE = 25.0               # until the next strike after a good trade...
STRIKE_PAUSE_BAD = 75.0           # ...and after a bad one
STRIKE_ARMY_UNKNOWN = 30.0        # distance to assume when we don't know where their army is
STRIKE_BLIND_SECONDS = 20.0       # hidden enemies near a strike without an observer: go home if in this time...
STRIKE_BLIND_SHARE = 0.25         # ...they would deal damage worth this share of the group's health
STRIKE_EYES_SECONDS = 120.0       # after that no strike leaves without an observer, for this long
EYES_WITH_MOST = _flag("BULWARK_EYES_WITH_MOST", True)     # with most of the army out, our only observer goes along
STRIKE_WALK_SPEED = 4.13          # stalkers, cells a second
STRIKE_STATIC_COST = 6.0          # each cannon, bunker or spine makes a base this much less attractive
STALKER_BLINK_SHIELD_FRACTION = 0.1
STALKER_BLINK_HP_FRACTION = 0.5
BLINK_COOLDOWN = 7.2              # 160 game frames: the 4.10 client refuses a second one after 158
BLINK_RANGE = 8.0
SHOT_LEAD = 5                     # give the next target this many frames before the weapon is ready (bot/shots.py)
STALKER_AIM_SECONDS = 0.6         # keep one target this long while the shot winds up
SHOT_SECONDS = 0.35               # from the order until a stalker's shot lands: turn, wind-up...
SHOT_SECONDS_PER_CELL = 0.045     # ...and flight (measured in the 4.10 client)
HIDDEN_MARGIN = 2.0               # keep this far outside the reach of enemies we can't see (cloaked, no observer near)
# Which enemy to shoot: the one that costs us the most damage per shot it takes to kill. Off: the weakest one.
FOCUS_THREAT = _flag("BULWARK_FOCUS", True)

# Taking a fight as a group (bot/engage.py). Each part has a switch, to compare them in full games.
ENGAGE_GATHER = _flag("BULWARK_ENGAGE_GATHER", True)
DIVES = _flag("BULWARK_DIVES", True)
CONCAVE = _flag("BULWARK_CONCAVE", False)  # better in staged fights, no better in full games vs Terran
ENGAGE_DISTANCE = 16.0            # enemies this close to our closest stalker are the ones we fight
ENGAGE_MIN_STALKERS = 6
ENGAGE_GATHER_SHARE = 0.7         # attacking: this share of the stalkers must have arrived before going in
ENGAGE_GATHER_DISTANCE = 20.0     # they wait this far from the enemy (sieged tanks reach 13)
ENGAGE_GATHER_SECONDS = 10.0
ENGAGE_MIN_VALUE = 400            # resources of enemy units worth spreading out for; a lone scout is not
CONCAVE_RADIUS = 5.0              # arc distance from the edge of the enemy group (stalker range is 6)
CONCAVE_SPACING = 1.3
CONCAVE_MAX_ANGLE = 80            # degrees to each side; more would surround them and split us
FORMING_SECONDS = 2.5             # at most this long to spread out before going in
DIVE_RATIO = 1.2                  # blink onto siege units only when we are this much stronger
DIVE_GROUP = 5                    # stalkers per tank: two volleys kill it
DIVE_MIN_GROUP = 4
MAX_SENTRIES = 5
EARLY_ZEALOTS = 2                 # at most this many zealots before EARLY_ZEALOT_UNTIL (none before the core)
EARLY_ZEALOT_UNTIL = 6 * 60
FIRST_ZEALOT = _flag("BULWARK_FIRST_ZEALOT", False)  # one zealot while the core builds, except against Terran, also
                                  # without any sign of a rush. Costs 5 probes and 3% income at 5:00 in a normal game

# Defensive positioning while nothing attacks (bot/army.py): pickets watch, the main army spreads out.
PICKETS_FROM = 3 * 60 + 30        # first picket once we have a few stalkers
PICKET_MIN_ARMY = 12 if GATHER else 4              # main army keeps at least this many units: 3 pickets out of 9 lost us early fights
MAX_PICKETS = 3
PICKET_FLEE_RATIO = 1.2           # a picket leaves when the enemy near it is worth this much more
FORMATION_SPACING = 1.7           # spacing between units in the idle formation (splash: tanks, banelings, storms)
# Where their army comes from (Posts.road): the walk from where we last saw most of it to where ours waits. A lookout stands on it,
# and the army faces along it. Before, both looked towards the enemy main.
FACE_THE_ROAD = _flag("BULWARK_FACE_THE_ROAD", True)
THEIR_ROAD_MEMORY = 90.0          # seconds since we saw it
ROAD_SHARE = 0.25                 # worth this much of our army, otherwise it is only a group
ROAD_STEP = 6.0                   # it has to move this far before we look at the road again
ROAD_AHEAD = 14                   # cells: this far in front of the army is the point it faces
ROAD_PICKET = 34                  # cells from our army to the lookout: 7 s until stimmed marines are there
ROAD_PICKET_OFF = 18              # cells from the lookout to the middle of their army: they see 9 to 10 far
ROAD_PICKET_LEAST = 14
# Everyone waits together, and their army can go to either of our two outer bases: a lookout on each road, as much further out as
# we have to walk to that base. Six practice pushes at 6:20 out of six went to the base we didn't wait at, past the only lookout, and we
# saw them 4 to 8 s before they were there. The walk takes 9 s, so our army arrived one by one.
BOTH_ROADS = _flag("BULWARK_BOTH_ROADS", True)
# Where lookouts stand while nobody knows where their army is (bot/lookouts.py)
WATCH_LINE = _flag("BULWARK_WATCH_LINE", True)
WATCH_DISTANCES = (30, 34, 38, 42, 46)      # cells of walking from our bases, the last one that sees (nearly) as much as any other counts
WATCH_SIGHT = 9.5                 # a stalker sees 10
WATCH_DETOUR = 16.0               # ways that are longer than the shortest one by more than this don't count...
WATCH_DETOUR_HALF = 6.0           # ...and with this much detour half as much
WATCH_CLIFF = 8                   # steps of the height map (1 of the game's units): higher ground than that is out of sight
WATCH_LEAST = 0.08                # one more lookout has to see at least this much more of the ways
WATCH_FURTHER = 0.05              # further out, and so seconds earlier, is worth this much of the ways
FEW_UNITS = 16                    # with fewer units than this two share the line instead of three, nobody stands further out than that,
                                  # and all of them come home as soon as their army is on its way
INCOMING_RADIUS = 45.0            # an enemy army seen this close to our bases, and coming closer, is a push
INCOMING_VALUE = 300.0            # smaller groups are a raid...
INCOMING_SHARE = 0.1              # ...and so are groups worth less than this share of our army
INCOMING_MEMORY = 20.0            # seconds since we saw it
INCOMING_CLOSE = 30.0             # this close it counts even when it stands still
FIRST_ON_FOOT = _flag("BULWARK_FIRST_ON_FOOT", True)       # it is coming for the base it walks to first, not for the nearest as the crow flies
AIR_SQUADS = _flag("BULWARK_AIR_SQUADS", True)      # flyers on their own are a raid and not the front of an army that walks
AIR_SQUAD_SHARE = 0.7             # this much of the group's value flies...
AIR_FORCE_SHARE = 0.5             # ...and less than this of their whole army. Else the flyers are their army
EYES_STAY = _flag("BULWARK_EYES_STAY", True)        # the first few units of a push may be a feint: lookouts on the other ways stay out...
EYES_STAY_UNTIL = 0.5             # ...until this much of the army we know of is on its way to us
APPROACH_WINDOW = 4.0             # seconds of movement we judge it by
APPROACH_SPEED = 1.2              # cells a second towards our base; marines walk 3.1, stalkers 4.1
APPROACH_SHARE = 0.3              # of the group must be coming

ALARM_SHARE = 0.3                 # enemies at our bases worth this share of our army call the lookouts home
ALARM_SECONDS = 6.0               # lookouts called home by an attack stay this long after it was last seen
LOOKOUT_COOL_OFF = 30.0           # nobody goes back for this long to a place a lookout fled from or died at
HOMEWARD_SECONDS = 25.0           # a lookout that walks home takes orders from the army after this long at the latest
MAX_VISION_SHARE = 0.25           # at most this share of the army (but at least 2 units) is away watching

# Two army groups between fights (bot/split.py): half at each of our two outermost bases.
SPLIT_ARMY = os.environ.get("BULWARK_SPLIT", "1") == "1"      # off switches for A/B tests
SPLIT_FROM = 5 * 60
SPLIT_MIN_BASES = 3
SPLIT_MIN_GROUP = 6               # units per half; a smaller army stays together
# Split only with an army lead: against an equal army, fighting with half of ours while the other half walks over
# lost full games. Without the lead the army stays together, between the two outermost bases.
SPLIT_LEAD = 1.3                  # our army value against our best guess of theirs to split...
SPLIT_KEEP_LEAD = 1.1             # ...and to stay split
SPLIT_EXPECTED_PER_MINUTE = 600   # their army is worth at least this per minute after 3:00, seen or not
SPLIT_GUESS = _flag("BULWARK_SPLIT_GUESS", True)     # ...and at least what we think they have by now (Scouting.army_estimate)
SPLIT_COVER_RADIUS = 14.0         # a base whose attack path passes this close to the front base is covered by it
SPLIT_WIN_RATIO = 1.5             # one half handles a raid alone when this much stronger...
SPLIT_KEEP_RATIO = 1.1            # ...and calls the other half when it drops below this
MUSTER_SHARE = 0.85               # an attack leaves once this share of the army...
MUSTER_RADIUS = 12.0              # ...is this close to the rally point...
MUSTER_SECONDS = 25.0             # ...or after this long
SPLIT_REJOIN_SECONDS = 8.0        # stay together this long after a big attack is gone
# Two posts can be 70 cells apart on foot, 17 seconds. Practice pushes of marines met 10 to 16 of our 40 units first, and the rest
# in small groups. When everybody happened to stand there already, the same push lost 3,650 for 2,300 of ours.
TOGETHER = _flag("BULWARK_TOGETHER", True)
TOGETHER_READY_ONLY = _flag("BULWARK_TOGETHER_READY_ONLY", True)     # a nexus still being built does not move everyone (0: it does)
TOGETHER_SPARE = 6.0              # seconds the other half should be there before them
TOGETHER_STEP = 6.0               # a new waiting place must be this far from the old one, or be one of the two posts
TOGETHER_SNAP = 12.0              # closer than this to one of the two posts: we wait at the post itself
TOGETHER_MARGIN = 3.0             # we stay where we wait as long as we are at both posts this many seconds before them
TOGETHER_FRONT = 0.4              # a group in sight worth this much of "their army" is its front: the others may be behind it...
TOGETHER_FRONT_SEEN = 2.0         # ...if we saw it this many seconds ago
TOGETHER_FRONT_NEAR = 12.0        # a group this close to that front is part of it, no raid
TOGETHER_HOLD = 8.0               # stay together this long after the last sign of danger
# One place, and no other in the last seconds. In two practice games on Thunderbird a Terran push met an army that was walking to and fro
# between its place and the two bases, wherever the first few of them seemed to go: 12,225 lost for 5,475, and 5,925 for 3,175.
ONE_PLACE = _flag("BULWARK_ONE_PLACE", True)
TOGETHER_GAIN = 2.0               # another place must give us this many seconds more until they are at one of the two posts...
TOGETHER_TOO_LATE = 6.0           # ...and nobody leaves once they could be at the place where we stand in less than this...
TOGETHER_ROOM = 14.0              # ...with half of our units this close to it
TOGETHER_MEMORY = 40.0            # seconds since we saw their army; until then it may have walked on
TOGETHER_REMEMBER = 120.0         # with the front of an army in sight, who else may be there: everyone seen this recently
TOGETHER_SHARE = 0.4              # a group worth this much of our army is their army
STIMPACK_FROM = 6 * 60            # Marines and Marauders can come half as fast again from here on

# Rovers (bot/rovers.py): stalkers that keep walking the middle of the map for vision.
ROVERS = os.environ.get("BULWARK_ROVERS", "1") == "1"
ROVERS_FROM = 5 * 60 + 30
ROVER_STALKERS = (8, 14)          # stalkers needed for the 1st and the 2nd rover
ROVER_BAND = (0.35, 0.62)         # how far out, as a share of the walk from our main to theirs
ROVER_SIGHT = 13.0                # look at enemies this close when deciding to leave
ROVER_COOL_OFF = 25.0             # stay out of a place we had to leave for this long

# The opening (research/early-army.md): natural before the core, 2nd gateway right after it, tech once units stand.
GATES_BEFORE_WALL = 2             # these gateways go into the main; the one at the natural would be 25 s later
THIRD_GAS_TIME = 200              # minerals, not gas, are what the first units are short of
EARLY_GAS_BANK = 250              # until 5:00 no new gas above this, and in a rush its probes go to minerals
                                  # (the early colossi against Terran have their own times for it, PVT_GASES)
ONE_BASE_FROM = 130               # no second base by now: a rush is likely
# In 63 ladder games opponents who prepared an early attack (many gateways or barracks, an early roach warren) won 15 of
# 27 against us, the others 8 of 36. In five losses the first fight came 22 to 79 s after we had paid for the third nexus.
THIRD_AFTER_ARMY = _flag("BULWARK_THIRD_AFTER_ARMY", True)
THIRD_ARMY_SUPPLY = 20            # with a timing attack read, this much army stands before the third nexus...
THIRD_AT_LATEST = 315             # ...or it is this late
FIRST_LOOK_BY = 82                # our nexus waits until then if we have not seen any production of theirs
# A starport's first banshee is over our probes 120 s after the starport was started, and an observer takes us 60 to 67 s.
# (Until a reactor shows that it makes medivacs.) Later starports get no special treatment: our robotics facility comes at 5:30 anyway.
STARPORT_TO_ROBO = 55
STARPORT_MATTERS_UNTIL = 270
DROP_NATURAL_UNTIL = 140          # a natural started before hidden production was found is cancelled until then...
DROP_NATURAL_PROGRESS = 0.8       # ...unless it is this far along
ONE_BASE_WAIT_FOR_LOOK = 165          # until then a slow expander gets the benefit of the doubt
# An early pool: gateways and zealots first, then back to stalkers.
EARLY_POOL_UNTIL = 240
POOL_LOOK_FROM = 115              # a look at their natural from then on can show that an early pool was no rush
# (before this time, this many zerglings seen in the last minute are a flood). The flood we lost to twice on the
# ladder had 8 at 2:52, 14 at 3:15 and 22 at 3:30. In 19 ladder games every Zerg had 8 or more at 3:00 and then a flood, or 6
# at most. With 7 as the first bar practice floods are read up to 30 s sooner: time for the pylons of the gate below.
FLOOD_SIZES = ((187, 7), (190, 9), (210, 10), (240, 14), (300, 20))
FLOOD_SIZE_WITH_WARREN = 14
LING_FLOOD_UNTIL = 330            # over by then, one way or the other
# A Zerg with three bases. No ladder bot floods us from there, people do: on 103 recorded games between Masters players
# (research/human-zergs.md) this rule rings 23 times, and 18 times a big attack came within 90 seconds.
FLOOD_THIRD = _flag("BULWARK_FLOOD_THIRD", True)
FLOOD_SIZES_THIRD = ((210, 12), (240, 14), (265, 16), (300, 20))
FLOOD_THIRD_FROM = 195
FLOOD_THIRD_SECONDS = 40.0        # the read lasts this long after we last knew of so many
# The gate (bot/gate.py): a flood is read, and pylons go into our natural's entrance until two cells stay open.
GATE = _flag("BULWARK_GATE", True)
GATE_FROM = 165
GATE_SHUT = _flag("BULWARK_GATE_SHUT", True)   # ...and one more, that leaves one cell or none until the flood is over
GATE_OVER = 12.0                  # no zerglings there for this long
GATE_UNTIL = 300                  # not placed any more after this
GATE_CLEAR = 16.0                 # nor with their fighters this close to the spot
GATE_FIGHT_UNTIL = 6 * 60 + 30
GATE_REACH = 16.0                 # units this close to the gap hold it
GATE_LEAKS = 5                    # with more of them inside than this, everyone fights in the mineral line
GATE_IN_PLACE = 0.35
GATE_HURRY = 25.0                 # with zerglings this close to the gap a stalker beside it holds it, not a zealot far away
GATE_SPACING = 1.3
GATE_FIELDS = _flag("BULWARK_GATE_FIELDS", True)   # Force Fields close what is open: useless in the open natural, enough in a gap this small
GATE_SENTRIES = 4                 # sentries in a flood: 50 minerals, and the gas lies unused then
FORCE_FIELD_ENERGY = 50           # a new sentry has it
FORCE_FIELD_SECONDS = 10.7
GATE_FIELD_NEAR = 4.0             # cast with this many zerglings this close to the gap
GATE_FIELD_FROM = 3
GATE_FIELD_SHARE = 0.5            # ...and at least this many for each unit of ours: a few are welcome inside
GATE_FIELD_CAST = 0.8             # seconds until it stands: the sentry gets no other order
GATE_FIELD_KEEP = 2.5             # our units stand this far from it, or it pushes them out
GATE_FIELD_OVER = 1.2             # no energy left: somebody walks into the gap this many seconds before it ends
GATE_PROBES = 14                  # so many probes help, from this close...
GATE_PROBES_FROM = 25.0
GATE_PROBES_WAIT = 3.5            # ...and wait this far behind the gap
GATE_CALL_FROM = 6                # called with this many zerglings at the gap...
GATE_CALL_BELOW = 0.6             # ...once those who hold it have this share of their hit points left
GATE_CALL_SECONDS = 4.0
GATE_SPARE_SUPPLY = 24            # with this much room left without its pylons, and this much money...
GATE_SPARE_MINERALS = 500
GATE_CREW = 4                     # ...so many stalkers...
GATE_CREW_FROM = 40.0             # ...from this close shoot it down after GATE_FIGHT_UNTIL
# The pylon that shuts it goes sooner: when we are clearly ahead and a base of ours stands outside, when an attack of ours wants to
# leave, and also while everybody else is out attacking. Off: only after the flood's read has ended, with units to spare.
GATE_LET_OUT = _flag("BULWARK_GATE_LET_OUT", True)
GATE_DIGGERS = 12                 # with no unit near, so many probes do it
TWO_GATES_BY = 75                 # a second gateway or barracks this early, or a third by the time below, is for an attack
THREE_GATES_BY = 125
# A Protoss with two gateways by TWO_GATES_BY and no second base: units before our second base (bot/two_gates.py).
TWO_GATES = _flag("BULWARK_TWO_GATES", True)
TWO_GATES_UNTIL = 6 * 60 + 45      # like PVP_HOLD_UNTIL
TWO_GATES_ABOVE_UNTIL = 9 * 60     # the army stays on top of our ramp up to here as long as it is weaker than theirs
TWO_GATES_PROBES = 23             # 16 on minerals, 6 on gas and the scout
TWO_GATES_AT_MOST = 4             # gateways on one base, the third and fourth only from money that is left over
TWO_GATES_PROBES_UNTIL = 0.6      # how far our second nexus is when more of them are made...
TWO_GATES_PROBES_WEAKER = 28      # ...but only so many until our army is as strong as theirs, or they have a second base too
TWO_GATES_BESIDE_BASE = 3         # gateways while it is being built
TWO_GATES_SENTRIES = 2            # from gas that lies there while we save minerals for it...
TWO_GATES_SPARE_GAS = 250         # ...or when there is this much of it
TWO_GATES_INCOME = 11.0           # minerals a second that are left beside probes, around 1:00
TWO_GATES_BASE_FROM = 2 * 60 + 30  # our second base, although we don't know of one of theirs: as soon as this much money lies there...
TWO_GATES_BASE_BANK = 250
TWO_GATES_BASE_AT = 3 * 60        # ...or once our first immortal is ordered...
TWO_GATES_BASE_LATEST = 3 * 60 + 35     # ...or without one
TWO_GATES_BASE_ANYWAY = 5 * 60 + 30     # after their first attack: once our army is a match for theirs, or from here on
TWO_GATES_CALL_OFF = 0.5          # their army is on its way, worth this share of ours: the nexus is cancelled, 300 of 400 come back...
TWO_GATES_CALL_OFF_UNTIL = 0.95   # ...unless it is this far
TWO_GATES_FEW = 0.5               # once it is finished we go down to so few of them (a share of our army) when we know where the others are
TWO_GATES_LEFT_ALONE = 22.0       # with more of them this close to it its probes mine in the main...
TWO_GATES_STILL_THERE = 15.0      # ...also when nobody has seen them for so long
ONE_BASE_ARMY = (1600, 20.0)      # one base makes an army worth this much by 4:00, and this much more every second
TWO_GATES_REACH = 10.0            # until then we wait on top of our ramp, and nobody goes further from there than this...
TWO_GATES_GO_DOWN = 1.35          # ...unless our army is worth this many times theirs
# An early attack that is only played against the opponents we have it for. 0: never, 1: against those named below, 2: every Zerg.
FOUR_GATE = int(_number("BULWARK_FOUR_GATE", 1))
FOUR_GATE_AGAINST = frozenset({"d9a9a116-b826-4d99-adb3-768d5b4b3348"})     # Atlas on AI Arena, as its page names it
# Which one: "glaives", two bases and Adepts with Resonating Glaives at 4:20 (bot/glaives.py), or "gates", three gateways on one base and
# Stalkers at 3:20 (bot/four_gate.py). The second one lost its only real match against Atlas.
EARLY_PLAN = os.environ.get("BULWARK_EARLY_PLAN", "glaives")
GAS_STEAL = _flag("BULWARK_GAS_STEAL", True)      # with it: two probes build on both geysers in their main at the same moment...
GAS_STEAL_AT = _number("BULWARK_GAS_STEAL_AT", 47)    # ...from here on, as soon as both are there and 150 minerals are...
GAS_STEAL_UNTIL = 64              # ...or never
FOUR_GATE_PROBES = 22             # until our second nexus stands: 16 on minerals and 6 on gas
FOUR_GATE_GATEWAY_SECONDS = 46.0
FOUR_GATE_INCOME = 11.0           # minerals a second that are left after probes at 1:10
FOUR_GATE_GATEWAYS = 3            # a fourth costs 1.2 Stalkers and there is no money for what it could make
FOUR_GATE_RESEARCH = 100.0        # seconds that the warpgate research takes without chrono boost
FOUR_GATE_LAST_TRAIN = 5.0        # no unit is begun in a gateway this shortly before warpgates: it would keep the gateway busy
FOUR_GATE_ZEALOT_BANK = 300       # without gas, from this many minerals on: a zealot
FOUR_GATE_MEET_AWAY = 28.0        # the group steps back to a place on the way that is this far from their first three bases
FOUR_GATE_BUILDER_AT = 2 * 60 + 38    # a probe leaves for that place and builds a pylon there...
FOUR_GATE_BUILDER_UNTIL = 3 * 60 + 20  # ...or gives up
FOUR_GATE_LEAVE = 5               # so many units leave our base together...
FOUR_GATE_LEAVE_AT = 3 * 60 + 20  # ...or one fewer from now on
FOUR_GATE_PACK = 3                # later ones follow in groups of this size
FOUR_GATE_GO = 8                  # so many at the meeting place go on to their third base...
FOUR_GATE_GO_AT = 3 * 60 + 46     # ...or three fewer from now on
FOUR_GATE_BALL = 7.0              # units this close to each other are one group
FOUR_GATE_ROAD_AHEAD = 12         # a group walks to the place on the road that is this far ahead
FOUR_GATE_RAID = 16.0             # two enemies this close to a nexus of ours: whoever is still at home goes there
FOUR_GATE_STEP_BACK = 1.0         # their strength as a share of ours at which the group walks back to the next units...
FOUR_GATE_COME_BACK = 0.75        # ...and at which it turns round again
FOUR_GATE_OPEN_SLOW = 1.35        # off their creep a group holds this much more, as long as their zerglings are slow...
FOUR_GATE_OPEN_FAST = 1.15        # ...and once they are fast
FOUR_GATE_LOADED = 3.0            # game loops until the next shot at which a unit stops for it
FOUR_GATE_KEEP = 7.0              # the group gives way while it reloads when a zergling is this close to a unit
FOUR_GATE_KEEP_FAST = 7.0         # the same once they are fast
FOUR_GATE_QUICK = 6.0             # a zergling that runs this many steps a second has its speed
FOUR_GATE_NEXUS_FROM = 4 * 60     # our second base once a base of theirs is dead...
FOUR_GATE_NEXUS_AT = 4 * 60 + 40  # ...or from here on
FOUR_GATE_OVER_FROM = 5 * 60      # the attack doesn't end before
GLAIVES_PROBES = 40              # two bases: 32 on minerals, 6 on gas, 2 that build
GLAIVES_GATEWAYS = 6
GLAIVES_FIRST = 2                # so many Adepts before warpgates: gateways and the upgrade come first
GLAIVES_CHRONO_PROBES = 80       # until then all Chrono Boost goes to probes, then to the upgrade and warpgates
GLAIVES_LEAVE = 16               # the first group leaves with so many...
GLAIVES_LEAVE_AT = 4 * 60 + 45   # ...and from here on...
GLAIVES_LEAVE_LATE = 12          # ...with these...
GLAIVES_LEAVE_WITH = 0.7         # ...once the upgrade is this far: it takes them half a minute to get there
GLAIVES_PACK = 8                 # later ones follow in groups of this size: Atlas hunts small ones with everything it has
GLAIVES_TOO_FEW = 6              # fewer than this on their own go home and leave again with the next ones
GLAIVES_HOLDS = 4.2              # how many zerglings one holds with Glaives (10 beat 36 fast ones, 8 don't)...
GLAIVES_HOLDS_BEFORE = 2.5       # ...and without
GLAIVES_QUIET = 1.5              # seconds without a drone in sight: on to the next base
GLAIVES_POOL = 22.0              # their pool this close on foot: we don't leave their main before it is gone
GLAIVES_SEARCH = 7               # when all bases that we know are dead we look at so many places for others
GLAIVES_WAIT = 6                 # seconds at most that the group waits for those behind it before it goes in
GLAIVES_PREY = 18.0              # drones this close to the group are hunted...
GLAIVES_CROWD = 3                # ...if there are so many
GLAIVES_BOLD = 0.3               # drones before zerglings while these are worth less than this share of the group
GLAIVES_SHADES = _flag("BULWARK_GLAIVES_SHADES", True)   # the group sends its shades ahead and jumps to them
GLAIVES_SHADE_GROUP = 3          # no jumps for fewer than this
GLAIVES_SHADE_LIFE = 7.1         # seconds until an Adept stands where its shade is...
GLAIVES_SHADE_AGAIN = 11.6       # ...and until it can send the next one (11.47 measured)
GLAIVES_SHADE_NEAR = 16.0        # from this far on foot...
GLAIVES_SHADE_FAR = 36.0         # ...to this far the group jumps right into their mineral line (a shade walks 5.6 a second)
GLAIVES_SHADE_CROWD = 8          # so many zerglings...
GLAIVES_SHADE_SEES = 15.0        # ...within this far of us: it jumps away from them...
GLAIVES_SHADE_STEP = 12.0        # ...by this much
GLAIVES_UNTIL = 6 * 60           # nothing but Adepts until here, then probes, a third base and our normal army
GLAIVES_GREEDY = _flag("BULWARK_GLAIVES_GREEDY", True)   # also against any Zerg who has nothing to hold it with...
GLAIVES_GREEDY_FROM = 2 * 60     # ...if we see that from here...
GLAIVES_GREEDY_UNTIL = 3 * 60 + 25   # ...to here: our scout counts his zerglings at about 3:00 to 3:20
GLAIVES_GREEDY_LINGS = 6         # he has no more than this
GLAIVES_GREEDY_SHARE = 0.5       # with two bases known: so much of his main was searched for them since 2:52
GLAIVES_ROACHES = 8              # so many Roaches before we have left: no attack
EARLY_ROACH_WARREN = 155          # a warren started before this is for an attack, not for the mid game
RUSH_ZEALOTS = 5
RUSH_LOW_GAS_UNTIL = 165          # zealots cost no gas
RUSH_GAS_UNTIL = 300              # with any rush read, one probe per geyser is enough above this much gas
RUSH_GAS_BANK = 150
RUSH_AIR_GAS = _flag("BULWARK_RUSH_AIR_GAS", True)   # ...but not when flyers come: only stalkers shoot up, for 50 gas each
# On one base, from the core on, 16 probes on minerals earn as much as 21 (1,090 and 1,120 a minute in the same rush). The other
# six bring 270 more gas a minute, and four gateways no longer wait for a stalker's 50 with 200 to 350 minerals in the bank.
RUSH_FULL_GAS = _flag("BULWARK_RUSH_FULL_GAS", True)
RUSH_FULL_GAS_PROBES = 20

# Rush defense (bot/rush.py): before RUSH_UNTIL, while the enemy army we know of is a match for ours. Ratios are army
# sizes by damage and hp, 1.0 is an even fight.
RUSH_DEFENSE = _flag("BULWARK_RUSH", True)                   # switches off everything in bot/rush.py
RUSH_UNTIL = 6 * 60 + 30
RUSH_MEMORY = 40.0                # count enemy fighters seen this recently, wherever they were
RUSH_MIN_WORTH = 150              # resources; one reaper or four zerglings are no rush
RUSH_MIN_WORTH_NEAR = 200         # the same for enemies on our half of the map...
RUSH_NEAR_RATIO = 1.5             # ...and those count as a match for us up to here
RUSH_WEAKER_RATIO = 1.2           # below this: units before probes, tech and the next nexus...
RUSH_HOLD_SECONDS = 40.0          # ...for this long
RUSH_FIGHT_SECONDS = 15.0         # enemies at our bases this recently: no saving for a nexus or tech
RUSH_MELEE_SHARE = 0.7            # zerglings and zealots are this share of the attack: probes can fight it...
RUSH_BANELINGS = 3                # ...unless this many banelings are among them
RUSH_GROUP_BELOW = 1.3            # weaker than this without probes: everyone fights in the mineral line, probes too...
RUSH_GROUP_UNTIL = 1.7            # ...until the army alone is this much stronger
RUSH_CRUSH = _number("BULWARK_RUSH_CRUSH", 3.0)    # all of us, wherever they stand, are this much stronger: no group, the usual defence. 100: off
RUSH_CRUSH_UNTIL = 1.3            # a group that stands together already breaks up at this many times that
RUSH_KITE = _flag("BULWARK_RUSH_KITE", True)    # stalkers step back from zealots while they reload...
RUSH_BACK_OFF = 3.5               # ...that are this close
RUSH_STAND = 4.5                  # where: this far from the nexus centre towards the minerals
RUSH_AHEAD_SUPPLY = 14            # with this army, and this much stronger than all we saw lately, the economy goes on
RUSH_AHEAD_FLOOD = 24             # the same once a zergling flood is read
RUSH_AHEAD_RATIO = 2.0
# The attack came and we beat it: nobody at our bases for this long, nothing of theirs left on our side of the map, and our army
# this much stronger than everybody we ever saw and didn't kill. Then the economy goes on: second base, chrono boost on probes.
RUSH_BEATEN = _flag("BULWARK_RUSH_BEATEN", True)
RUSH_BEATEN_QUIET = 10.0
RUSH_BEATEN_SUPPLY = 10
RUSH_BEATEN_RATIO = 2.5
POOL_OVER = _flag("BULWARK_POOL_OVER", True)   # an early pool that was only an opening: our second base doesn't wait until 3:30
POOL_OVER_FROM = 150              # not before this second...
POOL_OVER_SUPPLY = 6              # ...with this much army once their second base is seen...
POOL_OVER_SUPPLY_BLIND = 8        # ...or this much without
POOL_OVER_RATIO = 2.0             # ...that is this much stronger than every enemy fighter seen so far and not killed...
POOL_OVER_UNTIL_RATIO = 1.4       # ...and until it is weaker than this
# Sooner when our scout has seen the start of their second base and the few zerglings at their home: they need 35 s to us.
POOL_AT_HOME = _flag("BULWARK_POOL_AT_HOME", True)
POOL_AT_HOME_FROM = 125
POOL_AT_HOME_SUPPLY = 4           # two zealots stand by then
POOL_AT_HOME_MOST = 8             # zerglings
POOL_AT_HOME_SCOUTS = 2           # of them on our half
CLEAR_UNTIL = 8 * 60              # once clearly stronger, the army kills enemy buildings on our side of the map
CLEAR_SUPPLY = 14                 # 4 or 5 units took 30 s for a hatchery, and zerglings were at the probes meanwhile
CLEAR_START = 2.2                 # this much stronger to go, and to keep going
CLEAR_STOP = 1.1
CLEAR_LEASH = 16                  # attackers further than this from that building come first...
CLEAR_MEET = 12                   # ...unless the group is this close to them
CLEAR_ROOM = 10                   # units fight attackers this close to them before they go for the building...
CLEAR_PYLON_ROOM = 3              # ...but stalkers go on shooting at a pylon until one is this close
CLEAR_HOME_PROBES = 8             # it goes on while units at home and at most this many probes beat a raid there
# Nydus worms at our bases (bot/worm.py). The closest units go at once, as many as kill it before it opens.
WORMS = _flag("BULWARK_WORMS", True)
WORM_NEAR = 16.0                  # this close to a building of ours
WORM_SPARE = 1.5                  # seconds before it opens that it should be dead
WORM_LATE = 6.0                   # nobody is in time: still send who gets there this long after it opened
WORM_SHOOT = 5.0                  # an open one is worth shooting at if it is dead within so many seconds
WORM_REACH = 1.0                  # who stands this much out of range walks up to it
WORM_QUEUE = 8.0                  # somebody of ours is this close behind: the front ones walk on between two shots
WORM_CLOSE = 1.0                  # ... until they are this close to it
WORM_PROBES = 12                  # more don't get around it
WORM_PROBE_HP = 20
# Overlords, overseers, changelings above our bases (bot/spies.py).
SPIES = _flag("BULWARK_SPIES", True)
SPY_NEAR = 12.0                   # this close to a building of ours: they see 11 far
SPY_CLEAR = 14.0                  # no armed enemy this close to them
SPY_WALK = 25.0                   # stalkers walk this far for one, on foot
SPY_TEAM = 3
SPY_HEALTH_EACH = 75.0            # one stalker for this many hit points
SPY_AT_ONCE = 2
SPY_LOOK_EVERY = 1.0              # seconds between two looks at who goes and where to
# Their buildings beside ours that can't shoot, and their bases on our side, from CLEAR_UNTIL on.
INTRUDERS = _flag("BULWARK_INTRUDERS", True)
INTRUDER_TEAM = 5                 # stalkers
INTRUDER_BASE_TEAM = 10
INTRUDER_BASE_NEAR = 45.0         # a base this close to one of ours, and closer to it than to any of theirs...
INTRUDER_BASE_GUARD = 400.0       # ...with at most this much army beside it (a queen, two zealots)
INTRUDER_WALK = 90.0              # they come from this far, on foot: the army waits at the outer bases, the pylon is in the main
INTRUDER_LOOK_EVERY = 3.0
INTRUDER_SEARCH_EVERY = 1.0       # buildings don't run away, and measuring from all of theirs to all of ours takes time
FOOTHOLD_REACH = 55               # a building of theirs this close to our natural or main is a proxy...
FOOTHOLD_HALL = 25                # ...and a base of theirs this close is on our land
PROBES_ON_BUILDINGS = 10          # probes against buildings next to our bases, at most...
PROBES_KEEP_MINING = 12           # ...and never so many that fewer than this mine
PROBES_ON_BUILDER = 2             # on each of up to 2 enemy workers building there
PROBES_ON_BUILDING = 4            # on each unfinished cannon or bunker, and on each pylon
PROBES_ON_BITER = 3               # on each enemy worker that hits our probes...
BITER_MEMORY = 6.0                # ...until it hasn't for this long...
BITER_REACH = 14.0                # ...or is this far from our bases
# A cannon rush at our natural (bot/cannon_watch.py, bot/build_read.py cannon_rush).
CANNON_WATCH = _flag("BULWARK_CANNON_WATCH", True)
CANNON_FORGE_BY = 90              # a Protoss forge started before this is for cannons at our bases...
CANNON_FORGE_UNTIL = 300          # ...until then...
CANNON_PYLON_UNTIL = 180          # ...and so is a pylon beside us that we see before this
CANNON_UNTIL = 480                # a cannon beside us is one until then
CANNON_MAIN_UNTIL = 100           # a probe looks around the dark parts of our main until then, while nothing is found
CANNON_STOP_SECONDS = 6.0         # a watcher walks on to its next stop at the latest after this
CANNON_LOOK = 17                  # ground steps from our natural: a pylon this far away powers cannons that reach our nexus
CANNON_LOOK_FRESH = 45.0          # "we have looked around": this share of that ground was in view in the last seconds. A round takes 25
CANNON_LOOK_SHARE = 0.85
CANNON_NEAR_BASE = 25.0           # a pylon or cannon this close to a nexus of ours, or to the place of our natural, is a target
CANNON_NEAR_NATURAL = 18.0
CANNON_PROBES = 10                # at most, and at least so many go or nobody: two do no more damage than a cannon grows
CANNON_PROBES_LEAST = 6
CANNON_PROBES_FIRST = 8           # for a pylon without a cannon
CANNON_KEEP_MINING = 9
CANNON_WORKERS = 5                # so many enemy workers together near our buildings are an attack of their own. Fewer build, or keep us busy
WORKERS_TOGETHER = 10.0           # not further apart than this. Without a cannon rush three are enough
CANNON_BUILDER_STEP = 3.0         # units that shoot walk this far to get the worker who places the cannons into their range
PROBES_ON_DECOY = 2               # on each of those that hits our probes, or one while the others are at a cannon
CANNON_FINISH = 15.0              # probes who are there anyway finish a pylon that takes them no longer than this
CANNON_FIRE = 6.0                 # cannon-seconds that probes stand under fire: a cannon kills one in 1.8 s
CANNON_FIRE_ON = 9.0              # once they are there
CANNON_UNITS = 0.45               # units go when it costs this share of their health, and go on up to the next. What stands there cost more
CANNON_UNITS_ON = 0.7
CANNON_LAST_BLOW = 2.5            # who is there finishes a building that falls within so many seconds in any case
CANNON_ROOM = 4                   # so many Zealots find room beside a cannon that stands between pylons
CANNON_MELEE_STEP = 1.5           # on their way to a building they attack who is this close
CANNON_AMONG = 14.0               # enemies this close to those buildings belong to them. Few: worth this share of our army at most
CANNON_FEW = 0.35
CANNON_LINE = 0.7                 # probes work elsewhere when their cannons reach this share of a base's mineral fields
# Finished ones with units behind them (bot/cannon_nest.py). Strength is army strength as a ratio, as in RUSH_* below.
CANNON_NEST = _flag("BULWARK_CANNON_NEST", True)
NEST_STORM = 1.4                  # everyone goes in when we are this strong against their units and the cannons together. It costs a third of us
NEST_STORM_ON = 0.7               # ...and stays until we are weaker than this: on the way out they shoot as well
NEST_OPEN, NEST_OPEN_ON = 1.0, 0.8    # from outside we shoot at them when we are this strong without the cannons, and as long as that
NEST_MEMORY = 20.0                # seconds that we count units there after we saw them last
NEST_AROUND = 5.0                 # so far outside the reach of the cannons they still belong to them
NEST_CREW = 30.0                  # our units this close can go in together
NEST_ELSEWHERE = 0.4              # nobody goes in while others, worth this share of us, attack somewhere else
NEST_BELT = 1.5                   # nobody waits closer to their reach than this
NEST_VETO = 12.0                  # whose order leads in there from this close gets another one
NEST_RING = (6.0, 8.0, 10.0)      # so far from our nexus the army waits, the closest place to them that they don't reach
# One Bunker beside our natural (bot/bunker_watch.py, bot/build_read.py lone_bunker).
BUNKER_WATCH = _flag("BULWARK_BUNKER_WATCH", True)
BUNKER_NEAR = 16.0                # cells from our natural: a Bunker here is meant for it, and an SCV that waits here will build one
BUNKER_OURS = 12.0                # one of our probes this close to it stays there...
BUNKER_LOOK_UNTIL = 110           # ...until then while their main looks empty...
BUNKER_FOLLOW_UNTIL = 150         # ...and until then while an SCV is there
BUNKER_LOOK_RING = 6.0            # it walks to and fro this far in front of the nexus
BUNKER_SCV_MEMORY = 4.0           # an SCV out of sight for this long is gone
BUNKER_BUILDER_REACH = 5.0        # this close to an unfinished Bunker is who builds it
PROBES_ON_BUNKER_BUILDER = 4      # an SCV has 45 hit points, a finished Bunker 400
BUNKER_SUPPLY = 6                 # this much army goes for a lone Bunker...
BUNKER_START = 1.5                # ...when it is this much stronger
BUNKER_FIRST_MARINE = 145         # then the first Marine of a barracks at home can be in a Bunker beside our natural...
BUNKER_NEXT_MARINE = 18.0         # ...and one more this often
GUNS_NEAR = 30.0                  # cannons, bunkers and spine crawlers this close to our main or natural...
GUN_REACH = 9.5                   # ...shoot at units this far from them (a cannon's range is 7)...
GUN_REACH_NEXUS = 10.5            # ...and at a nexus
RUSH_NEAR = 70.0                  # enemies seen this close to our main are part of the attack
CANCEL_BELOW = 0.06               # an unfinished building with less than this share of its full hp is cancelled
RUSH_LINGER = 1.5                 # attackers out of sight this long: the group stays together
RUSH_NO_BUILDING = 10             # no new building this close to enemy fighters...
RUSH_NO_PYLON = 22                # ...and no pylon at a base outside the main with them this close to it
RUSH_LEASH = 10.0                 # while standing there, nobody chases further than this from it
RUSH_PROBE_REACH = 7.0            # attackers this close to there are in the mineral line
RUSH_PROBES_FROM = 60.0           # probes of other bases up to this far away can join
RUSH_STRIKE_RATIO = 1.6           # the army plus as many probes as make it this much stronger go for the attackers...
RUSH_STRIKE_SHARE = 0.8           # ...if that takes no more than this share of the probes
RUSH_STRIKE_REACH = 24.0          # how far from the mineral line
RUSH_GATHER_SECONDS = 6.0         # they wait for each other at most this long
RUSH_PROBE_MIN = 0.45             # attackers in the mineral line: its probes fight unless even all of them are this weak
RUSH_PROBE_HURT = 10              # a probe with no shield and this much health runs to another base
IMMINENT_UNTIL = 210              # a proxy or early pool read before this: units from every gateway before anything else
UNITS_FIRST_UNTIL = 240           # any rush read: until then no building is bought while a gateway stands idle
IMMINENT_PROBES = 19              # probes wait for the next unit too once we have this many
FLOOD_LINGS = 8                   # zerglings known at once: buy zealots
FLOOD_HOLD_SECONDS = 75.0
FLOOD_MIX = {"zealot": 0.70, "stalker": 0.30, "sentry": 0.0}
FLOOD_ROACHES = 0.25 if _flag("BULWARK_FLOOD_ROACHES", True) else 9.0   # this share of it is roaches and ravagers...
FLOOD_MIX_ROACHES = {"zealot": 0.30, "stalker": 0.70, "sentry": 0.0}    # ...then they shoot most zealots on their way in

# Default army mix (fractions of gateway army by count). Build reads shift it. Stalkers with Blink are the
# core (Noah, 2026-12-22). In three ladder losses stalkers did over 90% of our gateway units' killing and
# 58 zealots died for almost nothing. Zealots still soak up minerals when gas runs out (Army.desired_type).
DEFAULT_MIX = {"stalker": 0.80, "zealot": 0.10, "sentry": 0.10}

# Blink as early as the gas allows: 400+ gas used to sit unused at 4:00 in every test game.
TWILIGHT_TIME = 2 * 60 + 45
BLINK_MIN_ARMY = 8                # army supply that must stand before twilight/Blink: attacks land from 3:40 on
CHARGE_TIME = 9 * 60              # Charge after Blink, once zealots join in numbers
# Spare minerals now make zealots while gas is short: 13 to 18 of them at 8:00 in quiet games, and Charge was done at 10:35.
CHARGE_FOR_ZEALOTS = _flag("BULWARK_CHARGE_FOR_ZEALOTS", True)
CHARGE_ZEALOTS = 8                # with this many, Charge follows Blink directly

# Late game robotics units (immortals, colossi) on top of the gateway army.
LATE_TECH = True
LATE_TECH_TIME = 480              # 8:00
MAX_COLOSSI = 6
MAX_IMMORTALS = 4

# Mid-game tech on top of the stalker core (bot/midgame.py). Evidence is "resources worth" of enemy units seen.
# On against these races only: against Protoss and Zerg the plain Blink stalker army traded better (research/mid-game-units.md).
# BULWARK_TECH=auto turns it on against everyone, none turns it off; robo, templar, stargate (joined by +) force a tech.
MIDGAME_RACES = ("Terran",)
IMMORTALS_FROM = 330              # as soon as the robotics facility stands
ARMORED_PER_IMMORTAL = 900        # one more immortal for this much armored army seen
EXTRA_TECH_ARMY = 80              # army supply before any extra tech is bought...
SPARE_GAS = 300                   # ...and only from gas the stalkers leave over
TEMPLAR_TIME = 6 * 60 + 10        # Templar Archives not before this
STORM_MIN_EVIDENCE = 700
MAX_TEMPLAR = 6                   # more than this merge into archons
IMMORTALS_WITH_TEMPLAR = 2
FIGHTERS_PER_TEMPLAR = 7          # gas after a lost fight goes to stalkers first
TEMPLAR_AND_ARCHONS = 8           # templar bought in total at one time, an archon counting as two. This much supply is
                                  # kept free for them near 200 (Army.held_supply)
HUNT_MIN_EVIDENCE = 400           # two medivacs, or a raven and a starport...
MIN_PHOENIX_HUNTERS = 3
MAX_PHOENIX_HUNTERS = 3
HUNTERS_FROM = 6 * 60

# Against Protoss (bot/pvp.py): stalkers and a steady stream of immortals, later archons and charging zealots,
# instead of 45 stalkers. Measured in staged fights and full games: research/pvp-army.md.
PVP_ARMY = _flag("BULWARK_PVP_ARMY", True)
# The robotics facility comes before the Twilight Council, which waits for the first immortal, and Blink for the second. In staged fights
# without upgrades, 4,250 against 4,250 at 5:00 to 6:00, two immortals in the place of four stalkers and two zealots turn an even fight
# into one that leaves a third of our army standing. The money is the same: at 3:20 on top of the Twilight Council it had cost us
# three stalkers at 5:00, and a copy of Seraph's attack at 4:35 was held worse.
PVP_ROBO_FIRST = _flag("BULWARK_PVP_ROBO_FIRST", True)
PVP_ROBO_TIME = 200 if PVP_ROBO_FIRST else 230
PVP_BLINK_AT_LATEST = 6 * 60 + 30  # immortals or not
PVP_SECOND_ROBO_TIME = _number("BULWARK_PVP_ROBO2", 6 * 60 + 30)    # and with a third base; at 5:00 it cost 5 stalkers at 6:00,
                                  # at 7:30 its first unit came when we were nearly full
PVP_IMMORTALS = 10                # keep this many; supply for the next ones stays free
# The gateways filled 200 supply by 9:00. In four test games both robotics facilities then stood idle for one to two minutes, on
# 2,000 minerals, with 22 zealots, 3 to 5 of the 10 immortals and no archon: a full army does not change until somebody fights. So
# from PVP_LATE_FROM on the gateways leave room for this many units of each robotics facility, this many archons, and the phoenix guards.
PVP_ROOM = _flag("BULWARK_PVP_ROOM", True)
PVP_ROOM_PER_ROBO = int(_number("BULWARK_PVP_ROOM_PER_ROBO", 3))
PVP_ROOM_ROBO_UNITS = 6           # for no more than this many units of all robotics facilities together
PVP_ROOM_ARCHONS = 2
# Not while a war is on: in a test game 36 supply stayed free for minutes while the armies ground each other down, on 8,900 minerals.
WAR_SHARE = 0.1                   # this share of our army died in the last BEATEN_WINDOW seconds: every gateway fills what is free
# With this many minerals banked from 10:00 on, a third and a fourth robotics facility. Gas is what runs out then, and an immortal
# costs a third of an archon's: they come back twice as fast after a fight.
PVP_BANK_ROBOS = (2000, 4000) if _flag("BULWARK_PVP_BANK_ROBOS", True) else ()
PVP_CHRONO_IMMORTALS = True       # after Blink, before probes
PVP_IMMORTAL_FIRST = _flag("BULWARK_PVP_IMMORTAL_FIRST", True)     # the first one before the observer...
PVP_FIRST_IMMORTAL_AHEAD = 12.0   # ...and its money is saved from this many seconds before our first robotics facility stands
ROBOTICS_SECONDS = 46.4           # a Robotics Facility
GATEWAY_SECONDS = 46.4
# Fights before JUDGE_FROM: stalkers stay and shoot when two of ours or more, and this many times the number of their zealots, stand in
# front (zealots, immortals, archons) and zealots are at most this share of their army. Otherwise they step back between shots, and
# later always: in ten close fights from the ladder after 7:00 staying was worse.
PVP_STAND = _flag("BULWARK_PVP_STAND", True)
PVP_STAND_FRONT = 0.5
PVP_STAND_ZEALOTS = 0.25
PVP_STAND_REACH = 12.0
PVP_TETHER = _number("BULWARK_PVP_TETHER", 16)     # an army that is too big for us is not followed further than this from where we wait
# Small fights before JUDGE_FROM against Protoss (bot/skirmish.py): the whole group fights, or the whole group steps back to its place.
SKIRMISH = _flag("BULWARK_SKIRMISH", True)
SKIRMISH_SEES = 12.0              # somebody of theirs this close to one of ours: it has begun
SKIRMISH_UP = _number("BULWARK_SKIRMISH_UP", 0.45)       # all of us together are weaker than this: up our ramp, where the new units arrive...
SKIRMISH_DOWN_AGAIN = 0.8         # ...until we are this strong
SKIRMISH_SEES_UP = 20.0           # up there they may be this far away before it is over
SKIRMISH_TOP = 4.0                # we stand this far behind the top of the ramp
SKIRMISH_AROUND = 2.0             # they are in the way when it leads this much further than their range past one of them...
SKIRMISH_KEEP_OFF = 3.0           # ...then a unit waits this much further away than they can shoot
SKIRMISH_HERE = 13.0              # of ours, those this close to one of theirs count as being there
SKIRMISH_OVER = 3.0               # after this many seconds without any of them near, the next one starts from the beginning
SKIRMISH_GO = _number("BULWARK_SKIRMISH_GO", 1.05)        # fight when we are this strong there...
SKIRMISH_STAY = _number("BULWARK_SKIRMISH_STAY", 0.85)    # ...and go on until we are weaker than this
SKIRMISH_PRESSED = _number("BULWARK_SKIRMISH_PRESSED", 0.8)      # while they shoot at a nexus of ours this is enough
SKIRMISH_ENOUGH = 2.0             # this strong there: the others stay where they are
SKIRMISH_GO_OUT = 9.0             # it begins when the first of them is this close to our place...
SKIRMISH_BUILDINGS = 10.0         # ...or to a building of ours...
SKIRMISH_FOLLOW = 4.0             # ...and ends when he is this much further away. With 9 more our units died one by one at their end
SKIRMISH_FRONT = 5.0              # they are at another base than the one where we wait: we go back to this far in front of its nexus...
SKIRMISH_OTHER_BASE = 8.0         # ...when that is this much closer to them
SKIRMISH_MEMORY = 10.0            # they step out of sight between their shots: whoever was seen in the last so many seconds...
SKIRMISH_CROWD = 14.0             # ...this close to those we see counts as being there
SKIRMISH_MEMORY_UP, SKIRMISH_CROWD_UP = 30.0, 25.0     # the same two from the top of our ramp, where we see only the first few of them
SKIRMISH_SECONDS = 1.0            # a decision stands at least this long
SKIRMISH_LINE = 0.6               # a unit walks up only while this share of the line...
SKIRMISH_SLACK = 1.5              # ...is no more than this much further back
SKIRMISH_MARGIN = 0.4             # they reach a unit when it is no further out of their range than this
SKIRMISH_BACKED = 1.0             # ours that are this close to having one of them in range shoot back in a moment
SKIRMISH_EXPOSED = 1.2            # those who reach a unit are worth this many times ours who shoot back: it steps back while reloading
SKIRMISH_HURT = _number("BULWARK_SKIRMISH_HURT", 0.4)     # with less than this of health and shields a unit goes to the second row...
SKIRMISH_SPARE = _number("BULWARK_SKIRMISH_SPARE", 1.4)   # ...or leaves the fight, when the others are this strong without it...
SKIRMISH_HEALED = 0.6             # ...until it has this much of its shields again...
SKIRMISH_BEHIND = 4.0             # ...to this far behind our nexus...
SKIRMISH_REST_AWAY = 11.0         # ...while one of them is this close
SKIRMISH_STEP = 2.5
SKIRMISH_AT_PLACE = 5.0
PVP_UPON_US = 12.0                # ...and we step up to it once half of ours have it this close
PVP_ZEALOTS_WAIT = _number("BULWARK_PVP_ZEALOTS_WAIT", 7.5)      # until then a Zealot goes only for those that two of our shooters have this close...
PVP_ZEALOT_REACH = 3.0            # ...or that are this close to itself. 0 above: it runs at everybody within 12
PVP_KEEP_PLACE = _number("BULWARK_PVP_KEEP_PLACE", 30)     # "where we wait" is where we stood when they came, for this many seconds. 0: the
                                  # rally point at the front base, wherever we stood
# An attack from two bases is on its way: four gateways before 5:30, or an army about as big as ours while they have two bases. All money
# goes into units and what makes them. Our own bot as such an attacker, 34 to 38 probes and with our unit control, won two of four
# practice games. We had spent 1,900 of our 6,500 between 3:40 and 6:10 on a third nexus, Blink, a forge and 12 probes more than two
# bases need, and had no immortal. Their army says more than their gateways: in 14 of 22 ladder games it came that close to ours between 4:15
# and 6:45, and 10 of them attacked before 7:10. In the other 8 only smaller armies than ours came, in three games.
PVP_HOLD = _flag("BULWARK_PVP_HOLD", True)
PVP_HOLD_FROM = 3 * 60 + 30       # an early second gateway is read as an attack too; our second base stands by then
PVP_HOLD_COUNT_FROM = 4 * 60 + 15  # armies are too small to compare before that
PVP_HOLD_UNTIL = 6 * 60 + 45      # it has not come by then: back to the normal plan...
PVP_HOLD_ENOUGH = 1.5             # ...or our army is worth this many times theirs, from PVP_HOLD_SURE on...
PVP_HOLD_EVEN = 1.1               # ...or this many times, when nothing but the size of their army speaks for an attack
PVP_HOLD_KEEP = 0.2               # and so much more to stop once we have started
PVP_HOLD_SURE = 5 * 60            # before that we have seen too little of it
PVP_HOLD_BEATEN = 1000            # their first few in front of our base are no look at their army, unless we have killed this much
PVP_HOLD_PROBES = 42              # two bases with three geysers are full
PVP_HOLD_GATES = 4                # then the robotics facility, then as many gateways as we can feed
PVP_HOLD_BANK = 800               # money that has nowhere else to go still buys the third nexus
PVP_HOLD_DROP = 0.35              # a third nexus not further than this is cancelled: 300 of its 400 come back
PVP_HOLD_LOOK = 8.0               # ...but not in the first seconds: a scout may see their third base
PVP_HOLD_IMMORTALS = 3            # so many before the observer: its 15 s in the robotics facility are the second immortal
PVP_HOLD_IDLE_BANK = 100          # a gateway that waits for gas makes a zealot with this much beside what we save for
PVP_HOLD_THIRD_AGAIN = 40.0       # look for their third base every so many seconds: one that is begun ends the alarm
PVP_HOLD_THIRD_FROM = 4 * 60 + 5  # and once before PVP_HOLD_COUNT_FROM: it may be begun by then, and there is no alarm at all
PVP_SAVE_AHEAD = 0.75             # save for the next immortal once the current one is this far along
PVP_GAS_COMING = 100              # gas per minute: with less than this nothing waits for the next immortal
PVP_PRISM_FROM_IMMORTALS = 8      # the probe-carrying warp prism waits for this many: it took the place of the 5th
PVP_SENTRIES = 3                  # enough for the scouting
PVP_LATE_FROM = 7 * 60 + 20       # about 20 stalkers are enough: from here zealots and archons come in, see below
PVP_MIX = {"stalker": 0.50, "zealot": 0.40, "sentry": 0.10}
PVP_ARCHONS = 6                   # from gas the others leave over; they shoot up too
PVP_CHARGE_TIME = 6 * 60 + 30     # done at about 8:15, before the first big fights
PVP_DISRUPTORS = int(_number("BULWARK_DISRUPTORS", 3))     # keep this many (bot/nova.py); 0: none, as before
PVP_BAY_TIME = 7 * 60             # Robotics Bay for them, done 46 s later
PVP_IMMORTALS_BEFORE_BAY = 2      # the first immortals are not held up by it
PVP_STARGATE_TIME = 7 * 60 + 30   # phoenix guards: later than usual unless something flying has been seen
PVP_AIR_SHARE = 0.35              # this much of their army are ships (Void Rays and bigger): back to stalkers...
PVP_AIR_LEAVE = 0.2               # ...until it is below this again
PVP_AIR_MIN_EVIDENCE = 2000.0     # with less than this seen in total, one Void Ray decides nothing, two do
PVP_FEW_RAIDERS = 1000            # Phoenixes and Oracles for up to this many resources don't count as ships
PVP_IMMORTALS_VS_AIR = int(_number("BULWARK_IMMORTALS_VS_AIR", 0))      # 34 stalkers, 5 archons, 5 immortals... lose to a fleet that 50 stalkers
PVP_MIX_VS_AIR = {"stalker": 0.92, "zealot": 0.0, "sentry": 0.08}        # with a few archons and sentries beat for good (research/pvp-army.md)
PVP_MEMORY_SECONDS = 180.0        # judge their army by the most of each unit seen at once in this time

# Against Terran (bot/pvt.py): colossi and immortals next to the stalkers. Measured in staged fights: research/against-terran.md.
PVT_ROBO = _flag("BULWARK_PVT_ROBO", True)
# Splash by 8:00: a practice Terran who fights like a person (tools/bio_lab.py) broke 36 stalkers at 8:20 to 9:00 in eight of nine
# games. At equal cost two colossi in that army win the same fight. They come first now, paid with what the phoenix guards cost.
PVT_SPLASH = _flag("BULWARK_PVT_SPLASH", True)
# Two of them by 6:20 to 6:40, when the first big push of a good human comes: 29 marines, 6 marauders, 3 medivacs, a tank (3,350).
# Staged 75 times (research/against-terran.md, "The push at 6:20"): our army of that time (13 stalkers, 7 zealots, 3 sentries, an
# immortal: 3,775) always died and killed 1,340. Five more stalkers: 2,130. Two colossi in place of six units: 2,725 for 3,120.
# So the robotics facility comes before Twilight Council and forge, with two more geysers for it.
PVT_EARLY = _flag("BULWARK_PVT_EARLY", True) and PVT_SPLASH
# And one of each by 5:15 to 5:30, for a push that leaves home at 5:00: 13 marines, 9 marauders and a medivac with Stimpack (1,975) beat
# 9 stalkers and 2 sentries (1,875) every time and lost 370 of it. 14 stalkers don't hold them either. A colossus, an immortal,
# 9 stalkers and 2 sentries do. So the robotics facility comes 20 s earlier still and builds an immortal while the bay goes up, the
# first colossi get their supply before anything else, and while he stays on two bases the third nexus waits (Macro.push_expected).
PVT_FIRST_PUSH = _flag("BULWARK_PVT_FIRST_PUSH", True) and PVT_EARLY
PVT_FROM = 2 * 60 + 35 if PVT_FIRST_PUSH else 2 * 60 + 45 if PVT_EARLY else 4 * 60       # nothing changes before this
PVT_MIX_FROM = 4 * 60                                 # what gateways make follows the reads of early attacks until then
PVT_ROBO_TIME = _number("BULWARK_PVT_ROBO_TIME", 2 * 60 + 40) if PVT_FIRST_PUSH else 3 * 60 + 5 if PVT_EARLY else 4 * 60 + 10 if PVT_SPLASH else 5 * 60
PVT_BAY = (3 * 60 + 20, 6, 2) if PVT_FIRST_PUSH else (3 * 60 + 45, 10, 2) if PVT_EARLY else (4 * 60 + 50, 18, 2) if PVT_SPLASH else (6 * 60, 44, 2)      # Robotics Bay:
                                  # second, army supply that must stand, bases
PVT_SECOND_ROBO = (6 * 60 + 30, 34, 3) if PVT_EARLY else (6 * 60 + 10, 34, 3) if PVT_SPLASH else (8 * 60, 80, 3)
PVT_GASES = ((2 * 60 + 50, 3), (3 * 60 + 45, 4)) if PVT_EARLY else ()       # (second, geysers): 30 to 45 s earlier than otherwise
PVT_SAVE_FOR_BAY = 14.0           # nothing is held back for the first colossus until the bay is this close: a nexus fits in between
PVT_THIRD_FIRST_UNTIL = 5 * 60 + 5    # a third nexus that is due comes first: the money for the colossus once the bay stands, then the lance
PVT_PUSH_LEAD = _number("BULWARK_PVT_PUSH_LEAD", 1.2)     # against a Terran on two bases units come first until our army is worth so
PVT_PUSH_UNTIL = _number("BULWARK_PVT_PUSH_UNTIL", 6 * 60 + 30)     # many times what we think he has, or until this second (Macro.push_expected)
PVT_THIRD_LOOKS_FROM = 4 * 60     # meanwhile the scouts look for his third base, which ends it
PVT_LANCE_LEAD = 1.5              # the longer range of the colossi waits for so big a lead...
PVT_LANCE_AT_LATEST = 5 * 60 + 45     # ...or this second: then it is ready for a push that leaves at 6:20
PVT_PUSH_PROBES = 44              # two bases with four geysers are full
PVT_PUSH_GATES, PVT_PUSH_GATES_FROM = 4, 4 * 60     # so many before more stalkers from then on: 500 minerals lay idle at 5:20
PVT_WAITS = _flag("BULWARK_PVT_WAITS", True)     # before JUDGE_FROM his army is met at our place, as against Protoss (PVP_TETHER, PVP_UPON_US)...
PVT_TETHER = 11.0                 # ...we step up to those this close to it, until half of ours have somebody near...
PVT_GO_OUT = 1.5                  # ...and go out only when this much stronger than all that could be behind the first few: they step back while they shoot
OUTRANGE_NEAR = 30.0              # nobody waits for siege tanks and cyclones this close to our buildings
# After JUDGE_FROM the same against everybody, when the judge says that it is not worth walking out to them. The army used to turn back to
# the nexus then, and two seconds later, with one of them 15 from half of us, it walked out into the middle of all of them.
WAIT_LATE = _flag("BULWARK_WAIT_LATE", True)
WAIT_LATE_NEAR = 25.0             # we wait where we stood when they came, if that is this close to the base they come for
UPON_US_MASS = _number("BULWARK_UPON_US_MASS", 0.4)       # we step up to them when this share of the army they may have here is near us. 0: the first two are enough
BRACE = _flag("BULWARK_BRACE", True)     # until then our rows stand still and shoot...
BRACE_NEAR = _number("BULWARK_BRACE_NEAR", 9.0)           # ...from when one of them is this close to one of ours...
BRACE_SECONDS = 8.0               # ...but not for longer than this...
BRACE_FADE = 4.0                  # ...unless nobody was that close for so long
BRACE_LOOSE = 3.0                 # after that everybody fights as usual for this long: they step back, and we would run after them in ones and twos
BRACE_LAST_SHOT = 2.0             # a hit this long after one of them was near comes from somebody who reaches further than we do
BRACE_ROOM = 10.0                 # who is further than this from our place comes there first
PVT_BLINK_AT_LATEST = 6 * 60 + 10     # Twilight Council and Blink wait for colossi and their longer range, but not longer than this
PVT_FORGE_AFTER = 2 if PVT_EARLY else 0         # the forge waits until this many colossi are out or on their way...
PVT_FORGE_AT_LATEST = 6 * 60                    # ...or until this second
PVT_SECOND_EYES_AFTER = _number("BULWARK_PVT_SECOND_EYES_AFTER", 1)    # a Banshee was seen: so many immortals or colossi before the second observer
PVT_COLOSSI = 6
# This many before immortals and colossi take turns, unless this much of their ground army is armored: then from the start. A person
# makes as many marauders as marines (0.65). Against that army three colossi and three immortals beat every other use of the same gas
# in staged fights, and only against marauders without marines were more immortals better. With 4 and 0.65 the plan changed at 6:35.
PVT_COLOSSI_FIRST = 3 if PVT_SPLASH else 0
PVT_ARMORED = 0.8
PVT_ARMORED_MIN_EVIDENCE = 2000.0
PVT_WAIT_FOR_BAY = 22.0 if PVT_FIRST_PUSH else 47.0 if PVT_EARLY else 25.0     # no immortal in the last seconds before the bay stands: with chrono boost it
                                  # takes 26, and its gas is half a colossus
BAY_SECONDS = 46.4                # Robotics Bay
PVT_LANCE_COLOSSI = int(_number("BULWARK_LANCE_COLOSSI", 1))     # the longer range comes with this one: with the second it was done
                                  # at 8:35 to 8:50, in the middle of the fight against a push that left at 8:20
PVT_PHOENIXES_AFTER = 4 if PVT_EARLY else 2 if PVT_SPLASH else 0    # stargate for the phoenix guards after this many colossi, unless air units are seen...
PVT_PHOENIXES_BY = 8 * 60                       # ...or from this second on
PVT_IMMORTALS = 5
PVT_ROBO_ARMY = 24                # with less army supply than this no money is held back for a robotics facility
PVT_CHARGE_ARMY = 40 if PVT_SPLASH else 999     # Charge right after Blink from this much army supply on: the colossi's gas makes zealots
PVT_CHARGE_FROM = 6 * 60 + 45 if PVT_EARLY else 0
PVT_TECH_ARMY = 6 if PVT_FIRST_PUSH else 12 if PVT_EARLY else 18 if PVT_SPLASH else PVT_ROBO_ARMY     # the same against Terran
PVT_SAVE_AHEAD = 0.8              # save for its next unit once the current one is this far along
PVT_PRISM_FROM = 8                # the probe-carrying warp prism waits for this many colossi and immortals
PVT_COLOSSI_BEFORE_STORM = 3      # Templar Archives after this many colossi...
PVT_STORM_GAS = 800               # ...or with this much gas left over
PVT_VIKINGS = 6                   # from this many Vikings on: immortals instead of colossi
PVT_AIR_SHARE = 0.4               # this much of their army flies: stalkers instead of both...
PVT_AIR_LEAVE = 0.25              # ...until it is below this again
PVT_AIR_MIN_EVIDENCE = 4000.0     # count their army as at least this much: with 2,500 a few early Banshees were an air army
PVT_IMMORTALS_VS_AIR = 1
PVT_MIX = {"stalker": 0.90, "zealot": 0.0, "sentry": 0.10}     # zealots only from minerals that no gas goes with
# From this much supply on only units that cost gas, unless we are losing units. Staged fights against a Terran push (5,800), killed
# minus lost: a zealot more is worth 55, a stalker more 210, a stalker in the place of a zealot 160. So the last supply waits for gas.
PVT_ZEALOT_SUPPLY = int(_number("BULWARK_PVT_ZEALOT_SUPPLY", 160))      # 999: no limit
PVT_SECOND_FORGE_TIME = _number("BULWARK_PVT_SECOND_FORGE", 6 * 60 + 45 if PVT_EARLY else 5 * 60 + 20)      # armor 1 before the first big push: marines hit often
                                  # and little. With 6:00 the forge came at 7:29 to 8:36, behind the gateways, and armor 1 at 9:16

# Colossi (bot/lance.py)
LANCE_CONTROL = _flag("BULWARK_LANCE", True)
LANCE_SIDE = 1.4                  # the beam burns this far to each side of its target
LANCE_DEPTH = 0.15
LANCE_DAMAGE = 24.0               # both beams, with an upgrade or two
LANCE_KILL_BONUS = 0.5
LANCE_KEEP_AWAY = 1.5             # while reloading, step back from units this close to being able to shoot...
LANCE_LONGER = _number("BULWARK_LANCE_LONGER", 2.5)     # ...if we outrange them by this much: roaches (4) always, marines (5) and marauders (6)
                                  # only with the Extended Thermal Lance
COLOSSUS_REACH = 7.0
LANCE_REACH = _number("BULWARK_LANCE_REACH", 9.0)       # with it

# High Templar (bot/templar.py)
STORM_ENERGY = 75
FEEDBACK_ENERGY = 50
STORM_DAMAGE = 50.0               # what a unit really takes before it walks out (80-110 if it stays)
STORM_MIN_GAIN = 120.0            # resources a storm must destroy to be worth casting
STORM_FRIENDLY_WEIGHT = 1.5
STORM_IGNORE = {U.LARVA, U.EGG, U.BROODLING, U.LOCUSTMP, U.INTERCEPTOR, U.AUTOTURRET, U.MULE, U.OVERLORD}
ARCHON_FLOAT_GAS = 500            # merge spent templar freely with this much gas banked...
ARCHON_DANGER = 6.0               # ...or when an enemy is this close to them
TEMPLAR_BEHIND = 4.0              # distance behind the front unit in a fight
TEMPLAR_FIGHT_ENERGY = 45         # in a fight: next storm is 40 s or more away (fresh ones arrive with 50)
TEMPLAR_KEEP_ENERGY = 20          # out of combat, a templar below this becomes half an archon

# Against Zerg (bot/pvz.py): two or three colossi, or Void Rays, then Carriers beside the stalkers, instead of phoenix guards
# and an early second forge.
PVZ = _flag("BULWARK_PVZ", True)
PVZ_FROM = 4 * 60                 # nothing changes before this: early rushes are handled the same against every race
# Stalkers first: with Stargates at 4:30 and 5:40 we met the first flood with 14 stalkers instead of 28.
# 1st, 2nd and 3rd Stargate: not before this second, probes, ground army supply and banked gas.
PVZ_STARGATES = [(450, 58, 52, 200), (510, 62, 60, 250), (600, 64, 76, 400)]
PVZ_BEACON = (450, 58, 56)        # Fleet Beacon: second, probes, ground army supply
PVZ_VOID_FROM = (300, 30)         # against roaches or mutalisks the 1st Stargate comes already now: second, ground army supply
PVZ_ROACH_SHARE = 0.5             # that much of their army has to be roaches and ravagers
PVZ_ROBO_TIME = 8 * 60            # for the observer, when no colossi are wanted; earlier when we need one
# Our first attack walked into dug-in lurkers at 8:00 to 8:30 and lost about 3,000 there; the first observer came at 8:03 to 8:47.
PVZ_LURKER_EYES = _flag("BULWARK_LURKER_EYES", True)   # no attack without an observer once we know of lurkers, and...
PVZ_DEN_ROBO = (6 * 60, 40)       # ...a Robotics Facility from here on once a hydralisk den is seen: second, ground army supply
# Colossi against zerglings and hydralisks. Measured in staged fights: research/against-zerg.md.
PVZ_COLOSSI = 3 if _flag("BULWARK_PVZ_COLOSSI", True) else 0
# Atlas, the ladder's best bot, came at 8:28 with 70 zerglings and 20 hydralisks. Our first colossus was out at 8:40, the second at 9:58,
# and that fight ended the match. Played on from there with seven stalkers fewer and three colossi more, it was won every time. So
# they come 80 s sooner, from gas that lay unused: 230 to 400 at 5:00 to 6:30. A good human has half our army then.
PVZ_EARLY = _flag("BULWARK_PVZ_EARLY", True)
PVZ_ROBO = (4 * 60 + 50, 22) if PVZ_EARLY else (5 * 60 + 30, 36)     # Robotics Facility for them: second, ground army supply that must stand
PVZ_BAY = (5 * 60 + 30, 28) if PVZ_EARLY else (6 * 60 + 15, 44)      # Robotics Bay, the same. The first colossus is out 85 to 100 s later
PVZ_THIRD_FIRST_UNTIL = 6 * 60 + 15 if PVZ_EARLY else 0              # until then a third nexus that is due comes before the bay
PVZ_SAVE_FOR_BAY = 8.0 if PVZ_EARLY else 0.0                         # money for the first colossus is put aside when the bay is this close...
PVZ_CHRONO_FOR_BAY = 20.0 if PVZ_EARLY else 0.0                      # ...and the energy for its chrono boost from here on
PVZ_SECOND_OBSERVER = 9 * 60 if PVZ_EARLY else 0                     # until then the colossi come before a second observer
PVZ_GUARDS_FIRST = 16             # when mutalisks or a spire are seen, both wait for this much more army
PVZ_COLOSSI_FIRST = 2             # this many before the first Stargate for Carriers...
PVZ_CARRIERS_WAIT = 10 * 60       # ...which waits until this second at most
PVZ_AIR_SHARE = 0.35              # this much of their army flies: no more colossi
PVZ_GATEWAYS_PER_STARGATE = 2     # a Stargate at work eats the gas of two to three gateways: build that many fewer
PVZ_GATEWAYS = 5                  # but never fewer than this; an idle Stargate gets the money before more than this
PVZ_VOID_RAYS = 4                 # built until the Fleet Beacon is ready, or until...
PVZ_ANTI_AIR = 900                # ...we have seen this much that can shoot up (6 hydralisks, or a den and 4)
PVZ_CARRIERS = 8
PVZ_AIR_WEAPONS_FROM = 3          # flyers out before their weapons are upgraded
PVZ_GROUND_FIRST = 30             # below this much ground army supply no money is kept back for flyers
PVZ_SENTRIES = 3                  # enough for a scout in the air at all times; more only died in fights
PVZ_MIX = {"stalker": 0.92, "zealot": 0.0, "sentry": 0.08}
PVZ_GAS_BANK = 700                # with a Stargate, probes stay on gas until this much is in the bank (else 450)
PVZ_SECOND_FORGE_TIME = 9 * 60
# A Colossus does 34 damage to a zergling with weapons 1 and 38 with weapons 2, and a zergling has 35 health. So weapons 2 comes before
# armor 1, at about 9:05 instead of 11:10. Staged fights, 18 each: 2,900 of 6,200 left with it, 2,450 with armor 1.
PVZ_WEAPONS_FIRST = _flag("BULWARK_PVZ_WEAPONS_FIRST", True)
PVZ_PRISM_TIME = 9 * 60           # the prism's 250 minerals are two stalkers in the first big fight

# Void Rays, Tempests and Carriers in the army (bot/airsupport.py)
AIR_MARGIN = 1.5                  # an anti-air unit this close to having them in range counts as shooting
AIR_LEAVE_SHIELD = 0.1            # they leave with less than this share of their shields...
AIR_LEAVE_HEALTH = 0.7            # ...and less than this share of their health, while something can hit them
AIR_BEHIND = 2.5                  # distance behind the front ground unit
TEMPEST_FAR = _flag("BULWARK_TEMPEST_FAR", True)       # our Tempests shoot at flyers from as far as they can (13)...
TEMPEST_STEP_UP = 5.0             # ...walk up to big ships that are this much further away...
TEMPEST_ROOM = 5.0                # ...and step back while reloading from whoever could hit them after this many more cells
ALIGNMENT_COOLDOWN = 43.0         # Void Ray: extra damage to armored units for 14 s (Liquipedia, checked in our test client)
CARRIER_MARGIN = 2.5              # Carriers step back from an anti-air unit this close to having them in range
CARRIER_EMPTY = 1                 # with this few interceptors left it leaves the fight...
CARRIER_READY = 4                 # ...until it has this many again (9 s each)

# Phoenix hunting group (bot/hunters.py)
GRAVITON_ENERGY = 50
LIFT_REACH = 18.0                 # look this far for something to lift while our army fights there
GRAVITON_SECONDS = 7.0            # how long a phoenix that lifts is left alone
HUNT_MAX_COVER = 0.8              # hunt where enemy anti-air is worth at most this share of the group

# Pressing a lead (research/finishing.md). BULWARK_LEAD=0 brings the old rules back for comparing.
# We fill up at 9 to 10 minutes with about 1.5 times their army. From then on ours can't grow and theirs does, so
# that is the moment to go, with everybody.
LEAD = _flag("BULWARK_LEAD", True)
ARMY_BOOK_SECONDS = 240.0         # an enemy unit counts until we see it die, or have not seen it for this long
ARMY_UNSEEN_FACTOR = 1.1          # their army is usually a bit bigger than what we know of...
ARMY_UNSEEN = 500.0               # ...by this factor plus this much (ladder replays, 7:00 to 20:00)
ARMY_GROWTH = 900.0               # ...and it grows about this much per minute since we saw the units we count
ARMY_INFO_SECONDS = 75.0          # without a look at their army, main or natural this recent we know too little
GREEDY_ARMY_SHARE = 0.9           # before STRIKE_FROM: go only if their army, as far as we know it, is under this share of ours
PRESS_LEAD = 1.4                  # nearly full and this much more than our guess of their army: go now. Attacks between 1.5 and
                                  # 2 times their army killed 2.5 per 1 lost against Zerg, 1.1 against Terran, 0.7 against Protoss
# Against Protoss a full army goes with everyone or not at all, and from PVP_PRESS_LEAD on (research/mid-game-strikes.md). Without a lead
# of 1.4 a part of it went, three quarters at most: 28 units met the whole army on Disco Bloodbath and lost 4,225 for 1,475. Five such
# moments played on, nine runs each: 62,750 more killed than lost with everyone, 43,525 with a part. Our guess is about 1.2 times the truth.
PVP_EVERYONE = _flag("BULWARK_PVP_EVERYONE", True)
PVP_PRESS_LEAD = 1.0
PRESS_FROM = 7 * 60 + 30
PRESS_SUPPLY = 183                # really used, room kept free for templar not counted...
PRESS_LOCATED = 0.5               # ...and this share of their known army seen in the last PRESS_LOCATED_SECONDS: an army
PRESS_LOCATED_SECONDS = 45.0      # we can't find may be on its way to us, past ours
GUARD_FROM = 400.0                # while the army is away: attacks on our bases from this value on get a guard sent back,
GUARD_RATIO = 1.5                 # this much stronger than the attack...
GUARD_MAX_SHARE = 0.45            # ...unless that takes more than this share of the army: then everyone comes home
GUARD_STAY = 4.0                  # seconds the guard stays after the last attacker was seen
GUARD_GOES_HOME = _flag("BULWARK_GUARD_GOES_HOME", True)      # it doesn't fight on its way there...
GUARD_WALK = 30.0                 # ...before it is this close to the raid...
GUARD_RECALL_UNITS = 5            # ...and a nexus recalls it if it has at least this many units
GUARD_HEALTHY = 30.0              # rather a healthy unit from this much further away than one that is nearly dead
GUARDED_NEAR = 15.0               # the army that seems to come is the raid the guard deals with, if it is this close to it...
GUARDED_VALUE = 1.25              # ...and worth at most this many times as much
FLAK = _flag("BULWARK_FLAK", True)        # against flyers over our bases count only units that can shoot up (bot/flak.py)...
FLAK_NEAR = 25.0                  # ...this close to them; the gateways make Stalkers until that is enough...
FLAK_WAIT = 3.0                   # ...and after this many seconds some of the units that are away come back too
FLAK_BREAK = 5.0                  # flyers out of sight for this long: the next ones are a new raid
# Mutalisks that raid our bases: some Stalkers wait between the inner mineral lines and go only for them (bot/airwatch.py).
AIRWATCH = _flag("BULWARK_AIRWATCH", True)
AIRWATCH_FROM = 5                 # this many mutalisks; squads deal with fewer
AIRWATCH_NEAR = 16.0              # over a base: this close to its nexus
AIRWATCH_STAY = 90.0              # the watch goes on for this many seconds after their last visit
AIRWATCH_RATIO = 1.0              # Stalkers worth this many times the flock...
AIRWATCH_SHARE = 0.45             # ...but never more than this share of who is at home
AIRWATCH_LEAST = 0.35             # ...and nobody if that is less than this share of the flock
AIRWATCH_FRONT = 1.3              # the others must be worth this many times the ground army at our bases, or the watch helps them...
AIRWATCH_FRONT_RAIDED = 1.0       # ...and this many times while the flock is over a base
AIRWATCH_REACH = 13.0             # they step up to a flock this close to the mineral line, and don't run after it any further
AIRWATCH_HELD = 0.6               # a base with others around that are worth this share of the flock needs no watch
AIRWATCH_BLINK = 6.0              # on the way there Stalkers blink if that saves this many cells of walking
AIRWATCH_AHEAD = 1.5              # where the flock is in this many seconds decides which base is next
# Battlecruisers that jump into our bases (bot/shipwatch.py): enough Stalkers in time, and all of them at once.
SHIPWATCH = _flag("BULWARK_SHIPWATCH", True)
SHIP_STALKERS = 5                 # we want so many for every one we know of, and for one more. In staged fights 7 or 8 kill one...
SHIP_STALKERS_MOST = 40
SHIP_VOID_RAYS = 5                # ...and a stargate that stands makes Void Rays: seven beat three of them without a loss
SHIP_WATCH_SHARE = 0.5            # until they come at most this share of our Stalkers waits in the main
SHIP_CALL = 80.0                  # once they are here everybody closer than this comes, half a minute's walk at most...
SHIP_RING = 10.5                  # ...and waits this far from them: they shoot 8 far, from center to center...
SHIP_GO = 4.0                     # ...until there are this many Stalkers for each of them...
SHIP_GO_LATE = 3.0                # ...or this many, and no more on the way...
SHIP_PATIENCE = 6.0               # ...for this many seconds
SHIP_STAY = 1.5                   # fewer than this: step back and wait for more
SHIP_REACH = 7.8                  # a Stalker shoots this far at one, from center to center
SHIP_KEEP = 0.75                  # another target has to be down this much sooner than the one we shoot at
SHIP_WITH_ARMY = 0.6              # a ground army beside them, worth this share of them: that is their army, and it meets all of ours
SHIP_BUSY = 8.0                   # once the watch had to help the army it does so for this many seconds at least
SHIP_GROUND = 0.5                 # one at another base, worth this share of them: only as many as needed go for the ships
FLEET_TEMPESTS = _flag("BULWARK_FLEET_TEMPESTS", True)      # Tempests instead of Void Rays against them (bot/shipwatch.py)
SHIP_TEMPESTS = 1.5               # so many for every ship we know of...
SHIP_TEMPESTS_MORE = 2            # ...and so many more, because he goes on making them...
SHIP_TEMPESTS_MOST = 14           # ...but no more than this: 70 supply
SHIP_BEACON_SAVES = 0.75          # the Fleet Beacon's money is kept from this much of the stargate on, about ten seconds
SHIP_TEMPESTS_GO = 40.0           # our Tempests leave their place at our bases for ships that are this close to a nexus
SHIP_TEMPEST_ROUNDS = 2           # near 200 supply there is room for so many Tempests from each stargate
SHIP_FLEET = 3                    # who had this many goes on: Tempests for so many also while some of them are dead
SHIP_STARGATES = 3                # one for each ship, up to this many. Three of them take the gas of five geysers
SHIP_PYLON_SPARE = 8              # supply more than usual: pylons are what they shoot after the probes

# Tempests that keep out of our reach (bot/tempests.py): all free Stalkers go after them and don't turn round.
TEMPEST_HUNT = _flag("BULWARK_TEMPEST_HUNT", True)
TEMPEST_WIN = 1.3                 # the free Stalkers gather when all of them are this many times stronger than what is there, cannons and
                                  # batteries too...
TEMPEST_GO = 1.8                  # ...go in once those who are there are so much stronger: about 13 Stalkers for 5 Tempests...
TEMPEST_WAIT = 8.0                # ...or TEMPEST_WIN, after this many seconds...
TEMPEST_MOST = 0.9                # ...or when this share of all of them is there...
TEMPEST_STAY = 0.7                # ...and go on down to this
TEMPEST_FROM = 34.0               # they are near us when this close to one of our buildings...
TEMPEST_REACH = 13.0              # ...or to one of our units
TEMPEST_CALL = 45.0               # Stalkers within this come along...
TEMPEST_LEAST = 4                 # ...at least so many
TEMPEST_RING = 14.0               # this far from the closest one they wait for each other. It hits up to 11.8 from its middle
TEMPEST_DETOUR = 10.0             # nobody goes in when it is this much further on foot than straight, unless we have Blink
TEMPEST_MEASURE = 0.5             # seconds between two looks at that
TEMPEST_MEMORY = 4.0              # seconds we go on for when they are out of sight
TEMPEST_KNOWN = 30.0              # those seen in the last this many seconds count when we compare strengths
TEMPEST_WITH_ARMY = 0.6           # others beside them, worth this share of them: that is their army, and it meets all of ours...
TEMPEST_ARMY_JOINS = 1.0          # ...and this share once we are after them
TEMPEST_ELSEWHERE = 0.3           # attackers somewhere else, worth this share of the hunters: nobody leaves
TEMPEST_PATIENCE = 12.0           # nobody has hit one for this long: they are where we can't follow...
TEMPEST_REST = 10.0               # ...and we stay at home for this long
TEMPEST_SHOT = 7.8                # a Stalker shoots this far at one, from center to center
TEMPEST_HURT = 0.6                # with no shields and less than this share of its health a Stalker blinks out
# Loaded Medivacs, Warp Prisms and Overlords that come without their army (bot/drops.py).
DROPS = _flag("BULWARK_DROPS", True)
DROP_LOAD = 400.0                 # a full one: eight Marines, four Zealots, sixteen Zerglings
DROP_LOAD_DPS = 95.0              # what eight Marines do per second
DROP_ESCORT = 10.0                # ground units this close to it...
DROP_ESCORT_SECONDS = 4.0         # ...a moment ago...
DROP_ESCORT_WORTH = 1.25          # ...worth this many times what the transports there can carry: they fly with their army...
DROP_WARPS = 3.0                  # ...for a Warp Prism this many times: it brings more than it carries
DROP_ESCORT_ROAD = 75.0           # ...beyond THREAT_RADIUS more than this: two marines. A Medivac ahead of a push once took five stalkers out of
                                  # the army, a second before the first shot
DROP_AFTER_ARMY = 12.0            # one that was with its army is no drop for this long
DROP_REFILL = 40.0                # out of sight for this long: it may have been home for a new load
DROP_IDLE = 20.0                  # it hangs around one place for this long and nobody gets out: no drop...
DROP_HANGS = 8.0                  # ...until it has moved this far
DROP_AHEAD = 3.0                  # which mineral line it flies to: the one it comes closest to in this many seconds
DROP_OVER = 6.0                   # over a mineral line: this close to its middle
DROP_RUN_SECONDS = 2.5            # the probes leave when it will be there in this many seconds...
DROP_LEFT = 0.25                  # ...with at least this share of its load inside...
DROP_MET = 1.0                    # ...unless units of ours worth this many times the load...
DROP_MET_SECONDS = 2.0            # ...can be there this soon
DROP_RAID = 0.6                   # a squad deals with a drop, as long as that takes no more than this share of the army there
DROP_FIGHT = 0.3                  # before 6:30 nobody leaves for one while other enemies worth this share of our army are here
DROP_STAY = 3.0                   # out of sight or out of reach for this long, it still counts
DROP_FAR = 35.0                   # further than this from everything we have it is no danger...
DROP_SOON = 5.0                   # ...nor beyond THREAT_RADIUS, unless it will be within it in this many seconds
DROP_KEEP = 8.0                   # another unit goes instead only when its walk to the mineral line is this much shorter
DROP_DETOUR = 1.5                 # no way known on foot: this many times the straight line
RUNBY = _flag("BULWARK_RUNBY", True)      # full, rich and no attack possible: Zealots raid their bases (bot/runby.py)...
RUNBY_SUPPLY = 190                # ...from this supply...
RUNBY_BANK = 1500                 # ...and these minerals on...
RUNBY_WAIT = 10.0                 # ...if it has been like that for so many seconds, and nobody attacks us
RUNBY_LOCATED = 30.0              # most of their army seen in this many seconds, or...
RUNBY_WAIT_UNSEEN = 30.0          # ...they wait this much longer for a scout to find it
RUNBY_CALM = 0.1                  # enemies at our bases worth less than this share of our army don't count as an attack
RUNBY_BANK_EACH = 125             # one Zealot for so many minerals in the bank, but...
RUNBY_MIN = 6                     # ...at least this many, and...
RUNBY_MOST = 12                   # ...at most this many
RUNBY_LOOK_AGAIN = 5.0            # seconds until we look again after we found no base to go to
RUNBY_TOGETHER = 7.0              # they leave when most of them are this close to the rally point...
RUNBY_GATHER = 12.0               # ...or after this many seconds
RUNBY_MEMORY = 45.0               # their units count where we saw them this recently...
RUNBY_CROWD = 1.5                 # ...if there are others within 8 of them, worth this many times the raiders together...
RUNBY_AVOID = 13.0                # ...and the way stays this far from them
RUNBY_HEAD_START = 25.0           # such a crowd has to be at least this far from the base
RUNBY_GUARDS = 14.0               # smaller groups count if they stand this close to it
RUNBY_REACH_UNKNOWN = 40.0        # and if we have seen none lately, we take it for this far
RUNBY_THERE = 11.0                # this close to the townhall they start hitting
RUNBY_LOOK_CLOSER = 5.0           # a Zealot sees 9 far: nothing there, seen from this close, means that the base is gone
RUNBY_STUCK = 2.0                 # standing still for so long on the way: attack what is in the way
RUNBY_LOOK_EVERY = 2.0
RUNBY_AHEAD = 45                  # cells of the way ahead on which their army must not stand...
RUNBY_SEEN_AHEAD = 12.0           # ...if we saw it there this many seconds ago
RUNBY_KEEP = 40.0                 # on the way to a base another one has to be this much better: no running back and forth
RUNBY_LEAVE = 1.5                 # they leave a base when this many times their value stands around them...
RUNBY_FINISH = 0.35               # ...unless the townhall has less than this share of its health left
RUNBY_SECONDS = 180.0             # after that they are ordinary units again
RUNBY_PAYS = 0.5                  # a raid that killed this share of what it was worth...
RUNBY_PAUSE = 20.0                # ...is followed by the next one after so many seconds...
RUNBY_PAUSE_BAD = 90.0            # ...and any other one after so many
FOUGHT_NEAR = 15.0 if _flag("BULWARK_FOUGHT", True) else 0.0     # enemies this close to our attack are in a fight with it...
FOUGHT_SECONDS = 3.0              # ...if we saw them there this recently
FOUGHT_SHARE = 0.5                # this share of an "army on its way to our bases" is in that fight: it is not on its way
# Against a fleet (Carriers and the like) from this bank on: our own bot behind cannons had 5 Carriers at 11:00 and 14 at 15:00,
# and we stood full beside it with 3,600 and then 7,000 minerals. 1.4: the same bar as against everybody else.
PRESS_FLEET_LEAD = _number("BULWARK_FLEET_LEAD", 0.75)
PRESS_FLEET_BANK = 1500
PRESS_HOME_MIN = 3                # pressing, only this many units stay home (new ones warp in there anyway)...
PRESS_HOME_SHARE = 0.06           # ...or this share
PRESS_RECALL_SHARE = 0.4          # pressing, an attack on our bases by less than this share of their army is left to home
PRESS_PAUSE = 30.0                # full again with the lead: this long after a bad trade is enough
PRESS_BANK = 3000                 # full with this much banked: even a somewhat losing trade is rebuilt...
PRESS_BANK_LEAD = 1.15            # ...so go with less...
PRESS_BANK_HUGE = 10000           # ...and with this much banked (Voltron copy: idle for 5 minutes with 13,000 to 22,000)...
PRESS_BANK_HUGE_LEAD = 0.7        # ...into a somewhat bigger army: we rebuild all of ours, and go again
CLOSEOUT_LEAD = 1.5               # the older closeout rule (kills against losses) also needs this much more army today
COLLAPSED_LEAD = 3.0              # this many times their army: finish it off, whatever the fights before cost...
COLLAPSED_OVER = 1.5              # ...until they turn out to have more than ours divided by this
COLLAPSED_FROM = 9 * 60
# The game is won while a strike is out: the strike takes the closest base next, and the units at home take another one, as a
# second group. In a check game half of the army supply (four carriers, a colossus, 14 others) stood at home from 13:00 to
# 16:00 against an army of 1,200, while 25 stalkers walked from base to base and the Zerg built new ones.
FINISH_TOGETHER = _flag("BULWARK_FINISH_TOGETHER", True)
SECOND_FRONT = 1.5                # those at home go when they alone are this many times the army of theirs we know of
SAME_TARGET = 8.0                 # buildings this close to each other are one target: the groups don't go to the same one

# Attacking early when clearly ahead (research/early-lead.md). BULWARK_EARLY_LEAD=0 turns it off.
# In 63 ladder games our army was at least 1.5 times theirs in 43% of them at 5:00 and in 52% at 8:00, and stayed home
# until 8:30. The best bots win most of their games in exactly that window.
EARLY_LEAD = _flag("BULWARK_EARLY_LEAD", True)
EARLY_LEAD_FROM = _number("BULWARK_EARLY_FROM", 5 * 60)
EARLY_LEAD_RATIO = _number("BULWARK_EARLY_RATIO", 1.35)  # the group that goes, against their whole army as far as we know it
# Against Protoss less is enough since PR 177 and 185. A practice Protoss with an army like the strongest human players, one game on
# each of seven maps: with 1.15 all won, between 7:58 and 9:54. With 1.35 two of six were even at 14:00, because nobody attacked while we had
# 1.5 times their army from 6:20 to 8:10. Our guess is 1.15 times their real army, so on arrival it is about 1.3 times in truth.
PVP_EARLY_RATIO = _number("BULWARK_PVP_EARLY_RATIO", 1.15)
# They go on building while we gather and walk: 1.35 times their army at home was an even fight or worse on arrival in 11
# of 30 attacks (50 ladder games on paper). So their army counts as it will be this many seconds later (ARMY_GROWTH).
EARLY_LEAD_WALK = _number("BULWARK_EARLY_WALK", 45)
EARLY_LEAD_ALL = _flag("BULWARK_EARLY_ALL", True)        # sentries and zealots without Charge go along
EARLY_LEAD_UNITS = 7              # no fewer than this many fighters go
EARLY_LEAD_KEEP = 2               # units that stay home at least; new ones warp in there anyway
# Lookouts, rovers and tower watchers go along too, and nobody takes their place while the attack lasts. At 6:00 that is
# five to seven stalkers, a third of the army. Without them the group was too small to leave in 17 of 50 ladder games.
EARLY_EVERYONE = _flag("BULWARK_EARLY_EVERYONE", True)
EARLY_LEAD_TURN = 1.1             # on the way: we find out they have more than the group divided by this, so go back
EARLY_LEAD_COMMIT = 30.0          # this close to the target only the fight itself can turn them around
EARLY_LEAD_RECALL = 500.0         # an attack on our bases worth this much can call the group back...
EARLY_LEAD_RECALL_SHARE = 0.3     # ...if it is also worth this share of our army
# How they hit (BULWARK_EARLY_HITS=0 turns this block off). The first early attack on the ladder arrived with 2.5 times
# their army and did nothing: zealots ran after probes, stalkers shot a pylon for 20 s, 10 new units stayed at home.
EARLY_HITS = _flag("BULWARK_EARLY_HITS", True)
EARLY_WALK_PAST = 10.0            # further from the target than this they walk past buildings that can't shoot
EARLY_ARMED = 11.0                # a cannon, bunker or spine this close is a reason not to
EARLY_BASE_ON_THE_WAY = 16.0      # a base this close to the group becomes the target
EARLY_BLIND_SHARE = 0.35          # losing this share in 6 s to something unseen sends them home (later in the game: 0.15)
EARLY_PACK = 4                    # new units follow in packs of this many, and all but EARLY_LEAD_KEEP go
EARLY_PACK_NEAR = 45.0            # a pack this close is worth waiting for before we go home (with BULWARK_JUDGE_LEAD)

# The same for every later attack (bot/march.py), and nobody stops on a ramp. An attack order stops at each building in
# reach: the first four on the enemy's ramp shot at a gateway while 17 units waited below for 45 s.
WALK_PAST = _flag("BULWARK_WALK_PAST", True)
RAMP_CLEAR = 3                    # cells around a ramp where nobody waits for the others

# Everyone arrives together (March.waiting). Stalkers walk 4.1 cells a second; Colossi, Immortals, Sentries and Zealots without
# Charge 3.15. In 12 of 30 attacks of 12 ladder games a quarter of the army or more was still on its way when the first
# Stalkers met them (three Colossi 8 s behind, four lookouts 10 cells in front of 27 others), and those attacks lost 990
# in the first 15 s, the others 490. So the front stands still while the column is longer than this many cells, plus some for a
# big army. The last tenth of the army (in resources) doesn't count, nor does who is far behind: that is the next pack.
MARCH_TOGETHER = _flag("BULWARK_MARCH_TOGETHER", True)
COLUMN_LENGTH = 4.0
COLUMN_LENGTH_ROOT = 1.5          # times the square root of the number of units: 9 cells for 12 units, 13 for 40
COLUMN_TAIL = 0.1
COLUMN_REACH = 30.0               # this far behind the middle of the army is far behind
COLUMN_WAIT = 10.0                # seconds the front stands at most. Then somebody is stuck: go on for...
COLUMN_GO_ON = 20.0               # ...this long without waiting
COLUMN_UNDER_FIRE = 6.0           # the same when somebody who stands there is hit
COLUMN_MET = 14.0                 # an enemy this close to the front, worth a tenth of the army: the fight begins, nobody waits
COLUMN_THERE = 15.0               # nor this close to the target
# Against Protoss the slow ones who take the first shots walk in front (march.FRONT_ROW), everybody else this many cells behind them, and
# the column is shorter: 8 cells for 25 units. Before, the Stalkers arrived first, 7 to 10 of 36 against 18 (World of Sleepers, 7:12).
FRONT_ROW = _flag("BULWARK_FRONT_ROW", True)
FRONT_ROW_LEAD = 4.0
FRONT_ROW_LENGTH = 3.0
FRONT_ROW_ROOT = 1.0
# And a few lookouts are no fight. At the first three Stalkers, 40 cells from their base, everybody ran in at his own speed. Now who has one
# in range shoots, and the others keep walking in one piece, until a real part of their army is near (March.army_near). Both together, in
# seven attacks on a practice Protoss who holds his base, two runs each: 34,800 more killed than lost, before 29,525.
LOOKOUTS = _flag("BULWARK_LOOKOUTS", True)
LOOKOUTS_NEAR = 14.0              # their army is near when one of ours has a group of theirs this close...
LOOKOUTS_GROUP = 8.0              # ...of units that stand this close to one of them...
LOOKOUTS_SECONDS = 5.0            # ...as we saw them this recently...
LOOKOUTS_THEIRS = 0.35            # ...worth this share of all we know of...
LOOKOUTS_OURS = 0.2               # ...or this share of ours (an army of 10,000 in three groups)...
LOOKOUTS_LEAST = 0.1              # ...and always at least this share of ours
LURES = _flag("BULWARK_LURES", True)
LURE_SHARE = 0.1                  # an enemy who, with all around it, is worth no more than this share of an attack...
LURE_MOST = 600.0                 # ...and this much in resources...
LURE_ALONE = 10.0                 # ...within this distance...
LURE_SECONDS = 5.0                # ...as far as we saw them this recently, does not stop the attack...
LURE_ANSWER = 2.0                 # ...only units worth this many times as much go for it
LURE_SLOW = 8.0                   # whoever is not faster than it goes last (counts as this much more distance)
HALL_FIRST = _flag("BULWARK_HALL_FIRST", True)
HALL_NEAR = 16.0                  # an attack this close to a town hall takes it down...
HALL_LEVEL = 1.0                  # ...and follows nobody to ground this much higher or lower (one ramp is 2)...
HALL_ARMY = 25.0                  # ...of those this close to it...
HALL_SECONDS = 8.0                # ...a moment ago

# Zealots without Charge that catch nobody hit buildings instead (bot/chase.py). BULWARK_CHASE=0 turns it off.
CHASE = _flag("BULWARK_CHASE", True)
CHASE_REACH = 0.6                 # cells to the edge of an enemy: closer than this it can be hit
CHASE_SECONDS = 2.0               # after running this long...
CHASE_RUNNING = 1.6               # ...at least this fast (cells a second, a zealot can do 3.15)...
CHASE_CLOSER = 0.35               # ...and coming closer by less than this share of the way, it gives up...
CHASE_REST = 8.0                  # ...for this long
CHASE_BUILDING_RADIUS = 9.0
CHASE_WAY_COST = 20.0             # a cell to walk counts like this much health of a building

STAND_BY_WORKERS = _flag("BULWARK_STAND_BY_WORKERS", True)    # stalkers don't step back from workers while they reload

# Stepping out of storms, ravager and disruptor shots, nukes (bot/dodge.py)
DODGE = _flag("BULWARK_DODGE", True)
DODGE_MARGIN = 0.4                # this far clear of the edge
DODGE_MAX_WALK = 10.0             # look this far for a way out (a nuke hits everything within 8)
DODGE_REACH = {"bile": 0.1, "nova": 2.5, "baneling": 3.5}   # leave when this close to it. A disruptor shot rolls faster than we walk
BILE_SECONDS = 1.34               # from the spot showing up until the ravager shot lands (measured, 4.10 client)
DODGE_SHOT_SECONDS = 0.35         # what one shot costs before walking out
NOVA_RADIUS = 1.5                 # what a disruptor shot hits around itself
DODGE_BANELINGS = _flag("BULWARK_DODGE_BANELINGS", True)   # probes run from them...
BANELING_RADIUS = 2.2             # ...each hits everything this close to it
BANELING_NEAR = 16.0              # only those this close to one of our nexuses

# Burrowed lurkers that no observer sees (bot/buried.py). BULWARK_BURIED=0 turns it off.
BURIED = _flag("BULWARK_BURIED", True)
BURIED_REACH = 9.0                # cells their spines go, unless the game shows more (patch 5.0: 8, and 10 with the upgrade)
BURIED_SEEN = 10.0                # an observer this close would show it: nobody there any more
BURIED_SECONDS = 60.0             # remember one this long after its last attack
BURIED_STEPS = 5                  # units on their way out are sent this many cells ahead
BURIED_NEST = 10.0                # lurkers this close to each other are one place: everybody beside it stays, or everybody leaves
BURIED_DETOUR = 4                 # they leave to our side if that is at most this many cells further than the closest way out
BURIED_BELT = 4.0                 # who is this close to their reach doesn't walk in either
BURIED_DPS = 100.0                # damage a second of one lurker, for "do the others here hurt us more?" Its spines go through
                                  # 3 to 6 of us at once

# Observers. One died and the next came 56 s later, because a colossus was being built: 50 units waited in front of 5 lurkers.
EYES_AT_ONCE = _flag("BULWARK_EYES_AT_ONCE", True)      # stop the colossus, the game gives its cost back...
EYES_WAIT = 8.0                   # ...unless it is done within this many seconds
SECOND_OBSERVER_FROM = 8 * 60 if _flag("BULWARK_SECOND_OBSERVER", True) else 10**6   # always two: the army's, and one at home

# Our own Disruptors (bot/nova.py). Numbers of the shot as measured in the 4.10 client.
NOVA_SPEED = 5.95                 # the ball, per second
NOVA_SECONDS = 2.1                # it rolls this long, then it goes off
NOVA_COOLDOWN = 21.5
NOVA_DAMAGE = 145.0
NOVA_SHIELD_DAMAGE = 55.0         # on top, only against shields
NOVA_REACH = 11.0                 # shoot at clumps this close. The ball gets 12.5 far, but they walk
NOVA_MIN_GAIN = 330.0             # resources a shot has to be worth: about two stalkers
NOVA_HURT_SHARE = 0.7             # a unit that survives it counts for this share of the health it lost
NOVA_FRIENDLY_WEIGHT = 1.5        # our own losses count this much more
NOVA_FRIENDLY_MARGIN = 0.4        # keep this far from our own even when it is about to go off
NOVA_SLACK = 1.3                  # someone may be this far off per second that the ball still rolls
NOVA_THINK_AHEAD = 0.7            # seconds: nobody walks straight on for longer than that in a fight
NOVA_MOST_FOES = 40               # look at the most valuable ones only
NOVA_ORDER_SECONDS = 0.5          # no ball after this long: the order got lost, shoot again
NOVA_BEHIND = 3.5                 # behind the front unit with a shot ready...
NOVA_BEHIND_EMPTY = 7.5           # ...and while reloading
NOVA_COMES_BACK = 3.0             # seconds before the next shot it walks to the front again
NOVA_SEES = 17.0                  # keeps its place in the fight as long as enemies are this close

# Closeout: when far ahead, attack without retreating and sweep the map for every last building.
CLOSEOUT_EARLIEST = 12 * 60
CLOSEOUT_START_ARMY = 60          # army supply to start
CLOSEOUT_MIN_ARMY = 30            # below this, back to normal attack/defend decisions
CLOSEOUT_KILL_RATIO = 2.0         # killed value >= this x lost value
HUNTERS = 4                       # units sweeping for hidden buildings...
HUNT_LAST = _flag("BULWARK_HUNT_LAST", True)
HUNT_ARMY = 700.0                 # ...once we know of less army than this, or of no building. Alone against an army they die, and
                                  # new ones went from the front: half of all fighters lost while closing out in 9 test games

# Early positions (bot/early_positions.py): army behind the natural's opening, a stalker by the main minerals.
EARLY_POSITIONS_UNTIL = 6 * 60 + 30
ORACLE_GUARD_FROM = 3 * 60 + 15   # a proxied oracle can arrive from about 3:30
GUARD_ALONE_RATIO = 1.3           # guards take on intruders worth up to this much more than themselves
GUARD_ALONE_FROM_ARMY = 4         # with fewer other units, they help the guard
GUARD_HELP_RADIUS = 12.0          # other stalkers this close to an intruder they can see shoot it too
GUARD_JOINS_VALUE = 250           # an attack elsewhere worth more than this: guards fight with the army
# Against Terran: as many stalkers as the raid needs go after it, and nobody else. One Reaper in our main drew all four units in circles for
# 28 s while a Cyclone and three Marines walked into the natural (Phobos, lost at 6:00).
GUARDS_BY_NEED = _flag("BULWARK_GUARDS_BY_NEED", True)
GUARD_NEED = 1.2                  # they are worth this many times the raid...
GUARD_BANSHEE = 2.0               # ...where a Banshee counts double: it beats one stalker and is a match for two
GUARD_PACK = 3                    # fewer than this don't go near one: they wait this far away until...
GUARD_OFF = 8.0
GUARD_NEAR = 11.0                 # ...the others are this close to it, and an observer shows it
GUARD_PRESSING = 13.0             # enemies in front are at our buildings when they are this close. While nobody is, everybody helps
GUARD_FRONT = 1.0                 # what stays with the army is worth at least this many times the enemies in front of our bases...
GUARD_FRONT_SEEN = 12.0           # ...in sight, or seen there this many seconds ago
GUARD_STAY_AFTER = 6.0            # a Reaper comes and goes: the additional ones stay this long
GUARD_BEHIND = 32.0               # a flyer this close to our main nexus, and to no other one, is its guards' business
GUARD_FLYER_NEAR = 10.0           # a flyer over ground where nobody can walk is left alone unless it is this close to our buildings
GUARD_FIT = 80.0                  # hit points and shields a stalker should have for it
LOCKON_BACK = _flag("BULWARK_LOCKON_BACK", True)     # who is in the grip of a Cyclone walks away until it is free (bot/lockon.py)
LOCKON_REACH = 15.0

# Third base: the one with the fewest and narrowest ways in (bot/third_base.py).
CHOOSE_THIRD_BASE = _flag("BULWARK_CHOOSE_THIRD", True)
MINERAL_WALL_TIME = 175      # start opening a mineral wall in front of it (the nexus is wanted at 200-225 s)
MINERAL_WALL_TIMEOUT = 75    # give up on it after this long
MINERAL_WALL_PROBES = 8
