"""An attack on its way walks past buildings, doesn't stop on a ramp and arrives together (no game needed)."""

from types import SimpleNamespace as NS

import numpy as np
import pytest
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import config
from bot.march import March, head_of_column
from bot.split import WalkMap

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


def test_stalkers_wait_for_three_colossi():
    # Voltron, 7:44: three of 24 units, but a third of what the attack was worth.
    stalkers = [(i, 30.0 + i % 6, 175.0) for i in range(13)]
    colossi = [(100 + i, 52.0 + i, 500.0) for i in range(3)]
    assert head_of_column(stalkers + colossi) == {i for i, _, _ in stalkers}
    assert head_of_column(stalkers + [(tag, at - 18, worth) for tag, at, worth in colossi]) == set()


def test_lookouts_in_front_wait_for_the_army():
    # BigCheese, 7:02: four Stalkers 11 cells ahead of 27 others died first.
    army = [(i, 74.0 + i % 13, 175.0) for i in range(27)]
    lookouts = [(100 + i, 59.0 + i, 175.0) for i in range(4)]
    assert head_of_column(army + lookouts) == {100, 101, 102, 103}


def test_nobody_waits_for_one_straggler_or_for_the_next_pack():
    army = [(i, 40.0 + i % 10, 175.0) for i in range(20)]
    assert head_of_column(army + [(100, 70.0, 100.0)]) == set()
    assert head_of_column(army + [(100 + i, 95.0, 175.0) for i in range(8)]) == set()
    assert head_of_column([]) == set()
    assert head_of_column([(1, float("inf"), 175.0)]) == set()


def column(*places, health=160.0):
    """Stalkers at these x on the way to GOAL."""
    out = []
    for i, x in enumerate(places):
        p = Point2((x, 50.5))
        out.append(NS(tag=i, position=p, health=health, shield=0.0, is_flying=False, type_id=U.STALKER,
                      distance_to=lambda other, p=p: p.distance_to(getattr(other, "position", other))))
    return out


@pytest.fixture
def on_the_way():
    m = march()
    m.bot.time, m.bot.time_formatted = 400.0, "06:40"
    ground = NS(map=WalkMap(np.ones((100, 100), dtype=bool)))
    m.bot.army = NS(value=lambda units: 175.0 * len(units), posts=NS(ground=ground), _seen={})
    return m


GOAL = Point2((90, 50))
LONG = (45, 44, 43, 20, 19, 18)       # three in front, three 25 behind


def test_the_front_stands_still_until_the_others_are_there(on_the_way, caplog):
    m = on_the_way
    with caplog.at_level("INFO"):
        for _ in range(3):
            assert m.waiting("strike", column(*LONG), GOAL) == {0, 1, 2}
            m.bot.time += 0.5
            assert m.waiting("strike", column(45, 44, 43, 41, 40, 39), GOAL) == set()
            m.bot.time += 0.5
    assert len(caplog.records) == 1      # one line, not one for every step


def test_not_for_ever(on_the_way):
    m = on_the_way
    waited = 0
    for _ in range(40):
        waited += bool(m.waiting("strike", column(*LONG), GOAL))
        m.bot.time += 0.5
    assert waited == pytest.approx(config.COLUMN_WAIT / 0.5, abs=2)


def test_nobody_waits_in_a_fight_or_under_fire(on_the_way):
    m = on_the_way
    foe = NS(position=Point2((54, 50)), type_id=U.MARINE)
    m.bot.army._seen = {1: (foe, m.bot.time)}
    assert m.waiting("strike", column(*LONG), GOAL) == set()
    m.bot.army._seen = {}
    assert m.waiting("strike", column(*LONG), GOAL) == {0, 1, 2}
    m.bot.time += 0.5
    assert m.waiting("strike", column(*LONG, health=130.0), GOAL) == set()      # a tank we don't see
    m.bot.time += 0.5
    assert m.waiting("strike", column(*LONG, health=130.0), GOAL) == set()


def test_nobody_waits_in_front_of_a_bunker_or_at_the_target(on_the_way):
    m = on_the_way
    m.bot.scouting.structures = {1: NS(type_id=U.BUNKER, position=Point2((54, 50)))}
    m._ramps = None
    assert m.waiting("strike", column(*LONG), GOAL) == set()
    m.bot.scouting.structures = {}
    m.bot.state.game_loop += 1
    assert m.waiting("strike", column(80, 79, 78, 50, 49, 48), GOAL) == set()
