"""Pressing a lead: when to attack with everyone, and how many stay home."""

from bot import config
from bot.scouting import estimate_army
from bot.strike import group_size, should_press

FULL = config.ATTACK_SUPPLY


def test_goes_when_full_and_ahead():
    # Blinkstep, 2026-12-23, at 9:10: 9,000 against 5,975, of which we knew 5,250. The bot stayed home.
    assert should_press(ours=9000, theirs=estimate_army([5250]), supply=189, minerals=95)


def test_waits_while_still_growing():
    assert not should_press(ours=9000, theirs=2000, supply=FULL - 10, minerals=0)


def test_waits_against_an_equal_army():
    assert not should_press(ours=9000, theirs=9000, supply=200, minerals=500)


def test_a_bank_makes_an_even_trade_good():
    assert should_press(ours=9000, theirs=9000, supply=200, minerals=config.PRESS_BANK)
    assert not should_press(ours=9000, theirs=13000, supply=200, minerals=20000)


def test_estimate_follows_deaths():
    before, after = estimate_army([175] * 40), estimate_army([175] * 10)
    assert after < before / 2
    assert estimate_army([]) == config.ARMY_UNSEEN      # we never assume they have nothing


def test_pressing_leaves_only_a_few_home():
    assert group_size(available=50, at_home=55, press=True) == 50
    assert group_size(available=55, at_home=55, press=True) == 55 - max(config.PRESS_HOME_MIN, 3)
    assert group_size(available=55, at_home=55) < 45
