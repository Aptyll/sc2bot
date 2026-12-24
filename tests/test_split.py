import math
from types import SimpleNamespace

import numpy as np
import pytest
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import config
from bot.army import Army
from bot.posts import Posts
from bot.rovers import escape, pick_waypoint, waypoints
from bot.scouting import ComingArmy, Scouting, Sighting
from bot.split import Ground, arrival, divide, gathered, local_answer, match_posts, outer_bases, waiting_place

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
    # Three Colossi are 3 of 24 units, but a third of the army.
    army = [(50.0, 50.0)] * 21 + [(90.0, 90.0)] * 3
    assert gathered(army, (50, 50), 12, 0.85)
    assert not gathered(army, (50, 50), 12, 0.85, [150.0] * 21 + [500.0] * 3)


def test_everyone_waits_where_both_posts_are_equally_in_reach():
    # The other half needs 17 s for the 68 cells between the posts, and 6 s to spare.
    assert waiting_place(29, 38, 68, 6) is None
    assert waiting_place(18, 18, 68, 6) == 34
    assert waiting_place(6, 25, 68, 6) == 0             # they go to the first post
    assert waiting_place(25, 6, 68, 6) == 68
    assert waiting_place(12.7, 13, 37, 6) == pytest.approx(18, abs=1)       # a push that can still go either way
    x = waiting_place(13, 19, 68, 6)
    assert 13 - x / 4 == pytest.approx(19 - (68 - x) / 4)       # the same time left to both
    assert waiting_place(19, 29, 20, 6) is None         # posts side by side: both halves are always there in time
    assert waiting_place(math.inf, math.inf, 68, 6) is None
    assert waiting_place(5, math.inf, 68, 6) == 0       # there is no way for them to the second one


def test_everyone_stays_as_long_as_both_posts_are_in_reach():
    # We wait at the first post, 34 cells or 8.5 s from the second one.
    assert waiting_place(9, 12, 34, 6, margin=3, here=0) == 0       # the best place would be 11 cells away, but it's not needed
    assert waiting_place(9, 11, 34, 6, margin=3, here=0) == 13      # now it is: we would be there 2.5 s before them
    assert waiting_place(9, 11, 34, 6, margin=3, here=13) == 13
    assert waiting_place(2.5, 14, 34, 6, margin=3, here=0) == 0     # here they come
    assert waiting_place(16, 16, 34, 6, margin=3, here=0) is None   # gone


def test_nobody_walks_for_a_second_or_two():
    """A Terran camped 5 cells from us, between the posts. With every step of his the best place was 11 or 13 cells from the first
    post, which meant the post itself or 12 cells beside it: our army walked to and fro in front of him for a minute."""
    assert waiting_place(3, 5.5, 34, 6, margin=3, here=0) == 12
    assert waiting_place(3, 5.5, 34, 6, margin=3, here=0, gain=4) == 0
    assert waiting_place(3, 5.5, 34, 6, margin=3, here=0, gain=2) == 12
    assert waiting_place(3, 6, 34, 6, margin=3, here=12, gain=2) == 12
    assert waiting_place(1, 9.5, 34, 6, margin=3, here=12, gain=2) == 0     # now they do go to the first one


def test_an_army_is_there_when_enough_of_it_is():
    # Three groups: 30 cells away in sight, 60 cells away 10 s ago, and tanks that are slower.
    walks, speeds, ages, values = [30, 60, 60], [3, 3, 2], [0, 10, 0], [1000, 4000, 2000]
    assert arrival(walks, speeds, ages, values, 1000) == 10
    assert arrival(walks, speeds, ages, values, 1001) == 10     # the big group may have walked half of the way since
    assert arrival(walks, speeds, ages, values, 5001) == 30
    assert arrival(walks, speeds, ages, values, 7001) == math.inf
    assert arrival([math.inf, 9], [3, 3], [5, 0], [500, 500], 600) == math.inf      # no way for the first one
    assert arrival([10], [3], [60], [500], 500) == 0


def _posts(their_army, seen_at, at_home=False, our_value=7000.0, now=500.0, unit=U.IMMORTAL):
    """Two posts 60 cells apart on open ground, and what the scouts know about their army: (place, value)."""
    posts = Posts.__new__(Posts)
    posts._ground, posts._ground_open, posts._way_key = open_ground(), False, None
    posts.exposed, posts._waited, posts._watched_at, posts._exposed_at = None, None, -99.0, -99.0
    s = Scouting.__new__(Scouting)
    s.units = {} if their_army is None else {1: Sighting(unit, Point2(their_army[0]), seen_at, their_army[1])}
    s.away_from_their_bases, s.incoming_army = lambda where: not at_home, lambda: None
    posts.bot = s.bot = SimpleNamespace(
        time=now, time_formatted="8:20", scouting=s, is_visible=lambda where: False, third_base=SimpleNamespace(path_open=False),
        game_data=SimpleNamespace(units={unit.value: SimpleNamespace(_proto=SimpleNamespace(movement_speed=2.25))}))
    posts.army = SimpleNamespace(value=lambda units: our_value)
    return posts


def test_we_split_against_the_army_they_have_by_now(monkeypatch):
    """An army of 1,900 seen at home 35 s ago is one of 3,000 when it comes: our 2,600 stay together."""
    s = Scouting.__new__(Scouting)
    s.bot = SimpleNamespace(time=335.0, state=SimpleNamespace(game_loop=1))
    s.units = {i: Sighting(U.MARAUDER, Point2((70, 70)), 300.0, 125.0) for i in range(15)}
    s.army_book, s.peak_enemy_army_value = dict(s.units), 1875.0
    posts = Posts.__new__(Posts)
    posts.bot = SimpleNamespace(time=335.0, scouting=s)
    assert 2800 < posts.enemy_estimate() < 3300
    monkeypatch.setattr(config, "SPLIT_GUESS", False)
    assert posts.enemy_estimate() == 1875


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


def test_nobody_at_home_and_nothing_known():
    """Everybody was out with the attack: an army worth nothing waits nowhere. It used to be an error."""
    posts = _posts(None, 0, our_value=0.0)
    assert posts._watch([HERE, THERE], []) is None and posts.exposed is None


def test_marines_come_faster_with_stimpack():
    where = _posts(((79, 40), 4500), 499, unit=U.MARINE)._watch([HERE, THERE], [])
    assert where.distance_to(Point2((10, 40))) < 2


def test_a_few_that_stay_in_sight_dont_keep_the_others_where_they_were():
    p = _posts(((79, 40), 4000), 475)
    p.bot.scouting.units[2] = Sighting(U.IMMORTAL, Point2((79, 40)), 500, 500.0)
    assert p._watch([HERE, THERE], []).distance_to(Point2((10, 40))) < 2


def test_the_others_are_behind_those_in_sight():
    # 70 cells away 15 s ago. Now a third of them is in sight at the second post: the rest is no longer everywhere.
    p = _posts(((79, 40), 3000), 485)
    assert 30 < p._watch([HERE, THERE], []).y < 50
    p.bot.scouting.units[2] = Sighting(U.IMMORTAL, Point2((30, 70)), 500, 1500.0)
    p._watched_at = -99.0
    assert p._watch([HERE, THERE], []) == THERE


def test_an_army_that_left_its_base_may_be_on_its_way():
    p = _posts(((79, 40), 4500), 475, at_home=True)
    assert p._watch([HERE, THERE], []) is None
    p.bot.is_visible, p._watched_at = lambda where: True, -99.0         # we look at the place, and nobody is there
    assert p._watch([HERE, THERE], []) is not None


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


@pytest.mark.parametrize("walks, together", [(True, None), (False, THERE)])
def test_a_few_flyers_are_no_front_of_an_army_that_walks(walks, together):
    # Their army was last seen far away 60 s ago, and now 1,500 worth of Banshees hover beside the second post.
    p = _posts(((90, 40), 4500), 440, at_home=True)
    s = p.bot.scouting
    s.units.update({10 + i: Sighting(U.BANSHEE, Point2((20 + i, 70)), 500.0, 250.0, True) for i in range(6)})
    s.army_book = {1: Sighting(U.IMMORTAL, Point2((90, 40)), 440.0, 4500.0 if walks else 0.0), **{t: u for t, u in s.units.items() if t != 1}}
    s.could_be_at = lambda where, max_age: 6000.0
    p.bot.game_data.units[U.BANSHEE.value] = p.bot.game_data.units[U.IMMORTAL.value]
    assert p._watch([HERE, THERE], []) == together


def our_army(x, y, count=10):
    return [SimpleNamespace(position=Point2((x + i % 3, y + i // 3))) for i in range(count)]


@pytest.mark.parametrize("ours, their_army, stays", [
    ((10, 40), (22, 30), True),         # they go for the first post, and are 5 s away from us: too late to walk
    ((10, 40), (40, 12), False),        # 13 s: in time
    ((10, 66), (22, 30), False)])       # we are not there yet: go where they go
def test_nobody_leaves_his_place_when_they_are_almost_there(ours, their_army, stays, monkeypatch):
    p = _posts((their_army, 4500), 500)
    p._waited = Point2((10, 40))
    where = p._watch([HERE, THERE], our_army(*ours))
    assert (where == Point2((10, 40))) == stays and (where.y < 28) != stays
    monkeypatch.setattr(config, "ONE_PLACE", False)
    p.exposed, p._watched_at = None, -99.0
    assert p._watch([HERE, THERE], our_army(*ours)).y < 28          # the old rule: always


def test_everyone_waits_where_he_waited_before_we_saw_them():
    p = _posts(((42, 37), 4500), 500)
    p._waited = Point2((12, 41))
    assert p._watch([HERE, THERE], our_army(12, 41)) == Point2((12, 41))        # 3 cells further would be a little better
    p.exposed, p._waited, p._watched_at = None, None, -99.0                 # two halves until now
    assert p._watch([HERE, THERE], our_army(12, 41)).distance_to(Point2((10, 38))) < 2


def test_a_push_does_not_send_the_army_from_base_to_base(monkeypatch):
    """The first few of a push seem to go for one base and then for the other. Posts knows how soon the others could be at both."""
    army = Army.__new__(Army)
    army.posts = SimpleNamespace(middle=Point2((62, 114)))
    army.bot = SimpleNamespace(macro=SimpleNamespace(two_gates=SimpleNamespace(above=False)), natural=None,
                               scouting=SimpleNamespace(incoming_army=lambda: ComingArmy(Point2((68, 126)), Point2((82, 101)), 600.0, 500.0)))
    army.rally_point = lambda: Point2((48, 102))
    assert army.defense_point() == Point2((62, 114))
    army.posts.middle = None                                    # fewer than three bases
    assert army.defense_point().distance_to(Point2((68, 126))) < 7
    army.posts.middle = Point2((62, 114))
    monkeypatch.setattr(config, "ONE_PLACE", False)
    assert army.defense_point().distance_to(Point2((68, 126))) < 7


def test_who_could_have_walked_here():
    s = Scouting.__new__(Scouting)
    s.bot = SimpleNamespace(time=500.0, game_data=SimpleNamespace(
        units={U.IMMORTAL.value: SimpleNamespace(_proto=SimpleNamespace(movement_speed=2.25))}))
    s.units = {i: Sighting(type_id, Point2((x, 50)), seen, value) for i, (type_id, x, seen, value) in enumerate([
        (U.IMMORTAL, 45, 500, 1.0),       # here
        (U.IMMORTAL, 90, 500, 10.0),      # 40 away, in sight
        (U.IMMORTAL, 90, 480, 100.0),     # 40 away 20 s ago: may have come
        (U.IMMORTAL, 90, 450, 1000.0),    # too long ago
        (U.SCV, 50, 500, 10000.0)])}
    assert s.could_be_at(Point2((50, 50)), 40) == 101


def test_the_army_moves_along_with_theirs():
    def look(at, value=4500):
        p.bot.scouting.units = {1: Sighting(U.IMMORTAL, Point2(at), p.bot.time, value)} if at else {}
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
