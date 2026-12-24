"""The road their army takes to us: a lookout on it, the army faces along it, and where everyone waits (no game needed)."""

from types import SimpleNamespace as NS

import numpy as np
import pytest
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import config
from bot.army import Army, Mode
from bot.posts import Posts
from bot.scouting import Scouting, Sighting
from bot.split import Ground


class Halls(list):
    @property
    def amount(self):
        return len(self)


def _posts(their_place, seen=495.0, value=4000.0, main=(75, 75)):
    posts = Posts.__new__(Posts)
    posts._ground = Ground(np.ones((80, 80), dtype=bool), (5, 5), main)
    posts._ground_open, posts._way_key, posts.their_place, posts._looked_at, posts._roads = False, None, None, -99.0, {}
    s = Scouting.__new__(Scouting)
    s.units = {i: Sighting(U.MARINE, Point2(their_place).offset((i % 3, i // 3)), seen, value / 6) for i in range(6)} if their_place else {}
    posts.bot = s.bot = NS(time=500.0, scouting=s, third_base=NS(path_open=False))
    posts.army = NS(value=lambda units: 7000.0, units=list)
    return posts


def test_they_come_to_the_base_they_walk_to_first():
    """Our main lies behind a cliff that faces the enemy, and the way to it leads through the second base (Torches, Persephone)."""
    posts, main, second = _posts(None), Point2((20.5, 30.5)), Point2((70.5, 30.5))
    walk = np.ones((80, 80), dtype=bool)
    walk[40:42, :61] = False
    posts._ground, posts._to_base = Ground(walk, main, (20, 75)), {}
    assert posts.first_on_foot([main, second], Point2((25.5, 50.5))) == second
    assert posts.first_on_foot([main, second], Point2((25.5, 35.5))) == main        # they are on our side of the cliff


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
    army.posts.posts, army.posts.middle, army.posts.both = [], None, []
    army.watch = NS(places=lambda count: [], walk=lambda p: 10.0)
    army.units = lambda: NS(amount=20)
    spots = army.picket_spots()
    if first is None:
        assert len(spots) == 2 and spots[0].distance_to(bases[0]) < 8
    else:
        assert spots[0].distance_to(Point2(first)) < 2.5 and len(spots) == 3


def test_a_lookout_on_the_road_to_each_of_our_outer_bases(monkeypatch):
    """Everyone waits at one of them, and their army can go to the other one."""
    bot = NS(time=500.0, scouting=NS(enemy_main_guess=Point2((75, 75)), structures={}), expansion_locations_list=[],
             start_location=Point2((5, 5)), townhalls=NS(closer_than=lambda d, p: False))
    army = Army.__new__(Army)
    army.bot, army.posts, army.rally_point, army.mode = bot, _posts((74, 40)), lambda: Point2((10, 10)), Mode.DEFEND
    army.posts.posts, army.posts.middle, army.posts.both = [], Point2((10, 10)), [Point2((10, 10)), Point2((10, 70))]
    army.watch = NS(places=lambda count: [])
    army.units = lambda: NS(amount=20)
    here, there = army.picket_spots()
    assert here.y < 40 < there.y
    assert here.distance_to(Point2((10, 10))) < there.distance_to(Point2((10, 70)))      # we have to walk there first
    monkeypatch.setattr(config, "BOTH_ROADS", False)
    assert army.picket_spots() == [here]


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
    posts.bot.townhalls, posts.army.army_supply, posts._outer = halls, lambda: 80.0, {}
    posts.exposed = None
    assert 3 in [h.tag for h in posts.outer()] and posts.bases == 4
    posts.exposed = Point2((30, 14))                        # everyone waits together: their army could come
    assert {h.tag for h in posts.outer()} == {1, 2} and posts.bases == 3
    halls[2].is_ready = False                               # our third base itself is not done: it counts
    assert posts.bases == 3 and len(posts.outer()) == 2 and posts.bases == 4


def test_they_do_not_go_to_and_fro_for_a_nexus_being_built():
    """The two posts we watch are those of finished bases, whether everyone waits together or not."""
    other, watched = _posts(None), []
    halls = Halls(NS(tag=i, position=Point2(p), is_ready=i < 3) for i, p in enumerate([(5, 5), (30, 10), (10, 30), (45, 45)]))
    bot = NS(time=500.0, time_formatted="8:20", scouting=other.bot.scouting, third_base=other.bot.third_base, townhalls=halls)
    posts = Posts(NS(bot=bot, army_supply=lambda: 80.0, value=lambda units: 100.0, mode=Mode.DEFEND))
    posts._ground, posts._post = other._ground, lambda base: (base.position, base.position)
    posts._watch = lambda spots, army: watched.append(set(spots)) or posts.exposed
    for posts.exposed in (None, Point2((30, 14)), None):
        posts.refresh(NS(amount=8))
        assert watched.pop() == {(30, 10), (10, 30)}
    assert min(posts.middle) > 25                                   # nobody comes: we wait between the new one and the next


def test_the_first_few_of_their_army_are_no_raid():
    posts = _posts((70, 10), seen=440.0)                    # we saw them a minute ago, 60 cells away
    scouting = posts.bot.scouting
    first = [NS(position=Point2((25 + i, 10))) for i in range(4)]
    posts.front, scouting.pace = None, lambda type_id: 3.15
    scouting.incoming_army = lambda: NS(center=Point2((26, 10)), last_seen=500.0)
    assert posts.behind(first) == 0
    assert posts._their_army(2800.0)[0][1] == pytest.approx(4000.0)     # all of them had the time to walk there
    assert posts.behind(first) == pytest.approx(4000.0)
    assert posts.behind([NS(position=Point2((60, 60)))]) == 0           # a drop somewhere else
    posts.bot.time += 5
    assert posts.behind(first) == 0
