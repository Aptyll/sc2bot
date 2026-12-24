"""Our own buildings stay out of the ground in front of a base (bot/front.py)."""

import math

from bot.front import LENGTH, PYLON_FAR, front_of, pylon_places

NEXUS = (50.5, 50.5)
MINERALS = [(57.0, 47.0), (58.0, 49.0), (58.0, 52.0), (57.0, 54.0), (55.0, 56.0), (53.0, 57.0)]
GAS = [(57.5, 43.5), (48.5, 57.5)]
WAY_OUT = [(50.5 - 0.7 * i, 50.5 - 0.7 * i) for i in range(60)]      # away from the minerals, like at most bases


def test_the_front_is_the_first_part_of_the_walk():
    front = front_of(WAY_OUT)
    assert front[0] == WAY_OUT[0]
    assert LENGTH - 1 <= math.dist(front[0], front[-1]) <= LENGTH
    assert front_of([]) == []


def test_pylons_stand_beside_the_way_out():
    places = pylon_places(NEXUS, MINERALS + GAS, front_of(WAY_OUT), 5)
    assert len(places) >= 4
    for p in places:
        assert math.dist(p, NEXUS) <= PYLON_FAR                     # units still warp in there fast
        assert min(math.dist(p, f) for f in WAY_OUT) >= 5
        assert min(math.dist(p, m) for m in MINERALS) > 3
    # Without a front the best place is the one furthest from the minerals, and that is in the way.
    first = pylon_places(NEXUS, MINERALS + GAS, [], 5)[0]
    assert min(math.dist(first, f) for f in WAY_OUT) < 5


def test_no_place_is_no_place():
    everywhere = [(x, y) for x in range(40, 62, 3) for y in range(40, 62, 3)]
    assert pylon_places(NEXUS, MINERALS, everywhere, 5) == []
