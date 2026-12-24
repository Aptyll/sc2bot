"""Lone units that watch the map: how they get home again (no game needed)."""

from types import SimpleNamespace as NS

import pytest
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.units import Units

from bot import config
from bot.army import Army

HOME = Point2((20, 20))


class Lookout:
    type_id, radius, shield, shield_max, health, health_max = U.STALKER, 0.6, 80, 80, 80, 80

    def __init__(self, tag, x, y=20.0):
        self.tag, self.position, self.orders = tag, Point2((x, y)), []

    def distance_to(self, other):
        return self.position.distance_to(getattr(other, "position", other))

    def move(self, where):
        self.orders.append(("move", where))


@pytest.fixture
def army():
    bot = NS(time=300.0, in_map_bounds=lambda p: True, in_pathing_grid=lambda p: True,
             _distance_units_to_pos=lambda units, to: [u.distance_to(to) for u in units])
    army = Army(bot)
    army.lone, army.others, army.foes = Lookout(1, 80), Lookout(2, 21), []
    army.units = lambda: Units([army.lone, army.others], bot)
    bot.units = army.units()
    army.enemy_fighters = lambda: Units(army.foes, bot)
    army.rally_point = lambda: HOME
    army.rovers.leave = lambda u, danger: u.orders.append(("leave", len(danger)))
    army.detached = {1: "picket"}
    army.send_home(1)
    return army


def test_a_lookout_that_flees_is_not_called_into_the_fight(army):
    army.foes = [Lookout(9, 85), Lookout(8, 86)]
    army._walk_home()
    assert army.lone.orders == [("leave", 2)]       # one order, and the army gives none:
    assert army.detached == {1: "homeward"}


def test_it_walks_home_and_joins_the_army_there(army):
    army._walk_home()
    assert army.lone.orders == [("move", HOME)] and army.detached
    army.lone.position = Point2((31, 20))
    army._walk_home()
    assert not army.detached and not army._homeward and len(army.lone.orders) == 1


def test_it_joins_an_army_it_meets_on_the_way(army):
    army.others.position = Point2((76, 20))
    army._walk_home()
    assert not army.detached


def test_the_army_takes_it_back_after_a_while_wherever_it_is(army):
    army.bot.time += config.HOMEWARD_SECONDS + 1
    army._walk_home()
    assert not army.detached


def test_a_dead_one_is_forgotten(army):
    army.units = lambda: Units([army.others], army.bot)
    army._walk_home()
    assert not army._homeward


def test_nobody_goes_back_at_once_to_where_a_lookout_died(army):
    spot = Point2((80, 20))
    army._picket_spot, army._tower_of = {5: spot}, {6: 77}
    army.strike.on_unit_destroyed = army.rovers.on_unit_destroyed = army.rush.on_unit_destroyed = lambda tag: None
    army.on_unit_destroyed(5)
    army.on_unit_destroyed(6)
    until = army.bot.time + config.LOOKOUT_COOL_OFF
    assert list(army._picket_cooldown.values()) == [until] and army._tower_cooldown == {77: until}


def test_a_lookout_keeps_its_tower_when_the_tower_goes_out_of_sight(army):
    """The game gives a watchtower a new tag whenever that happens. On Thunderbird, where it stands on a hill, the zealot lost
    its job on the way up, went home with the army, was sent again..."""
    bot = army.bot
    others = [Lookout(tag, 21) for tag in range(10, 18)]
    army.detached, army._homeward = {}, {}
    army.units = lambda: Units([army.lone, *others], bot)
    army.rovers.side = {1: 1}        # they look at the enemy's natural, nobody else has to
    bot.scouting = NS(incoming=lambda: None)

    def look(tower_tag):
        tower = NS(tag=tower_tag, position=Point2((90.5, 20.5)))
        tower.distance_to = lambda other: tower.position.distance_to(getattr(other, "position", other))
        bot.watchtowers = Units([tower], bot)
        army._vision_duty(False)

    look(100)
    assert army.detached == {1: "tower"}
    others[0].position = Point2((85, 20))        # now somebody else is closer
    look(200)
    assert army.detached == {1: "tower"} and len(army.lone.orders) == 2
    army.strike.on_unit_destroyed = army.rovers.on_unit_destroyed = army.rush.on_unit_destroyed = lambda tag: None
    army.on_unit_destroyed(1)
    army.units, army.detached = lambda: Units(others, bot), {}
    look(300)
    assert not army.detached         # whatever killed it is still there


@pytest.mark.parametrize("share, stays", [(0.3, True), (0.6, False)])
def test_a_few_of_their_army_dont_call_the_lookouts_home(army, share, stays):
    """The first few that come may be a feint: the lookouts on the other ways stay out until most of their army is on its way."""
    army.detached, army._picket_spot = {1: "picket"}, {1: Point2((80, 20))}
    army.bot.time_formatted = "8:04"
    army.bot.scouting = NS(incoming_army=lambda: NS(value=share * 5000.0), army_seen=lambda: 5000.0)
    army.picket_spots = lambda: [Point2((80, 20))]
    army.vision_room = lambda: 2
    army._pickets(False)
    assert (army.detached.get(1) == "picket") is stays
