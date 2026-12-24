from bot import config
from bot.combat import Beating, Side, Stance, battery_hp, choose_point, decide, sentry_cap, strength_ratio


def test_equal_armies_are_even_and_double_is_two():
    assert strength_ratio(Side(100, 1000), Side(100, 1000)) == 1.0
    assert strength_ratio(Side(200, 2000), Side(100, 1000)) == 2.0


def test_no_enemy_is_a_won_fight_and_no_army_a_lost_one():
    assert strength_ratio(Side(10, 100), Side()) > 10
    assert strength_ratio(Side(), Side(10, 100)) == 0


def test_batteries_turn_a_losing_fight_into_a_holdable_one():
    ours, theirs = Side(130, 2400), Side(180, 3000)
    assert strength_ratio(ours, theirs) < 1
    helped = ours.plus(hp=battery_hp([100, 100, 100]))
    assert strength_ratio(helped, theirs) > strength_ratio(ours, theirs)
    assert battery_hp([0, 5]) == 15  # empty batteries are worth almost nothing


def test_picks_the_most_forward_point_that_holds():
    good, bad = config.HOME_FIGHT_RATIO + 0.1, config.HOME_FIGHT_RATIO - 0.1
    assert choose_point([good, 1.3, 1.5], [10, 40, 80]) == 0
    assert choose_point([bad, 1.3, 1.5], [10, 40, 80]) == 1


def test_keeps_the_current_point_while_it_holds():
    assert choose_point([1.0, 1.3], [10, 40], current=1) == 1
    assert choose_point([1.0, config.HOME_FIGHT_RATIO - 0.2], [10, 40], current=1) == 0


def test_best_point_when_none_holds_and_furthest_when_hopeless():
    fight, stay = config.HOME_FIGHT_RATIO, config.HOME_STAY_RATIO
    assert choose_point([fight - 0.2, fight - 0.05, fight - 0.2], [10, 40, 80]) == 1
    assert choose_point([stay - 0.2, stay - 0.1, stay - 0.2], [10, 40, 80]) == 2


def test_without_batteries_gathers_further_back():
    tie = config.HOME_FIGHT_RATIO - 0.1
    assert choose_point([tie, tie, tie], [10, 40, 80]) == 2


FIGHT, STAY = config.OPEN_FIGHT_RATIO, config.OPEN_STAY_RATIO


def test_does_not_walk_out_to_a_bigger_army():
    assert decide(Stance.HOLD, FIGHT - 0.1, in_reach=False, at_point=True) is Stance.HOLD
    assert decide(Stance.HOLD, FIGHT - 0.1, in_reach=False, at_point=False) is Stance.FALL_BACK
    assert decide(Stance.HOLD, 1.5, in_reach=False, at_point=True) is Stance.FIGHT


def test_stays_in_a_close_fight_instead_of_flapping():
    assert STAY < FIGHT
    assert decide(Stance.FIGHT, FIGHT - 0.1, in_reach=False, at_point=False) is Stance.FIGHT
    assert decide(Stance.FIGHT, STAY - 0.1, in_reach=False, at_point=False) is Stance.FALL_BACK


def test_fights_at_the_batteries():
    assert decide(Stance.HOLD, STAY - 0.1, in_reach=True, at_point=True) is Stance.FIGHT


def test_sentries_never_replace_a_dead_army():
    assert sentry_cap(scheduled=3, fighters=0, under_threat=True, maximum=4) == 0
    assert sentry_cap(scheduled=1, fighters=0, under_threat=False, maximum=4) == 1   # the early scout
    assert sentry_cap(scheduled=3, fighters=12, under_threat=False, maximum=4) == 3
    assert sentry_cap(scheduled=3, fighters=60, under_threat=False, maximum=4) == 4


def test_does_not_back_off_once_shooting_at_home():
    assert decide(Stance.HOLD, STAY - 0.1, in_reach=False, at_point=True, contact=True) is Stance.FIGHT
    assert decide(Stance.FIGHT, STAY - 0.1, in_reach=False, at_point=False, contact=True) is Stance.FALL_BACK


def test_close_fight_already_in_contact_is_fought():
    """57 units at 0.93 turned around at contact and lost twice what they killed (CheatInsane Terran, 2026-12-22)."""
    assert decide(Stance.HOLD, FIGHT - 0.1, in_reach=False, at_point=False, contact=True) is Stance.FIGHT
    assert decide(Stance.FALL_BACK, STAY - 0.1, in_reach=False, at_point=False, contact=True) is Stance.FALL_BACK


def rings(army, steps):
    """Feeds (seconds, lost so far, killed so far) to the alarm. True if it is on after the last one."""
    alarm = Beating()
    for t, lost, killed in steps:
        alarm.update(t, army, lost, killed)
    return alarm.on(steps[-1][0], army, 0.0)


def test_a_fight_that_costs_us_a_fifth_of_the_army_is_a_beating():
    assert rings(1500, [(300, 500, 0), (305, 700, 50), (310, 1000, 100)])


def test_good_trades_small_losses_and_slow_losses_are_not():
    assert not rings(1500, [(300, 500, 0), (305, 700, 400), (310, 1000, 900)])   # killed more than we lost
    assert not rings(8000, [(300, 500, 0), (305, 700, 0), (310, 1000, 0)])       # a scratch for this army
    assert not rings(600, [(300, 500, 0), (310, 700, 0)])                        # one stalker
    slow = [(300 + t, 10 * t, 0) for t in range(0, 100, 5)]                      # 200 in any 20 s
    assert not rings(700, slow)


def test_a_war_is_a_war_also_while_we_win_it():
    alarm = Beating()
    alarm.update(300, 8000, 500, 0)
    assert alarm.share == 0.0                               # what died before we looked does not count
    alarm.update(310, 7000, 1500, 3000)
    assert alarm.share == 1000 / 8000 >= config.WAR_SHARE and not alarm.on(310, 7000, 0.0)
    alarm.update(310 + config.BEATEN_WINDOW + 1, 7000, 1500, 3000)
    assert alarm.share == 0.0


def test_the_alarm_lasts_longer_against_a_bigger_army():
    alarm = Beating()
    alarm.update(300, 1000, 0, 0)
    alarm.update(305, 1000, 500, 0)
    later = 305 + config.BEATEN_SECONDS + 1
    assert not alarm.on(later, 1000, enemy_army=900)
    assert alarm.on(later, 1000, enemy_army=2000)
    assert not alarm.on(305 + config.BEATEN_SECONDS_WEAKER + 1, 1000, enemy_army=2000)
