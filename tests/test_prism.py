"""Warp prism transfers and raids (bot/prism.py). No game needed."""

import asyncio
from types import SimpleNamespace

import pytest

pytest.importorskip("sc2")

from sc2.ids.ability_id import AbilityId  # noqa: E402
from sc2.position import Point2  # noqa: E402

from bot.prism import PrismLogistics, Stage, Transfer  # noqa: E402

MAIN, NATURAL, THIRD = 1, 2, 3


class Things(list):
    def find_by_tag(self, tag):
        return next((u for u in self if u.tag == tag), None)

    def closer_than(self, d, other):
        return Things(u for u in self if u.distance_to(other) < d)

    @property
    def ready(self):
        return self


class Thing:
    def __init__(self, tag, x, y=0.0):
        self.tag, self.position, self.sent = tag, Point2((x, y)), []

    def distance_to(self, other):
        return self.position.distance_to(getattr(other, "position", other))

    def stop(self):
        self.sent.append("stop")

    def move(self, where):
        self.sent.append(("move", where))

    def __call__(self, ability, target=None, queue=False):
        self.sent.append((ability, target))


def on_the_way(aboard, walking=()):
    """Probes on a transfer to the third base: those aboard, and those still at the main."""
    probes = Things(Thing(t, 1) for t in walking)
    eco = SimpleNamespace(closed=set(), raided=set(), workers_at_base=lambda tag: [])
    bot = SimpleNamespace(townhalls=Things([Thing(MAIN, 0), Thing(NATURAL, 40), Thing(THIRD, 90)]), economy=eco, workers=probes,
                          mineral_field=Things(), reserved_workers={*aboard, *walking}, time=100.0, time_formatted="")
    log = PrismLogistics(bot)
    prism = Thing(9, 60)
    prism.passengers_tags = set(aboard)
    log.prism_tag, bot.units = 9, Things([prism])
    log.job = Transfer({*aboard, *walking}, THIRD, Point2((90, 0)), 95.0, 90.0, Stage.FLY if not walking else Stage.PICKUP)
    return log, prism, probes


def test_probes_are_not_dropped_into_a_raid():
    log, prism, _ = on_the_way({5, 6, 7})
    log._run(prism)
    assert prism.sent[-1] == (AbilityId.UNLOADALLAT_WARPPRISM, Point2((90, 0)))
    log.bot.economy.closed = {THIRD}
    log._run(prism)
    assert prism.sent[-1] == (AbilityId.UNLOADALLAT_WARPPRISM, Point2((40, 0)))      # the closest quiet base
    prism.passengers_tags = set()
    log._run(prism)
    assert log.job is None and not log.bot.reserved_workers


def test_nor_when_the_new_nexus_fell_and_those_still_walking_go_back_to_work():
    log, prism, probes = on_the_way({5}, walking=(6, 7))
    log.bot.townhalls.pop()
    log._run(prism)
    assert log.job.workers == {5} and log.bot.reserved_workers == {5} and all(p.sent == ["stop"] for p in probes)
    log, prism, probes = on_the_way((), walking=(6, 7))
    log.bot.townhalls.pop()
    log._run(prism)
    assert log.job is None and not log.bot.reserved_workers


def test_a_transfer_waits_until_the_raid_is_over():
    log, prism, _ = on_the_way({5})
    log.job, log._pending_targets = None, []
    log.bot.economy.raided = {THIRD}
    asyncio.run(log._start_job(THIRD, prism))
    assert log.job is None and log._pending_targets == [THIRD]
    log._pending_targets, log.bot.economy.raided = [], set()
    asyncio.run(log._start_job(THIRD, prism))
    assert not log._pending_targets                  # nobody to spare at the old bases: walked instead
