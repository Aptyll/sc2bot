"""The probe scout's route planning and stepping, on real map grids."""
import math
from pathlib import Path

import numpy as np
import pytest

from bot.early_scout import LOOKS, TOURS, EarlyScout, Threat, along, danger, descend, hiding_worth, lanes, safe_step, tour
from bot.wall import bfs

GRIDS = sorted((Path(__file__).parent / "data" / "walls").glob("*.npz"))


def open_field(n=60):
    walk = np.ones((n, n), dtype=bool)
    walk[0], walk[-1], walk[:, 0], walk[:, -1] = False, False, False, False
    return walk


def test_there_are_grids():
    assert GRIDS


def test_lanes_cover_the_way_to_each_mineral_and_nothing_far_away():
    out = lanes((60, 60), (30, 30), [(37, 30), (30, 37)], width=2.5)
    assert out[30, 34] and out[34, 30]
    assert not out[30, 24] and not out[24, 30]


def test_tour_sees_the_asked_share_and_stays_on_the_allowed_ground():
    walk = open_field()
    walk[25:35, 25:35] = False
    ground = {(x, y) for x in range(10, 50) for y in range(10, 50)}
    stops = tour(walk, ground, (10, 10), share=0.9)
    seen = sum(any(math.dist(c, s) <= 8.0 for s in stops) for c in ground)
    assert seen >= 0.88 * len(ground)
    assert all(walk[int(s.y), int(s.x)] for s in stops)


def test_tour_goes_to_the_valuable_ground_first():
    walk = open_field()
    near = {(x, y): 0.15 for x in range(12, 22) for y in range(12, 22)}
    far = {(x, y): 1.0 for x in range(40, 50) for y in range(12, 22)}
    entry = (11, 16)
    assert tour(walk, set(near) | set(far), entry)[0].x < 25
    first = tour(walk, near | far, entry, least=2.5)[0]
    assert first.x > 35


def test_hidden_buildings_are_expected_on_the_way_to_us():
    assert hiding_worth(33, 13) > hiding_worth(40, 30) > hiding_worth(40, 60) == hiding_worth(16, 5) == hiding_worth(50, 5)


def test_only_a_zerg_without_a_known_warren_gets_the_look_for_one():
    from types import SimpleNamespace

    from sc2.ids.unit_typeid import UnitTypeId as U

    def worth(race, *structures):
        scout = EarlyScout.__new__(EarlyScout)
        seen = SimpleNamespace(race=race, structures=set(structures), bases=2)
        scout.bot = SimpleNamespace(scouting=SimpleNamespace(snapshot=lambda: seen))
        return scout._worth_it("warren")

    assert worth("Zerg", U.SPAWNINGPOOL)
    assert not worth("Zerg", U.SPAWNINGPOOL, U.ROACHWARREN)
    assert not worth("Terran") and not worth("Protoss") and not worth("Unknown")


def test_looks_are_in_order():
    assert [t for t, _ in LOOKS] == sorted(t for t, _ in LOOKS)
    assert {kind for _, kind in LOOKS} == {"natural", *TOURS}


def test_tour_of_nothing_is_empty():
    assert tour(open_field(), set(), (5, 5)) == []


def test_descend_and_along_follow_a_shortest_path():
    walk = open_field()
    walk[1:50, 30] = False                      # a wall with a gap at the top
    dist = bfs(walk, [(50, 10)])
    path = descend(dist, (10, 10))
    assert path[0] == (10, 10) and path[-1] == (50, 10)
    assert all(walk[y, x] for x, y in path)
    points = along(path, [5, 20, 10_000])
    assert len(points) == 2                     # the third is further than the path goes


def test_safe_step_goes_to_the_goal_when_nothing_is_near():
    step = safe_step((10, 10), [], lambda p: math.dist(p, (40, 10)), lambda p: True)
    assert step.x > 12 and abs(step.y - 10) < 1


def test_safe_step_never_walks_deeper_into_reach():
    guard = Threat((16, 10), reach=6.0, margin=2.0, fighter=True)
    step = safe_step((10, 10), [guard], lambda p: math.dist(p, (40, 10)), lambda p: True)
    assert danger(tuple(step), [guard]) < danger((10, 10), [guard])


def test_safe_step_is_none_in_a_closed_cell():
    assert safe_step((10, 10), [], lambda p: 0.0, lambda p: False) is None


@pytest.mark.parametrize("path", GRIDS, ids=lambda p: p.stem)
def test_tour_works_on_real_maps(path):
    """From the natural side of each main: most of the ground seen, every stop reachable."""
    from bot.layout import main_ground

    data = np.load(path)
    keys = set(data.files)
    if not {"walk", "place"} <= keys:
        pytest.skip(f"no walk and place grid: {sorted(keys)}")
    walk, place = data["walk"].astype(bool), data["place"].astype(bool)
    x, y = (int(v) for v in path.stem.rsplit("-", 1)[1].split("x"))
    walk[y - 3:y + 3, x - 3:x + 3] = True
    ground = set(main_ground(place, (x + 0.5, y + 0.5)))
    entry = next(c for c in sorted(ground) if walk[c[1], c[0]])
    stops = tour(walk, ground, entry)
    from_entry = bfs(walk, [entry])
    assert stops and all(from_entry[int(s.y), int(s.x)] >= 0 for s in stops)
    seen = sum(any(math.dist(c, s) <= 8.0 for s in stops) for c in ground)
    assert seen >= 0.8 * len(ground)
