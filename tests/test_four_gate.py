"""The early attack that is only played against the opponents we have it for (bot/four_gate.py)."""

from types import SimpleNamespace as NS

import pytest
from sc2.data import Race
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import config
from bot.four_gate import THIRD_BASES, FourGate, GasSteal, our_strength, plays, their_strength, third_bases

ATLAS = next(iter(config.FOUR_GATE_AGAINST))


@pytest.mark.parametrize("mode, opponent, race, expected", [
    (1, ATLAS, Race.Zerg, True),
    (1, "somebody else", Race.Zerg, False),
    (1, None, Race.Zerg, False),            # local games and games against people have no id
    (1, ATLAS, Race.Terran, False),
    (0, ATLAS, Race.Zerg, False),
    (2, None, Race.Zerg, True),
    (2, None, Race.Random, False),
])
def test_only_against_those_we_have_it_for(mode, opponent, race, expected):
    assert plays(mode, opponent, race) is expected


def test_a_normal_game_is_left_alone():
    """Off, nothing of it does anything: the opening, the army and the gas steal belong to the rest of the bot."""
    plan = FourGate(NS(opponent_id="somebody else", enemy_race=Race.Zerg, army=None))
    plan.on_start()
    assert not (plan.on or plan.opening or plan.attacking) and plan.steal.over
    plan.lead()                 # asks the bot for nothing
    plan.hide()


def test_strength_counts_in_zerglings():
    assert their_strength([(U.ZERGLING, 1.0)] * 8 + [(U.QUEEN, 1.0)]) == 12
    assert their_strength([(U.QUEEN, 0.0)]) == 2               # nearly dead it still shoots
    assert their_strength([(U.OVERLORD, 1.0), (U.DRONE, 1.0)]) == 0
    assert our_strength([(U.STALKER, 1.0)] * 4) == 4 * our_strength([(U.STALKER, 1.0)])
    assert our_strength([(U.STALKER, 0.5)] * 2) == our_strength([(U.STALKER, 1.0)])


def test_their_third_base_on_the_maps_we_know():
    main, natural, us = Point2((42.5, 40.5)), Point2((55.0, 70.0)), Point2((155.5, 133.5))
    spots = [main, natural, Point2((80.0, 50.0)), Point2((43.5, 96.5)), Point2((120.0, 110.0))]
    assert third_bases("Ley Lines AIE", main, natural, us, spots)[0] == Point2((43.5, 96.5))
    # On another map: near their natural and far from us.
    left = third_bases("Somewhere", main, natural, us, spots)
    assert set(left) == set(spots) - {main, natural} and left[-1] == Point2((120.0, 110.0))


def test_the_table_holds_both_sides_of_every_ladder_map():
    names = [name for name, _, _ in THIRD_BASES]
    assert len(set(names)) == 7 and all(names.count(n) == 2 for n in names)


def test_the_biggest_group_leads():
    def unit(x):
        return NS(x=x, distance_to=lambda other: abs(other.x - x))

    plan = FourGate(NS())
    assert [len(pack) for pack in plan._packs([unit(x) for x in (100, 101, 0, 1, 2, 3, 50)])] == [4, 2, 1]


def test_of_two_groups_about_as_big_the_same_one_leads_on():
    def pack(first_tag, x, many):
        return [NS(tag=first_tag + i, x=x, distance_to=lambda other, x=x: abs(other.x - x)) for i in range(many)]

    plan = FourGate(NS())
    a, b = pack(1, 0, 8), pack(100, 50, 8)
    assert plan._leader_first(a + b)[0] == a and plan._leader_first(b + a)[0] == a
    b += pack(200, 50, 2)
    assert plan._leader_first(b + a)[0] == a                    # ten are not many more than eight
    b += pack(300, 50, 6)
    assert [len(p) for p in plan._leader_first(b + a)] == [16, 8]


def test_everybody_walks_on_the_same_road():
    plan = FourGate(NS())
    third = Point2((60, 0))
    assert plan._by_road(Point2((0, 0)), third) == third        # no road known
    plan._road = [Point2((x, 0)) for x in range(61)]
    assert plan._by_road(Point2((10, 3)), third) == Point2((10 + config.FOUR_GATE_ROAD_AHEAD, 0))
    assert plan._by_road(Point2((55, 0)), third) == third       # nearly there
    assert plan._by_road(Point2((40, 0)), Point2((6, 0))) == Point2((6, 0))         # on the way home
    assert plan._by_road(Point2((10, 30)), third) == third      # somewhere else


def test_money_for_the_geysers_is_only_kept_while_the_probes_are_on_their_way():
    steal = GasSteal(NS())
    assert steal.wants() == 0
    steal.jobs = {1: Point2((0, 0)), 2: Point2((5, 5))}
    assert steal.wants() == 150
    steal.over = True
    assert steal.wants() == 0
