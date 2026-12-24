"""Where the army waits when nothing is attacking."""

from types import SimpleNamespace as NS

from sc2.position import Point2
from sc2.units import Units

from bot import config
from bot.army import Army
from tests.stand_ins import NO_NEST, NO_TWO_GATES

MAIN, NATURAL, THIRD, ENEMY, RAMP, HOLD, TOP = (Point2(p) for p in ((40, 45), (68, 42), (100, 38), (140, 110), (52, 52), (74, 48), (49, 50)))


class Nexus:
    def __init__(self, tag, position, is_ready=True):
        self.tag, self.position, self.is_ready = tag, position, is_ready

    def distance_to(self, other):
        return self.position.distance_to(getattr(other, "position", other))


def rally(*nexuses, supply=60, two_gates=NO_TWO_GATES):
    army = Army.__new__(Army)
    army.bot = bot = NS(start_location=MAIN, natural=NATURAL, main_base_ramp=NS(top_center=RAMP), state=NS(game_loop=0),
                        scouting=NS(enemy_main_guess=ENEMY), macro=NS(two_gates=two_gates),
                        _distance_units_to_pos=lambda units, spot: [u.distance_to(spot) for u in units],
                        early=NS(hold_point=lambda: HOLD, ramp_point=lambda: TOP, front_base=lambda bases: min(bases, key=lambda b: b.distance_to(ENEMY))))
    halls = [Nexus(i, n) if isinstance(n, Point2) else Nexus(i, *n) for i, n in enumerate(nexuses)]
    bot.townhalls = Units(halls, bot)
    army.regroup, army.rush, army.army_supply = NS(active=False), NS(weaker=False, nest=NO_NEST), lambda: supply
    return army.rally_point()


def test_opening():
    assert rally(MAIN) == RAMP.towards(MAIN, 2)
    assert rally(MAIN, (NATURAL, False), supply=4) == HOLD
    assert rally(MAIN, NATURAL) == HOLD


def test_an_attack_from_one_base_is_met_on_top_of_our_ramp():
    waiting = NS(above=True)
    assert rally(MAIN, two_gates=waiting) == rally(MAIN, (NATURAL, False), two_gates=waiting) == rally(MAIN, NATURAL, two_gates=waiting) == TOP
    assert rally(NATURAL, two_gates=waiting) == HOLD        # nothing left up there


def test_with_one_base_left_everyone_waits_there():
    assert rally(THIRD) == THIRD.towards(ENEMY, 7)
    assert rally(NATURAL) == HOLD
    assert rally((NATURAL, False), THIRD) == THIRD.towards(ENEMY, 7)      # a new nexus elsewhere, all probes are at the old one
    assert rally((MAIN, False), THIRD) == THIRD.towards(ENEMY, 7)
    assert rally() == RAMP.towards(MAIN, 2)


def test_a_big_army_covers_a_new_nexus():
    assert rally(MAIN, NATURAL, (THIRD, False), supply=config.NEXUS_GUARD_SUPPLY) == THIRD.towards(ENEMY, 5)
    assert rally(MAIN, NATURAL, (THIRD, False), supply=config.NEXUS_GUARD_SUPPLY - 1) == HOLD
