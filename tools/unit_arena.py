"""Fight arena for mid-game units: does swapping some stalkers for templar, archons, immortals or phoenixes pay off?

Two armies are created in the middle of the map and fight to the end. Ours is moved by the bot's real army,
templar and phoenix code; the other side attack-moves (sieging its tanks). Both sides have all upgrades.
Each of our armies costs about the same, so the comparison is per resource, not per unit.

    python tools/unit_arena.py --enemy bio --ours stalkers templar --rounds 6

Prints, per army, the average share of value left on each side. Needs StarCraft II (SC2PATH).
"""

from __future__ import annotations

import argparse
import json
import logging
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from sc2 import maps
from sc2.bot_ai import BotAI
from sc2.data import Race
from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.main import run_game
from sc2.player import Bot

from bot import config
from bot.army import Mode
from bot.main import BulwarkBot

# Our armies, all about 3,500 resources (minerals + gas).
OURS = {
    "stalkers": {U.STALKER: 20},
    "mix": {U.STALKER: 15, U.ZEALOT: 9},
    "templar": {U.STALKER: 16, U.HIGHTEMPLAR: 4},
    "archons": {U.STALKER: 15, U.ARCHON: 2},
    "immortals": {U.STALKER: 14, U.IMMORTAL: 3},
    "phoenixes": {U.STALKER: 14, U.PHOENIX: 4},
    "templar-immortals": {U.STALKER: 11, U.HIGHTEMPLAR: 4, U.IMMORTAL: 2},
}
ENEMY = {
    "bio": (Race.Terran, {U.MARINE: 28, U.MARAUDER: 8, U.MEDIVAC: 4}),
    "tanks": (Race.Terran, {U.MARINE: 24, U.SIEGETANK: 5, U.MEDIVAC: 2, U.RAVEN: 1}),
    "hydras": (Race.Zerg, {U.HYDRALISK: 14, U.ROACH: 10, U.ZERGLING: 16}),
    "roaches": (Race.Zerg, {U.ROACH: 28}),
    "mutas": (Race.Zerg, {U.MUTALISK: 12, U.ZERGLING: 30}),
    "stalkers": (Race.Protoss, {U.STALKER: 14, U.ZEALOT: 6, U.IMMORTAL: 2}),
}
FIGHT_SECONDS = 45


class Foe(BotAI):
    async def on_start(self) -> None:
        self.client.game_step = 4
        await self.client.debug_upgrade()

    async def on_step(self, iteration: int) -> None:
        center = self.game_info.map_center
        for u in self.units.exclude_type({U.PROBE, U.SCV, U.DRONE, U.OVERLORD, U.LARVA}):
            seen = self.enemy_units.closer_than(12, u)
            if u.type_id == U.SIEGETANK and seen:
                u(AbilityId.SIEGEMODE_SIEGEMODE)
            elif u.type_id == U.SIEGETANKSIEGED:
                pass
            elif u.type_id in (U.MEDIVAC, U.RAVEN):
                army = self.units.of_type({U.MARINE, U.MARAUDER})
                if u.is_idle and army:
                    u.move(army.center) if u.type_id == U.RAVEN else u(AbilityId.SCAN_MOVE, army.center)
            elif u.is_idle:
                u.attack(self.enemy_units.closest_to(u) if self.enemy_units else center)


class Arena(BulwarkBot):
    def __init__(self, ours: list[str], enemy: str, rounds: int, energy: float) -> None:
        super().__init__()
        self.plan = [(name, r) for r in range(rounds) for name in ours]
        self.enemy_army = ENEMY[enemy][1]
        self.energy = energy
        self.results: dict[str, list] = {n: [] for n in ours}
        self.phase = "clear"
        self.since = 0.0
        self.before = (0, 0, 0)
        self.finished = False
        self.energised = False

    async def on_start(self) -> None:
        await super().on_start()
        await self.client.debug_upgrade()
        await self.client.debug_show_map()

    def cost(self, units) -> float:
        total = 0.0
        for u in units:
            v = self.calculate_unit_value(u.type_id)
            total += (v.minerals + v.vespene) * (u.health + u.shield) / (u.health_max + u.shield_max)
        return total

    def theirs(self):
        return self.enemy_units.exclude_type({U.SCV, U.DRONE, U.PROBE, U.LARVA, U.EGG, U.OVERLORD, U.MULE, U.AUTOTURRET})

    def mine(self):
        return self.units.exclude_type(U.PROBE)

    async def on_step(self, iteration: int) -> None:
        now = self.time
        if self.phase == "clear":
            left = self.mine() + self.theirs()
            if left:
                await self.client.debug_kill_unit(left)
            elif now - self.since > 2:
                if not self.plan:
                    self.finished = True
                    await self.client.leave()
                    return
                await self.spawn(self.plan[0][0])
            return
        if self.phase == "spawned":
            if not self.energised and now - self.since > 0.5:
                self.energised = True
                for u in self.units.of_type({U.HIGHTEMPLAR, U.PHOENIX, U.SENTRY}):
                    await self.client.debug_set_unit_value(u, 1, self.energy)
            if now - self.since > 1.0:
                self.start_values = (self.cost(self.mine()), self.cost(self.theirs()))
                self.phase, self.since = "fight", now
                self.before = (self.templar.storms, self.templar.merges, self.hunters.lifts)
            return
        self.scouting.update_memory()
        army = self.army.units()
        self.army.in_combat, self.army.mode = True, Mode.ATTACK
        seen = self.theirs()
        target = seen.closest_to(army.center).position if seen and army else self.game_info.map_center
        await self.templar.merge()
        self.army._micro(army, target, self.start_location)
        self.hunters.step()
        if not self.mine() or not seen or now - self.since > FIGHT_SECONDS:
            name, _ = self.plan.pop(0)
            row = (round(self.cost(self.mine()) / self.start_values[0], 3), round(self.cost(seen) / self.start_values[1], 3),
                   *(a - b for a, b in zip((self.templar.storms, self.templar.merges, self.hunters.lifts), self.before)),
                   round(now - self.since))
            self.results[name].append(row)
            print(name, [round(v) for v in self.start_values], row, flush=True)
            self.phase, self.since = "clear", now

    async def spawn(self, name: str) -> None:
        c = self.game_info.map_center
        toward = self.enemy_start_locations[0]
        ours_at, theirs_at = c.towards(self.start_location, 9), c.towards(toward, 9)
        await self.client.debug_create_unit([[t, n, ours_at, self.player_id] for t, n in OURS[name].items()])
        await self.client.debug_create_unit([[t, n, theirs_at, 3 - self.player_id] for t, n in self.enemy_army.items()])
        self.phase, self.since, self.energised = "spawned", self.time, False


def main() -> int:
    ap = argparse.ArgumentParser()
    ap.add_argument("--ours", nargs="+", default=["stalkers", "templar"], choices=OURS)
    ap.add_argument("--enemy", default="bio", choices=ENEMY)
    ap.add_argument("--rounds", type=int, default=6)
    ap.add_argument("--energy", type=float, default=100.0, help="starting energy of our casters")
    ap.add_argument("--map", default="AcropolisLE")
    ap.add_argument("--debug", action="store_true")
    args = ap.parse_args()
    logging.basicConfig(level=logging.INFO if args.debug else logging.WARNING, format="%(message)s")
    config.PHOENIX_GUARDS = 0  # every phoenix hunts here
    arena = Arena(args.ours, args.enemy, args.rounds, args.energy)
    try:
        run_game(maps.get(args.map), [Bot(Race.Protoss, arena), Bot(ENEMY[args.enemy][0], Foe())], realtime=False)
    except Exception:  # python-sc2 sometimes trips over one side leaving; the fights are done by then
        if not arena.finished:
            raise
    print(f"\nagainst {args.enemy}: share of value left (ours, theirs), storms, merges, lifts")
    for name, rows in arena.results.items():
        if rows:
            n = len(rows)
            avg = [round(sum(r[i] for r in rows) / n, 2) for i in range(6)]
            wins = sum(r[0] > r[1] for r in rows)
            print(json.dumps({"army": name, "won": f"{wins}/{n}", "ours_left": avg[0], "theirs_left": avg[1],
                              "storms": avg[2], "merges": avg[3], "lifts": avg[4], "seconds": avg[5]}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
