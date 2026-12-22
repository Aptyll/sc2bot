"""Stage the same attacks on our outer bases and measure how well they are held.

    python tools/stage_attacks.py --map PylonAIE_v4 --race zerg --push 1
    BULWARK_SPLIT=0 BULWARK_ROVERS=0 python tools/stage_attacks.py ...     # the same with one undivided army

Bulwark plays its normal game against a bot that does nothing but attack with spawned units:
a small raid on the second outer base at 7:30, one on the front base at 8:15, and at 9:00 a push worth
--share of our army on the outer base given by --push (0 = front). Prints one JSON line per attack:
what we lost, what they lost, and how long until our army reached them.
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(ROOT))

from sc2 import maps  # noqa: E402
from sc2.bot_ai import BotAI  # noqa: E402
from sc2.data import Race  # noqa: E402
from sc2.ids.unit_typeid import UnitTypeId as U  # noqa: E402
from sc2.main import run_game  # noqa: E402
from sc2.player import Bot  # noqa: E402
from sc2.position import Point2  # noqa: E402

from bot.main import BulwarkBot  # noqa: E402

RAID = {"terran": {U.MARINE: 8, U.MARAUDER: 2}, "zerg": {U.ZERGLING: 12, U.ROACH: 3}, "protoss": {U.ZEALOT: 3, U.STALKER: 2}}
# Mix of a push, scaled to the wanted value.
PUSH = {"terran": {U.MARINE: 8, U.MARAUDER: 4, U.SIEGETANK: 1}, "zerg": {U.ROACH: 6, U.HYDRALISK: 3, U.ZERGLING: 4},
        "protoss": {U.ZEALOT: 3, U.STALKER: 3, U.IMMORTAL: 1}}
RACES = {"terran": Race.Terran, "zerg": Race.Zerg, "protoss": Race.Protoss}


class Shared:
    order: tuple | None = None      # (units, where, target) for the attacker to spawn


class Attacker(BotAI):
    async def on_start(self):
        self.client.game_step = 4
        self.target = None

    async def on_step(self, iteration):
        if Shared.order is not None:
            units, where, self.target = Shared.order
            Shared.order = None
            await self.client.debug_create_unit([[t, n, where, self.player_id] for t, n in units.items()])
        if self.target is not None and iteration % 8 == 0:
            for u in self.units.exclude_type({U.SCV, U.DRONE, U.PROBE, U.OVERLORD, U.LARVA}):
                if u.is_idle:
                    u.attack(self.target)


class Staged(BulwarkBot):
    plan: list = []
    race_name = "terran"
    share = 0.8
    out = None

    async def on_start(self):
        await super().on_start()
        self.todo = list(self.plan)
        self.event = None

    def score(self):
        s = self.state.score
        return {"army": s.lost_minerals_army + s.lost_vespene_army, "eco": s.lost_minerals_economy,
                "probes": self.probes_lost, "killed": s.killed_minerals_army + s.killed_vespene_army}

    async def on_step(self, iteration):
        await super().on_step(iteration)
        e = self.event
        if e is not None:
            foes = self.enemy_units.exclude_type({U.SCV, U.DRONE, U.PROBE, U.OVERLORD})
            for f in foes:
                if e["met"] is None and self.army.units().closer_than(9, f).amount >= 3:
                    e["met"] = round(self.time - e["start"], 1)
            if self.time > e["start"] + e["length"]:
                now = self.score()
                row = {k: round(now[k] - e["before"][k]) for k in now}
                row |= {"kind": e["kind"], "base": e["base"], "met_after": e["met"], "sent": e["sent"], "ours": e["ours"],
                        "bases": f"{e['halls']}->{self.townhalls.ready.amount}", "split": self.army.posts.active,
                        "middle_seen": e["seen"], "map": self.game_info.map_name, "race": self.race_name}
                print("RESULT " + json.dumps(row), flush=True)
                self.event = None
                await self.client.debug_kill_unit(set(foes.tags) or {0})
        elif self.todo and self.time >= self.todo[0][0]:
            _, kind, k, length = self.todo.pop(0)
            outer = self.army.posts.outer()
            base = outer[min(k, len(outer) - 1)]
            path = self.army.posts.ground.path_to_enemy(base.position)
            ours = self.army.value(self.army.units())
            if kind == "raid":
                units = dict(RAID[self.race_name])
            else:
                piece = PUSH[self.race_name]
                worth = sum((self.calculate_unit_value(t).minerals + self.calculate_unit_value(t).vespene) * n for t, n in piece.items())
                units = {t: max(1, round(c * self.share * ours / worth)) for t, c in piece.items()}
            sent = sum((self.calculate_unit_value(t).minerals + self.calculate_unit_value(t).vespene) * n for t, n in units.items())
            Shared.order = (units, Point2(path[min(30 if kind == "raid" else 62, len(path) - 1)]), base.position)
            self.event = {"kind": kind, "base": k, "start": self.time, "length": length, "met": None, "before": self.score(),
                          "sent": sent, "ours": round(ours), "halls": self.townhalls.ready.amount,
                          "seen": round(self.army.rovers.seen_share(), 2)}
        elif not self.todo:
            await self.client.leave()


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--map", default="PylonAIE_v4")
    ap.add_argument("--race", default="terran", choices=RACES)
    ap.add_argument("--push", type=int, default=0, help="outer base the push goes for: 0 front, 1 second")
    ap.add_argument("--share", type=float, default=0.8, help="value of the push as a share of our army")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    Staged.race_name, Staged.share = args.race, args.share
    Staged.plan = [(450, "raid", 1, 35), (495, "raid", 0, 35), (540, "push", args.push, 70)]
    (ROOT / "replays").mkdir(exist_ok=True)
    run_game(maps.get(args.map), [Bot(Race.Protoss, Staged()), Bot(RACES[args.race], Attacker())], realtime=False,
             game_time_limit=700)
    return 0


if __name__ == "__main__":
    sys.exit(main())
