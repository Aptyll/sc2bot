"""Early positions on real map grids (tests/data/walls), plus the rules for the mineral line guard."""

import math
from pathlib import Path

import numpy as np
import pytest

from bot.early_positions import DEPTHS, arc_slots, cliff_entry, ground_distance, guard_spot, guards_wanted, inside_choke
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


def test_guards_wanted():
    assert guards_wanted("Terran", 150, 1, air=False) == 1      # reapers, from the first stalker
    assert guards_wanted("Unknown", 150, 1, air=False) == 1     # Random: could be Terran
    assert guards_wanted("Zerg", 240, 4, air=False) == 0
    assert guards_wanted("Zerg", 240, 4, air=True) == 1
    assert guards_wanted("Protoss", 180, 2, air=False) == 0
    assert guards_wanted("Protoss", 210, 2, air=False) == 1     # proxied oracle
    assert guards_wanted("Terran", 300, 7, air=True) == 2
    assert guards_wanted("Terran", 600, 9, air=True) == 0       # phoenixes and the army take over
