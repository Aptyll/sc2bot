"""When does the bot say that an enemy army is on its way to us? (no game needed)"""

from types import SimpleNamespace

from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot.scouting import Scouting, Sighting

HOME, FRONT = Point2((20, 20)), Point2((60, 20))


class Watch:
    """A scouting memory fed by hand, half a second at a time."""

    def __init__(self, our_army=4000.0):
        army = SimpleNamespace(units=lambda: [], value=lambda units: our_army)
        self.bot = SimpleNamespace(time=600.0, army=army, townhalls=[SimpleNamespace(position=p) for p in (HOME, FRONT)])
        self.scouting = Scouting(self.bot)

    def see(self, groups, seconds=3.0):
        """groups: (first tag, how many marauders, start, cells per second)"""
        for i in range(int(seconds * 2) + 1):
            for first, amount, start, (vx, vy) in groups:
                for n in range(amount):
                    where = start.offset((vx * i / 2, vy * i / 2 + 0.3 * n))
                    self.scouting.units[first + n] = Sighting(U.MARAUDER, where, self.bot.time, 125.0)
                    self.scouting._note_position(first + n, where)
            self.bot.time += 0.5
        return self.scouting.incoming_army()


def test_an_army_standing_near_our_base_is_no_alarm():
    assert Watch().see([(0, 20, Point2((95, 20)), (0, 0))]) is None


def test_an_army_walking_towards_us_is():
    army = Watch().see([(0, 20, Point2((98, 20)), (-3, 0))])
    assert army.base == FRONT and army.value == 2500 and army.center.x < 95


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
