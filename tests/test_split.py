import math
from types import SimpleNamespace

import numpy as np
import pytest
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import config
from bot.posts import Posts
from bot.rovers import escape, pick_waypoint, waypoints
from bot.scouting import ComingArmy, Scouting, Sighting
from bot.split import Ground, divide, gathered, local_answer, match_posts, outer_bases, waiting_place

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


def test_everyone_waits_where_both_posts_are_equally_in_reach():
    # Marines walk 60 cells in 19 s. The other half needs 17 s for the 68 cells between the posts, and 6 s to spare.
    assert waiting_place([90, 120], 3.15, 0, 68, 6) is None
    assert waiting_place([90, 90], 3.15, 10, 68, 6) == 34           # seen 10 s ago: they may have walked 30 cells since
    assert waiting_place([20, 80], 3.15, 0, 68, 6) == 0             # they go to the first post
    assert waiting_place([80, 20], 3.15, 0, 68, 6) == 68
    assert waiting_place([40, 41], 3.15, 0, 37, 6) == pytest.approx(18, abs=1)      # a push that can still go either way
    x = waiting_place([40, 60], 3.15, 0, 68, 6)
    assert 40 / 3.15 - x / 4 == pytest.approx(60 / 3.15 - (68 - x) / 4)     # the same time left to both
    assert waiting_place([60, 90], 3.15, 0, 20, 6) is None          # posts side by side: both halves are always there in time
    assert waiting_place([math.inf, math.inf], 3.15, 0, 68, 6) is None


def _posts(their_army, seen_at, at_home=False, our_value=7000.0, now=500.0):
    """Two posts 60 cells apart on open ground, and what the scouts know about their army: (place, value)."""
    posts = Posts.__new__(Posts)
    posts._ground, posts._way_key = open_ground(), None
    posts.exposed, posts._watched_at, posts._exposed_at = None, -99.0, -99.0
    cluster = None if their_army is None else (Point2(their_army[0]), their_army[1], seen_at)
    marine = SimpleNamespace(type_id=U.MARINE, position=cluster[0] if cluster else None)
    posts.bot = SimpleNamespace(
        time=now, time_formatted="8:20",
        game_data=SimpleNamespace(units={U.MARINE.value: SimpleNamespace(_proto=SimpleNamespace(movement_speed=2.25))}),
        scouting=SimpleNamespace(enemy_army_cluster=lambda max_age: cluster if cluster and now - seen_at <= max_age else None,
                                 away_from_their_bases=lambda where: not at_home, units={1: marine} if cluster else {},
                                 incoming_army=lambda: None))
    posts.army = SimpleNamespace(value=lambda units: our_value)
    return posts


HERE, THERE = Point2((10, 10)), Point2((10, 70))


@pytest.mark.parametrize("their_army, seen_at, at_home, y", [
    (((20, 70), 4500), 499, False, 70),         # 10 cells from the second post
    (((20, 10), 4500), 499, False, 10),
    (((40, 40), 4500), 499, False, 40),         # as far from one as from the other: in between
    (((79, 40), 4500), 499, False, None),       # far from both
    (((79, 40), 4500), 480, False, 40),         # the same 20 s ago, on its way: it may be close by now
    (((79, 40), 4500), 480, True, None),        # at home 20 s ago: there until we see it elsewhere
    (((20, 70), 1500), 499, False, None),       # a raid, not their army
    (((20, 70), 4500), 440, False, None),       # seen a minute ago: we don't know
    (None, 0, False, None)])
def test_where_everyone_waits(their_army, seen_at, at_home, y):
    place = _posts(their_army, seen_at, at_home)._watch([HERE, THERE], [])
    assert place is None if y is None else place.distance_to(Point2((10, y))) < 2


def test_the_front_of_an_army_counts_for_all_of_it():
    # Seen at home 30 s ago, and now a few of them walk towards the second post.
    p = _posts(((90, 40), 4500), 470, at_home=True)
    assert p._watch([HERE, THERE], []) is None
    front, behind = ComingArmy(THERE, Point2((45, 70)), 600.0, 500.0), 4000.0
    p.bot.scouting.incoming_army, p._watched_at = lambda: front, -99.0
    p.bot.scouting.could_be_at = lambda where, max_age: front.value + behind
    assert p._watch([HERE, THERE], []) == THERE
    behind, p.exposed, p._watched_at = 0.0, None, -99.0         # the others are in sight elsewhere: this is a raid
    assert p._watch([HERE, THERE], []) is None


def test_who_could_have_walked_here():
    s = Scouting.__new__(Scouting)
    s.bot = SimpleNamespace(time=500.0, game_data=SimpleNamespace(
        units={U.MARINE.value: SimpleNamespace(_proto=SimpleNamespace(movement_speed=2.25))}))
    s.units = {i: Sighting(type_id, Point2((x, 50)), seen, value) for i, (type_id, x, seen, value) in enumerate([
        (U.MARINE, 45, 500, 1.0),       # here
        (U.MARINE, 90, 500, 10.0),      # 40 away, in sight
        (U.MARINE, 90, 480, 100.0),     # 40 away 20 s ago: may have come
        (U.MARINE, 90, 450, 1000.0),    # too long ago
        (U.SCV, 50, 500, 10000.0)])}
    assert s.could_be_at(Point2((50, 50)), 40) == 101


def test_the_army_moves_along_with_theirs():
    def look(at, value=4500):
        p.bot.scouting.enemy_army_cluster = lambda max_age: at and (Point2(at), value, p.bot.time)
        p.bot.time += 1
        return p._watch([HERE, THERE], [])

    p = _posts(((40, 40), 4500), 499)
    middle = look((40, 40))
    assert middle.distance_to(Point2((10, 40))) < 2
    assert look((40, 41)) == middle                     # a step aside: we stay
    assert look((30, 20)).y < 25
    assert look((20, 12)) == HERE
    for _ in range(int(config.TOGETHER_HOLD)):
        assert look(None) == HERE                       # out of sight for a moment
    assert look(None) is None
