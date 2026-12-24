"""The search for a building spot outside the main's plan: fast, and the same answers as asking cell by cell."""

import asyncio
import random
from types import SimpleNamespace as NS

import numpy as np
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import config
from bot.macro import Macro
from bot.wall import _footprint

SIZE = 60
AREA = NS(x=4, y=6, width=50, height=46)


def a_map(seed):
    rng = random.Random(seed)
    walk = np.ones((SIZE, SIZE), dtype=np.uint8)
    for _ in range(14):     # buildings and rocks
        x, y = rng.randrange(SIZE - 3), rng.randrange(SIZE - 3)
        walk[y:y + 3, x:x + 3] = 0
    somewhere = lambda n: [Point2((rng.randrange(8, 52) + 0.5, rng.randrange(8, 50) + 0.5)) for _ in range(n)]  # noqa: E731
    return NS(
        game_info=NS(pathing_grid=NS(data_numpy=walk), playable_area=AREA),
        main_base_ramp=NS(top_center=somewhere(1)[0], bottom_center=somewhere(1)[0]),
        wall=NS(line=[(int(p.x), int(p.y)) for p in somewhere(2)]) if seed % 2 else None,
        expansion_locations_list=somewhere(2),
        mineral_field=[NS(position=p) for p in somewhere(3)],
        vespene_geyser=[NS(position=p) for p in somewhere(1)],
        front=somewhere(1),
    )


def roomy(bot, spot):
    """The rule in words: two walkable cells on every side of a 3x3, inside the map, and far enough from what we keep free."""
    keep_off = [(6, bot.main_base_ramp.top_center), (6, bot.main_base_ramp.bottom_center)]
    keep_off += [(5, Point2(c)) for c in (bot.wall.line if bot.wall else [])]
    keep_off += [(7, p) for p in bot.expansion_locations_list]
    keep_off += [(6, r.position) for r in bot.mineral_field + bot.vespene_geyser]
    keep_off += [(config.CLEAR_FRONT_BUILDING, p) for p in bot.front]
    if any(spot.distance_to(p) < d for d, p in keep_off):
        return False
    cells = [(int(spot.x) + dx, int(spot.y) + dy) for dx in range(-3, 4) for dy in range(-3, 4)]
    return all(AREA.x <= x < AREA.x + AREA.width and AREA.y <= y < AREA.y + AREA.height
               and bot.game_info.pathing_grid.data_numpy[y, x] for x, y in cells)


def test_the_fast_search_finds_the_same_spots():
    found = 0
    for seed in range(40):
        bot = a_map(seed)
        macro = Macro.__new__(Macro)
        macro.bot = bot
        macro._fronts = lambda bot=bot: bot.front
        rng = random.Random(seed)
        where, reach = Point2((rng.uniform(1, 59), rng.uniform(1, 59))), rng.choice((6, 13))     # also next to the edge
        near = [Point2((int(where.x) + dx + 0.5, int(where.y) + dy + 0.5))
                for dx in range(-reach, reach + 1) for dy in range(-reach, reach + 1)]
        want = [p for p in near if roomy(bot, p)]
        assert macro._roomy_near(where, reach, macro._room()) == want
        found += len(want)
    assert found > 200


def test_a_spot_is_taken_by_what_stands_less_than_one_away():
    macro = Macro.__new__(Macro)
    macro._spot_ordered = {(20.5, 20.5): (95.0, 3), (30.5, 20.5): (50.0, 3)}
    middles = [(10.5, 10.5), (14.0, 11.0)]
    macro.bot = NS(time=100.0, state=NS(game_loop=1), structures=[NS(position=Point2(p)) for p in middles])
    for x in range(18, 32):
        for y in range(18, 25):
            spot = (x / 2, y / 2)
            assert macro._spot_taken(spot) == any(Point2(spot).distance_to(Point2(m)) < 1 for m in middles), spot
    assert macro._spot_taken((20.5, 20.5))          # a probe is on its way
    assert not macro._spot_taken((30.5, 20.5))      # ordered long ago, nothing came of it


GATEWAYS = [(25.5, 34.5), (30.5, 34.5), (25.5, 37.5), (30.5, 37.5), (25.5, 40.5), (30.5, 40.5)]
PYLONS = [(28, 35), (28, 39)]


def block(gateways=GATEWAYS, pylons=PYLONS, ordered=(), walk=None):
    """A building block of the main: two columns of gateways with pylons between them. (28, 37) is still free."""
    macro = Macro.__new__(Macro)
    macro._spot_ordered = dict(ordered)
    macro.hot = lambda pos: False
    sent = []

    async def yes(kind, pos):
        return True
    macro.bot = NS(
        time=100.0, time_formatted="6:59", state=NS(game_loop=1), layout=None, can_place_single=yes,
        structures=[NS(type_id=U.GATEWAY, position=Point2(p)) for p in gateways] + [NS(type_id=U.PYLON, position=Point2(p)) for p in pylons],
        game_info=NS(pathing_grid=NS(data_numpy=np.ones((SIZE, SIZE), np.uint8) if walk is None else walk)),
        army=NS(rush=NS(contested=lambda pos: False)),
        economy=NS(pick_worker=lambda pos: NS(build=lambda kind, where: sent.append(kind))))
    macro.sent = sent
    return macro


def test_no_order_for_a_place_no_probe_can_reach():
    """Incorporeal: the place between two gateways and two pylons was ordered 11 times in five minutes, and nothing was built."""
    assert block().shut_in((28, 37), 2)
    assert not asyncio.run(block()._order_at(U.PYLON, (28, 37)))
    open_side = [g for g in GATEWAYS if g != (30.5, 37.5)]
    assert not block(open_side).shut_in((28, 37), 2)
    assert asyncio.run(block(open_side)._order_at(U.PYLON, (28, 37)))
    assert block(open_side).shut_in((28, 37), 2, set(_footprint((30.5, 37.5), 3)))


def test_a_cliff_closes_a_place_too():
    """Magannatha, natural: three pylons and the cliff. Ordered 12 times."""
    walk = np.ones((SIZE, SIZE), np.uint8)
    walk[:, 38:] = 0
    pylons = [(35, 18), (35, 20), (37, 17), (37, 21)]
    assert block((), pylons, walk=walk).shut_in((37, 19), 2)
    assert not block((), pylons).shut_in((37, 19), 2)


def test_nothing_closes_the_way_of_a_probe_that_is_still_walking():
    """How that place was lost: the gateway next to it was begun before the probe with the pylon arrived."""
    open_side = [g for g in GATEWAYS if g != (30.5, 37.5)]
    walking = {(28, 37): (95.0, 2)}
    assert not asyncio.run(block(open_side, ordered=walking)._order_at(U.GATEWAY, (30.5, 37.5)))
    assert asyncio.run(block(open_side, [*PYLONS, (28, 37)], ordered=walking)._order_at(U.GATEWAY, (30.5, 37.5)))
    assert asyncio.run(block(open_side, ordered={(28, 37): (50.0, 2)})._order_at(U.GATEWAY, (30.5, 37.5)))    # ordered long ago


def test_a_rich_bot_opens_a_new_place_for_a_gateway():
    """With the main full it stayed at 12 gateways for five minutes on 8,000 to 20,000 minerals."""
    def opened(type_id, minerals, supply=199, made=232):
        macro = Macro.__new__(Macro)
        macro.supply_made = lambda: made
        macro._next_outside_search = macro._next_new_spot = 0.0
        macro.bot = NS(time=800.0, supply_used=supply, minerals=minerals, layout=None, start_location=Point2((0, 0)),
                       structures=Nothing())
        macro._room = lambda: None

        async def spot():
            return True
        macro.open_spot_at_a_base = spot
        return asyncio.run(macro.build_outside_plan(type_id))

    assert opened(U.GATEWAY, 1500)
    assert not opened(U.GATEWAY, 1000)
    assert not opened(U.GATEWAY, 2000, supply=150)      # the money still buys units
    assert opened(U.GATEWAY, 3000, supply=150)          # more than ten gateways can spend
    assert opened(U.TEMPLARARCHIVE, 300, supply=120)
    assert opened(U.GATEWAY, 300, supply=120, made=140)     # that pylon is needed for supply anyway


def test_gateways_come_closer_to_the_front_only_when_rich_and_nothing_else_fits():
    """Ley Lines: 9 gateways and 3,955 minerals banked at 11:00, 10 or 11 gateways before the front was kept clear."""
    def ordered(minerals, fits_at):
        macro, asked = Macro.__new__(Macro), []
        pylon = NS(position=Point2((20, 20)), distance_to=lambda p: 20.0)
        macro.supply_made = lambda: 200
        macro._next_outside_search = macro._next_new_spot = 0.0
        macro.bot = NS(time=600.0, supply_used=150, minerals=minerals, layout=None, start_location=Point2((0, 0)),
                       structures=SomePylons([pylon]))
        macro._room = lambda: None

        def near(where, reach, room, clear):
            asked.append(clear)
            return [Point2((23.5, 20.5))] if clear <= fits_at else []

        async def everywhere(type_id, spots):
            return spots

        async def order(type_id, spot):
            return True
        macro._roomy_near, macro._placeable, macro._order_at = near, everywhere, order
        return asyncio.run(macro.build_outside_plan(U.GATEWAY)), asked

    assert ordered(200, fits_at=8.0) == (True, [config.CLEAR_FRONT_BUILDING])
    assert ordered(5000, fits_at=8.0) == (True, [config.CLEAR_FRONT_BUILDING])
    assert ordered(200, fits_at=5.0) == (False, [config.CLEAR_FRONT_BUILDING])
    assert ordered(1200, fits_at=5.0) == (True, [config.CLEAR_FRONT_BUILDING, config.CLEAR_FRONT_RICH])


class SomePylons(list):
    amount = 0

    def __call__(self, _):
        return NS(ready=list(self))

    def exclude_type(self, _):
        return NS(closer_than=lambda *_: NS(amount=0))


class Nothing(list):
    ready = ()

    def __call__(self, _):
        return self

    def exclude_type(self, _):
        return self


def anywhere(enemies=(), guns=(), pylons=((20, 20), (60, 20)), shut=()):
    """The core that is ordered when nothing tidy is left: our main nexus is at (12, 20), the other base at (68, 20)."""
    class Of(list):
        ready = property(lambda self: self)

        def closer_than(self, d, where):
            return [p for p in self if p.position.distance_to(where.position) < d]

    def thing(x, y, **kw):
        return NS(position=Point2((x, y)), **kw)

    built, asked = [], []
    halls = Of(NS(position=Point2(p), distance_to=Point2(p).distance_to, tag=i) for i, p in enumerate([(12, 20), (68, 20)]))
    power = [Point2(p) for p in pylons]
    macro = Macro.__new__(Macro)
    macro._next_anywhere, macro._spot_ordered = 0.0, {}
    macro.bot = NS(time=230.0, time_formatted="03:50", townhalls=halls, start_location=Point2((12, 20)), mineral_field=[], vespene_geyser=[],
                   structures=lambda _: Of(thing(*p) for p in pylons), main_base_ramp=NS(top_center=Point2((40, 40))),
                   economy=NS(pick_worker=lambda p: NS(build=lambda kind, at: built.append((kind, at)))),
                   army=NS(rush=NS(_guns=[Point2(g) for g in guns]), enemy_fighters=lambda: [thing(*e, type_id=U.STALKER) for e in enemies]))
    macro._powered = lambda p: any(p.distance_to(q) < 6.5 for q in power)
    macro.shut_in = lambda spot, size: spot in shut

    async def everywhere(type_id, spots):
        return spots

    async def a_pylon(nexus):
        asked.append(nexus.position)
        return True
    macro._placeable, macro._pylon_at_base = everywhere, a_pylon
    return asyncio.run(macro.build_anywhere(U.CYBERNETICSCORE)), built, asked


def test_the_only_core_goes_wherever_nobody_shoots():
    # Three cannons in our main killed it, and for 1:46 there was no tidy place for another: only Zealots, 600 gas unused.
    done, [(kind, at)], asked = anywhere(guns=[(20, 26)])
    assert done and kind is U.CYBERNETICSCORE and not asked
    assert at.distance_to(Point2((60, 20))) < 6.5                                   # at the other base, far from the cannon
    done, [(_, at)], _ = anywhere(enemies=[(60, 24)])
    assert at.distance_to(Point2((20, 20))) < 6.5 and at.distance_to(Point2((12, 20))) > 5.5


def test_without_a_safe_pylon_one_goes_up_at_the_base_furthest_from_them():
    done, built, asked = anywhere(guns=[(20, 22)], pylons=[(20, 20)])
    assert done and not built and asked == [Point2((68, 20))]
    assert anywhere(guns=[(20, 22)], enemies=[(66, 22)], pylons=[(20, 20)]) == (False, [], [])
