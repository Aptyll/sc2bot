"""The gate: when a flood of zerglings is on its way, pylons shut our natural's entrance until it is over.

Our natural gateway and its pylon leave 4 to 5 cells, because the army has to get out. Zerglings run through that and
stand around every unit at once. A flood is read at 3:00 to 3:30 and arrives at about 3:46. A pylon blocks from the moment
it is placed, so there is time for two or three: first one or two that leave a way of two cells, then one more that leaves
one cell or nothing.

In a gap this small one Force Field holds everything out for 11 seconds, and every new sentry has the energy for one. They
follow one another while everybody shoots over the pylons and the probes go on mining. Without energy a zealot stands in
the gap. Once more than a few zerglings got in, bot/rush.py takes over: everyone and the probes together in the mineral
line. Results: research/early-rushes.md.

plan_gate() is pure (numpy and scipy, no game connection): tests/test_gate.py runs it on stored map grids.
"""

from __future__ import annotations

import logging
import math
from dataclasses import dataclass
from typing import TYPE_CHECKING

import numpy as np
from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.unit import Unit
from sc2.units import Units

from bot import config
from bot.wall import Cell, Passage, WallPlan, _dist, _fits, _footprint, bfs, find_choke

if TYPE_CHECKING:
    from bot.main import BulwarkBot

log = logging.getLogger(__name__)
Pos = tuple[float, float]
ROLE = "gate"
EXTRA_WAY = 0.8        # two gaps are a little worse than one of the same width: a zealot more to hold them
CORNER = 1.5           # zerglings slip through where two buildings touch only at a corner
WAY_OUT = 1.4          # a straight gap of two cells measures 1.41 (bot/openings.py): the way out for every unit of ours
TWO_CELLS = 1.6
ONE_CELL = 0.5
TOO_WIDE = 3.0         # more than two zealots can hold: not worth the pylons
FEW_SPOTS = 24         # with no more places for a pylon than this, every pair of them is tried
MOST_SPOTS = 70        # places tried, the ones closest to the gap: 10 ms each


# ------------------------------------------------------------------ pure --
@dataclass
class Stage:
    pylons: list[Pos]      # 2x2 centres of all that have to stand, the more useful ones first
    ways: list[list[Cell]] # what stays open: the cells of each gap, on our side of the line
    width: float           # all gaps together, as bot/openings.py measures them
    ours: np.ndarray       # [y, x]: ground behind the gaps

    @property
    def cells(self) -> list[Cell]:
        return [c for way in self.ways for c in way]

    @property
    def middle(self) -> Pos:
        cells = max(self.ways, key=len)
        return sum(x for x, _ in cells) / len(cells) + 0.5, sum(y for _, y in cells) / len(cells) + 0.5


@dataclass
class GatePlan:
    narrow: Stage          # two or three cells stay open
    shut: Stage | None     # with one pylon more: nothing, or one cell

    def __str__(self) -> str:
        more = "" if self.shut is None else f", {self.shut.width:.1f} with {self.shut.pylons[-1]}"
        return f"{self.narrow.width:.1f} stay open with {self.narrow.pylons}{more}"


def corners(buildings: set[Cell], walk: np.ndarray) -> list[tuple[Cell, Cell]]:
    """Where a building touches another one or a cliff only at a corner: the two free cells beside it. Zerglings walk from one
    to the other (seen in the game at both)."""
    def free(x: int, y: int) -> bool:
        return (x, y) not in buildings and bool(walk[y, x])

    out = []
    for x, y in buildings:
        for dx in (-1, 1):
            for dy in (-1, 1):
                other = (x + dx, y + dy)
                if (not free(*other) and free(x + dx, y) and free(x, y + dy)
                        and (dy > 0 or other not in buildings)):      # two buildings: count it once
                    out.append(((x + dx, y), (x, y + dy)))
    return out


def ends(way: list[Cell]) -> tuple[Pos, Pos]:
    """The two sides of a gap: its outermost cells, half a cell further."""
    a, b = max(((p, q) for p in way for q in way), key=lambda pair: _dist(*pair))
    a, b = (a[0] + 0.5, a[1] + 0.5), (b[0] + 0.5, b[1] + 0.5)
    long = _dist(a, b)
    if not long:
        return a, b
    dx, dy = 0.5 * (b[0] - a[0]) / long, 0.5 * (b[1] - a[1]) / long
    return (a[0] - dx, a[1] - dy), (b[0] + dx, b[1] + dy)


def needed(way: list[Cell]) -> int:
    """So many zealots (one cell wide) leave no hole a zergling (0.75 wide) fits through."""
    return max(1, math.ceil((max(1.0, _dist(*ends(way))) - 0.7) / 1.7))


def plugs(way: list[Cell], count: int) -> list[Pos]:
    """Where `count` units (one cell wide) stand to close a gap: the same hole between any two of them and at the sides."""
    a, b = ends(way)
    width = max(_dist(a, b), float(count))
    hole = (width - count) / (count + 1)
    at = [(hole + 0.5 + i * (1 + hole)) / width for i in range(count)]
    return [(a[0] + (b[0] - a[0]) * t, a[1] + (b[1] - a[1]) * t) for t in at]


def plan_gate(walk: np.ndarray, place: np.ndarray, natural: Pos, main: Pos, enemy: Pos, wall: WallPlan,
              blocked: set[Cell]) -> GatePlan | None:
    """The one or two pylons that leave the narrowest way in through which units two cells wide still get out, and the one that
    shuts it. None where the entrance is narrow already, or far too wide."""
    from bot.openings import GroundMap

    choke = find_choke(walk, (int(natural[0]), int(natural[1])), (int(main[0]), int(main[1])),
                       (int(enemy[0]), int(enemy[1])))
    if choke is None:
        return None
    _, line, inside = choke
    standing: set[Cell] = {c for b in wall.buildings for c in _footprint(b, 3)}
    if wall.pylon is not None:
        standing |= set(_footprint(wall.pylon, 2))
    passage = Passage(walk, natural, line, inside, blocked)

    def closed(extra: set[Cell]) -> np.ndarray:
        grid = walk.copy()
        for x, y in standing | extra:
            grid[y, x] = False
        return grid

    def feet(pylons: tuple[Pos, ...]) -> set[Cell]:
        return {c for p in pylons for c in _footprint(p, 2)}

    def measure(pylons: tuple[Pos, ...]) -> tuple[float, tuple[Pos, ...], list] | None:
        """(how bad, the pylons, the gaps they leave)"""
        if not passage.opens(standing | feet(pylons)):
            return None
        ways = GroundMap(closed(feet(pylons))).openings([main, natural], enemy)
        if not ways or ways[0].width < WAY_OUT:
            return None
        far = 0.01 * sum(_dist(p, natural) for p in pylons)
        holes = len(corners(standing | feet(pylons), walk))
        return sum(o.width for o in ways) + EXTRA_WAY * len(ways) + CORNER * holes + far, pylons, ways

    def stage(pylons: tuple[Pos, ...], ways: list) -> Stage:
        grid = closed(feet(pylons))
        for o in ways:
            for x, y in o.cells:
                grid[y, x] = False
        ours = bfs(grid, [(int(main[0]), int(main[1]))]) >= 0
        return Stage(list(pylons), [list(o.cells) for o in ways], sum(o.width for o in ways), ours)

    before = measure(())
    if before is None:
        return None
    near = {(x + dx, y + dy) for o in before[2] for x, y in o.cells for dx in range(-2, 4) for dy in range(-2, 4)}
    spots = [(float(x), float(y)) for x, y in sorted(near) if _fits(place, _footprint((x, y), 2), blocked | standing)]
    center = before[2][0].center
    spots = sorted(sorted(spots, key=lambda p: _dist(p, center))[:MOST_SPOTS])
    seals = []
    for x, y in {c for pair in corners(standing, walk) for c in pair}:      # the wall itself has a hole: close it first
        seals += [p for p in ((float(x + dx), float(y + dy)) for dx in (0, 1) for dy in (0, 1))
                  if _fits(place, _footprint(p, 2), blocked | standing)
                  and len(corners(standing | feet((p,)), walk)) < len(corners(standing, walk))]
    if seals:
        spots = [min(seals, key=lambda p: _dist(p, natural))] + spots
    singles = sorted((m for m in map(measure, ((p,) for p in spots)) if m is not None), key=lambda m: m[0])
    if not singles:
        return None
    best = singles[0]
    if best[0] > TWO_CELLS + EXTRA_WAY + 0.3:
        # One is not enough: a second one beside the best, or every pair where there are only a few places.
        first = spots if len(spots) <= FEW_SPOTS else spots[:1] if seals else [best[1][0]]
        pairs = {(p, q) if first is not spots or p < q else (q, p) for p in first for q in spots
                 if p != q and not feet((p,)) & feet((q,))}
        best = min([best] + [m for m in map(measure, sorted(pairs)) if m is not None and m[0] < best[0] - 0.3], key=lambda m: m[0])
    _, pylons, ways = best
    if best[0] > before[0] - 0.3 or sum(o.width for o in ways) > TOO_WIDE:
        return None
    narrow = stage(pylons, ways)
    # The last pylon goes into the gap itself.
    best = None
    around = {(x + dx, y + dy) for x, y in narrow.cells for dx in range(-1, 3) for dy in range(-1, 3)}
    for x, y in sorted(around):
        p = (float(x), float(y))
        if not _fits(place, _footprint(p, 2), blocked | standing | feet(pylons)):
            continue
        shut = pylons + (p,)
        if corners(standing | feet(shut), walk):
            continue
        ways = GroundMap(closed(feet(shut))).openings([main, natural], enemy)
        value = sum(o.width for o in ways) + 0.01 * _dist(p, natural)
        if value < ONE_CELL + 0.3 and (best is None or value < best[0]):
            best = (value, shut, ways)
    return GatePlan(narrow, None if best is None else stage(best[1], best[2]))


# ------------------------------------------------------------------- bot --
class Gate:
    def __init__(self, bot: BulwarkBot) -> None:
        self.bot = bot
        self.plan: GatePlan | None = None
        self.holding = False
        self._ordered: dict[Pos, float] = {}
        self._failures = 0
        self._plugs: dict[Pos, int] = {}       # place in a gap -> tag of the unit that holds it
        self._slots: dict[tuple[int, bool], list[Point2]] = {}    # by the number of pylons, and whether Force Fields close the gap
        self._held_at = -99.0
        self._crew: set[int] = set()           # stalkers that shoot the gate down again
        self._diggers: set[int] = set()        # probes that do it, with no unit near
        self.asked_at = -99.0                  # an attack of ours wanted to get out
        self._called_at = -99.0                # when the probes were needed last
        self._field_at = -99.0                 # the last Force Field...
        self._caster = 0                       # ...and whose it was

    # ------------------------------------------------------------ building --
    def _aim(self) -> Stage:
        """What should stand when a flood arrives."""
        return self.plan.shut if config.GATE_SHUT and self.plan.shut else self.plan.narrow

    def _missing(self, stage: Stage) -> list[Pos]:
        """Its pylons that neither stand nor are on their way."""
        pylons = self.bot.structures(U.PYLON)
        return [p for p in stage.pylons if not pylons.closer_than(1.0, Point2(p))
                and self.bot.time - self._ordered.get(p, -99.0) > 10]

    def _possible(self) -> bool:
        bot = self.bot
        rush = bot.army.rush
        return (self.plan is not None and config.GATE_FROM < bot.time < config.GATE_UNTIL and self._failures < 10
                and bot.natural is not None and bool(bot.townhalls.closer_than(3, bot.natural)) and self._wall_stands()
                and not rush.grouped and not self._let_out()
                and not rush.contested(Point2(self.plan.narrow.pylons[0]), config.GATE_CLEAR))

    async def build(self) -> bool:
        """A flood is read: the pylons of the gate before anything else. True if money is spent or kept for them."""
        if not self._possible() or not self.bot.army.rush.flood_read():
            return False
        missing = self._missing(self._aim())
        if not missing:
            return False
        if not self.bot.can_afford(U.PYLON):
            self.bot.macro.saving_for = U.PYLON
            return True
        return await self._order(missing[0])

    async def _order(self, pylon: Pos) -> bool:
        bot, spot = self.bot, Point2(pylon)
        if not await bot.can_place_single(U.PYLON, spot):
            self._failures += 1
            return False
        worker = bot.economy.pick_worker(spot)
        if worker is None:
            return False
        worker.build(U.PYLON, spot)
        if not self._ordered:
            bot.early.narrow(self.plan.narrow)
        self._ordered[pylon] = bot.time
        log.info("[%s] gate: pylon at %s", bot.time_formatted, spot.rounded)
        return True

    # ------------------------------------------------------------- opening --
    @property
    def shut(self) -> bool:
        """Its last pylon stands or is being built: nobody walks in or out."""
        return self.plan is not None and self.plan.shut is not None and self.stage() is self.plan.shut

    def outside(self) -> Units:
        """Our bases on the other side of it, also those still being built."""
        bot = self.bot
        return bot.townhalls.filter(lambda n: n.distance_to(bot.start_location) > 5 and n.distance_to(bot.natural) > 5
                                    and not self.inside(n.position))

    def cut_off(self) -> set[int]:
        """Those bases while it is shut: no new probes go there."""
        return {n.tag for n in self.outside()} if config.GATE_LET_OUT and self.shut else set()

    def _let_out(self) -> bool:
        """A base or an attack of ours needs the way out, and we beat what we know of with ease, whatever the scouting still reads.

        In a practice game nine zerglings that never came shut it at 4:53. Our third nexus stood outside, 20 probes waited behind the
        pylons from 5:20 to 7:45, and 3 of the 14 units of our first attack as well."""
        if not config.GATE_LET_OUT:
            return False
        return self.bot.time - self.asked_at < 2 or self.bot.army.rush.ahead and bool(self.outside())

    def open_up(self, threats: Units, lookouts: bool) -> None:
        """The pylon in the gap goes as soon as the flood is over: nobody gets out past it. The others once we have supply to
        spare, because big armies walk through here later. A few units shoot them down, or probes if none is near.

        lookouts: the army can spare a few units. For the pylon in the gap it always can."""
        bot, army = self.bot, self.bot.army
        spots = (self.plan.shut or self.plan.narrow).pylons[::-1] if self.plan and self._ordered else []
        standing = [p for spot in spots for p in bot.structures(U.PYLON).closer_than(1.0, Point2(spot))]
        narrow = [] if not standing else [p for p in standing if any(p.distance_to(Point2(q)) < 1 for q in self.plan.narrow.pylons)]
        supply = 8 * len(narrow)
        spare = bot.supply_left >= supply + config.GATE_SPARE_SUPPLY or bot.macro.supply_made() - supply >= 200
        shut = len(standing) > len(narrow)
        over = ((not army.rush.flood_read() or shut and self._let_out())
                and not self.holding and bot.time - self._held_at > config.GATE_OVER)
        calm = lookouts and not threats
        if shut and config.GATE_LET_OUT:
            calm = not threats.closer_than(config.GATE_CLEAR, standing[0])      # a raid at a base outside: all the more
        go = calm and standing and over and (
            shut or bot.time > config.GATE_FIGHT_UNTIL and spare and (bot.minerals >= config.GATE_SPARE_MINERALS or self._crew))
        if not go:
            self._dismiss()
            return
        crew = army.units().filter(lambda u: u.tag in self._crew and army.detached.get(u.tag) == ROLE)
        if not crew:
            near = army.units().tags_not_in(set(army.detached)).closer_than(config.GATE_CREW_FROM, standing[0])
            near = near.filter(lambda u: u.can_attack_ground)
            if near.amount < (1 if shut else config.GATE_CREW):
                if shut and config.GATE_LET_OUT:
                    self._dig(standing[0])
                return
            crew = near.closest_n_units(standing[0], config.GATE_CREW)
            self._dismiss()
            self._crew = crew.tags
            army.detached.update((tag, ROLE) for tag in self._crew)
            log.info("[%s] gate: %d units open it", bot.time_formatted, crew.amount)
        for u in crew:
            if u.order_target != standing[0].tag:
                u.attack(standing[0])

    def _dig(self, pylon: Unit) -> None:
        """Every unit is out: probes take the pylon down, twelve of them in 9 seconds."""
        bot = self.bot
        crew = bot.workers.tags_in(self._diggers)
        if crew.amount < config.GATE_DIGGERS / 2:
            free = bot.army.rush.free_probes().tags_not_in(self._diggers).closer_than(config.GATE_CREW_FROM, pylon)
            free = free.filter(lambda w: not w.is_carrying_resource and self.inside(w.position))
            if not free:
                return
            crew += free.closest_n_units(pylon, config.GATE_DIGGERS - crew.amount)
            self._diggers = crew.tags
            bot.reserved_workers |= self._diggers
            log.info("[%s] gate: %d probes open it", bot.time_formatted, crew.amount)
        for w in crew:
            if w.order_target != pylon.tag:
                w.attack(pylon)

    def _dismiss(self) -> None:
        """Whoever opened it goes back to the army or the minerals."""
        detached = self.bot.army.detached
        for tag in self._crew:
            if detached.get(tag) == ROLE:
                del detached[tag]
        self.bot.reserved_workers -= self._diggers
        self._crew, self._diggers = set(), set()

    # ------------------------------------------------------------- holding --
    def _wall_stands(self) -> bool:
        """The gateway and the pylon between which the gate goes up."""
        wall = self.bot.wall
        parts = [*wall.buildings, *([] if wall.pylon is None else [wall.pylon])]
        return all(self.bot.structures.closer_than(1.0, Point2(p)) for p in parts)

    def stage(self) -> Stage | None:
        """What stands of it now."""
        if self.plan is None or not self._ordered or not self._wall_stands():
            return None
        pylons = self.bot.structures(U.PYLON)
        for stage in (self.plan.shut, self.plan.narrow):
            if stage is not None and all(pylons.closer_than(1.0, Point2(p)) for p in stage.pylons):
                return stage
        return None

    def inside(self, p: Point2) -> bool:
        return bool((self.stage() or self.plan.narrow).ours[int(p.y), int(p.x)])

    def fight(self, army: Units, threats: Units) -> bool:
        """Hold what is left of the entrance while the zerglings are outside, and wait there for them. True if the army has
        its orders."""
        was, self.holding = self.holding, False
        stage, rush = self.stage(), self.bot.army.rush
        if stage is None or self.bot.time > config.GATE_FIGHT_UNTIL:
            return False
        ground = threats.filter(lambda e: not e.is_flying)
        # Waiting there only once the last pylon is placed: who stands in the gap would block it.
        if not (rush._melee(threats) if ground
                else rush.flood_read() and not threats and stage is self._aim() and not self._let_out()):
            return False
        got_in = ground.filter(lambda e: bool(stage.ours[int(e.position.y), int(e.position.x)]))
        middle = Point2(self.plan.narrow.middle)
        here = army.closer_than(config.GATE_REACH, middle)
        if here.amount < sum(needed(w) for w in stage.ways) or got_in.amount > (config.GATE_LEAKS if was else 1):
            if was:
                log.info("[%s] gate lost: %d inside, %d units", self.bot.time_formatted, got_in.amount, here.amount)
                rush.striking = rush.striking or self.called     # the probes are here already: no gathering first
            self._called_at = -99.0
            return False
        if not was:
            log.info("[%s] gate: %d units hold it against %d, %.1f open", self.bot.time_formatted, here.amount, ground.amount,
                     stage.width)
        self.holding = True
        if ground:
            self._held_at = self.bot.time
        fields = self._fields(here, ground, stage)
        men = {} if fields else self._man(here, stage, ground)
        for spot, u in men.items():
            self._plug(u, spot, ground)
        busy = {u.tag for u in men.values()} | ({self._caster} if self.bot.time - self._field_at < config.GATE_FIELD_CAST else set())
        rest = army.tags_not_in(busy).sorted(lambda u: (u.type_id == U.SENTRY, u.type_id != U.ZEALOT, u.distance_to(middle)))
        free = self._places(middle, stage, fields)[:rest.amount + 2]
        for u in rest:
            slot = min(free, key=u.distance_to) if free else middle
            if free:
                free.remove(slot)
            self._behind(u, slot, ground, got_in)
        if config.GATE_PROBES:
            self._probes(men, ground, got_in, middle, stage, fields)
        return True

    # -------------------------------------------------------- force fields --
    def saves_energy(self) -> bool:
        """The sentries' energy is for Force Fields: no hallucinations now."""
        return (config.GATE_FIELDS and self.plan is not None and self.bot.time < config.GATE_FIGHT_UNTIL
                and self.bot.army.rush.flood_read())

    def wants_sentry(self, sentries: float) -> bool:
        """Each comes with the energy for one Force Field. They cost the gas that lies unused in a flood, and shoot over the wall."""
        return self.saves_energy() and bool(self._ordered) and sentries < config.GATE_SENTRIES

    def _fields(self, here: Units, ground: Units, stage: Stage) -> bool:
        """What is still open is closed by one Force Field at a time, 11 seconds each. True while one is up or can be cast at once:
        nobody has to stand in the gap, and it would push him out."""
        if not config.GATE_FIELDS or not stage.ways:
            return False
        now = self.bot.time
        spot = Point2.center([Point2(p) for p in ends(max(stage.ways, key=len))])
        casters = here.of_type(U.SENTRY).filter(lambda s: s.energy >= config.FORCE_FIELD_ENERGY)
        up = any(e.id == "FORCEFIELD" and any(p.distance_to(spot) < 1.0 for p in e.positions) for e in self.bot.state.effects)
        left = config.FORCE_FIELD_SECONDS - (now - self._field_at) if up else 0.0
        near = ground.closer_than(config.GATE_FIELD_NEAR, spot).amount
        many = near >= max(config.GATE_FIELD_FROM, config.GATE_FIELD_SHARE * here.amount)
        if casters and many and left < 0.4 and now - self._field_at > config.GATE_FIELD_CAST:
            caster = casters.closest_to(spot)
            caster(AbilityId.FORCEFIELD_FORCEFIELD, spot)
            self._field_at, self._caster = now, caster.tag
            log.info("[%s] gate: force field against %d, %d more sentries have the energy", self.bot.time_formatted, near,
                     casters.amount - 1)
            return True
        return bool(casters) or left > config.GATE_FIELD_OVER or now - self._field_at < config.GATE_FIELD_CAST

    @property
    def called(self) -> bool:
        return self.bot.time - self._called_at < config.GATE_CALL_SECONDS

    def _probes(self, men: dict[Point2, Unit], ground: Units, got_in: Units, middle: Point2, stage: Stage, fields: bool) -> None:
        """Before the last zealot in the gap falls, probes come and stand behind it. They kill what gets in, take the empty places
        in the gap, and are there when it breaks. Called only then, they came 5 s too late: every unit was dead."""
        bot, army = self.bot, self.bot.army
        members = army.worker_defenders
        plug = [*men.values()] or [p for p in bot.structures(U.PYLON) if p.distance_to(Point2(stage.pylons[-1])) < 1]
        strong = 1.0 if fields else sum(u.health + u.shield for u in plug) / sum(u.health_max + u.shield_max for u in plug)
        if ground.closer_than(8, middle).amount >= config.GATE_CALL_FROM and (strong < config.GATE_CALL_BELOW or got_in.amount >= 2):
            self._called_at = bot.time
        if not self.called:
            return
        free = army.rush.free_probes().closer_than(config.GATE_PROBES_FROM, middle)
        joining = free.tags_not_in(members).sorted_by_distance_to(middle)[:max(0, config.GATE_PROBES - free.tags_in(members).amount)]
        members |= {w.tag for w in joining}
        bot.reserved_workers |= {w.tag for w in joining}
        crew = bot.workers.tags_in(members)
        if got_in:
            army.probe_fight.attack(crew, got_in)
            return
        wait = middle.towards(bot.natural, config.GATE_PROBES_WAIT)
        for w in crew:
            if w.distance_to(wait) > 1.5:
                w.move(wait)

    def _man(self, here: Units, stage: Stage, ground: Units) -> dict[Point2, Unit]:
        """Who stands in the gaps: every gap gets as many as it takes, then more zealots side by side. A stalker close by
        rather than a zealot that comes too late: once 26 zerglings walked in past three stalkers."""
        zealots = here.of_type(U.ZEALOT)
        counts = [needed(w) for w in stage.ways]
        for i, way in enumerate(stage.ways):
            room = max(1, int(_dist(*ends(way)) + 0.1))
            counts[i] += max(0, min(room - counts[i], zealots.amount - sum(counts)))
        spots = [Point2(p) for way, n in zip(stage.ways, counts) for p in plugs(way, n)]
        out: dict[Point2, Unit] = {}
        for spot in spots:
            u = here.find_by_tag(self._plugs.get(tuple(spot), 0))
            if u is not None and (u.type_id == U.ZEALOT or ground.closer_than(config.GATE_HURRY, spot)):
                out[spot] = u
        for spot in spots:
            if spot in out:
                continue
            free = here.tags_not_in({u.tag for u in out.values()})
            if free:
                hurry = bool(ground.closer_than(config.GATE_HURRY, spot))
                price = {U.ZEALOT: 0.0, U.STALKER: 4.0 if hurry else 20.0}
                out[spot] = min(free, key=lambda u: price.get(u.type_id, 30.0) + u.distance_to(spot))
        self._plugs = {tuple(spot): u.tag for spot, u in out.items()}
        return out

    def _places(self, middle: Point2, stage: Stage, fields: bool) -> list[Point2]:
        """Places for the others, the closest to the gap first: a stalker 5 cells behind it reaches nobody outside."""
        slots = self._slots.get((len(stage.pylons), fields))
        if slots is None:
            taken = [Point2(p) for way in stage.ways for p in plugs(way, max(needed(way), int(_dist(*ends(way)) + 0.1)))]
            clear = [Point2((x + 0.5, y + 0.5)) for x, y in stage.cells] if fields else []
            x0, y0 = int(middle.x), int(middle.y)
            cells = [Point2((x + 0.5, y + 0.5)) for x in range(x0 - 9, x0 + 10) for y in range(y0 - 9, y0 + 10)
                     if stage.ours[y, x] and self.bot.in_pathing_grid(Point2((x + 0.5, y + 0.5)))]
            slots = []
            for c in sorted(cells, key=middle.distance_to):
                if (all(c.distance_to(t) >= config.GATE_SPACING for t in taken)
                        and all(c.distance_to(t) >= config.GATE_FIELD_KEEP for t in clear)):
                    taken.append(c)
                    slots.append(c)
            self._slots[(len(stage.pylons), fields)] = slots
        return list(slots)

    def _plug(self, u: Unit, spot: Point2, ground: Units) -> None:
        if u.distance_to(spot) <= config.GATE_IN_PLACE:
            if not (u.orders and u.orders[0].ability.exact_id == AbilityId.HOLDPOSITION_HOLD):
                u.hold_position()
            return
        biting = ground.closer_than(1.6, u)
        if biting and u.distance_to(spot) > 1.2:
            u.attack(biting.closest_to(u))
        else:
            u.move(spot)

    def _behind(self, u: Unit, slot: Point2, ground: Units, got_in: Units) -> None:
        targets = got_in if u.type_id == U.ZEALOT else ground.filter(lambda e: u.target_in_range(e))
        if targets:
            if u.weapon_cooldown <= 2 or u.type_id == U.ZEALOT:
                u.attack(min(targets, key=lambda e: (e.tag not in got_in.tags, e.health + e.shield, e.distance_to(u))))
        elif u.distance_to(slot) > 0.8:
            u.move(slot)


__all__ = ["Gate", "GatePlan", "Stage", "ends", "needed", "plan_gate", "plugs"]
