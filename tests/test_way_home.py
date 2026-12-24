"""Where a group goes that leaves a fight (no game needed)."""

import math

from bot.way_home import best_base


def test_the_closest_base_on_our_side():
    assert best_base([30.0, 60.0], [70.0, 90.0], [0.0, 0.0]) == 0


def test_not_through_the_enemy_to_a_closer_base():
    # A new nexus in the middle of the map: 30 away for us, 15 for them.
    assert best_base([30.0, 60.0], [15.0, 80.0], [0.0, 0.0]) == 1


def test_of_two_equal_bases_the_one_where_the_rest_of_the_army_stands():
    assert best_base([40.0, 42.0], [80.0, 80.0], [50.0, 5.0]) == 1


def test_no_enemy_in_sight():
    assert best_base([40.0, 20.0], [math.inf, math.inf], [0.0, 0.0]) == 1
