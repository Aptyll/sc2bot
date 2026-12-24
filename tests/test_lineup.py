"""The arc our army waits in against Terran, and the road it lies across (no game needed)."""

import math
from types import SimpleNamespace as NS

import numpy as np
import pytest
from sc2.data import Race
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.units import Units

from bot import config
from bot.army import Army, Mode
from bot.lineup import LineUp, arc_places, gaps, give
from bot.posts import Posts
from bot.scouting import Scouting, Sighting
from bot.split import Ground


class Unit:
    is_structure = is_flying = False
    can_be_attacked = True
    weapon_cooldown, radius, energy = 0.0, 0.6, 0
    health, shield = 80, 80

    def __init__(self, tag, type_id, x, y, ground_range=6.0):
        self.tag, self.type_id, self.position, self.ground_range, self.orders = tag, type_id, Point2((x, y)), ground_range, []

    def distance_to(self, other):
        return self.position.distance_to(getattr(other, "position", other))

    def target_in_range(self, other):
        return self.distance_to(other) <= self.ground_range + 1.2

    def move(self, where):
        self.orders.append(("move", where))

    def attack(self, what):
        self.orders.append(("attack", what))


def test_the_first_row_goes_through_the_middle_and_bends_around_them():
    places = arc_places((50, 62), (50, 50), 11, 1.5, 60, lambda x, y: True)
    assert places[0] == pytest.approx((50, 50))
    assert all(math.dist(p, (50, 62)) == pytest.approx(12) for p in places)
    xs = sorted(p[0] for p in places)
    assert xs[0] == pytest.approx(100 - xs[-1], abs=0.01) and xs[-1] - xs[0] > 13
    assert min(math.dist(a, b) for a in places for b in places if a != b) > 1.4


def test_the_next_row_stands_behind_and_nobody_in_a_wall():
    places = arc_places((50, 62), (50, 50), 40, 1.5, 60, lambda x, y: x > 45)
    assert len(places) == 40 and all(p[0] > 45 for p in places)
    rows = {round(math.dist(p, (50, 62)), 1) for p in places}
    assert min(rows) == 12.0 and len(rows) >= 3
    taken = [(50.0, 50.0)]
    assert all(math.dist(p, taken[0]) > 1 for p in arc_places((50, 62), (50, 50), 9, 1.5, 60, lambda x, y: True, taken))
    assert len(arc_places((50, 62), (50, 50), 9, 1.5, 60, lambda x, y: False)) == 0


def test_everybody_gets_the_place_that_is_close():
    units = [Unit(1, U.STALKER, 10, 0), Unit(2, U.STALKER, 0, 0), Unit(3, U.STALKER, 5, 0)]
    assert give(units, [(0, 1), (5, 1), (10, 1)]) == {1: (10, 1), 2: (0, 1), 3: (5, 1)}
    assert give([], [(0, 1)]) == {} == give(units, [])
    assert gaps(np.array([[0.0, 0.0], [10.0, 0.0]]), np.array([[3.0, 4.0], [10.0, 2.0]])).tolist() == [5.0, 2.0]


OURS = [U.ZEALOT] * 4 + [U.STALKER] * 12 + [U.SENTRY] * 2 + [U.COLOSSUS] * 2


@pytest.fixture
def line():
    """Our 20 units at a base at (50, 40), the enemy comes from above."""
    bot = NS(time=500.0, time_formatted="8:20", macro=NS(enemy_race=lambda: Race.Terran), in_map_bounds=lambda p: True,
             in_pathing_grid=lambda p: True, get_terrain_z_height=lambda p: 10.0,
             scouting=NS(could_be_at=lambda where, max_age: 0.0),
             _distance_units_to_pos=lambda units, to: [u.distance_to(to) for u in units])
    ours = Units([Unit(i, kind, 45 + i % 10, 46 + i // 10, 0.1 if kind is U.ZEALOT else 6.0) for i, kind in enumerate(OURS)], bot)
    hall = NS(position=Point2((50, 40)))
    bot.townhalls = Units([Unit(900, U.NEXUS, 50, 40)], bot)
    bot.workers = Units([], bot)
    ground = Ground(np.ones((100, 100), dtype=bool), (50, 5), (50, 95))
    army = NS(bot=bot, foes=[], shots=[], posts=NS(ground=ground), value=lambda units: 150.0 * len(list(units)), _body=lambda units: list(units),
              cast_shield=lambda *a: False, calls=[])
    army.lookouts_home = lambda: army.calls.append(bot.time)
    army._enemies_around = lambda where, radius, memory: army.foes
    army.enemy_fighters = lambda: Units(army.foes, bot)
    army.shoot = lambda u, in_range, near: army.shots.append(u.tag)
    return NS(line=LineUp(army), army=army, ours=ours, bot=bot, hall=hall)


def _marines(n, y, x=50.0, first=1000):
    return [Unit(first + i, U.MARINE, x - 5 + i % 10, y + i // 10, 5.0) for i in range(n)]


def test_waits_in_an_arc_across_the_road(line):
    assert line.line.stand(line.ours, Point2((50, 48)), Point2((50, 62)))
    to = {u.tag: u.orders[-1][1] if u.orders else u.position for u in line.ours}
    kinds = {kind: [to[u.tag] for u in line.ours if u.type_id is kind] for kind in set(OURS)}
    focus = line.line._arcs[-1].focus
    away = {kind: max(p.distance_to(focus) for p in places) for kind, places in kinds.items()}
    assert away[U.ZEALOT] < away[U.STALKER] < min(p.distance_to(focus) for p in kinds[U.COLOSSUS])
    xs = [p.x for p in kinds[U.STALKER]]
    assert max(xs) - min(xs) > 14       # a box of eight a row is 12 wide
    # Nobody is sent around again for nothing, and everybody keeps the place while the army comes from about there.
    places = dict(line.line._arcs[-1].places)
    assert line.line.stand(line.ours, Point2((50, 49)), Point2((52, 62)))
    assert line.line._arcs[-1].places == places
    assert line.line.stand(line.ours, Point2((50, 48)), Point2((62, 50)))       # now they come from the side
    assert line.line._arcs[-1].places != places


@pytest.mark.parametrize("change", [
    lambda s: setattr(s.bot.macro, "enemy_race", lambda: Race.Zerg), lambda s: setattr(s.bot, "time", 200.0),
    lambda s: setattr(s, "ours", Units(s.ours[:7], s.bot)), lambda s: setattr(s.line, "on", False),
    lambda s: setattr(s.bot, "in_pathing_grid", lambda p: p.y > 52)])
def test_the_old_formation_everywhere_else(line, change):
    change(line)
    assert not line.line.stand(line.ours, Point2((50, 48)), Point2((50, 62)))
    assert all(not u.orders for u in line.ours)


def test_holds_its_place_and_shoots_what_comes_in_range(line):
    line.army.foes = _marines(30, 70)
    assert line.line.run(line.ours) and line.line.count == 1
    assert all(kind == "move" for u in line.ours for kind, _ in u.orders)
    assert line.army.calls == [500.0]           # and the lookouts come home
    line.bot.time += 2
    line.army.foes = [*_marines(1, 54), *_marines(29, 66, first=2000)]      # one of them is far ahead
    assert line.line.run(line.ours)
    assert line.army.shots and not [u for u in line.ours if u.type_id is U.STALKER and u.orders[-1][0] == "attack"]


def test_the_front_of_an_army_is_no_raid(line):
    line.army.foes = _marines(3, 66)
    assert not line.line.run(line.ours)
    line.bot.scouting.could_be_at = lambda where, max_age: 4000.0       # 60 others were seen 20 s ago, 50 cells behind them
    assert line.line.run(line.ours)


def test_nobody_leaves_the_arc_for_the_front_of_an_army(line):
    front, drop = _marines(8, 66), _marines(8, 20, first=2000)
    line.army.foes = [*front, *drop]
    line.bot.scouting.could_be_at = lambda where, max_age: 4000.0
    assert line.line.behind(front) == 0                     # we don't wait for anybody yet
    assert line.line.run(line.ours)
    assert line.line.behind(front) == 4000 and line.line.behind(drop) == 0
    line.army.foes = []
    assert not line.line.run(line.ours) and line.line.behind(front) == 0


def test_not_against_an_army_on_the_other_side_of_a_rock(line):
    line.army.foes = _marines(30, 68)
    walk = np.ones((100, 100), dtype=bool)
    walk[60, :90] = False
    line.army.posts.ground = Ground(walk, (50, 5), (50, 95))
    assert not line.line.run(line.ours)
    line.army.posts.ground = Ground(np.ones((100, 100), dtype=bool), (50, 5), (50, 95))
    assert line.line.run(line.ours)


def test_over_when_enough_of_us_can_shoot_or_they_hit_us(line):
    line.army.foes = _marines(30, 70)
    assert line.line.run(line.ours)
    line.army.foes = _marines(30, 53)
    assert not line.line.run(line.ours) and line.line.middle is None
    line.army.foes = _marines(30, 70)
    assert not line.line.run(line.ours)         # the usual orders go on, we don't line up again in the same fight
    line.bot.time += config.LINE_UP_AGAIN + 1
    assert line.line.run(line.ours) and line.line.count == 2
    line.army.foes = _marines(30, 59)
    for u in line.ours:
        u.shield = 40
    assert line.line.run(line.ours)
    line.bot.time += config.LINE_UP_HIT + 0.1
    assert not line.line.run(line.ours)


@pytest.mark.parametrize("foes", [
    [], _marines(3, 60), _marines(30, 90),                                  # nobody, a raid, too far away
    [Unit(i, U.HELLIONTANK, 50, 60, 2.0) for i in range(30)],               # they have to come to us anyway
    [*_marines(30, 58), *(Unit(i, U.SIEGETANKSIEGED, 40 + i, 58, 13.0) for i in range(20))],        # waiting is what tanks want
    _marines(30, 46)])                                                      # the nexus is under fire
def test_no_reason_to_wait_for_them(line, foes):
    line.army.foes = foes
    assert not line.line.run(line.ours)


def test_a_tank_or_two_behind_an_army_are_no_reason_to_run_about(line):
    line.army.foes = [*_marines(30, 58), *(Unit(i, U.SIEGETANK, 49 + i, 60, 7.0) for i in range(2))]
    assert line.line.run(line.ours)


def test_they_dont_come(line):
    line.army.foes = _marines(30, 66)
    assert line.line.run(line.ours)
    for _ in range(int(config.LINE_UP_WAIT)):
        line.bot.time += 1
        on = line.line.run(line.ours)
    line.bot.time += 1
    assert on and not line.line.run(line.ours)


# --------------------------------------------------------------------------- the road
def _posts(their_place, seen=495.0, value=4000.0, main=(75, 75)):
    posts = Posts.__new__(Posts)
    posts._ground = Ground(np.ones((80, 80), dtype=bool), (5, 5), main)
    posts._ground_open, posts._way_key, posts.their_place, posts._looked_at, posts._roads = False, None, None, -99.0, {}
    s = Scouting.__new__(Scouting)
    s.units = {i: Sighting(U.MARINE, Point2(their_place).offset((i % 3, i // 3)), seen, value / 6) for i in range(6)} if their_place else {}
    posts.bot = s.bot = NS(time=500.0, scouting=s, third_base=NS(path_open=False))
    posts.army = NS(value=lambda units: 7000.0, units=list)
    return posts


def test_the_road_begins_where_we_saw_their_army():
    post = Point2((10.5, 10.5))
    road = _posts((70, 10)).road(post)
    assert Point2(road[0]).distance_to(post) < 2 and Point2(road[-1]).distance_to(Point2((71, 10))) < 2
    assert _posts((70, 10)).facing_to(post).distance_to(Point2((24.5, 10.5))) < 2
    for unknown in (_posts(None), _posts((70, 10), value=900.0), _posts((70, 10), seen=300.0)):
        assert Point2(unknown.road(post)[-1]).distance_to(Point2((75, 75))) < 2


def test_the_road_follows_their_army_but_not_every_step():
    posts, post = _posts((70, 10)), Point2((10.5, 10.5))
    road = posts.road(post)
    for sight in posts.bot.scouting.units.values():
        sight.position = sight.position.offset((0, 3))
    posts.bot.time += 2
    assert posts.road(post) is road
    for sight in posts.bot.scouting.units.values():
        sight.position = sight.position.offset((0, 30))
    assert posts.road(post) is road             # looked up once a second
    posts.bot.time += 2
    assert Point2(posts.road(post)[-1]).y > 40


@pytest.mark.parametrize("their_place, first", [
    ((74, 10), (10 + config.ROAD_PICKET, 10)),
    ((55, 10), (56 - config.ROAD_PICKET_OFF, 10)),          # not into their arms
    ((30, 10), None)])                                      # they are here
def test_a_lookout_on_the_road_comes_before_one_at_a_future_base(their_place, first):
    bases = [Point2((10, 40)), Point2((40, 30))]
    bot = NS(time=500.0, scouting=NS(enemy_main_guess=Point2((75, 75)), structures={}), expansion_locations_list=bases,
             start_location=Point2((5, 5)), townhalls=NS(closer_than=lambda d, p: False))
    army = Army.__new__(Army)
    army.bot, army.posts, army.rally_point, army.mode = bot, _posts(their_place), lambda: Point2((10, 10)), Mode.DEFEND
    army.posts.posts, army.posts.middle = [], None
    army.units = lambda: NS(amount=20)
    spots = army.picket_spots()
    if first is None:
        assert len(spots) == 2 and spots[0].distance_to(bases[0]) < 8
    else:
        assert spots[0].distance_to(Point2(first)) < 2.5 and len(spots) == 3


def test_new_ways_once_the_mineral_wall_is_gone():
    """Two bases behind a wall of patches: the way through it is short, the way around it long."""
    walk = np.ones((80, 80), dtype=bool)
    walk[40, :70] = False
    grid = NS(data_numpy=walk)
    bot = NS(game_info=NS(pathing_grid=grid), start_location=Point2((10, 10)), scouting=NS(enemy_main_guess=Point2((70, 70))),
             third_base=NS(path_open=False), time=300.0)
    posts = Posts(NS(bot=bot))
    a, b = Point2((10, 30)), Point2((10, 50))
    assert posts.ground.walks(a, [b])[0] > 100
    grid.data_numpy = np.ones((80, 80), dtype=bool)
    assert posts.ground.walks(a, [b])[0] > 100      # nobody told us
    bot.third_base.path_open = True
    ground = posts.ground
    assert ground.walks(a, [b])[0] < 21 and posts.ground is ground


def test_a_nexus_being_built_does_not_move_the_army_while_theirs_could_come():
    posts = _posts(None)
    halls = [NS(tag=i, position=Point2(p), is_ready=i < 3) for i, p in enumerate([(5, 5), (30, 10), (10, 30), (45, 45)])]
    posts.bot.townhalls, posts.army.army_supply, posts._key = halls, lambda: 80.0, None
    posts.exposed = None
    assert 3 in [h.tag for h in posts.outer()] and posts.bases == 4
    posts.exposed = Point2((30, 14))                        # everyone waits together: their army could come
    assert {h.tag for h in posts.outer()} == {1, 2} and posts.bases == 3
    halls[2].is_ready = False                               # our third base itself is not done: it counts
    assert posts.bases == 3 and len(posts.outer()) == 2 and posts.bases == 4
