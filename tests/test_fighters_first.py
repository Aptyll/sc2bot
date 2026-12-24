"""Which unit replaces a lost army: after a lost fight 21% of what we lost next was Sentries that killed nothing."""

from types import SimpleNamespace

import pytest
from sc2.ids.unit_typeid import UnitTypeId as U

from bot import config
from bot.army import Army


class Units(list):
    amount = property(len)

    def exclude_type(self, kind):
        return Units(t for t in self if t is not kind)


def army(stalkers, now=600.0, fight_at=-99.0, rebuilding=False, pushed=False):
    a = Army.__new__(Army)
    a.units = lambda: Units([U.STALKER] * stalkers + [U.SENTRY])
    a.regroup = SimpleNamespace(active=False)
    a._home_fight_at = fight_at
    a.bot = SimpleNamespace(time=now, pvz=None, macro=SimpleNamespace(under_threat=lambda: False, rebuilding=lambda: rebuilding,
                                                                      push_expected=lambda: pushed))
    return a


def test_scouting_sentries_come_first_while_nothing_happens():
    assert army(5).sentries_scheduled() == config.SCOUT_SENTRIES
    assert army(40).sentries_scheduled() == config.SENTRY_SCHEDULE[-1][1]


@pytest.mark.parametrize("state", [{"fight_at": 590.0}, {"rebuilding": True}])
def test_fighters_come_first_under_attack_and_while_rebuilding(state):
    assert army(5, **state).sentries_scheduled() == 0
    assert army(13, **state).sentries_scheduled() == 2
    assert army(40, **state).sentries_scheduled() == config.SENTRY_SCHEDULE[-1][1]


def test_the_opening_keeps_its_own_rules():
    assert army(5, now=300.0, fight_at=295.0).sentries_scheduled() == 2


def test_the_second_sentry_comes_early_from_gas_that_lies_unused():
    a = army(5, now=200.0)
    a.bot.vespene = config.SECOND_SENTRY_GAS
    assert a.sentries_scheduled() == 2
    a.bot.vespene -= 1
    assert a.sentries_scheduled() == 1
    a.bot.vespene, a.bot.macro.under_threat = 300, lambda: True
    assert a.sentries_scheduled() == 1           # one for every three others while a rush is likely


def test_the_third_sentry_waits_while_a_terran_can_push_from_two_bases():
    assert army(12, now=350.0).sentries_scheduled() == 3
    assert army(12, now=350.0, pushed=True).sentries_scheduled() == 2
