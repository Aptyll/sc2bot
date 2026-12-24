from bot import config
from bot.regroup import bad_trade, go_ratio, meeting_base, passes


def test_the_bar_for_going_back_drops_while_waiting_but_stays_above_the_one_for_stopping():
    assert go_ratio(0) == config.REGROUP_GO
    assert go_ratio(config.REGROUP_PATIENCE / 2) < config.REGROUP_GO
    assert go_ratio(1000) == config.REGROUP_GO_LATE > config.REGROUP_BELOW


def test_a_bad_trade_needs_real_losses_and_little_in_return():
    assert bad_trade(5000, 1500)
    assert not bad_trade(5000, 4000)
    assert not bad_trade(500, 0)


def test_passes_measures_to_the_way_and_not_beyond_its_ends():
    assert passes((0, 0), (10, 0), (5, 3)) == 3
    assert passes((0, 0), (10, 0), (14, 3)) == 5
    assert passes((2, 2), (2, 2), (2, 6)) == 4


ENEMY = [(50, 50), (52, 50)]


def test_gathers_at_a_base_out_of_their_reach():
    assert meeting_base([(55, 60), (50, 90), (40, 45)], ENEMY, (50, 70)) == 1


def test_no_base_out_of_reach():
    assert meeting_base([(55, 60), (40, 45)], ENEMY, (50, 70)) is None


def test_does_not_walk_past_the_enemy():
    assert meeting_base([(51, 10), (51, 80)], ENEMY, (51, 75)) == 1
    assert meeting_base([(51, 10)], ENEMY, (51, 75)) is None


def test_a_slightly_safer_base_is_not_worth_a_long_walk():
    assert meeting_base([(50, 90), (50, 140)], ENEMY, (50, 85)) == 0
