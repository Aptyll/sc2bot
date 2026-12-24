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


def patches(contents, probes):
    eco = economy([])
    eco._minerals = {i: SimpleNamespace(mineral_contents=c) for i, c in enumerate(contents)}
    eco._base_of_patch = dict.fromkeys(eco._minerals, "nexus")
    eco.patch_of = {n: 0 for n in range(probes)}
    eco.closed = set()
    return eco


def test_nearly_empty_patches_do_not_count_when_planning_the_next_base():
    assert not patches([1000] * 8, 16).running_dry()
    assert patches([1000] * 4 + [100] * 4, 16).running_dry()
    assert not patches([1000] * 4 + [100] * 4, 8).running_dry()  # few probes left: enough patches for them


def test_a_raid_is_no_reason_for_another_base():
    eco = patches([1000] * 8, 32)       # two mineral lines of probes at the one that is left
    assert eco.running_dry()
    eco.closed = {"raided base"}
    assert not eco.running_dry()


def test_probes_inside_a_geyser_are_counted(monkeypatch):
    eco = economy([Probe(1, 6)])
    eco.bot.workers = SimpleNamespace(amount=62)
    eco.bot.supply_workers = 70
    monkeypatch.setattr("bot.config.COUNT_ALL_PROBES", True)
    assert eco.workers_total() == 70
    monkeypatch.setattr("bot.config.COUNT_ALL_PROBES", False)
    assert eco.workers_total() == 62


def test_close_patches_fill_first_and_third_probes_go_far():
    class Spot(Point2):
        tag = 7

    nexus = Spot((0, 0))
    eco = economy([])
    eco.unsafe_bases, eco.raided, eco.under_guns = set(), set(), set()
    eco._minerals = {1: Point2((6, 0)), 2: Point2((7, 0))}   # patch 1 is closer
    eco._base_of_patch = dict.fromkeys(eco._minerals, nexus)
    order = []
    for n in range(6):
        eco.patch_of[n] = eco._best_patch(Point2((1, 0)))
        order.append(eco.patch_of[n])
    assert order[0] == 1 and sorted(order[:4]) == [1, 1, 2, 2]
    assert order[4:] == [2, 1]


def test_a_probe_that_waits_for_its_gas_building_goes_back_to_work():
    """The live game counts that as an order (patch 5.0.14), one that python-sc2 has no name for."""
    def probe(tag, order):
        p = Probe(tag, 3)
        p.is_carrying_minerals, p.is_carrying_vespene, p.order_target, p.sent = False, False, 99, []
        p.orders[0].ability.id = order
        p.gather = p.sent.append
        return p

    builder, building, on_gas = (probe(1, AbilityId.NULL_NULL), probe(2, AbilityId.PROTOSSBUILD_ASSIMILATOR),
                                 probe(3, AbilityId.NULL_NULL))
    eco = economy([builder, building, on_gas], on_gas=(3,))
    eco.bot.safety = SimpleNamespace(steered=set())
    eco.closed, eco.speed_mining = set(), True
    patch = SimpleNamespace(tag=1, position=Point2((7, 0)))
    eco._minerals = {1: patch}
    eco._assign = lambda w, gas: None                   # it keeps its patch
    eco._tell(eco.bot.workers, {99: GEYSER})
    assert builder.sent == [patch]
    assert building.sent == []                          # still on its way
    assert on_gas.sent == []


class Group(list):
    ready = property(lambda self: self)

    def tags_not_in(self, tags):
        return Group(n for n in self if n.tag not in tags)

    def closer_than(self, d, thing):
        return Group(n for n in self if n.position.distance_to(thing.position) < d)

    def closest_to(self, thing):
        return min(self, key=lambda n: n.position.distance_to(thing.position))

    def closest_distance_to(self, thing):
        return min(n.position.distance_to(thing.position) for n in self)


def works_at(nexuses, fields=(), under_guns=()):
    """Which mineral fields (tags from 0 on) and which geysers (99, at (0, 0)) get probes."""
    def thing(tag, at, **kw):
        at = Point2(at)
        return SimpleNamespace(tag=tag, position=at, distance_to=lambda o: at.distance_to(o.position), **kw)

    eco, seen = economy([]), []
    eco._target_cache, eco._points, eco.unsafe_bases, eco.closed, eco.under_guns = {}, {}, set(), set(), set(under_guns)
    eco.bot.townhalls = Group(thing(i, p) for i, p in enumerate(nexuses))
    eco.bot.mineral_field = Group(thing(i, p) for i, p in enumerate(fields))
    eco.bot.gas_buildings = Group([thing(99, (0, 0), vespene_contents=900)])
    eco.bot.natural = Point2((40, 0))
    eco._balance_gas, eco._rebalance_oversaturation, eco._tell = seen.append, lambda: None, lambda workers, gas: None
    eco.step()
    return list(eco._base_of_patch), list(seen[0])


def test_nobody_takes_gas_where_no_nexus_stands_yet():
    """Assimilators of a new base start before its nexus is done."""
    assert works_at([(7, 0)]) == ([], [99])
    assert works_at([(30, 0)]) == ([], [])
    assert works_at([]) == ([], [])


def test_nobody_works_where_their_cannons_reach():
    """Three cannons in our main: one probe died every five seconds while it mined."""
    fields = [(13, 2), (13, -2), (47, 0)]            # two at our only nexus, one at the place of our next base
    assert works_at([(7, 0)], fields) == ([0, 1], [99])
    assert works_at([(7, 0)], fields, under_guns=[1]) == ([0], [99])
    assert works_at([(7, 0)], fields, under_guns=[0, 1, 99]) == ([2], [])        # the long way is better than none
