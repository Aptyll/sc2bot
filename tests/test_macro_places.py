"""The search for a building spot outside the main's plan: fast, and the same answers as asking cell by cell."""

import random
from types import SimpleNamespace as NS

import numpy as np
from sc2.position import Point2

from bot.macro import Macro

SIZE = 60
AREA = NS(x=4, y=6, width=50, height=46)


def a_map(seed):
    rng = random.Random(seed)
    walk = np.ones((SIZE, SIZE), dtype=np.uint8)
    for _ in range(14):     # buildings and rocks
        x, y = rng.randrange(SIZE - 3), rng.randrange(SIZE - 3)
        walk[y:y + 3, x:x + 3] = 0
    somewhere = lambda n: [Point2((rng.randrange(8, 52) + 0.5, rng.randrange(8, 50) + 0.5)) for _ in range(n)]  # noqa: E731
    return NS(
        game_info=NS(pathing_grid=NS(data_numpy=walk), playable_area=AREA),
        main_base_ramp=NS(top_center=somewhere(1)[0], bottom_center=somewhere(1)[0]),
        wall=NS(line=[(int(p.x), int(p.y)) for p in somewhere(2)]) if seed % 2 else None,
        expansion_locations_list=somewhere(2),
        mineral_field=[NS(position=p) for p in somewhere(3)],
        vespene_geyser=[NS(position=p) for p in somewhere(1)],
    )


def roomy(bot, spot):
    """The rule in words: two walkable cells on every side of a 3x3, inside the map, and far enough from what we keep free."""
    keep_off = [(6, bot.main_base_ramp.top_center), (6, bot.main_base_ramp.bottom_center)]
    keep_off += [(5, Point2(c)) for c in (bot.wall.line if bot.wall else [])]
    keep_off += [(7, p) for p in bot.expansion_locations_list]
    keep_off += [(6, r.position) for r in bot.mineral_field + bot.vespene_geyser]
    if any(spot.distance_to(p) < d for d, p in keep_off):
        return False
    cells = [(int(spot.x) + dx, int(spot.y) + dy) for dx in range(-3, 4) for dy in range(-3, 4)]
    return all(AREA.x <= x < AREA.x + AREA.width and AREA.y <= y < AREA.y + AREA.height
               and bot.game_info.pathing_grid.data_numpy[y, x] for x, y in cells)


def test_the_fast_search_finds_the_same_spots():
    found = 0
    for seed in range(40):
        bot = a_map(seed)
        macro = Macro.__new__(Macro)
        macro.bot = bot
        rng = random.Random(seed)
        where, reach = Point2((rng.uniform(1, 59), rng.uniform(1, 59))), rng.choice((6, 13))     # also next to the edge
        near = [Point2((int(where.x) + dx + 0.5, int(where.y) + dy + 0.5))
                for dx in range(-reach, reach + 1) for dy in range(-reach, reach + 1)]
        want = [p for p in near if roomy(bot, p)]
        assert macro._roomy_near(where, reach, macro._room()) == want
        found += len(want)
    assert found > 200


def test_a_spot_is_taken_by_what_stands_less_than_one_away():
    macro = Macro.__new__(Macro)
    macro._spot_ordered = {(20.5, 20.5): (95.0, 3), (30.5, 20.5): (50.0, 3)}
    middles = [(10.5, 10.5), (14.0, 11.0)]
    macro.bot = NS(time=100.0, state=NS(game_loop=1), structures=[NS(position=Point2(p)) for p in middles])
    for x in range(18, 32):
        for y in range(18, 25):
            spot = (x / 2, y / 2)
            assert macro._spot_taken(spot) == any(Point2(spot).distance_to(Point2(m)) < 1 for m in middles), spot
    assert macro._spot_taken((20.5, 20.5))          # a probe is on its way
    assert not macro._spot_taken((30.5, 20.5))      # ordered long ago, nothing came of it
