"""Decisions of the early rush defense (bot/rush.py) that need no running game."""

from sc2.ids.unit_typeid import UnitTypeId as U

from bot import config
from bot.combat import Side
from bot.rush import group_up, mostly_melee, probes_to_win


def test_zerglings_and_zealots_are_melee_rushes():
    assert mostly_melee({U.ZERGLING: 500})
    assert mostly_melee({U.ZEALOT: 300, U.STALKER: 100})
    assert not mostly_melee({U.ZERGLING: 100, U.ROACH: 300})
    assert not mostly_melee({U.MARINE: 400})
    assert not mostly_melee({})


def test_the_group_does_not_form_and_break_up_around_one_number():
    between = (config.RUSH_GROUP_BELOW + config.RUSH_GROUP_UNTIL) / 2
    assert not group_up(between, before=False)
    assert group_up(between, before=True)
    assert group_up(config.RUSH_GROUP_BELOW - 0.1, before=False)
    assert not group_up(config.RUSH_GROUP_UNTIL + 0.1, before=True)


def test_only_as_many_probes_as_needed():
    army, probe, enemy = Side(20.0, 320.0), Side(4.7, 40.0), Side(56.0, 450.0)
    few = probes_to_win(army, probe, enemy, 30, 1.0)
    many = probes_to_win(army, probe, enemy, 30, 1.4)
    assert few is not None and many is not None and 0 < few < many
    assert probes_to_win(army, probe, enemy, few - 1, 1.0) is None


def test_no_probes_when_the_army_wins_alone():
    assert probes_to_win(Side(100.0, 2000.0), Side(4.7, 40.0), Side(20.0, 200.0), 20, 1.6) == 0
