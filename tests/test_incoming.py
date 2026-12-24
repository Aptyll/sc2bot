"""When does the bot say that an enemy army is on its way to us? (no game needed)"""

from types import SimpleNamespace

import pytest
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot.scouting import Scouting, Sighting

HOME, FRONT = Point2((20, 20)), Point2((60, 20))


class Watch:
    """A scouting memory fed by hand, half a second at a time."""

    def __init__(self, our_army=4000.0):
        army = SimpleNamespace(units=lambda: [], value=lambda units: our_army, posts=SimpleNamespace(first_on_foot=self.first_on_foot))
        self.first = None       # the base an army walks to first, None: ask the crow
        self.bot = SimpleNamespace(time=600.0, army=army, townhalls=[SimpleNamespace(position=p) for p in (HOME, FRONT)])
        self.scouting = Scouting(self.bot)

    def first_on_foot(self, bases, start):
        return self.first

    def see(self, groups, seconds=3.0, flyers=()):
        """groups: (first tag, how many marauders, start, cells per second). flyers: first tags of the groups that are Banshees."""
        for i in range(int(seconds * 2) + 1):
            for first, amount, start, (vx, vy) in groups:
                for n in range(amount):
                    where = start.offset((vx * i / 2, vy * i / 2 + 0.3 * n))
                    fly = first in flyers
                    self.scouting.units[first + n] = Sighting(U.BANSHEE if fly else U.MARAUDER, where, self.bot.time, 250.0 if fly else 125.0, fly)
                    self.scouting._note_position(first + n, where)
            self.bot.time += 0.5
        return self.scouting.incoming_army()


def test_an_army_standing_near_our_base_is_no_alarm():
    assert Watch().see([(0, 20, Point2((95, 20)), (0, 0))]) is None


def test_an_army_walking_towards_us_is():
    army = Watch().see([(0, 20, Point2((98, 20)), (-3, 0))])
    assert army.base == FRONT and army.value == 2500 and army.center.x < 95


def test_it_comes_for_the_base_it_walks_to_first():
    """Torches: the main lies behind a cliff that faces the enemy, and the way to it leads through the second base."""
    watch = Watch()
    watch.first = HOME
    assert watch.see([(0, 20, Point2((98, 20)), (-3, 0))]).base == HOME
    flown = Watch()
    flown.first = HOME
    army = flown.see([(0, 10, Point2((98, 20)), (-3, 0)), (50, 1, Point2((98, 25)), (-3, 0))], flyers=(0,))
    assert army is None or army.base == FRONT


def test_an_army_walking_home_is_not_even_when_it_is_close():
    assert Watch().see([(0, 20, Point2((70, 20)), (3, 0))]) is None


def test_an_army_in_front_of_our_base_counts_without_moving():
    assert Watch().see([(0, 20, Point2((78, 20)), (0, 0))]).base == FRONT


def test_a_bigger_army_that_stays_put_does_not_hide_the_one_that_comes():
    army = Watch().see([(0, 30, Point2((100, 50)), (0, 0)), (50, 10, Point2((98, 5)), (-3, 0))])
    assert army.value == 1250


def test_a_few_units_are_a_raid_and_what_is_few_depends_on_our_army():
    raid = [(0, 4, Point2((90, 20)), (-3, 0))]
    assert Watch(our_army=4000).see(raid) is not None
    assert Watch(our_army=9000).see(raid) is None


def test_an_army_we_lost_sight_of_keeps_coming_for_a_while():
    watch = Watch()
    watch.see([(0, 20, Point2((98, 20)), (-3, 0))])
    watch.bot.time += 10
    assert watch.scouting.incoming() == FRONT
    watch.bot.time += 15
    assert watch.scouting.incoming() is None


def test_one_glimpse_far_away_is_not_enough():
    assert Watch().see([(0, 20, Point2((95, 20)), (-3, 0))], seconds=0.5) is None


def knows_army(watch, marauders=0, banshees=0):
    watch.scouting.army_book = {
        **{500 + i: Sighting(U.MARAUDER, Point2((150, 80)), 560.0, 125.0) for i in range(marauders)},
        **{800 + i: Sighting(U.BANSHEE, Point2((150, 80)), 560.0, 250.0, True) for i in range(banshees)}}
    return watch


THREE_BANSHEES = (0, 3, Point2((98, 20)), (-3, 0))


def test_flyers_on_their_own_are_a_raid_when_their_army_walks():
    assert knows_army(Watch(), marauders=20, banshees=3).see([THREE_BANSHEES], flyers=[0]) is None


@pytest.mark.parametrize("marauders, banshees", [(5, 3), (0, 8)])
def test_but_they_are_the_army_of_somebody_who_mostly_flies(marauders, banshees):
    assert knows_army(Watch(), marauders, banshees).see([THREE_BANSHEES], flyers=[0]).value == 750


def test_the_ones_who_walk_are_seen_behind_the_flyers():
    walk = (50, 5, Point2((98, 60)), (-3, -3))
    army = knows_army(Watch(), marauders=20, banshees=3).see([THREE_BANSHEES, walk], flyers=[0])
    assert army.value == 625


def test_flyers_among_the_others_come_with_them():
    walk = (50, 10, Point2((99, 21)), (-3, 0))
    assert knows_army(Watch(), marauders=20, banshees=3).see([THREE_BANSHEES, walk], flyers=[0]).value == 2000
