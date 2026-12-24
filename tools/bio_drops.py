"""Drops for the practice Terran of bio_lab.py: `--drops 345`.

From that second on two Medivacs at a time take 16 supply of infantry, fly along the edge of the map, boost, and land in the mineral
line with the fewest of our units around, as a scan would show it. They shoot probes first as long as hardly anybody defends. When
more comes than they can beat, everybody gets back on board, and they land at the next base, at up to three. A drop that sees
defenders before it lands goes somewhere else. The army at home does its push all the same.

Every landing is a PERSON line: how long we had seen the Medivacs by then, how many of our units stood there, how many of our probes
had died by then, and how much of the drop is alive.
"""

from __future__ import annotations

from sc2.ids.ability_id import AbilityId as A
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

INFANTRY = {U.MARINE, U.MARAUDER}
LOAD = 16                  # supply in one drop
PAUSE = 50.0               # seconds from one drop to the next
SECOND_FROM = 430.0        # one drop at a time before this second, two after it
STAY = 28.0                # seconds on the ground at most
IGNORED = (U.OBSERVER, U.PROBE, U.INTERCEPTOR)


class OurSide:
    """What a person could know about us, and what the notes need. bio_lab.py fills it in every step."""
    halls: list[Point2] = []
    army: list[tuple[Point2, float]] = []
    probes: list[Point2] = []
    dead_probes = 0
    sight: dict[int, tuple[float, float]] = {}       # Medivac -> (we see it since, until)

    @classmethod
    def look(cls, now: float, medivacs) -> None:
        for m in medivacs:
            first, last = cls.sight.get(m.tag, (now, -99.0))
            cls.sight[m.tag] = first if now - last < 3 else now, now

    @classmethod
    def near(cls, where: Point2, radius: float) -> float:
        return sum(worth for p, worth in cls.army if p.distance_to(where) < radius)

    @classmethod
    def probes_at(cls, base: Point2) -> int:
        return sum(p.distance_to(base) < 10 for p in cls.probes)

    @classmethod
    def warned(cls, tags: set[int], now: float) -> float:
        return max((now - cls.sight[t][0] for t in tags if t in cls.sight and now - cls.sight[t][1] < 1), default=0.0)


class Squad:
    def __init__(self, number: int, medivacs, infantry, now: float, value: float) -> None:
        self.id, self.medivacs, self.infantry = number, {m.tag for m in medivacs}, {u.tag for u in infantry}
        self.doing, self.since, self.value = "load", now, value
        self.base = self.goal = Point2((0, 0))
        self.path: list[Point2] = []
        self.been: list[Point2] = []
        self.boosted = False


class Dropper:
    """A part of the opponent in bio_lab.py. It needs `worth(type)`, `front()`, `shoot(unit, enemies)` and `note()` of that one."""
    first_drop: float | None = None

    def ready_to_drop(self) -> None:
        self.squads: list[Squad] = []
        self.next_drop, self.sent = self.first_drop, 0

    def dropping(self) -> set[int]:
        """The tags the army has to do without."""
        return set().union(*(q.medivacs | q.infantry for q in self.squads))

    def drops(self, army, iteration: int) -> None:
        now = self.time
        if self.next_drop is not None and now >= self.next_drop and len(self.squads) < (1 if now < SECOND_FROM else 2):
            self.new_squad(army, now)
        for q in list(self.squads):
            self.steer(q, iteration, now)

    def tell(self, q: Squad, what: str, **more) -> None:
        medivacs = self.units.tags_in(q.medivacs)
        alive = self.units.tags_in(q.infantry).amount + sum(len(m.passengers_tags) for m in medivacs)
        self.note("drop " + what, id=q.id, infantry=alive, medivacs=medivacs.amount, dead_probes=OurSide.dead_probes, **more)

    def new_squad(self, army, now: float) -> None:
        fit = army.filter(lambda u: u.health_percentage > 0.7 and u.distance_to(self.front()) < 25)
        medivacs, infantry, room = fit.of_type(U.MEDIVAC).take(2), [], LOAD
        for u in sorted(fit.of_type(INFANTRY), key=lambda u: u.type_id != U.MARINE):
            if (size := self.calculate_supply_cost(u.type_id)) <= room:
                infantry.append(u)
                room -= size
        if len(medivacs) < 2 or room > 2:
            return
        q = Squad(self.sent + 1, medivacs, infantry, now, sum(self.worth(u.type_id) for u in infantry))
        if self.choose_base(q):
            self.sent, self.next_drop = self.sent + 1, now + PAUSE
            self.squads.append(q)

    def choose_base(self, q: Squad) -> bool:
        """The mineral line with the fewest of our units near it, where no other drop is and this one has not been."""
        taken = [o.base for o in self.squads if o is not q] + q.been
        free = [b for b in OurSide.halls if all(b.distance_to(o) > 4 for o in taken)]
        if not free:
            return False
        q.base = min(free, key=lambda b: OurSide.near(b, 14))
        minerals = self.mineral_field.closer_than(10, q.base)
        q.goal = q.base.towards(minerals.center, 4.5) if minerals else q.base
        q.been.append(q.base)
        q.boosted = False
        return True

    def along_the_edge(self, start: Point2, goal: Point2) -> list[Point2]:
        area = self.game_info.playable_area
        x0, y0, w, h = area.x + 2, area.y + 2, area.width - 4, area.height - 4
        around = 2 * (w + h)

        def at(d: float) -> Point2:
            d %= around
            if d < w:
                return Point2((x0 + d, y0))
            if d < w + h:
                return Point2((x0 + w, y0 + d - w))
            if d < 2 * w + h:
                return Point2((x0 + 2 * w + h - d, y0 + h))
            return Point2((x0, y0 + around - d))

        a, b = (min(range(0, int(around), 3), key=lambda d: at(d).distance_to(p)) for p in (start, goal))
        way = (b - a + around / 2) % around - around / 2          # the shorter way round
        steps = max(1, int(abs(way) // 12))
        return [at(a + way * k / steps) for k in range(steps + 1)] + [goal]

    # ----------------------------------------------------------------- one drop --
    def steer(self, q: Squad, iteration: int, now: float) -> None:
        medivacs, out = self.units.tags_in(q.medivacs), self.units.tags_in(q.infantry)
        inside = set().union(*(m.passengers_tags for m in medivacs))
        if not medivacs:
            if not out:
                self.tell(q, "is dead")
                self.squads.remove(q)
                return
            self.raid(q, out, medivacs)          # no way home: they fight on
        elif q.doing == "load":
            if inside and (not out or now - q.since > 14):
                q.infantry &= inside
                self.set_off(q, medivacs, now)
            elif iteration % 6 == 0:
                self.load(out, medivacs)
        elif q.doing in ("fly", "home"):
            self.fly(q, medivacs, inside, iteration, now)
        elif q.doing == "ground":
            self.raid(q, out, medivacs)
            for m in medivacs:
                if m.passengers_tags and not m.orders and now - q.since < 7:
                    m(A.UNLOADALLAT_MEDIVAC, m.position)
            alive = sum(self.worth(u.type_id) for u in out) + 60 * len(inside)
            against = OurSide.near((out or medivacs).center, 13)
            bored = now - q.since > 9 and OurSide.probes_at(q.base) < 3 and against < 200
            if now - q.since > 1.5 and (against > 0.85 * alive or alive < 0.5 * q.value or bored or now - q.since > STAY):
                q.doing, q.since = "pick up", now
                self.tell(q, "picks up", against=round(against))
        elif not out or now - q.since > 4.5:
            q.infantry &= inside
            if len(inside) >= 8 and len(q.been) < 3 and min(m.health_percentage for m in medivacs) > 0.45 and self.choose_base(q):
                self.set_off(q, medivacs, now)
            else:
                self.go_home(q, medivacs)
        elif iteration % 2 == 0:
            self.load(out, medivacs)

    def set_off(self, q: Squad, medivacs, now: float) -> None:
        q.doing, q.since, q.path = "fly", now, self.along_the_edge(medivacs.center, q.goal)
        self.tell(q, "sets off", base=[round(q.base.x), round(q.base.y)])

    def go_home(self, q: Squad, medivacs) -> None:
        q.doing, q.path = "home", self.along_the_edge(medivacs.center, self.start_location)
        self.tell(q, "goes home")

    def fly(self, q: Squad, medivacs, inside: set[int], iteration: int, now: float) -> None:
        middle = medivacs.center
        while len(q.path) > 1 and middle.distance_to(q.path[0]) < 5:
            q.path.pop(0)
        if q.doing == "fly":
            left = middle.distance_to(q.goal)
            if left < 40 and not q.boosted:
                q.boosted = True
                for m in medivacs:
                    m(A.EFFECT_MEDIVACIGNITEAFTERBURNERS)
                return
            if left < 26 and OurSide.near(q.base, 12) > 0.8 * q.value:
                self.tell(q, "sees defenders", base=[round(q.base.x), round(q.base.y)])
                if len(q.been) < 3 and self.choose_base(q):
                    self.set_off(q, medivacs, now)
                else:
                    self.go_home(q, medivacs)
                return
        if len(q.path) == 1 and middle.distance_to(q.path[0]) < 3:
            for m in medivacs:
                m(A.UNLOADALLAT_MEDIVAC, m.position)
            if q.doing == "home":
                if not inside:
                    self.squads.remove(q)
                return
            q.doing, q.since = "ground", now
            self.tell(q, "lands", base=[round(q.base.x), round(q.base.y)], defenders=round(OurSide.near(q.base, 14)),
                      probes=OurSide.probes_at(q.base), warned=round(OurSide.warned(q.medivacs, now), 1))
        elif iteration % 3 == 0:
            for m in medivacs:
                m.move(q.path[0])

    def load(self, out, medivacs) -> None:
        room = {m.tag: m.cargo_max - m.cargo_used for m in medivacs}
        for u in out.sorted_by_distance_to(medivacs.center):
            size = self.calculate_supply_cost(u.type_id)
            if able := [m for m in medivacs if room[m.tag] >= size]:
                m = min(able, key=u.distance_to)
                room[m.tag] -= size
                u.smart(m)
        for m in medivacs:
            if out and room[m.tag] > 0 and m.distance_to(out.closest_to(m)) > 2:
                m.move(out.closest_to(m).position)

    def raid(self, q: Squad, out, medivacs) -> None:
        """Probes first as long as hardly anybody defends, else the defenders."""
        foes = self.enemy_units.filter(lambda e: e.can_be_attacked and not e.is_hallucination and e.type_id not in IGNORED)
        probes = self.enemy_units(U.PROBE)
        alone = not out or OurSide.near(out.center, 13) < 0.45 * q.value
        for u in out:
            close = foes.closer_than(13, u).filter(lambda e: u.type_id == U.MARINE or not e.is_flying)
            prey = probes.closer_than(16, u)
            if prey and (alone or not close):
                self.shoot(u, prey)
            elif close:
                self.shoot(u, close)
            else:
                u.attack(q.goal)
        for m in medivacs:
            if not m.passengers_tags:
                self.heal(m, out, None)
