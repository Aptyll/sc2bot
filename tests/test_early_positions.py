"""Early positions on real map grids (tests/data/walls), plus the rules for the mineral line guard."""

import math
from pathlib import Path
from types import SimpleNamespace

import numpy as np
import pytest
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import config
from bot.early_positions import (
    DEPTHS,
    EarlyPositions,
    arc_slots,
    cliff_entry,
    ground_distance,
    guard_spot,
    guards_wanted,
    inside_choke,
)
from bot.wall import bfs, plan_gateway

DATA = sorted((Path(__file__).parent / "data" / "walls").glob("*.npz"))
# Where a real reaper, sent from the enemy start to our mineral line, entered our main (4.10 client).
# Site Delta is left out: there the reaper came over the natural's cliff 15 cells from our guess.
REAPER_ENTRY = {
    "PersephoneAIE-37x145": (49.9, 124.4), "MagannathaAIE-141x38": (130.1, 51.1),
    "PylonAIE-72x171": (87.7, 153.4), "UltraloveAIE-42x46": (56.4, 62.3),
}


def load(path):
    d = np.load(path)
    walk = d["walk"].copy()
    enemy = tuple(d["enemy"])
    walk[int(enemy[1]) - 3:int(enemy[1]) + 3, int(enemy[0]) - 3:int(enemy[0]) + 3] = True
    return d, walk, tuple(d["natural"]), tuple(d["main"]), enemy


def main_ramp(d, walk, main, natural):
    """Sloped (unbuildable) cells on the way from the main to the natural."""
    dm, dn = bfs(walk, [(int(main[0]), int(main[1]))]), bfs(walk, [(int(natural[0]), int(natural[1]))])
    shortest = ground_distance(dm, natural)
    ys, xs = np.nonzero(walk & ~d["place"] & (dm > 8) & (dn > 8) & (dm + dn <= shortest + 6))
    return list(zip(xs.tolist(), ys.tolist()))


@pytest.mark.parametrize("path", DATA, ids=lambda p: p.stem)
def test_army_stands_behind_the_opening(path):
    d, walk, natural, main, enemy = load(path)
    blocked = {(int(x), int(y)) for x, y in d["blocked"]}
    plan = plan_gateway(walk, d["place"], natural, main, enemy, blocked=blocked)
    opening = plan.gap or plan.line
    middle = (sum(x for x, _ in opening) / len(opening) + 0.5, sum(y for _, y in opening) / len(opening) + 0.5)
    depth = inside_choke(walk, natural, plan.line, opening)
    rows = arc_slots(depth, middle, [(2, DEPTHS["front"]), (4, DEPTHS["mid"]), (2, DEPTHS["back"])], 1.7)
    assert [len(r) for r in rows] == [2, 4, 2]
    spots = [p for r in rows for p in r]
    for i, p in enumerate(spots):
        assert walk[int(p.y), int(p.x)]
        assert (int(p.x), int(p.y)) not in plan.line
        assert math.dist(p, middle) < 13
        assert all(math.dist(p, q) >= 1.7 for q in spots[:i])
    # Zealots nearer the opening than sentries.
    assert np.mean([math.dist(p, middle) for p in rows[0]]) < np.mean([math.dist(p, middle) for p in rows[2]])


@pytest.mark.parametrize("name", ["TorchesAIE-124x159", "PersephoneAIE-37x145"])
def test_front_base_is_the_natural_where_the_main_is_closer_in_a_straight_line(name):
    _, walk, natural, main, enemy = load(next(p for p in DATA if p.stem == name))
    assert math.dist(main, enemy) < math.dist(natural, enemy)
    dist = bfs(walk, [(int(enemy[0]), int(enemy[1]))])
    assert ground_distance(dist, natural) < ground_distance(dist, main)


@pytest.mark.parametrize("name", sorted(REAPER_ENTRY))
def test_cliff_entry_matches_a_real_reaper(name):
    d, walk, natural, main, enemy = load(next(p for p in DATA if p.stem == name))
    entry = cliff_entry(walk, main, enemy, main_ramp(d, walk, main, natural), main)
    assert entry is not None
    assert math.dist(entry, REAPER_ENTRY[name]) < 6


def test_guard_covers_the_mineral_line_without_blocking_it():
    walk = np.ones((60, 60), dtype=bool)
    nexus = (30.5, 30.5)
    minerals = [(23.0, 26.5), (23.0, 28.5), (23.0, 31.5), (24.0, 34.5), (26.0, 36.5), (28.0, 37.5), (31.0, 37.5), (33.0, 37.5)]
    for x, y in minerals:
        walk[int(y), int(x) - 1:int(x) + 1] = False
    north, south = guard_spot(walk, nexus, minerals, [], (30, 58)), guard_spot(walk, nexus, minerals, [], (30, 2))
    for spot in (north, south):
        assert max(math.dist(spot, m) for m in minerals) < 12
    assert north.y > south.y  # on the side the attacker comes from


class Units(list):
    amount = property(len)

    def filter(self, keep):
        return Units(u for u in self if keep(u))

    def of_type(self, kind):
        return self.filter(lambda u: u.type_id == kind)

    def tags_in(self, tags):
        return self.filter(lambda u: u.tag in tags)

    def tags_not_in(self, tags):
        return self.filter(lambda u: u.tag not in tags)

    @property
    def tags(self):
        return {u.tag for u in self}

    def closest_to(self, p):
        return min(self, key=lambda u: u.distance_to(p))

    def closest_distance_to(self, p):
        return min(u.distance_to(p) for u in self)

    def __getitem__(self, i):
        return Units(super().__getitem__(i)) if isinstance(i, slice) else super().__getitem__(i)


class Unit:
    def __init__(self, tag, kind, x, visible=True):
        self.tag, self.type_id, self.position = tag, kind, Point2((x, 0))
        self.is_flying, self.can_be_attacked, self.shoots, self.sent_to = kind == U.BANSHEE, visible, None, None

    def distance_to(self, other):
        return self.position.distance_to(getattr(other, "position", other))

    def move(self, spot):
        self.sent_to = spot


def raid(banshee, stalkers, air=True):
    """Who shoots a Banshee that has come to our mineral line at x=0, guarded from x=5."""
    army = SimpleNamespace(units=lambda: stalkers, detached={}, value=lambda units: 175 * len(units),
                           rush=SimpleNamespace(all_hands=False),
                           guard_attack=lambda u, enemies: setattr(u, "shoots", {e.tag for e in enemies}))
    bot = SimpleNamespace(army=army, start_location=Point2((0, 0)), time=305.0,
                          scouting=SimpleNamespace(read=SimpleNamespace(has=lambda signal: air), incoming_army=lambda: None,
                                                   snapshot=lambda: SimpleNamespace(race="Terran")))
    early = EarlyPositions(bot)
    early.spot = Point2((5, 0))
    early.leave_to_guards(Units())                 # quiet: the two closest take up their post
    left = early.leave_to_guards(Units([banshee]) if banshee else Units())
    return early, army, left


def test_the_guard_joins_the_army_when_a_push_is_on_its_way():
    """It is a long walk from the main to the third base."""
    for air, on_guard in ((False, 0), (True, 2)):        # with Banshees about somebody has to stay
        early, army, _ = raid(None, Units([Unit(i, U.STALKER, 4 * i) for i in range(1, 9)]), air)
        assert army.detached
        early.bot.scouting.incoming_army = lambda: SimpleNamespace(value=config.GUARD_JOINS_VALUE + 1)
        early.leave_to_guards(Units())
        assert len(army.detached) == on_guard


def test_stalkers_next_to_a_banshee_keep_shooting_it_at_our_main():
    # yenniku, 5:06: four of them turned around when it became the guards' business, and it killed 28 probes.
    stalkers = Units([Unit(1, U.STALKER, 4), Unit(2, U.STALKER, 6)] + [Unit(i, U.STALKER, 24) for i in (3, 4)]
                     + [Unit(i, U.STALKER, 60) for i in (5, 6, 7)])
    early, army, left = raid(Unit(99, U.BANSHEE, 15), stalkers)
    assert left == [] and early.guards == {1, 2}
    assert {u.tag for u in stalkers if u.shoots} == {1, 2, 3, 4}
    assert set(army.detached) == {1, 2, 3, 4}
    early.leave_to_guards(Units())                 # it is gone: only the guards stay behind
    assert set(army.detached) == {1, 2}


def test_nobody_leaves_the_army_for_a_banshee_they_cannot_shoot():
    stalkers = Units([Unit(1, U.STALKER, 4), Unit(2, U.STALKER, 6)] + [Unit(i, U.STALKER, 24) for i in (3, 4, 5, 6)])
    _, army, _ = raid(Unit(99, U.BANSHEE, 15, visible=False), stalkers)
    assert set(army.detached) == {1, 2}


def test_guards_wanted():
    assert guards_wanted("Terran", 150, 1, air=False) == 1      # reapers, from the first stalker
    assert guards_wanted("Unknown", 150, 1, air=False) == 1     # Random: could be Terran
    assert guards_wanted("Zerg", 240, 4, air=False) == 0
    assert guards_wanted("Zerg", 240, 4, air=True) == 1
    assert guards_wanted("Protoss", 180, 2, air=False) == 0
    assert guards_wanted("Protoss", 210, 2, air=False) == 1     # proxied oracle
    assert guards_wanted("Terran", 300, 7, air=True) == 2
    assert guards_wanted("Terran", 600, 9, air=True) == 0       # phoenixes and the army take over
