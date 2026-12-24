"""Pressing a lead: when to attack with everyone, and how many stay home."""

from types import SimpleNamespace as NS

from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.units import Units

from bot import config
from bot.army import guard_need
from bot.scouting import Sighting, estimate_army
from bot.strike import Strike, group_size, lead_needed, should_press

FULL = config.PRESS_SUPPLY


def test_goes_when_full_and_ahead():
    # Blinkstep, 2026-12-23, at 9:10: 9,000 against 5,975, of which we knew 5,250. The bot stayed home.
    assert should_press(ours=9000, theirs=estimate_army([(5250, 10)]), supply=189, minerals=95)


def test_waits_while_still_growing():
    assert not should_press(ours=9000, theirs=2000, supply=FULL - 10, minerals=0)


def test_waits_without_a_clear_lead():
    # On the ladder, attacks with 1.0 to 1.5 times their army killed 36,675 for 38,875 lost.
    assert not should_press(ours=9000, theirs=9000, supply=200, minerals=500)
    assert not should_press(ours=9000, theirs=7500, supply=200, minerals=500)


def test_a_bank_lowers_the_bar():
    assert should_press(ours=9000, theirs=7500, supply=200, minerals=config.PRESS_BANK)
    assert not should_press(ours=9000, theirs=9000, supply=200, minerals=config.PRESS_BANK)
    # Copy of the Voltron game, 13:00 on: 8,900 against 10,675 (really 9,250) with 10,000 to 22,000 banked: we stood still.
    assert should_press(ours=8900, theirs=10675, supply=199, minerals=10500)
    assert not should_press(ours=9000, theirs=13000, supply=200, minerals=20000)
    needed = [lead_needed(m) for m in (0, 2999, 3000, 6000, 10000, 30000)]
    assert needed == sorted(needed, reverse=True)


def test_estimate_follows_deaths():
    before, after = estimate_army([(175, 0)] * 40), estimate_army([(175, 0)] * 10)
    assert after < before / 2
    assert estimate_army([]) == config.ARMY_UNSEEN      # we never assume they have nothing


def test_pressing_leaves_only_a_few_home():
    assert group_size(available=50, at_home=55, press=True) == 50
    assert group_size(available=55, at_home=55, press=True) == 55 - max(config.PRESS_HOME_MIN, 3)
    assert group_size(available=55, at_home=55) < 45


def test_packs_do_not_empty_home():
    # 40 out, 12 at home: a quarter of all 52 stays, so nobody follows. A quarter of the 12 would leave only 6.
    assert group_size(available=12, at_home=12, away=40) == 0
    assert group_size(available=12, at_home=12) == 6
    assert group_size(available=24, at_home=24, away=40) == 8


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
        self.scouting = NS(structures=dict(enumerate(structures)))
        self.army = NS(bot=self, judge=NS(on=False), rally_point=lambda: Point2((0, 0)))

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


class _Unit:
    def __init__(self, tag, type_id):
        self.tag, self.type_id, self.shield, self.shield_max = tag, type_id, 80, 80

    def distance_to(self, _):
        return float(self.tag)


def _army(out: int, stalkers: int, sentries: int):
    """A strike with `out` stalkers on the map, and an army at home that may send more."""
    everyone = [_Unit(i, U.STALKER) for i in range(out + stalkers)]
    everyone += [_Unit(100 + i, U.SENTRY) for i in range(sentries)]
    bot = NS(state=NS(upgrades=set()), pvp=None, templar=NS(busy=lambda u: False))
    army = NS(bot=bot, detached={i: "strike" for i in range(out)}, posts=NS(active=False),
              units=lambda: Units(everyone, bot), rally_point=lambda: Point2((0, 0)))
    return Strike(army)


def test_spare_counts_only_real_guards():
    # 20 stalkers and 5 sentries at home, nobody out: 14 may go, 6 stalkers stay and the sentries are not counted.
    sent = _army(out=0, stalkers=20, sentries=5)._spare(6)
    assert len(sent) == 14 and all(u.type_id is U.STALKER for u in sent)
    # 40 out already: a quarter of 52 stays, so the 12 at home stay.
    assert _army(out=40, stalkers=12, sentries=5)._spare(6) == []


def test_spare_sends_nearly_everyone_when_pressing():
    strike = _army(out=0, stalkers=40, sentries=5)
    strike.pressing = True
    sent = strike._spare(6)
    assert len([u for u in sent if u.type_id is U.STALKER]) == 40 - config.PRESS_HOME_MIN
    assert len([u for u in sent if u.type_id is U.SENTRY]) == 5
