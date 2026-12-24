import math

import numpy as np

from bot.rovers import escape, pick_waypoint, waypoints
from bot.split import Ground, divide, gathered, local_answer, match_posts, outer_bases

OURS, ENEMY = (5, 5), (75, 75)


def open_ground():
    return Ground(np.ones((80, 80), dtype=bool), OURS, ENEMY)


def test_outer_bases_skips_a_base_hidden_behind_the_front():
    # (30, 30) is behind (40, 40) on the way to the enemy; (15, 50) has its own road.
    bases = [(5, 5), (30, 30), (40, 40), (15, 50)]
    assert outer_bases(bases, open_ground(), 12) == [2, 3]


def test_outer_bases_uses_walking_distance_not_air_distance():
    walk = np.ones((80, 80), dtype=bool)
    walk[60, 0:70] = False                 # a cliff: (10, 58) is near the enemy side by air only
    g = Ground(walk, OURS, (10, 75))
    assert outer_bases([(10, 55), (68, 50)], g, 12)[0] == 1


def test_outer_bases_with_everything_in_one_line_still_gives_two():
    assert outer_bases([(5, 5), (20, 20), (40, 40)], open_ground(), 12) == [2, 1]
    assert outer_bases([(5, 5)], open_ground(), 12) == [0]


def test_the_walk_to_the_enemy_is_searched_once_per_start():
    walk = np.ones((80, 80), dtype=bool)
    walk[40, 0:60] = False
    g = Ground(walk, OURS, ENEMY)
    searches = []
    search = g._path_to_enemy
    g._path_to_enemy = lambda start: (searches.append(start), search(start))[1]
    first = g.path_to_enemy((10.2, 12.7))
    assert first == search((10.2, 12.7)) and math.dist(first[-1], ENEMY) < 1.5
    first.clear()       # whoever changes their copy changes nobody else's
    assert g.path_to_enemy((10.9, 12.1)) == search((10.2, 12.7))
    assert len(searches) == 1
    g.path_to_enemy((30, 12))
    assert len(searches) == 2


def test_divide_halves_every_type_and_keeps_units_where_they_are():
    posts = [(0, 0), (50, 0)]
    units = [(i, "STALKER", (i, 0)) for i in range(20)] + [(100 + i, "ZEALOT", (0, i)) for i in range(5)]
    first = divide(units, posts, {})
    ones = sum(first.values())
    assert ones in (12, 13)
    assert sum(first[i] for i in range(20)) == 10
    assert divide(units, posts, first) == first
    # Losing a few on one side does not shuffle everyone.
    alive = [u for u in units if u[0] not in [t for t, g in first.items() if g == 0][:4]]
    after = divide(alive, posts, first)
    assert sum(after[t] != first[t] for t in after) <= 2


def test_divide_spreads_single_units_of_many_types():
    posts = [(0, 0), (50, 0)]
    units = [(i, kind, (0, 0)) for i, kind in enumerate(["COLOSSUS", "IMMORTAL", "SENTRY", "ZEALOT"])]
    assert sum(divide(units, posts, {}).values()) == 2


def test_posts_swap_when_that_is_less_walking():
    assert match_posts([(0, 0), (50, 0)], [(49, 0), (1, 0)])
    assert not match_posts([(0, 0), (50, 0)], [(1, 0), (60, 0)])


def test_local_answer_needs_a_clear_win_to_start():
    assert local_answer([2.0, None], False, 1.5, 1.1)
    assert not local_answer([1.3, None], False, 1.5, 1.1)
    assert local_answer([1.3, None], True, 1.5, 1.1)
    assert not local_answer([2.0, 0.9], True, 1.5, 1.1)


def test_waypoints_are_in_the_middle_and_on_both_sides():
    pts = [(x, y) for x in range(4, 80, 8) for y in range(4, 80, 8)]
    left, right = waypoints(pts, open_ground(), OURS, ENEMY, 0.35, 0.62)
    assert left and right
    assert all(y > x for x, y in left) and all(y <= x for x, y in right)
    assert all(math.dist(p, OURS) > 20 and math.dist(p, ENEMY) > 20 for p in left + right)


def test_pick_waypoint_prefers_unseen_and_avoids_danger():
    opts = [(10, 0), (30, 0), (12, 5)]
    seen = {(10, 0): 100.0, (30, 0): 0.0, (12, 5): 0.0}
    assert pick_waypoint((8, 0), opts, seen, 101.0, []) == (12, 5)
    assert pick_waypoint((8, 0), opts, seen, 101.0, [((12, 5), 3)]) == (30, 0)
    assert pick_waypoint((8, 0), opts, seen, 101.0, [((20, 0), 50)]) is None


def test_escape_goes_away_from_the_enemy_and_homewards():
    p = escape((40, 40), [((44, 44), 6)], open_ground(), 8, lambda q: True)
    assert math.dist(p, (44, 44)) > 12
    # Not into a wall, even if that is the best direction.
    q = escape((40, 40), [((44, 44), 6)], open_ground(), 8, lambda q: q[0] > 38)
    assert q[0] > 38


def test_gathered_needs_nearly_everyone():
    here = [(50.0, 50.0)] * 17
    assert gathered(here + [(90.0, 90.0)] * 3, (50, 50), 12, 0.85)
    assert not gathered(here + [(90.0, 90.0)] * 4, (50, 50), 12, 0.85)
    assert gathered([], (50, 50), 12, 0.85)
