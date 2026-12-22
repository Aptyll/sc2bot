from bot import config
from bot.combat import Side, Stance, battery_hp, choose_point, decide, sentry_cap, strength_ratio


def test_equal_armies_are_even_and_double_is_two():
    assert strength_ratio(Side(100, 1000), Side(100, 1000)) == 1.0
    assert strength_ratio(Side(200, 2000), Side(100, 1000)) == 2.0


def test_no_enemy_is_a_won_fight_and_no_army_a_lost_one():
    assert strength_ratio(Side(10, 100), Side()) > 10
    assert strength_ratio(Side(), Side(10, 100)) == 0


def test_batteries_turn_a_losing_fight_into_a_holdable_one():
    ours, theirs = Side(130, 2400), Side(180, 3000)
    assert strength_ratio(ours, theirs) < config.OPEN_FIGHT_RATIO
    helped = ours.plus(hp=battery_hp([100, 100, 100]))
    assert strength_ratio(helped, theirs) > strength_ratio(ours, theirs)
    assert battery_hp([0, 5]) == 15  # empty batteries are worth almost nothing


def test_picks_the_most_forward_point_that_holds():
    assert choose_point([1.0, 1.3, 1.5], [10, 40, 80]) == 0
    assert choose_point([0.7, 1.3, 1.5], [10, 40, 80]) == 1


def test_keeps_the_current_point_while_it_holds():
    assert choose_point([1.0, 1.3], [10, 40], current=1) == 1
    assert choose_point([1.0, 0.5], [10, 40], current=1) == 0


def test_best_point_when_none_holds_and_furthest_when_hopeless():
    assert choose_point([0.70, 0.75, 0.70], [10, 40, 80]) == 1
    assert choose_point([0.30, 0.35, 0.30], [10, 40, 80]) == 2


def test_does_not_walk_out_to_a_bigger_army():
    assert decide(Stance.HOLD, 0.9, in_reach=False, at_point=True) is Stance.HOLD
    assert decide(Stance.HOLD, 0.9, in_reach=False, at_point=False) is Stance.FALL_BACK
    assert decide(Stance.HOLD, 1.5, in_reach=False, at_point=True) is Stance.FIGHT


def test_stays_in_a_close_fight_instead_of_flapping():
    assert decide(Stance.FIGHT, 0.9, in_reach=False, at_point=False) is Stance.FIGHT
    assert decide(Stance.FIGHT, 0.6, in_reach=False, at_point=False) is Stance.FALL_BACK


def test_fights_at_the_batteries():
    assert decide(Stance.HOLD, 0.7, in_reach=True, at_point=True) is Stance.FIGHT


def test_sentries_never_replace_a_dead_army():
    assert sentry_cap(scheduled=3, fighters=0, under_threat=True, maximum=4) == 0
    assert sentry_cap(scheduled=1, fighters=0, under_threat=False, maximum=4) == 1   # the early scout
    assert sentry_cap(scheduled=3, fighters=12, under_threat=False, maximum=4) == 3
    assert sentry_cap(scheduled=3, fighters=60, under_threat=False, maximum=4) == 4


def test_does_not_back_off_once_shooting_at_home():
    assert decide(Stance.HOLD, 0.5, in_reach=False, at_point=True, contact=True) is Stance.FIGHT
    assert decide(Stance.FIGHT, 0.5, in_reach=False, at_point=False, contact=True) is Stance.FALL_BACK
