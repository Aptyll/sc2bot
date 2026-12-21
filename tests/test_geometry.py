import pytest
from sc2.position import Point2

from bot import config
from bot.geometry import (
    SpeedMineStep,
    away_from_minerals,
    carried_travel_time,
    defense_anchor,
    leapfrog_hop_point,
    leapfrog_travel_time,
    mineral_gather_point,
    nexus_return_point,
    speed_mine_step,
)

NEXUS = Point2((50, 50))
MINERAL = Point2((50, 57))


def test_gather_point_is_in_front_of_patch():
    gp = mineral_gather_point(MINERAL, NEXUS)
    assert gp.distance_to(MINERAL) == pytest.approx(config.MINERAL_MINING_OFFSET)
    assert gp.distance_to(NEXUS) < MINERAL.distance_to(NEXUS)


def test_return_point_is_at_nexus_edge():
    rp = nexus_return_point(NEXUS, MINERAL)
    assert rp.distance_to(NEXUS) == pytest.approx(config.NEXUS_RETURN_OFFSET)
    assert rp.distance_to(MINERAL) < NEXUS.distance_to(MINERAL)


def test_speed_mine_only_inside_window():
    gp = mineral_gather_point(MINERAL, NEXUS)
    rp = nexus_return_point(NEXUS, MINERAL)
    far = gp.towards(NEXUS, 3.0)
    mid = gp.towards(NEXUS, 1.2)
    there = gp.towards(NEXUS, 0.2)
    assert speed_mine_step(far, False, gp, rp) is SpeedMineStep.NONE
    assert speed_mine_step(mid, False, gp, rp) is SpeedMineStep.MOVE_THEN_GATHER
    assert speed_mine_step(there, False, gp, rp) is SpeedMineStep.NONE
    assert speed_mine_step(rp.towards(MINERAL, 1.5), True, gp, rp) is SpeedMineStep.MOVE_THEN_RETURN
    assert speed_mine_step(rp.towards(MINERAL, 0.1), True, gp, rp) is SpeedMineStep.NONE


def test_leapfrog_hop_is_inside_load_range():
    probe = Point2((0, 0))
    dest = Point2((40, 0))
    hop = leapfrog_hop_point(probe, dest, load_range=6)
    assert 0 < hop.distance_to(probe) < 6
    assert hop.distance_to(dest) < probe.distance_to(dest)
    assert leapfrog_hop_point(Point2((38, 0)), dest, load_range=6) == dest


@pytest.mark.parametrize("prism_speed", [4.13, 5.36])
def test_leapfrog_is_no_faster_than_carrying(prism_speed):
    # The reasoning in bot/prism.py: in an ideal world the drop/re-load loop ties with carrying.
    d = 60.0
    leap = leapfrog_travel_time(d, walk_speed=3.94, prism_speed=prism_speed, load_range=6.0)
    carry = carried_travel_time(d, prism_speed)
    assert leap == pytest.approx(carry)
    assert carry < carried_travel_time(d, 3.94)  # and either beats walking


def test_defense_anchor_and_pylon_spot():
    enemy = Point2((150, 150))
    anchor = defense_anchor(NEXUS, enemy, 5.5)
    assert anchor.distance_to(NEXUS) == pytest.approx(5.5)
    assert anchor.distance_to(enemy) < NEXUS.distance_to(enemy)
    behind = away_from_minerals(NEXUS, MINERAL, 7)
    assert behind.distance_to(MINERAL) > NEXUS.distance_to(MINERAL)


def test_mineral_move_target_sits_on_the_patch_edge_facing_the_nexus():
    from bot.geometry import mineral_move_target

    nexus = Point2((50.5, 50.5))
    mineral = Point2((50.0, 57.5))  # 2x1 patch straight above the nexus
    target = mineral_move_target(mineral, nexus, [])
    # just below the patch's bottom edge (y = 57.0) by a worker radius, between patch and nexus
    assert 56.4 < target.y < 56.6
    assert target.distance_to(nexus) < mineral.distance_to(nexus)
