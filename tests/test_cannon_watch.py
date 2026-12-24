"""A cannon rush at our natural: how we read it, in which order we kill it, and when the second nexus may go up."""

from collections import Counter
from types import SimpleNamespace

import numpy as np
import pytest
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import config
from bot.army import Army
from bot.build_read import EnemySnapshot, Signal, read_build
from bot.cannon_watch import HP, PROBE_DPS, SECONDS, CannonWatch, Piece, dead_at, plan, under_fire
from bot.rush import RushDefense

EIGHT = 8 * PROBE_DPS


def pylon(x, y, left=0.0):
    return Piece(U.PYLON, Point2((x, y)), HP[U.PYLON] * (1 - 0.9 * left / SECONDS[U.PYLON]), left)


def cannon(x, y, left=0.0, dark=False):
    return Piece(U.PHOTONCANNON, Point2((x, y)), HP[U.PHOTONCANNON] * (1 - 0.9 * left / SECONDS[U.PHOTONCANNON]), left, dark)


# ------------------------------------------------------------- the read --
def snap(**kw):
    base = dict(race="Protoss", time=60.0, bases=1, seen_main=True, structures=Counter({U.NEXUS: 1, U.PYLON: 1}))
    return EnemySnapshot(**base | kw)


def test_a_forge_before_a_gateway_is_a_cannon_rush():
    r = read_build(snap(time=62.0, structures=Counter({U.NEXUS: 1, U.PYLON: 1, U.FORGE: 1}), started={U.FORGE: 40}))
    assert r.has(Signal.CANNONS)
    assert not r.has(Signal.PROXY) and not r.response.hold_natural       # we know where the money went


def test_the_forge_explains_an_empty_main_for_a_while():
    s = dict(time=130.0, structures=Counter({U.NEXUS: 1, U.PYLON: 2, U.FORGE: 1}))
    assert not read_build(snap(**s, started={U.FORGE: 40})).has(Signal.PROXY)
    assert read_build(snap(**s, started={U.FORGE: 100})).has(Signal.PROXY)


@pytest.mark.parametrize("kind, time", [(U.PYLON, 55.0), (U.PHOTONCANNON, 90.0), (U.PHOTONCANNON, 300.0)])
def test_a_pylon_or_cannon_beside_us_is_one(kind, time):
    s = snap(time=time, structures=Counter({U.NEXUS: 1, U.GATEWAY: 1, kind: 1}), structures_near_us=Counter({kind: 1}))
    assert read_build(s).has(Signal.CANNONS)


def test_normal_games_are_not():
    home = Counter({U.NEXUS: 2, U.GATEWAY: 2, U.FORGE: 1, U.PYLON: 4})
    assert not read_build(snap(time=240.0, bases=2, structures=home, started={U.FORGE: 143})).has(Signal.CANNONS)      # upgrades
    late = snap(time=300.0, bases=2, structures=home, structures_near_us=Counter({U.PYLON: 1}))
    assert not read_build(late).has(Signal.CANNONS)
    hidden = snap(time=100.0, structures=home, structures_near_us=Counter({U.PYLON: 1, U.GATEWAY: 2}))
    r = read_build(hidden)
    assert r.has(Signal.PROXY) and not r.has(Signal.CANNONS)              # their pylon powers gateways


def test_the_switch_brings_the_old_read_back(monkeypatch):
    monkeypatch.setattr(config, "CANNON_WATCH", False)
    r = read_build(snap(time=90.0, structures_near_us=Counter({U.PYLON: 1, U.PHOTONCANNON: 1})))
    assert r.has(Signal.PROXY) and not r.has(Signal.CANNONS)


# ------------------------------------------------------------- the sums --
def test_a_fresh_cannon_dies_in_two_seconds_and_a_half_finished_one_in_eight():
    assert dead_at(cannon(0, 0, left=29), 0, EIGHT) == pytest.approx(1.5, abs=0.3)
    assert dead_at(cannon(0, 0, left=14.5), 0, EIGHT) == pytest.approx(8.5, abs=0.6)
    assert dead_at(cannon(0, 0), 0, EIGHT) == pytest.approx(300 / EIGHT)


def test_a_cannon_grows_while_we_walk_there():
    assert dead_at(cannon(0, 0, left=29), 10, EIGHT) - 10 > 2 * dead_at(cannon(0, 0, left=29), 0, EIGHT)


def test_two_probes_never_stop_one():
    assert dead_at(cannon(0, 0, left=29), 0, 2 * PROBE_DPS) > 29


def test_only_a_finished_cannon_with_power_shoots():
    assert under_fire([cannon(0, 0, left=29)], EIGHT, 0) == 0
    assert under_fire([cannon(0, 0)], EIGHT, 0) == pytest.approx(300 / EIGHT)
    assert under_fire([cannon(0, 0, dark=True)], EIGHT, 0) == 0
    assert under_fire([cannon(0, 0, dark=True), pylon(3, 0)], EIGHT, 0) > 0      # it gets power back
    assert under_fire([pylon(30, 0), cannon(0, 0)], EIGHT, 0) == pytest.approx(300 / EIGHT)      # out of its reach at first


def test_unfinished_cannons_come_first_and_the_pylon_of_three_finished_ones():
    growing = [pylon(0, 0), cannon(3, 0, left=20), cannon(0, 3, left=12)]
    order, fire = plan(growing, EIGHT, 0)
    assert [p.left for p in order] == [12, 20, 0] and fire < 0.5
    done = [cannon(3, 0), cannon(0, 3), cannon(-3, 0), pylon(0, 0)]
    order, fire = plan(done, EIGHT, 0)
    assert order[0].kind == U.PYLON
    assert fire < under_fire(done, EIGHT, 0)


# -------------------------------------------------------------- the bot --
class Some(list):
    """Enough of sc2.units.Units for this."""
    amount = property(len)

    def closer_than(self, d, where):
        return Some(u for u in self if u.position.distance_to(getattr(where, "position", where)) < d)

    def closest_distance_to(self, where):
        return min(u.position.distance_to(where) for u in self)

    def tags_in(self, tags):
        return Some(u for u in self if u.tag in tags)

    def exclude_type(self, kinds):
        return Some(u for u in self if u.type_id not in kinds)

    @property
    def ready(self):
        return self


def unit(tag, x, y, **kw):
    return SimpleNamespace(tag=tag, position=Point2((x, y)), ground_dps=0.0, **kw)


@pytest.fixture
def watch():
    """Their buildings are at our natural (60, 20), our main is at (20, 20) with ten probes."""
    natural = Point2((60, 20))
    nexus = SimpleNamespace(tag=1, position=Point2((20, 20)), distance_to=lambda p: Point2((20, 20)).distance_to(p))
    bot = SimpleNamespace(
        time=80.0, time_formatted="01:20", natural=natural, townhalls=Some([nexus]), macro=SimpleNamespace(bases=1),
        start_location=nexus.position, get_terrain_z_height=lambda p: 12.0 if p.x < 45 else 10.0,
        workers=Some(unit(100 + i, 20, 20) for i in range(18)), mineral_field=Some(), state=SimpleNamespace(game_loop=1),
        enemy_units=SimpleNamespace(of_type=lambda kinds: Some()),
        scouting=SimpleNamespace(read=SimpleNamespace(has=lambda s: s is Signal.CANNONS)))
    army = SimpleNamespace(worker_defenders=set(), units=Some, enemy_fighters=Some)
    w = CannonWatch(SimpleNamespace(bot=bot, army=army))
    w._seen_at = np.full(100, bot.time - 5.0)
    w.set = lambda *there: setattr(w, "pieces", lambda: [(SimpleNamespace(name=p.kind.name, position=p.place), p) for p in there])
    w.set()
    return w


def test_eight_probes_go_for_the_first_pylon(watch):
    watch.set(pylon(60, 25))
    [(goal, probes)] = watch.jobs(10)
    assert goal.name == "PYLON" and probes == 8


def test_later_only_for_cannons_and_for_what_blocks_our_nexus(watch):
    watch.strikes = 1
    watch.set(pylon(70, 25))
    assert watch.jobs(10) == []
    watch.set(pylon(70, 25), cannon(72, 25, left=25))
    assert watch.jobs(10)[0][0].name == "PHOTONCANNON"
    watch._at_it["probes"] = False
    watch.set(pylon(61, 21))
    assert watch.jobs(10)[0][0].name == "PYLON"


def test_nobody_walks_into_three_finished_cannons(watch):
    watch.set(cannon(60, 25), cannon(62, 25), cannon(58, 25), pylon(60, 28))
    assert watch.jobs(10) == []


def test_who_is_there_stays_until_it_is_over(watch):
    watch.set(pylon(60, 25), cannon(62, 25, left=29))
    watch._at_it["probes"] = True
    watch.rush.army.worker_defenders = {100 + i for i in range(9)}
    assert watch.jobs(10)[0][1] == 9


def test_the_natural_is_free_once_we_have_looked_and_no_cannon_is_left(watch):
    assert watch.natural_is_free()
    watch.set(pylon(70, 25))
    assert watch.natural_is_free()                          # a pylon shoots at nobody
    watch.set(pylon(70, 25), cannon(72, 25, left=25))
    assert not watch.natural_is_free()
    watch.goal = object()                                   # our probes are killing it right now
    assert watch.natural_is_free()
    watch._seen_at[:] = -999.0
    assert not watch.natural_is_free()


def test_cannons_up_in_our_main_do_not_keep_us_from_a_second_base(watch):
    # With three of them there and nobody left to kill them our natural stayed empty, and that was the end of the game.
    watch.set(cannon(12, 30), cannon(15, 33, left=10))
    assert watch.natural_is_free()
    watch.set(cannon(47, 20))                               # down there, and it reaches the nexus
    assert not watch.natural_is_free()


def fighters(zealots, stalkers, x=20.0):
    army = Some([*(unit(i, x, 20, type_id=U.ZEALOT, ground_range=0.1, health=100, shield=50) for i in range(zealots)),
                 *(unit(50 + i, x, 20, type_id=U.STALKER, ground_range=6.0, health=80, shield=80) for i in range(stalkers))])
    for u in army:
        u.ground_dps = 18.6 if u.type_id is U.ZEALOT else 9.7
    return army


class Going(Some):
    center = Point2((20, 20))

    def filter(self, keep):
        return Going(u for u in self if keep(u))


def test_zealots_find_no_room_beside_three_cannons_and_stalkers_do(watch):
    # Persephone, 5:04: seven Zealots and a Stalker went for three cannons that stood between pylons, killed one, and all of them died.
    three = [cannon(60, 25), cannon(65, 25), cannon(62, 29)]
    watch.rush.nest, watch._send = SimpleNamespace(storming=False), lambda army: None
    watch.set(*three)
    assert not watch.units_go(Going(fighters(8, 1)))
    assert watch.units_go(Going(fighters(0, 10)))
    watch.step = watch._at_it.update(units=False)
    watch.set(three[0])
    assert watch.units_go(Going(fighters(4, 2)))            # one alone


def test_nobody_leaves_a_cannon_that_falls_in_a_moment(watch):
    # Persephone, 4:46: 7 hit points left, three Stalkers without a scratch beside it, and all of them went back.
    watch.rush.nest, watch._send = SimpleNamespace(storming=False), lambda army: None
    weak = Piece(U.PHOTONCANNON, Point2((65, 25)), 58)
    watch.set(cannon(60, 25), weak, cannon(62, 29))
    three = Going(fighters(0, 3))
    assert not watch.units_go(three)                        # they don't start such a thing
    watch._at_it["units"] = True
    assert watch.units_go(three) and watch.goal.position == weak.place
    watch.goal = None
    watch.set(cannon(60, 25), cannon(65, 25), cannon(62, 29))
    assert not watch.units_go(three)


def test_the_way_from_one_to_the_next_counts_for_those_who_walk_it():
    three = [cannon(0, 0), cannon(5, 0), cannon(0, 5)]
    home = Point2((-30, 0))
    assert under_fire(three, 80, 0, home, gap=1.5, pace=0.32) > under_fire(three, 80, 0, home, gap=1.5) + 5


def test_a_few_of_them_between_their_pylons_do_not_turn_us_round(watch):
    # Torches, 5:06 to 5:20: seven of ours, a Stalker with 3 hit points and one cannon.
    watch.rush.army.value = lambda units: 175.0 * len(units)
    watch.set(pylon(60, 25), cannon(62, 25))
    ours = fighters(4, 3)
    assert watch.among_themselves([unit(90, 64, 24)], ours)
    assert not watch.among_themselves([unit(90, 20, 22)], ours)                     # he is at our nexus
    assert not watch.among_themselves([unit(90 + i, 64, 24) for i in range(3)], ours)


def test_probes_do_not_mine_under_a_finished_cannon(watch):
    fields = [SimpleNamespace(position=Point2((13, 14 + 2 * i))) for i in range(6)]
    watch.bot.mineral_field = Some(fields)
    watch.set(cannon(10, 20, left=5))
    assert watch.bases_under_fire() == set()
    watch.set(cannon(10, 20))
    assert watch.bases_under_fire() == {1}
    watch.set(cannon(10, 20, dark=True))
    assert watch.bases_under_fire() == set()
    watch.set(cannon(30, 20))
    assert watch.bases_under_fire() == set()                # too far on the other side


# ------------------------------------------------------- the decoys --
def theirs(tag, x, y):
    w = unit(tag, x, y, type_id=U.PROBE, is_flying=False)
    w.distance_to = lambda o: w.position.distance_to(getattr(o, "position", o))
    return w


@pytest.mark.parametrize("cannons, places, attack", [
    (True, [(20, 40), (60, 20), (61, 20)], False),          # one builds in our main, two bite our probes at the natural
    (True, [(60, 20), (61, 20), (62, 21)], False),
    (True, [(60 + i, 20) for i in range(5)], True),         # they all come
    (False, [(20, 40), (60, 20), (61, 20)], False),
    (False, [(60, 20), (61, 20), (62, 21)], True),
])
def test_a_builder_and_two_decoys_are_no_attack(cannons, places, attack):
    # sharkbot, 1:33: everybody left the first cannon for two probes that ran away over the minerals.
    army = Army.__new__(Army)
    army.bot = SimpleNamespace(structures=Some([unit(1, 20, 35), unit(2, 60, 25)]),
                               scouting=SimpleNamespace(read=SimpleNamespace(response=SimpleNamespace(pull_workers=False))))
    army.rush = SimpleNamespace(cannons=SimpleNamespace(rushed=cannons), nest=SimpleNamespace(sheltered=lambda e: False))
    army.answer = SimpleNamespace(on=True)

    class Crowd(Some):
        def filter(self, keep):
            return Crowd(u for u in self if keep(u))

        def of_type(self, kinds):
            return self

        def exclude_type(self, kinds):
            return Crowd()

        def __add__(self, more):
            return Crowd([*self, *more])

    army.enemy_fighters = lambda: Crowd(theirs(i, x, y) for i, (x, y) in enumerate(places))
    army._without_onlookers = lambda units: units
    assert bool(army.threats()) == attack


def test_the_cannon_comes_before_those_who_bite(watch):
    cannon_there, biter = theirs(900, 60, 25), theirs(901, 20, 24)
    sent = {}
    probes = Some()
    for i in range(18):
        w = theirs(100 + i, 20, 20)
        w.health, w.shield, w.order_target = 20, 20, None
        w.attack = lambda t, tag=w.tag: sent.setdefault(tag, t.tag)
        probes.append(w)
    rush = RushDefense.__new__(RushDefense)
    rush.bot, rush.army, rush.cannons = watch.bot, watch.rush.army, watch
    rush.bot.workers, rush.bot.reserved_workers = probes, set()
    rush._biters_here, rush.free_probes = lambda: [biter], lambda: probes
    watch.jobs = lambda room: [(cannon_there, min(8, room))]
    assert rush.small_jobs()
    assert sorted(sent.values()) == [900] * 8 + [901]
    sent.clear()
    watch.jobs = lambda room: []
    rush.army.worker_defenders.clear()
    assert rush.small_jobs()
    assert sorted(sent.values()) == [901] * config.PROBES_ON_DECOY


def test_who_shoots_takes_the_worker_that_places_the_cannons(watch):
    watch.goal, orders = theirs(900, 60, 25), {}
    builder, far = theirs(901, 62, 27), theirs(902, 60, 60)
    builder.radius = far.radius = 0.375
    watch.bot.enemy_units = SimpleNamespace(of_type=lambda kinds: Some([builder, far]))
    army = Some()
    for tag, x, reach in ((1, 55, 6.0), (2, 45, 6.0), (3, 59, 0.1)):        # a stalker close by, one on its way, a zealot
        u = theirs(tag, x, 25)
        u.ground_range, u.radius = reach, 0.6
        u.attack = lambda t, tag=tag: orders.__setitem__(tag, t.tag)
        army.append(u)
    assert watch.units_go(army)
    assert orders == {1: 901, 2: 900, 3: 900}
