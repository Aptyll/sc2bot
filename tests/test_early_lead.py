"""Attacking before the usual time because their army is far smaller than ours."""

from types import SimpleNamespace as NS

import pytest
from sc2.ids.unit_typeid import UnitTypeId as U

from bot import config
from bot.scouting import estimate_army
from bot.strike import Strike, early_lead


class _Units(list):
    amount = property(len)

    def tags_not_in(self, tags):
        return _Units(u for u in self if u.tag not in tags)

    def tags_in(self, tags):
        return _Units(u for u in self if u.tag in tags)

    def of_type(self, types):
        return _Units(u for u in self if u.type_id in types)

    def exclude_type(self, types):
        return _Units(u for u in self if u.type_id not in types)

    def filter(self, keep):
        return _Units(u for u in self if keep(u))


def _army(stalkers, sentries=0, shield=80, time=360.0, estimate=1000.0, fresh=True, located=True, proxy=False):
    """Just enough of a game for Strike to decide whether it may leave early."""
    units = _Units(NS(tag=i, type_id=U.STALKER if i < stalkers else U.SENTRY, shield=shield, shield_max=80,
                      distance_to=lambda _: 0.0) for i in range(stalkers + sentries))
    bot = NS(time=time, time_formatted="06:00", state=NS(upgrades=set()), pvp=None, pvt=None,
             scouting=NS(army_info_fresh=lambda: fresh, army_located=lambda: located, army_estimate=lambda: estimate, army_seen=lambda: estimate))
    return Strike(NS(bot=bot, units=lambda: units, detached={}, posts=NS(active=False), rally_point=lambda: None,
                     rush=NS(unfinished=proxy),
                     value=lambda group: sum(175 if u.type_id is U.STALKER else 150 for u in group)))


@pytest.fixture(autouse=True)
def switched_on(monkeypatch):
    monkeypatch.setattr(config, "EARLY_LEAD", True)


def test_yenniku_at_6_50():
    # Ladder loss of 2026-12-23: our phoenix had just seen all of their 425 of army. We had 2,800 and stayed home.
    assert early_lead(group=2100, theirs=estimate_army([(425, 0)]))


def test_goes_when_far_ahead():
    assert _army(stalkers=11)._ahead_early()


def test_hidden_gateways_next_to_us_come_first():
    assert not _army(stalkers=11, proxy=True)._ahead_early()


def test_stays_against_a_normal_army():
    assert not _army(stalkers=11, estimate=1600)._ahead_early()


@pytest.mark.parametrize("why", [{"fresh": False}, {"located": False}, {"time": config.EARLY_LEAD_FROM - 1},
                                 {"time": config.STRIKE_FROM}])
def test_never_on_a_guess_or_outside_its_time(why):
    assert not _army(stalkers=20, **why)._ahead_early()


def test_too_few_or_hurt_units_stay_home():
    few = config.EARLY_LEAD_UNITS + config.EARLY_LEAD_KEEP - 1
    assert not _army(stalkers=few, estimate=100)._ahead_early()
    assert _army(stalkers=few + 1, estimate=100)._ahead_early()
    assert not _army(stalkers=20, estimate=100, shield=10)._ahead_early()


def test_sentries_guard_home_when_not_everyone_goes(monkeypatch):
    monkeypatch.setattr(config, "EARLY_LEAD_ALL", False)
    strike = _army(stalkers=9, sentries=3)
    strike.early = True
    assert {u.type_id for u in strike._spare(config.EARLY_LEAD_UNITS)} == {U.STALKER}
    assert len(strike._spare(config.EARLY_LEAD_UNITS)) == 9


def test_everyone_goes_except_two(monkeypatch):
    monkeypatch.setattr(config, "EARLY_LEAD_ALL", True)
    strike = _army(stalkers=9, sentries=3)
    strike.early = True
    group = strike._spare(config.EARLY_LEAD_UNITS)
    assert len(group) == 12 - config.EARLY_LEAD_KEEP
    assert sum(u.type_id is U.SENTRY for u in group) == 3


def test_turns_back_when_the_scouts_find_more():
    strike = _army(stalkers=10, estimate=1500)
    assert strike._still_ahead(strike.army.units())
    strike.bot.scouting.army_estimate = lambda: 2500        # only the clock: nobody saw more of them
    assert strike._still_ahead(strike.army.units())
    strike.bot.scouting.army_seen = lambda: 2500
    assert not strike._still_ahead(strike.army.units())


def test_a_small_attack_can_call_it_home():
    strike = _army(stalkers=10)
    assert strike._recall_value() == config.STRIKE_RECALL_VALUE
    strike.early = True
    assert strike._recall_value() < config.STRIKE_RECALL_VALUE
