"""Who goes where when our bases are attacked (no game needed)."""

import numpy as np

from bot import config
from bot.answer import pick_main, split_groups, squad_budget, squad_size, touching_share

STALKER = 175.0


def test_enemies_in_a_line_are_one_group_and_a_raider_far_away_is_its_own():
    column = [(float(6 * i), 0.0) for i in range(6)]            # 30 long, but each close to the next
    groups = split_groups([*column, (60.0, 40.0)], link=9.0)
    assert groups == [[0, 1, 2, 3, 4, 5], [6]]
    assert split_groups([], link=9.0) == []


def test_the_army_goes_for_their_army_not_for_the_zergling():
    assert pick_main([50.0, 3000.0], None, [0.0, 0.0]) == 1


def test_it_does_not_turn_round_for_a_small_difference():
    assert pick_main([1000.0, 1200.0], 0, [0.0, 0.0]) == 0       # already on its way to the first one
    assert pick_main([1000.0, 1400.0], 0, [0.0, 0.0]) == 1
    assert pick_main([1000.0, 1400.0], 0, [0.5, 0.0]) == 0       # half of us already shoot at it


def test_only_what_we_can_spare_leaves_the_big_fight():
    assert squad_budget(3000.0, 1000.0) == 3000.0 - config.ANSWER_RESERVE * 1000.0
    assert squad_budget(3000.0, 3000.0) == config.ANSWER_ALWAYS * 3000.0      # an even fight: only a couple of units
    assert squad_budget(3000.0, 0.0) == 3000.0


def test_a_raid_gets_enough_to_win_cheaply_or_nobody():
    six_lings = 150.0
    assert squad_size([STALKER] * 17, six_lings, budget=2000.0) == 3          # 2.5 times its worth
    assert squad_size([STALKER] * 17, six_lings, budget=200.0) == 2           # an even fight elsewhere: just enough
    drop = 1000.0
    assert squad_size([STALKER] * 17, drop, budget=360.0) == 0                # can't win it now: don't feed it
    assert squad_size([], six_lings, budget=2000.0) == 0


def test_share_of_the_army_in_contact():
    ours = np.array([[0.0, 0.0], [5.0, 0.0], [50.0, 0.0], [60.0, 0.0]])
    assert touching_share(ours, np.array([[8.0, 0.0]]), 9.0) == 0.5
    assert touching_share(np.empty((0, 2)), np.array([[8.0, 0.0]]), 9.0) == 0.0
