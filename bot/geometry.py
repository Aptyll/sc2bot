"""Pure geometry helpers. No game connection needed, so these are unit tested."""

from __future__ import annotations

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
