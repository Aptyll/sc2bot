"""Base spots the game refuses are moved next door (Ley Lines: one cell, 1,180 failed orders in one game)."""

import asyncio
from types import SimpleNamespace

from sc2.position import Point2

from bot.base_spots import MAX_SHIFT, best_spot, repair_base_spots

START, ENEMY = Point2((40.5, 40.5)), Point2((155.5, 133.5))
GOOD, BAD = Point2((67.5, 55.5)), Point2((94.5, 66.5))
# Minerals and geyser of the real base, relative to the refused spot.
RESOURCES = [Point2((BAD.x + dx, BAD.y + dy)) for dx, dy in
             ((0.5, -6), (5.5, -3), (6.5, -2), (-2.5, -6), (3.5, -6), (-0.5, -7), (4.5, -5), (-4, -7))]


class Near(list):
    def closer_than(self, d, p):
        return [r for r in self if r.position.distance_to(p) < d]


def bot(legal):
    async def can_place(_, spots):
        return [legal(p) for p in spots]

    b = SimpleNamespace(
        start_location=START, enemy_start_locations=[ENEMY], can_place=can_place,
        _expansion_positions_list=[START, GOOD, BAD, ENEMY],
        _resource_location_to_expansion_position_dict={RESOURCES[0]: {BAD}, Point2((60, 55)): {GOOD}},
        mineral_field=Near(SimpleNamespace(position=p) for p in RESOURCES), vespene_geyser=Near())
    return b


def test_a_refused_spot_moves_to_the_closest_legal_one():
    # What the game answered on Ley Lines: everything from one cell to the left is fine.
    b = bot(lambda p: p == GOOD or p.x <= BAD.x - 1 and p.y >= BAD.y)
    moved = asyncio.run(repair_base_spots(b))
    assert moved == {BAD: Point2((93.5, 66.5))}
    assert b._expansion_positions_list == [START, GOOD, Point2((93.5, 66.5)), ENEMY]
    assert b._resource_location_to_expansion_position_dict[RESOURCES[0]] == {Point2((93.5, 66.5))}


def test_our_own_start_is_left_alone_and_a_blocked_base_too():
    b = bot(lambda p: p == GOOD)  # our nexus stands on START, rocks lie on BAD
    assert asyncio.run(repair_base_spots(b)) == {}
    assert b._expansion_positions_list == [START, GOOD, BAD, ENEMY]


def test_spots_stay_close():
    assert best_spot([], RESOURCES) is None
    from bot.base_spots import nearby
    assert max(max(abs(p.x - BAD.x), abs(p.y - BAD.y)) for p in nearby(BAD)) == MAX_SHIFT
