"""Pure geometry helpers. No game connection needed, so these are unit tested."""

from __future__ import annotations

import math
from enum import Enum

from sc2.position import Point2

from bot import config


def mineral_gather_point(mineral: Point2, nexus: Point2, offset: float = config.MINERAL_MINING_OFFSET) -> Point2:
    """The spot a speed-mining worker runs to before its gather order kicks in."""
    return mineral.towards(nexus, offset)


def nexus_return_point(nexus: Point2, mineral: Point2, offset: float = config.NEXUS_RETURN_OFFSET) -> Point2:
    """The spot a carrying worker runs to before its return order kicks in."""
    return nexus.towards(mineral, offset)


class SpeedMineStep(Enum):
    NONE = 0
    MOVE_THEN_GATHER = 1
    MOVE_THEN_RETURN = 2


def speed_mine_step(
    worker: Point2,
    carrying: bool,
    gather_point: Point2,
    return_point: Point2,
    gather_window: tuple[float, float] = config.GATHER_WINDOW,
    return_window: tuple[float, float] = config.RETURN_WINDOW,
) -> SpeedMineStep:
    """Decide whether to replace a worker's harvest order with move + queued harvest.

    Outside the window we do nothing: far away the default pathing is fine, and
    right next to the target the worker is already there.
    """
    if carrying:
        d = worker.distance_to(return_point)
        if return_window[0] < d < return_window[1]:
            return SpeedMineStep.MOVE_THEN_RETURN
        return SpeedMineStep.NONE
    d = worker.distance_to(gather_point)
    if gather_window[0] < d < gather_window[1]:
        return SpeedMineStep.MOVE_THEN_GATHER
    return SpeedMineStep.NONE


def leapfrog_hop_point(probe: Point2, destination: Point2, load_range: float = config.PRISM_LOAD_RANGE) -> Point2:
    """Where the prism should be to re-load a walking probe from as far ahead as possible."""
    hop = max(0.0, load_range - 0.5)
    if probe.distance_to(destination) <= hop:
        return destination
    return probe.towards(destination, hop)


def carried_travel_time(distance: float, speed: float) -> float:
    return distance / speed if speed > 0 else float("inf")


def leapfrog_travel_time(distance: float, walk_speed: float, prism_speed: float, load_range: float) -> float:
    """Ideal time for the drop / re-load cycle over a straight line, ignoring command delays.

    Each cycle: the probe is dropped under the prism, the prism flies on and the gap
    grows at (prism_speed - walk_speed) until it equals the load range, then the
    probe is re-loaded and jumps the gap. Distance covered per cycle is
    walk_speed * t + load_range with t = load_range / (prism_speed - walk_speed),
    which works out to exactly prism_speed * t: the same as just carrying the probe.
    This function exists so the claim is tested, not just asserted.
    """
    if prism_speed <= walk_speed:
        # The prism can never get ahead again, so after the first jump it is a walk.
        return carried_travel_time(max(0.0, distance - load_range), walk_speed)
    t_cycle = load_range / (prism_speed - walk_speed)
    per_cycle = walk_speed * t_cycle + load_range
    return distance / per_cycle * t_cycle


def defense_anchor(nexus: Point2, towards: Point2, distance: float = config.DEFENSE_CLUSTER_DISTANCE) -> Point2:
    """Where to put the pylon that powers a base's cannons and batteries."""
    if nexus.distance_to(towards) < 1e-6:
        return nexus
    return nexus.towards(towards, distance)


def away_from_minerals(nexus: Point2, mineral_center: Point2, distance: float = 7.0) -> Point2:
    """A spot on the far side of the nexus from its minerals: safe for pylons, out of the mining paths."""
    if nexus.distance_to(mineral_center) < 1e-6:
        return nexus
    return nexus.towards(mineral_center, -distance)


# ---------------------------------------------------------------------------------------------------
# Speed-mining move targets, after Ares-SC2's ResourceManager (MIT, credit to sharpy-sc2).
# A mineral field is a 2x1 footprint and a townhall a 5x5 minus corners, so "centre towards nexus"
# can land inside a patch or beside it. The best target is the edge of the patch nearest the
# townhall, pushed out by a worker radius, unless another patch is in the straight path.
MINING_RADIUS = 1.35
WORKER_RADIUS = 0.375
MINERAL_HALF = (1.0, 0.5)
TOWNHALL_HALVES = ((2.5, 1.5), (1.5, 2.5))
MINERAL_TARGET_OFFSET = 0.1


def _circle_intersections(a: Point2, ra: float, b: Point2, rb: float) -> list[Point2]:
    d = a.distance_to(b)
    if d == 0 or d > ra + rb or d < abs(ra - rb):
        return []
    x = (ra * ra - rb * rb + d * d) / (2 * d)
    h = math.sqrt(max(0.0, ra * ra - x * x))
    mx, my = a.x + x * (b.x - a.x) / d, a.y + x * (b.y - a.y) / d
    ox, oy = h * (b.y - a.y) / d, h * (b.x - a.x) / d
    return [Point2((mx + ox, my - oy)), Point2((mx - ox, my + oy))]


def _closest_points_between_rects(a: Point2, a_half, b: Point2, b_half) -> tuple[Point2, Point2]:
    pa, pb = [0.0, 0.0], [0.0, 0.0]
    for i in (0, 1):
        a_lo, a_hi = a[i] - a_half[i], a[i] + a_half[i]
        b_lo, b_hi = b[i] - b_half[i], b[i] + b_half[i]
        if a_hi < b_lo:
            pa[i], pb[i] = a_hi, b_lo
        elif b_hi < a_lo:
            pa[i], pb[i] = a_lo, b_hi
        else:
            pa[i] = pb[i] = min(max(a[i], a_lo, b_lo), a_hi, b_hi)
    return Point2(pa), Point2(pb)


def _leg_blocked(start: Point2, end: Point2, others: list[Point2]) -> bool:
    half_x, half_y = MINERAL_HALF[0] + WORKER_RADIUS, MINERAL_HALF[1] + WORKER_RADIUS
    for i in range(1, 20):
        p = start + (end - start) * (i / 20)
        if any(abs(p.x - o.x) < half_x and abs(p.y - o.y) < half_y for o in others):
            return True
    return False


def mineral_move_target(mineral: Point2, townhall: Point2, other_minerals: list[Point2]) -> Point2:
    """Where a speed-mining worker should run to before its queued gather order on `mineral`."""
    target = mineral.towards(townhall, MINING_RADIUS)
    for other in other_minerals:
        if other.distance_to(target) < MINING_RADIUS and other != mineral:
            points = _circle_intersections(mineral, MINING_RADIUS, other, MINING_RADIUS)
            if len(points) == 2:
                target = townhall.closest(points)
    if mineral.distance_to(townhall) < 10:
        pa, pb = min(
            (_closest_points_between_rects(mineral, MINERAL_HALF, townhall, half) for half in TOWNHALL_HALVES),
            key=lambda pair: pair[0].distance_to(pair[1]),
        )
        mineral_end = pa.towards(pb, WORKER_RADIUS + MINERAL_TARGET_OFFSET)
        nearby = [o for o in other_minerals if o != mineral and o.distance_to(mineral) < 5]
        if not _leg_blocked(mineral_end, pb.towards(pa, WORKER_RADIUS), nearby):
            target = mineral_end
    return target


def townhall_move_target(townhall: Point2, worker: Point2, factor: float = 1.08) -> Point2:
    """Where a carrying worker should run to before its queued return order (Ares: radius 2.75 x 1.08)."""
    return townhall.towards(worker, 2.75 * factor)
