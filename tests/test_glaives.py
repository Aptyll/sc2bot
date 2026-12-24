"""The Adept attack that is only played against the opponents we have it for (bot/glaives.py)."""

from types import SimpleNamespace as NS

from sc2.data import Race
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import config
from bot.glaives import Glaives

ATLAS = next(iter(config.FOUR_GATE_AGAINST))
THIRD, NATURAL, MAIN = Point2((90, 30)), Point2((120, 30)), Point2((140, 40))


class Bot(NS):
    """Just enough of the bot: a clock, how far the upgrade is, which drones and which places we see."""

    def __init__(self, time=300.0, upgrade=1.0, drones=(), visible=()):
        ground = NS(walks=lambda start, ends: [Point2(start).distance_to(Point2(e)) for e in ends])
        super().__init__(time=time, time_formatted="05:00", opponent_id=ATLAS, enemy_race=Race.Zerg, enemy_start_locations=[MAIN],
                         already_pending_upgrade=lambda up: upgrade, is_visible=lambda p: p in visible,
                         enemy_units=NS(of_type=lambda kinds: [NS(distance_to=p.distance_to) for p in drones]),
                         army=NS(posts=NS(ground=ground)))


def plan(**about):
    it = Glaives(Bot(**about))
    it.on_start()
    it.thirds, it.natural = [THIRD], NATURAL
    return it


def test_it_is_a_plan_of_its_own():
    it = plan()
    assert it.on and it.opening and it.attacking and it.chooses
    assert it.steal.over                        # nobody goes for their geysers
    it._grow("test")
    assert it.attacking and not it.opening and not it.chooses    # the attack goes on, gateways make our normal units again


def test_our_normal_units_stay_with_the_army():
    it = plan()
    assert it._joins(NS(type_id=U.ADEPT)) and it._joins(NS(type_id=U.STALKER))
    it._grow("test")
    assert it._joins(NS(type_id=U.ADEPT)) and not it._joins(NS(type_id=U.STALKER))


def test_the_first_group_waits_for_the_upgrade():
    assert plan(upgrade=0.5)._enough_to_leave()[0] > 50
    assert plan(upgrade=config.GLAIVES_LEAVE_WITH)._enough_to_leave() == (config.GLAIVES_LEAVE, config.GLAIVES_PACK)


def test_an_adept_is_worth_more_with_the_upgrade():
    adepts = [NS(type_id=U.ADEPT, health=70, shield=70, health_max=70, shield_max=70)] * 10
    assert plan(upgrade=0.9)._ours(adepts) < plan(upgrade=1.0)._ours(adepts) == 10 * config.GLAIVES_HOLDS


def test_it_goes_where_the_drones_are():
    # On the way to their third base nothing changes the goal.
    it = plan(drones=[THIRD])
    assert it._next_hall(Point2((40, 40))) == THIRD
    assert it._next_hall(THIRD) == THIRD        # there are drones here
    # They are gone: after a moment it goes on to the next base, and doesn't come back at once.
    it.bot.enemy_units = NS(of_type=lambda kinds: [])
    assert it._next_hall(THIRD) == THIRD
    it.bot.time += config.GLAIVES_QUIET + 0.1
    assert it._next_hall(THIRD) == NATURAL
    it._next_hall(NATURAL)
    it.bot.time += config.GLAIVES_QUIET + 0.1
    assert it._next_hall(NATURAL) == MAIN
    it._next_hall(MAIN)
    it.bot.time += config.GLAIVES_QUIET + 0.1
    assert it._next_hall(MAIN) == THIRD         # every base is empty: the one we left first


def test_a_place_without_a_base_is_no_goal():
    it = plan(visible=[THIRD])
    assert it._next_hall(Point2((40, 40))) == NATURAL
    it = plan(visible=[THIRD, NATURAL, MAIN])
    assert it._next_hall(Point2((40, 40))) is None
    it._hall_spots = [Point2((20, 90))]         # one that a scout has seen elsewhere
    assert it._next_hall(Point2((40, 40))) == Point2((20, 90))
