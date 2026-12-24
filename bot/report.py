"""Match tags for AI Arena: what a replay does not show.

A chat message "Tag:xyz" becomes a tag of the match on aiarena.net, and anyone can read those
(`python tools/ladder_status.py --tags`), while our log there is only for the owner of the bot. The tags say which version
played, which part of the bot failed, what the scouts made of the opening, and how we stood at a few fixed times.
Only ladder/run.py sends them, to our own team, so an opponent never sees them. What each one means: ladder/README.md.
"""

from __future__ import annotations

import re
from pathlib import Path
from typing import TYPE_CHECKING

from bot import config

if TYPE_CHECKING:
    from bot.main import BulwarkBot

LONGEST = 32                                       # characters AI Arena keeps of a tag...
MOST = 32                                          # ...and tags per match
FOR_ERRORS = 6                                     # of these, so many stay free for errors
CHECKPOINTS = (240, 360, 480, 600, 900, 1200)      # seconds: how we stand
COUNTERS = (480, 900)                              # seconds: how often the newest parts of the army acted


def build_commit(folder: Path) -> str:
    """The commit the ladder zip was built from: the first line of the BUILD.txt that ladder/make_zip.py puts into it."""
    try:
        return (folder / "BUILD.txt").read_text().split()[1]
    except (OSError, IndexError):
        return ""


def clean(tag: str) -> str:
    return re.sub(r"[^a-z0-9_-]", "-", tag.lower())[:LONGEST]


def clock(seconds: float) -> str:
    return f"{int(seconds) // 60:02d}{int(seconds) % 60:02d}"


class Report:
    def __init__(self, bot: BulwarkBot, version: str = "") -> None:
        self.bot = bot
        self.tags: list[str] = []                  # everything reported so far
        self._new: list[str] = []
        self._seen: set[str] = set()               # errors and reads we told about
        self._checkpoints, self._counters = list(CHECKPOINTS), list(COUNTERS)
        if version:
            self._add(f"v_{version}")

    def _add(self, tag: str, error: bool = False) -> None:
        if len(self.tags) < (MOST if error else MOST - FOR_ERRORS):
            self.tags.append(clean(tag))
            self._new.append(self.tags[-1])

    def _once(self, tag: str, error: bool = False) -> None:
        """With the time when it was first true."""
        if tag not in self._seen:
            self._seen.add(tag)
            self._add(f"{tag}_{clock(self.bot.time)}", error)

    def step(self) -> list[str]:
        """The tags that are new since the last step."""
        bot = self.bot
        for part in bot.errors:
            self._once(f"err_{part}", error=True)
        for signal in bot.scouting.read.signals:
            self._once(f"read_{signal.value}")
        if bot.opponent_id and "opponent" not in self._seen:         # is it one that we have a plan for? (bot/four_gate.py)
            self._seen.add("opponent")
            self._add(f"opp_{str(bot.opponent_id)[:8]}")
        if bot.four_gate.on:
            self._once("fourgate")
            if bot.four_gate.steal.taken and bot.four_gate.steal.over:
                self._once(f"gas-steal-{bot.four_gate.steal.stood}")
            if bot.four_gate.halls_killed:
                self._once("fourgate-hall")
            if not bot.four_gate.attacking:
                self._once("fourgate-over")
        if bot.army.cliffs.times:
            self._once("cliff")
        if bot.army.runby.times:
            self._once("runby")
        if bot.prism.front.brought >= 5:
            self._once("prism")
        if bot.army.spies.buildings:
            self._once("intruder")
        if bot.army.airwatch.formed:
            self._once("airwatch")
        if bot.army.shipwatch.fights:
            self._once("ships")
        if bot.army.tempests.hunts:
            self._once("tempests")
        if bot.army.drops.count:
            self._once("drop")
        if bot.unblock.times:
            self._once("unblock")
        if bot.macro.held_for and bot.time > config.PVP_HOLD_UNTIL:       # it can't start again
            self._once(f"held-{bot.macro.held_for:.0f}s")
        if self._checkpoints and bot.time >= self._checkpoints[0]:
            self._add(f"t{self._checkpoints.pop(0) // 60:02d}_{self._standing()}")
        if self._counters and bot.time >= self._counters[0]:
            self._add(f"x{self._counters.pop(0) // 60:02d}_{self._acted()}")
        new, self._new = self._new, []
        return new

    def _standing(self) -> str:
        """Probes, army supply, bases, and what we killed and lost in hundreds."""
        s = self.bot.stats()
        return f"w{s['workers']}_a{s['army_supply']:.0f}_b{s['bases']}_k{s['killed'] // 100}_l{s['lost'] // 100}"

    def _acted(self) -> str:
        """Regroups, recalls, strikes, squads against raids, times probes ran away, seconds of units first."""
        bot, army = self.bot, self.bot.army
        return (f"rg{army.regroup.times}_rc{army.recall.times}_st{len(army.strike.history)}_sq{army.answer.squads_sent}"
                f"_pf{bot.safety.left}_uf{bot.macro.units_first_seconds:.0f}")
