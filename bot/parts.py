"""A step of the bot is made of many parts. One that fails is left out, and the others still run.

python-sc2 ends the game on the first error, so main.py runs every big part on its own. But the army's step alone has about thirty
parts, one after the other, and an error in one of them, again and again, left everybody after it without orders until the end of the
game. Tried in full games with one part broken from 5:00 on: without the Zealot raids the army got no orders any more, without Chrono
Boost nothing was built any more, and 7,700 minerals lay in the bank at 10:00.
"""

from __future__ import annotations

import inspect
from collections.abc import Callable
from typing import TYPE_CHECKING, Any

if TYPE_CHECKING:
    from bot.main import BulwarkBot


def part(bot: BulwarkBot, name: str, fn: Callable, *args: Any, otherwise: Any = None) -> Any:
    """What fn returns, or `otherwise` when it fails."""
    try:
        return fn(*args)
    except Exception:
        bot.failed(name)
        return otherwise


async def asking(bot: BulwarkBot, name: str, fn: Callable, *args: Any, otherwise: Any = None) -> Any:
    """The same for a part that has to ask the game something."""
    try:
        result = fn(*args)
        return await result if inspect.isawaitable(result) else result
    except Exception:
        bot.failed(name)
        return otherwise
