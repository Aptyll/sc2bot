"""AI Arena entry point. The ladder zip ships this file as its root run.py.

The arena client starts the bot as:
    python run.py --GamePort <p> --StartPort <p> --LadderServer <host> --OpponentId <id> [--RealTime]

python-sc2 and s2clientprotocol are vendored next to this file in the zip, so the ladder's own
(older) burnysc2 install is never imported. Locally, `python ladder/run.py` with no ladder flags
plays one fast game against the built-in AI as a smoke test.
"""

from __future__ import annotations

import argparse
import asyncio
import logging
import sys
from pathlib import Path

# Vendored packages and bot/ sit next to this file in the zip: make sure they win over site-packages.
HERE = Path(__file__).resolve().parent
sys.path.insert(0, str(HERE))

from sc2.main import play_from_websocket  # noqa: E402
from sc2.data import Race, Result  # noqa: E402
from sc2.player import Bot  # noqa: E402
from sc2.portconfig import Portconfig  # noqa: E402

from bot.main import BulwarkBot  # noqa: E402
from bot.report import Report, build_commit  # noqa: E402


class LadderBulwark(BulwarkBot):
    """Bulwark plus match tags (bot/report.py) and a step-time report in the ladder log, so timeouts show up there."""

    def __init__(self) -> None:
        super().__init__()
        self.report: Report | None = Report(self, build_commit(HERE))

    async def _send_tags(self) -> None:
        if self.report is None:
            return
        try:
            for tag in self.report.step():
                await self.client.chat_send(f"Tag:{tag}", team_only=True)
        except Exception:
            logging.exception("match tags failed, no more of them in this game")
            self.report = None

    async def on_step(self, iteration: int) -> None:
        await super().on_step(iteration)
        await self._send_tags()
        if iteration and iteration % 1000 == 0:
            lo, avg, hi, last = self.step_time
            print(f"[ladder] {self.time_formatted} step_ms avg={avg:.1f} max={hi:.1f} last={last:.1f}", flush=True)

    async def on_end(self, game_result: Result) -> None:
        await super().on_end(game_result)
        lo, avg, hi, _ = self.step_time
        print(f"[ladder] result={game_result.name} game_time={self.time_formatted} "
              f"step_ms min={lo:.1f} avg={avg:.1f} max={hi:.1f}", flush=True)


def parse_args() -> argparse.Namespace:
    ap = argparse.ArgumentParser()
    ap.add_argument("--GamePort", type=int)
    ap.add_argument("--StartPort", type=int)
    ap.add_argument("--LadderServer", type=str, default="127.0.0.1")
    ap.add_argument("--OpponentId", type=str)
    ap.add_argument("--RealTime", action="store_true")
    # Older/other arena clients send these for games vs the built-in AI; accepted and ignored.
    ap.add_argument("--ComputerOpponent", type=str)
    ap.add_argument("--ComputerRace", type=str)
    ap.add_argument("--ComputerDifficulty", type=str)
    args, _unknown = ap.parse_known_args()
    return args


def ladder_portconfig(start_port: int) -> Portconfig:
    # The convention every ladder bot uses: server ports start+2/3, the guest's start+4/5.
    return Portconfig(server_ports=[start_port + 2, start_port + 3], player_ports=[[start_port + 4, start_port + 5]])


def main() -> int:
    logging.basicConfig(level=logging.INFO, format="%(message)s")
    args = parse_args()
    if args.GamePort is None:
        # Not on a ladder: quick local smoke test.
        from sc2 import maps
        from sc2.data import Difficulty
        from sc2.main import run_game
        from sc2.player import Computer

        map_name = sys.argv[1] if len(sys.argv) > 1 else "AcropolisAIE"
        run_game(maps.get(map_name), [Bot(Race.Protoss, LadderBulwark()), Computer(Race.Random, Difficulty.VeryHard)],
                 realtime=False)
        return 0

    ai = LadderBulwark()
    ai.opponent_id = args.OpponentId
    player = Bot(Race.Protoss, ai, name=BulwarkBot.NAME)
    portconfig = ladder_portconfig(args.StartPort) if args.StartPort else None
    url = f"ws://{args.LadderServer}:{args.GamePort}/sc2api"
    print(f"[ladder] connecting to {url} opponent={args.OpponentId}", flush=True)
    result = asyncio.run(play_from_websocket(url, player, args.RealTime, portconfig))
    print(f"[ladder] finished: {result}", flush=True)
    return 0


if __name__ == "__main__":
    sys.exit(main())
