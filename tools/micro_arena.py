"""Measure stalker micro on its own: staged fights with the bot's real micro code, no economy.

    python tools/micro_arena.py --rounds 4                       # every matchup, with Blink
    python tools/micro_arena.py --no-blink --only roach marauder
    python tools/micro_arena.py --set STALKER_BLINK_HP_FRACTION=1.0   # try another bot/config.py value

Our stalkers (Army._micro) fight an enemy squad that attack-moves at them. Every round spawns both sides
fresh with debug commands. The number that matters is "trade": enemy resources killed / ours lost.
Real opponents retreat, focus fire and bring mixed armies, so use this to compare two versions of the
micro, not to predict who wins a real fight.
"""

from __future__ import annotations

import argparse
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sc2 import maps  # noqa: E402
from sc2.bot_ai import BotAI  # noqa: E402
from sc2.data import Race  # noqa: E402
from sc2.ids.unit_typeid import UnitTypeId as U  # noqa: E402
from sc2.ids.upgrade_id import UpgradeId as Up  # noqa: E402
from sc2.main import run_game  # noqa: E402
from sc2.player import Bot  # noqa: E402

from bot import config  # noqa: E402
from bot.army import Mode  # noqa: E402
from bot.main import BulwarkBot  # noqa: E402

# name -> (stalkers, enemy squad). About equal resources on both sides.
MATCHUPS = {
    "roach": (12, {U.ROACH: 20}),
    "ling": (12, {U.ZERGLING: 50}),
    "roach_hydra": (14, {U.ROACH: 12, U.HYDRALISK: 8}),
    "marine_marauder": (14, {U.MARINE: 20, U.MARAUDER: 11}),
    "marauder": (12, {U.MARAUDER: 16}),
    "stalker": (12, {U.STALKER: 12}),
    "zealot_immortal": (14, {U.ZEALOT: 10, U.IMMORTAL: 3}),
}
# Bigger fights we should win; the question is how cheaply. Like the ones around 12:00 on the ladder.
MATCHUPS |= {
    "big_bio": (28, {U.MARINE: 30, U.MARAUDER: 12}),
    "tank_line": (28, {U.MARINE: 24, U.MARAUDER: 8, U.SIEGETANKSIEGED: 3}),
    "big_stalker": (28, {U.STALKER: 22}),
    "big_roach_hydra": (28, {U.ROACH: 24, U.HYDRALISK: 12}),
}
# We attack in a long column: a third of the stalkers there, the rest 12 and 24 behind.
IN_A_COLUMN = {"column_tank_line": "tank_line", "column_big_bio": "big_bio"}
MATCHUPS |= {name: MATCHUPS[base] for name, base in IN_A_COLUMN.items()}
# Two sentries with 100 energy join our side in these.
WITH_SENTRIES = {"sentry_marine_marauder": "marine_marauder", "sentry_roach_hydra": "roach_hydra", "sentry_stalker": "stalker"}
MATCHUPS |= {name: MATCHUPS[base] for name, base in WITH_SENTRIES.items()}
ROUND_SECONDS = 45
GAP = 20  # distance between the two squads at the start


class ArenaBot(BulwarkBot):
    def __init__(self, names: list[str], rounds: int, blink: bool) -> None:
        super().__init__()
        self.todo = [n for n in names for _ in range(rounds)]
        self.use_blink = blink
        self.current: str | None = None
        self.started = 0.0
        self.results: dict[str, list[tuple[float, float]]] = {}
        self.sentries_lost: dict[str, list[int]] = {}
        self.fired: dict[str, list] = {}      # matchup -> [shots, stalker seconds]
        self.cooldowns: dict[int, float] = {}
        self.last_time = 0.0
        self.phase = "setup"

    async def on_start(self) -> None:
        self.client.game_step = 2
        self.scouting.on_start()
        self.mid = self.game_info.map_center
        await self.client.debug_show_map()
        if self.use_blink:
            await self.client.debug_fast_build()
            await self.client.debug_all_resources()
            p = self.start_location.towards(self.mid, 8)
            await self.client.debug_create_unit([[U.PYLON, 1, p, 1], [U.TWILIGHTCOUNCIL, 1, p.offset((3, 3)), 1]])

    def cost(self, units) -> float:
        total = 0
        for u in units:
            c = self.calculate_unit_value(u.type_id)
            total += c.minerals + c.vespene
        return total

    async def on_step(self, iteration: int) -> None:
        self.scouting.update_memory()
        ours = self.units({U.STALKER, U.SENTRY})
        theirs = self.enemy_units.filter(lambda e: e.type_id != U.PROBE)
        if self.phase == "setup":
            done = not self.use_blink or self.already_pending_upgrade(Up.BLINKTECH) == 1
            if not done:
                if self.structures(U.TWILIGHTCOUNCIL).ready.idle:
                    self.research(Up.BLINKTECH)
                if self.time > 60:
                    raise RuntimeError("Blink never finished in the arena setup")
                return
            self.phase = "spawn"
        if self.phase == "spawn":
            if ours or theirs:
                await self.client.debug_kill_unit([u.tag for u in ours + theirs])
                return
            if not self.todo:
                await self.client.leave()
                return
            self.current = self.todo.pop(0)
            n, squad = MATCHUPS[self.current]
            left, right = self.mid.offset((-GAP / 2, 0)), self.mid.offset((GAP / 2, 0))
            sentries = [[U.SENTRY, 2, left, 1]] if self.current in WITH_SENTRIES else []
            self.army.mode = Mode.ATTACK if self.current in IN_A_COLUMN else Mode.DEFEND
            stalkers = [[U.STALKER, n, left, 1]]
            if self.current in IN_A_COLUMN:
                stalkers = [[U.STALKER, n // 3 + (i < n % 3), left.offset((-12 * i, 0)), 1] for i in range(3)]
            await self.client.debug_create_unit(stalkers + sentries + [[t, k, right.offset((5, 0)) if t == U.SIEGETANKSIEGED else right, 2] for t, k in squad.items()])
            self.started, self.phase = self.time, "wait"
            return
        if self.phase == "wait":
            if ours and theirs and self.time - self.started > 1:
                if ours(U.SENTRY):
                    await self.client.debug_set_unit_value(ours(U.SENTRY), 1, 100)
                self.start_value = (self.cost(ours), self.cost(theirs))
                self.phase = "fight"
                self.last_time = self.time
            return
        over = not ours or not theirs or self.time - self.started > ROUND_SECONDS
        if over:
            lost, killed = self.start_value[0] - self.cost(ours), self.start_value[1] - self.cost(theirs)
            self.results.setdefault(self.current, []).append((killed, lost))
            if self.current in WITH_SENTRIES:
                self.sentries_lost.setdefault(self.current, []).append(2 - ours(U.SENTRY).amount)
            self.phase = "spawn"
            return
        self.army.in_combat = True
        fired = self.fired.setdefault(self.current, [0, 0.0])
        for s in ours(U.STALKER):
            fired[0] += s.weapon_cooldown > self.cooldowns.get(s.tag, 0.0)
            fired[1] += self.time - self.last_time
        self.cooldowns = {s.tag: s.weapon_cooldown for s in ours(U.STALKER)}
        self.last_time = self.time
        self.army._micro(ours, theirs.center, self.mid.offset((-20, 0)))

    async def on_end(self, game_result) -> None:
        pass


class AttackMove(BotAI):
    """The enemy: every unit attack-moves at the closest of our units (the built-in AI just stands there)."""

    async def on_step(self, iteration: int) -> None:
        self.client.game_step = 4
        if iteration % 4:
            return
        for u in self.units.exclude_type({U.PROBE}):
            if self.enemy_units:
                u.attack(self.enemy_units.closest_to(u).position)
            else:
                u.attack(self.game_info.map_center)


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--map", default="AcropolisLE")
    ap.add_argument("--rounds", type=int, default=4)
    ap.add_argument("--only", nargs="+", default=[m for m in MATCHUPS if m not in WITH_SENTRIES | IN_A_COLUMN], choices=list(MATCHUPS))
    ap.add_argument("--no-blink", action="store_true")
    ap.add_argument("--set", nargs="*", default=[], metavar="NAME=NUMBER", help="override bot/config.py numbers")
    args = ap.parse_args()
    for kv in args.set:
        name, value = kv.split("=", 1)
        if not hasattr(config, name):
            ap.error(f"bot/config.py has no {name}")
        setattr(config, name, float(value))
    bot = ArenaBot(args.only, args.rounds, not args.no_blink)
    try:
        run_game(maps.get(args.map), [Bot(Race.Protoss, bot), Bot(Race.Protoss, AttackMove())], realtime=False)
    except AssertionError:
        pass  # python-sc2 trips over the second client closing first; the rounds are done by then
    print(f"{'matchup':<18}{'rounds':>7}{'killed':>8}{'lost':>8}{'trade':>7}{'shots':>7}")
    all_k = all_l = 0.0
    for name, rows in bot.results.items():
        k, lo = sum(r[0] for r in rows), sum(r[1] for r in rows)
        all_k, all_l = all_k + k, all_l + lo
        print(f"{name:<18}{len(rows):>7}{k / len(rows):>8.0f}{lo / len(rows):>8.0f}{k / max(lo, 1):>7.2f}"
              f"{bot.fired[name][0] * 1.34 / max(bot.fired[name][1], 1):>7.0%}"
              + (f"   sentries lost {sum(bot.sentries_lost[name])}/{2 * len(rows)}" if name in bot.sentries_lost else ""))
    print(f"{'all':<33}{'':>8}{all_k / max(all_l, 1):>7.2f}")
    if bot.todo:
        print(f"stopped early: {len(bot.todo)} rounds not played")
    return 1 if bot.todo else 0


if __name__ == "__main__":
    sys.exit(main())
