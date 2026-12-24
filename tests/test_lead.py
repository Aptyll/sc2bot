"""Pressing a lead: when to attack with everyone, and how many stay home."""

from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import config
from bot.army import guard_need
from bot.scouting import Sighting, estimate_army
from bot.strike import Strike, group_size, should_press

FULL = config.PRESS_SUPPLY


def test_goes_when_full_and_ahead():
    # Blinkstep, 2026-12-23, at 9:10: 9,000 against 5,975, of which we knew 5,250. The bot stayed home.
    assert should_press(ours=9000, theirs=estimate_army([(5250, 10)]), supply=189, minerals=95)


def test_waits_while_still_growing():
    assert not should_press(ours=9000, theirs=2000, supply=FULL - 10, minerals=0)


def test_waits_against_an_equal_army():
    assert not should_press(ours=9000, theirs=9000, supply=200, minerals=500)


def test_a_bank_makes_an_even_trade_good():
    assert should_press(ours=9000, theirs=9000, supply=200, minerals=config.PRESS_BANK)
    assert not should_press(ours=9000, theirs=13000, supply=200, minerals=config.PRESS_BANK)
    # Copy of the Voltron game, 13:00 on: 9,043 against 10,675 with up to 22,687 banked, and we stood still.
    assert should_press(ours=9000, theirs=10675, supply=199, minerals=20000)
    assert not should_press(ours=9000, theirs=16000, supply=200, minerals=20000)


def test_estimate_follows_deaths():
    before, after = estimate_army([(175, 0)] * 40), estimate_army([(175, 0)] * 10)
    assert after < before / 2
    assert estimate_army([]) == config.ARMY_UNSEEN      # we never assume they have nothing


def test_pressing_leaves_only_a_few_home():
    assert group_size(available=50, at_home=55, press=True) == 50
    assert group_size(available=55, at_home=55, press=True) == 55 - max(config.PRESS_HOME_MIN, 3)
    assert group_size(available=55, at_home=55) < 45


def test_an_old_look_counts_for_less():
    # PaperCuts copy at 8:12: we knew of 3,200 but had seen only 775 of it in the last minute. 5,500 were on their way.
    assert estimate_army([(3200, 120)]) > estimate_army([(3200, 5)]) + 1500


def test_a_raid_gets_a_guard_and_a_real_attack_everyone():
    assert guard_need(raid=200, there=0, army=9000) == 0
    assert guard_need(raid=1500, there=0, army=9000) == 1500 * config.GUARD_RATIO
    assert guard_need(raid=1500, there=3000, army=9000) < 0
    assert guard_need(raid=4000, there=0, army=9000) is None


class _Field:
    """Just enough of a game for Strike's choice of target."""

    def __init__(self, structures):
        from types import SimpleNamespace as NS
        self.scouting = NS(structures=dict(enumerate(structures)))
        self.army = NS(bot=self, rally_point=lambda: Point2((0, 0)))

    def in_pathing_grid(self, _):
        return True


def test_strikes_any_building_when_no_base_is_left():
    # PaperCuts, 2026-12-23: 19 known buildings, no townhall, and nobody went for 24 minutes.
    near, far = Point2((30, 0)), Point2((60, 0))
    field = _Field([Sighting(U.REFINERY, far, 0.0, 75), Sighting(U.STARPORT, near, 0.0, 250),
                    Sighting(U.BARRACKSFLYING, Point2((10, 0)), 0.0, 150)])
    strike = Strike(field.army)
    strike.target = strike._next_target([]).position
    assert strike.target == near and strike._target_stands()
    del field.scouting.structures[1]
    assert not strike._target_stands()
