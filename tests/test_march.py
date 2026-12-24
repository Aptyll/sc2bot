"""An attack on its way walks past buildings and doesn't stop on a ramp (no game needed)."""

from types import SimpleNamespace as NS

import numpy as np
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import config
from bot.march import March

TARGET = Point2((50, 50))


def march(*structures):
    grid = NS(data_numpy=np.ones((100, 100), dtype=np.uint8))
    ramp = NS(points=frozenset(Point2((x, y)) for x in range(20, 24) for y in range(30, 34)))
    return March(NS(state=NS(game_loop=1), game_info=NS(pathing_grid=grid, map_ramps=[ramp]),
                    scouting=NS(structures={i: NS(type_id=t, position=Point2(p)) for i, (t, p) in enumerate(structures)})))


def unit(x, y):
    p = Point2((x, y))
    return NS(position=p, distance_to=lambda other: p.distance_to(getattr(other, "position", other)))


def test_walks_past_a_gateway_but_not_past_a_cannon():
    far = unit(50, 20)
    assert march((U.GATEWAY, (52, 20))).passes(far, TARGET)
    assert not march((U.PHOTONCANNON, (52, 20))).passes(far, TARGET)
    assert march((U.PHOTONCANNON, (80, 20))).passes(far, TARGET)


def test_attacks_once_it_is_there():
    assert not march().passes(unit(50, 50 - config.EARLY_WALK_PAST + 1), TARGET)


def test_knows_the_ramps():
    m = march()
    assert m.near_ramp(Point2((21.5, 31.5)))
    assert m.near_ramp(Point2((23.5 + config.RAMP_CLEAR, 31.5)))
    assert not m.near_ramp(Point2((24.5 + config.RAMP_CLEAR, 31.5)))
