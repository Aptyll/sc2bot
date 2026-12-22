"""Gas staffing: geysers that run short get mineral probes back."""

from types import SimpleNamespace

from sc2.ids.ability_id import AbilityId
from sc2.position import Point2

from bot.economy import Economy


class Probe:
    def __init__(self, tag, x, carrying=False):
        self.tag, self.position, self.is_carrying_resource = tag, Point2((x, 0)), carrying
        self.orders = [SimpleNamespace(ability=SimpleNamespace(id=AbilityId.HARVEST_GATHER), target=1)]


def economy(probes, wanted=3, on_gas=()):
    eco = Economy.__new__(Economy)
    eco.gas_workers_wanted = wanted
    eco.gas_of = {t: 99 for t in on_gas}
    eco.patch_of = {p.tag: 1 for p in probes if p.tag not in on_gas}

    class Workers(list):
        def filter(self, f):
            return Workers(p for p in self if f(p))

        def closer_than(self, d, g):
            return Workers(p for p in self if p.position.distance_to(g.position) < d)

        def closest_to(self, g):
            return min(self, key=lambda p: p.position.distance_to(g.position))

    eco.bot = SimpleNamespace(workers=Workers(probes), reserved_workers=set(), time=600)
    return eco


GEYSER = SimpleNamespace(tag=99, position=Point2((0, 0)))


def test_short_geyser_gets_the_closest_free_probe():
    eco = economy([Probe(1, 6), Probe(2, 3, carrying=True), Probe(3, 4), Probe(4, 40)])
    eco._refill_gas({99: GEYSER})
    assert eco.gas_of == {3: 99}
    assert 3 not in eco.patch_of


def test_full_geyser_takes_nobody():
    eco = economy([Probe(1, 6), Probe(2, 3), Probe(3, 4)], wanted=2, on_gas=(1, 2))
    eco._refill_gas({99: GEYSER})
    assert set(eco.gas_of) == {1, 2}


def test_far_probes_stay_on_their_minerals():
    eco = economy([Probe(4, 40)])
    eco._refill_gas({99: GEYSER})
    assert not eco.gas_of
