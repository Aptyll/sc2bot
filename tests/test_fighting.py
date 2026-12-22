"""Geometry of fighting as a group (no game needed)."""

from sc2.position import Point2

from bot.army import behind


def test_sentries_stand_behind_the_stalkers_seen_from_the_enemy():
    spot = behind(Point2((50, 50)), Point2((60, 50)), 2.5)
    assert abs(spot.x - 47.5) < 1e-6 and abs(spot.y - 50) < 1e-6


def test_behind_survives_an_enemy_on_top_of_us():
    assert behind(Point2((50, 50)), Point2((50, 50)), 2.5) == Point2((50, 50))
