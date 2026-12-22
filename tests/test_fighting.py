"""Geometry of fighting as a group (no game needed)."""

<<<<<<< HEAD
import math

from sc2.position import Point2

from bot import config
from bot.army import behind
from bot.engage import arc_points, sort_by_angle
=======
from sc2.position import Point2

from bot.army import behind
>>>>>>> origin/main


def test_sentries_stand_behind_the_stalkers_seen_from_the_enemy():
    spot = behind(Point2((50, 50)), Point2((60, 50)), 2.5)
    assert abs(spot.x - 47.5) < 1e-6 and abs(spot.y - 50) < 1e-6


def test_behind_survives_an_enemy_on_top_of_us():
    assert behind(Point2((50, 50)), Point2((50, 50)), 2.5) == Point2((50, 50))
<<<<<<< HEAD


def test_arc_is_wide_spaced_and_at_the_right_distance():
    enemy, us = Point2((50, 50)), Point2((60, 50))
    points = arc_points(enemy, us, 12, 8.0)
    assert len(points) == 12
    assert all(8.0 - 1e-6 <= p.distance_to(enemy) <= 8.0 + 2 * config.CONCAVE_SPACING for p in points)
    assert min(a.distance_to(b) for i, a in enumerate(points) for b in points[:i]) > 0.9
    assert max(p.y for p in points) > 54 and min(p.y for p in points) < 46  # both flanks
    assert all(p.x > 50 for p in points)  # never behind the enemy


def test_a_big_group_stays_within_the_maximum_angle():
    enemy, us = Point2((50, 50)), Point2((50, 60))
    for p in arc_points(enemy, us, 40, 8.0):
        off = abs(math.degrees(math.atan2(p.x - 50, p.y - 50)))
        assert off <= config.CONCAVE_MAX_ANGLE + 1e-6


def test_one_unit_goes_straight_in():
    (p,) = arc_points(Point2((50, 50)), Point2((60, 50)), 1, 8.0)
    assert abs(p.x - 58) < 1e-6 and abs(p.y - 50) < 1e-6


def test_slots_do_not_cross_over():
    enemy, us = Point2((50, 50)), Point2((60, 50))
    units = [(1, Point2((60, 55))), (2, Point2((60, 45))), (3, Point2((60, 50)))]
    assert [tag for tag, _ in sort_by_angle(units, enemy, us)] == [2, 3, 1]
    points = arc_points(enemy, us, 3, 8.0)
    assert points[0].y < points[1].y < points[2].y
=======
>>>>>>> origin/main
