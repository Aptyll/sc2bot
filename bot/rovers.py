"""Rovers: one or two stalkers that keep walking the middle of the map, one on the left and one on the right.

They are eyes, not an attack. Each goes to the place on its side of the map that we have not seen for the
longest, somewhere between our bases and theirs. When something stronger shows up they leave at once, along
the way with the fewest enemies, and blink when it gets close (over a cliff if there is one). They come back
to another place once it is quiet and their shields have recovered. Everything they see goes into
bot/scouting.py like every other sighting.

No game connection in this file (unit tested in tests/test_rovers.py). bot/army.py moves the units.
"""

from __future__ import annotations

import math

from bot.split import Ground, Pos


def side_of(p: Pos, ours: Pos, enemy: Pos) -> int:
    """0 left, 1 right of the line from our main to theirs."""
    cross = (enemy[0] - ours[0]) * (p[1] - ours[1]) - (enemy[1] - ours[1]) * (p[0] - ours[0])
    return 0 if cross > 0 else 1


def waypoints(points: list[Pos], ground: Ground, ours: Pos, enemy: Pos,
              low: float, high: float) -> list[list[Pos]]:
    """The middle of the map per side: points whose walk from us is between `low` and `high` of the total."""
    sides: list[list[Pos]] = [[], []]
    for p in points:
        a, b = ground.to_us(p), ground.to_enemy(p)
        if math.isinf(a) or math.isinf(b) or a + b == 0:
            continue
        if low <= a / (a + b) <= high:
            sides[side_of(p, ours, enemy)].append(p)
    return sides


def pick_waypoint(origin: Pos, options: list[Pos], seen_at: dict[Pos, float], now: float,
                  avoid: list[tuple[Pos, float]]) -> Pos | None:
    """The place not seen for the longest, minus the walk there. avoid: (place, radius) to stay out of."""
    best, best_score = None, -math.inf
    for p in options:
        if any(math.dist(p, a) < r for a, r in avoid):
            continue
        age = min(120.0, now - seen_at.get(p, -120.0))
        score = age - 1.0 * math.dist(origin, p)
        if score > best_score:
            best, best_score = p, score
    return best


def escape(origin: Pos, enemies: list[tuple[Pos, float]], ground: Ground, reach: float, usable) -> Pos | None:
    """Best spot `reach` away: far from what can shoot us, and closer to home on foot.

    enemies: (position, weapon range). usable(p): can we stand there (and see it, for a blink)?
    """
    here = ground.to_us(origin)
    best, best_score = None, -math.inf
    for i in range(16):
        a = 2 * math.pi * i / 16
        p = (origin[0] + math.cos(a) * reach, origin[1] + math.sin(a) * reach)
        if not usable(p):
            continue
        home = ground.to_us(p)
        if math.isinf(home):
            continue
        room = min((math.dist(p, e) - r for e, r in enemies), default=0.0)
        # A blink up or down a cliff changes the walk home by more than its own length: cap both ways.
        gain = max(-2 * reach, min(2 * reach, here - home))
        score = min(room, 12.0) + 0.35 * gain
        if score > best_score:
            best, best_score = p, score
    return best
