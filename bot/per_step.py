"""Work an answer out once per step.

The army list and its supply are asked for several hundred times in one step, and each time the bot went through all our units again.
That was half of our computing time in the mid game, and at normal game speed a slow step means fewer shots.
"""

from __future__ import annotations

import functools
from collections.abc import Callable
from typing import Any


def per_step(fn: Callable[[Any], Any]) -> Callable[[Any], Any]:
    """For methods without arguments of an object with a `bot`, whose answer can't change before the next step.

    The game loop tells the steps apart: events such as a unit's death already come with the new state, before on_step().
    """
    name = f"_{fn.__name__}_this_step"

    @functools.wraps(fn)
    def once(self):
        loop = self.bot.state.game_loop
        kept = self.__dict__.get(name)
        if kept is None or kept[0] != loop:
            kept = self.__dict__[name] = (loop, fn(self))
        return kept[1]

    return once
