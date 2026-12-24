"""Staged fights against casters: does stepping out of storms and shots (bot/dodge.py) pay?

    python tools/dodge_lab.py --rounds 6                       # storms, ravagers, disruptors
    BULWARK_DODGE=0 python tools/dodge_lab.py --rounds 6       # the same without stepping out

The practice enemy casts at our biggest clump as soon as it is in range, steers disruptor shots into it, and attacks
with the rest. Everyone has every upgrade. Prints one JSON line per kind of fight. Two game clients run side by side.
"""

from __future__ import annotations

import argparse
import json
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from loguru import logger  # noqa: E402

logger.remove()

from sc2 import maps  # noqa: E402
from sc2.bot_ai import BotAI  # noqa: E402
from sc2.data import Race  # noqa: E402
from sc2.ids.ability_id import AbilityId  # noqa: E402
from sc2.ids.unit_typeid import UnitTypeId as U  # noqa: E402
from sc2.main import run_game  # noqa: E402
from sc2.player import Bot  # noqa: E402

from bot.army import Mode  # noqa: E402
from bot.main import BulwarkBot  # noqa: E402

FIGHTS = {
    "storm": ({U.STALKER: 18, U.ZEALOT: 3}, {U.ZEALOT: 14, U.STALKER: 4, U.HIGHTEMPLAR: 3}),
    "ravager": ({U.STALKER: 16}, {U.ROACH: 10, U.RAVAGER: 7}),
    "disruptor": ({U.STALKER: 20}, {U.STALKER: 9, U.ZEALOT: 4, U.DISRUPTOR: 3}),
}
CASTERS = {U.HIGHTEMPLAR, U.DISRUPTOR}
SECONDS = 45


class Ours(BulwarkBot):
    """Bulwark's army code on a staged fight, nothing else."""

    def __init__(self, kinds: list[str], rounds: int) -> None:
        super().__init__()
        self.todo = [k for _ in range(rounds) for k in kinds]
        self.phase = "spawn"
        self.results: dict[str, list[tuple[float, float]]] = {}
        self.side = 1

    async def on_start(self) -> None:
        self.client.game_step = 2
        self.scouting.on_start()
        await self.client.debug_show_map()
        await self.client.debug_upgrade()

    def cost(self, units) -> float:
        return sum(c.minerals + c.vespene for c in (self.calculate_unit_value(u.type_id) for u in units))

    async def on_step(self, iteration: int) -> None:
        self.scouting.update_memory()
        ours = self.units.exclude_type(U.PROBE)
        theirs = self.enemy_units.exclude_type({U.PROBE, U.DISRUPTORPHASED})
        if self.phase == "spawn":
            if ours or theirs:
                await self.client.debug_kill_unit([u.tag for u in ours + theirs])
                return
            if not self.todo:
                await self.client.leave()
                return
            self.kind = self.todo.pop(0)
            self.side = -self.side
            mid = self.game_info.map_center
            left, right = mid.offset((-12 * self.side, 0)), mid.offset((12 * self.side, 0))
            self.home = left.offset((-12 * self.side, 0))
            self.army.mode = Mode.ATTACK
            mine, squad = FIGHTS[self.kind]
            await self.client.debug_create_unit(
                [[t, n, left, self.player_id] for t, n in mine.items()]
                + [[t, n, right, 3 - self.player_id] for t, n in squad.items() if t not in CASTERS]
                + [[t, n, right.offset((3 * self.side, 0)), 3 - self.player_id] for t, n in squad.items() if t in CASTERS])
            self.phase, self.since = "wait", self.time
            return
        if self.phase == "wait":
            if ours and theirs and self.time - self.since > 1:
                templar = theirs(U.HIGHTEMPLAR)
                if templar:
                    await self.client.debug_set_unit_value(templar, 1, 170)
                self.start = (self.cost(ours), self.cost(theirs))
                self.phase = "fight"
            return
        soldiers = theirs.exclude_type(CASTERS)
        if not ours or not theirs or self.time - self.since > SECONDS:
            self.results.setdefault(self.kind, []).append(
                (self.start[1] - self.cost(theirs), self.start[0] - self.cost(ours)))
            self.phase = "spawn"
            return
        self.army.in_combat = True
        self.army._micro(ours, (soldiers or theirs).center, self.home)
        self.dodge.step()

    async def on_end(self, game_result) -> None:
        pass


class Casters(BotAI):
    async def on_start(self) -> None:
        self.client.game_step = 4
        self.next_cast: dict[int, float] = {}
        self.stormed: list[tuple[float, object]] = []
        await self.client.debug_upgrade()

    def clump(self, foes, caster, reach: float, radius: float):
        """The unit of theirs with the most others around it, among those in reach and not in a storm already."""
        spots = [f for f in foes if f.distance_to(caster) < reach
                 and all(self.time - t > 2.5 or f.distance_to(p) > 2.5 for t, p in self.stormed)]
        if not spots:
            return None, 0
        best = max(spots, key=lambda f: foes.closer_than(radius, f).amount)
        return best.position, foes.closer_than(radius, best).amount

    async def on_step(self, iteration: int) -> None:
        foes = self.enemy_units.exclude_type(U.PROBE)
        army = self.units.exclude_type(U.PROBE)
        if not foes:
            return
        for u in army:
            ready = self.time >= self.next_cast.get(u.tag, 0)
            if u.type_id is U.HIGHTEMPLAR:
                spot, n = self.clump(foes, u, 9.5, 1.8)
                if ready and u.energy >= 75 and n >= 3:
                    u(AbilityId.PSISTORM_PSISTORM, spot)
                    self.stormed.append((self.time, spot))
                    self.next_cast[u.tag] = self.time + 1.5
                elif ready:
                    u.move(u.position.towards(foes.closest_to(u), 2 if foes.closest_distance_to(u) > 8 else -2))
            elif u.type_id is U.DISRUPTOR:
                spot, n = self.clump(foes, u, 11, 1.8)
                if ready and spot is not None:
                    u(AbilityId.EFFECT_PURIFICATIONNOVA, spot)
                    self.next_cast[u.tag] = self.time + 21
                elif foes.closest_distance_to(u) < 9:
                    u.move(u.position.towards(foes.closest_to(u), -3))
            elif u.type_id is U.DISRUPTORPHASED:
                spot, _ = self.clump(foes, u, 9, 1.8)
                if spot is not None:
                    u.move(spot)
            elif u.type_id is U.RAVAGER and ready and foes.closest_distance_to(u) < 9:
                spot, _ = self.clump(foes, u, 9, 1.2)
                u(AbilityId.EFFECT_CORROSIVEBILE, spot or foes.closest_to(u).position)
                self.next_cast[u.tag] = self.time + 7.2
            elif iteration % 4 == 0 and (ready or u.type_id is not U.RAVAGER):
                u.attack(foes.closest_to(u).position)


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--only", nargs="+", choices=list(FIGHTS), default=list(FIGHTS))
    ap.add_argument("--rounds", type=int, default=6)
    ap.add_argument("--map", default="AcropolisLE")
    ap.add_argument("--seed", type=int, default=1)
    args = ap.parse_args()
    bot = Ours(args.only, args.rounds)
    try:
        run_game(maps.get(args.map), [Bot(Race.Protoss, bot), Bot(Race.Protoss, Casters())], realtime=False,
                 random_seed=args.seed)
    except AssertionError:
        pass    # python-sc2 has no result when a side leaves
    for kind, rows in bot.results.items():
        killed, lost = sum(k for k, _ in rows), sum(x for _, x in rows)
        print("RESULT " + json.dumps({"fight": kind, "rounds": len(rows), "killed": round(killed / len(rows)),
                                      "lost": round(lost / len(rows)), "trade": round(killed / max(lost, 1), 2),
                                      "each": [[round(k), round(x)] for k, x in rows], "dodged": bot.dodge.dodged}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
