"""Who goes where when our bases are attacked (no game needed)."""

from types import SimpleNamespace

import numpy as np
import pytest
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.units import Units

from bot import config
from bot.answer import Answer, _Memory, pick_main, split_groups, squad_budget, squad_size, touching_share
from bot.army import Army, Mode
from bot.combat import Side
from bot.locusts import last_few
from tests.stand_ins import NO_DROPS

STALKER = 175.0


def test_enemies_in_a_line_are_one_group_and_a_raider_far_away_is_its_own():
    column = [(float(6 * i), 0.0) for i in range(6)]            # 30 long, but each close to the next
    groups = split_groups([*column, (60.0, 40.0)], link=9.0)
    assert groups == [[0, 1, 2, 3, 4, 5], [6]]
    assert split_groups([], link=9.0) == []


def test_the_army_goes_for_their_army_not_for_the_zergling():
    assert pick_main([50.0, 3000.0], None, [0.0, 0.0]) == 1


def test_it_does_not_turn_round_for_a_small_difference():
    assert pick_main([1000.0, 1200.0], 0, [0.0, 0.0]) == 0       # already on its way to the first one
    assert pick_main([1000.0, 1400.0], 0, [0.0, 0.0]) == 1
    assert pick_main([1000.0, 1400.0], 0, [0.5, 0.0]) == 0       # half of us already shoot at it


def test_only_what_we_can_spare_leaves_the_big_fight():
    assert squad_budget(3000.0, 1000.0) == 3000.0 - config.ANSWER_RESERVE * 1000.0
    assert squad_budget(3000.0, 3000.0) == 0.0                # an even fight: everyone counts
    assert squad_budget(3000.0, 0.0) == 3000.0


def test_a_raid_gets_enough_to_win_cheaply_or_nobody():
    six_lings = 150.0
    assert squad_size([STALKER] * 17, six_lings, budget=2000.0) == 3          # 2.5 times its worth
    assert squad_size([STALKER] * 17, six_lings, budget=200.0) == 2           # an even fight elsewhere: just enough
    drop = 1000.0
    assert squad_size([STALKER] * 17, drop, budget=360.0) == 0                # can't win it now: don't feed it
    assert squad_size([], six_lings, budget=2000.0) == 0
    assert squad_size([STALKER] * 17, 50.0, budget=0.0) == 0                  # not even one for a single marine


def test_share_of_the_army_in_contact():
    ours = np.array([[0.0, 0.0], [5.0, 0.0], [50.0, 0.0], [60.0, 0.0]])
    assert touching_share(ours, np.array([[8.0, 0.0]]), 9.0) == 0.5
    assert touching_share(np.empty((0, 2)), np.array([[8.0, 0.0]]), 9.0) == 0.0


class FakeUnit:
    def __init__(self, tag, x, y, type_id=U.ROACH):
        self.tag, self.position, self.type_id, self.is_flying = tag, Point2((x, y)), type_id, type_id in (U.BANSHEE, U.MEDIVAC)

    def distance_to(self, p):
        return self.position.distance_to(p)


def test_locusts_are_worth_what_they_do_and_call_nobody_home_from_an_attack():
    locusts = [FakeUnit(i, 50 + i % 4, 50, U.LOCUSTMP) for i in range(20)]
    bot = SimpleNamespace(time=600.0, buried=SimpleNamespace(spots={}))
    army = SimpleNamespace(bot=bot, value=lambda units: sum(u.type_id is not U.LOCUSTMP for u in units) * STALKER, _seen={},
                           posts=SimpleNamespace(behind=lambda group: 0.0), prey=frozenset, drops=NO_DROPS)
    answer = Answer(army)
    assert answer._worth([locusts]) == [20 * config.LOCUST_WORTH]
    assert squad_size([STALKER] * 45, 20 * config.LOCUST_WORTH, budget=45 * STALKER) == 29       # it was one
    assert not answer._same_army([], None, locusts, 20 * config.LOCUST_WORTH)                    # all of them are in sight
    assert answer.total([*locusts, FakeUnit(99, 80, 50)]) == STALKER
    assert last_few(locusts[:3]) and not last_few(locusts[:4]) and not last_few([*locusts[:2], FakeUnit(99, 80, 50)])


def test_the_first_unit_of_an_army_counts_with_the_army_behind_it():
    first, zergling = FakeUnit(1, 50, 50), FakeUnit(2, 90, 50)
    behind = [FakeUnit(10 + i, 70 + i % 3, 50) for i in range(20)]
    bot = SimpleNamespace(time=600.0, buried=SimpleNamespace(spots={}))
    army = SimpleNamespace(bot=bot, value=lambda units: STALKER * len(units), _seen={u.tag: (u, 585.0) for u in behind},
                           posts=SimpleNamespace(behind=lambda group: 0.0), prey=frozenset, drops=NO_DROPS)
    army._seen |= {u.tag: (u, 600.0) for u in (first, zergling)}
    army._seen[99] = (FakeUnit(99, 52, 50), 570.0)            # half a minute ago: long gone
    army._seen[98] = (FakeUnit(98, 10, 50), 599.0)            # on the other side of the base
    worth = Answer(army)._worth([[first], [zergling]])
    assert sum(worth) == 22 * STALKER                         # each unit behind them counts once, for the closest group
    assert Answer(army)._worth([[first]]) == [21 * STALKER]
    bot.buried.spots[99] = "a lurker went into the ground there"
    assert Answer(army)._worth([[first]]) == [22 * STALKER]
    army.prey = lambda: {u.tag for u in behind}              # mutalisks the air watch takes care of
    assert Answer(army)._worth([[first]]) == [2 * STALKER]
    army.prey = frozenset
    army.posts.behind = lambda group: 60 * STALKER if first in group else 0.0     # we wait for an army that is not in sight yet
    assert Answer(army)._worth([[first], [zergling]])[0] == 60 * STALKER


def test_early_everybody_goes_for_the_biggest_group():
    """Phobos, 4:38: the Banshee behind our main was closest to the middle of our bases, and two Cyclones shot the new stalkers one by one."""
    price = {U.BANSHEE: 250.0, U.CYCLONE: 250.0}
    army = SimpleNamespace(bot=SimpleNamespace(time=280.0), value=lambda units: sum(price.get(u.type_id, STALKER) for u in units))
    answer = Answer(army)
    banshee, cyclones = FakeUnit(1, 19, 21, U.BANSHEE), [FakeUnit(i, 78 + 2 * i, 45, U.CYCLONE) for i in (2, 3)]
    stalkers = [FakeUnit(i, 70, 36 + i % 3, U.STALKER) for i in range(10, 14)]
    assert {e.tag for e in answer.front(stalkers, [banshee, *cyclones])} == {2, 3}
    assert {e.tag for e in answer.front(stalkers, [banshee, cyclones[0]])} == {2}      # one of them stepped back: no turning round
    assert {e.tag for e in answer.front(stalkers, [banshee])} == {1}


def test_the_army_our_attack_is_fighting_is_not_behind_a_raid():
    # One zergling near our third base, their army in a fight with our attack: half of the attack was sent home.
    zergling = FakeUnit(1, 100, 50)
    theirs = [FakeUnit(10 + i, 90 - i, 50) for i in range(20)]
    home = FakeUnit(200, 100, 52)
    a = Army.__new__(Army)
    a.bot = SimpleNamespace(time=600.0, state=SimpleNamespace(game_loop=0))
    a._seen = {u.tag: (u, 599.0) for u in [zergling, *theirs]}
    a.detached, a.value = {home.tag: "observer"}, lambda us: STALKER * len(us)
    a.posts, a.prey, a.drops = SimpleNamespace(behind=lambda group: 0.0), frozenset, NO_DROPS
    a.answer = SimpleNamespace(on=True, total=Answer(a).total)

    def raid(x: float, mode: Mode = Mode.ATTACK) -> tuple[int, float]:
        a.units, a.mode = lambda: [*(FakeUnit(100 + i, x, 50 + i) for i in range(20)), home], mode
        a.bot.state.game_loop += 1
        return len(a._fought()), a._raid_value([zergling]) / STALKER

    assert raid(68) == (12, 1)                       # most of them are close to our attack: a raid of one zergling
    assert raid(60) == (4, 17)                       # most of them are past us: it is the front of an army
    assert raid(66, Mode.DEFEND) == (0, 21)          # nobody of ours is out there


def test_a_drop_brings_only_what_is_in_it():
    # One Medivac over a lone pylon, their army 25 cells from it: 21 of the 25 units of our attack turned round.
    medivac, theirs = FakeUnit(1, 100, 50), [FakeUnit(10 + i, 75, 45 + i / 2) for i in range(20)]
    a = Army.__new__(Army)
    a.bot = SimpleNamespace(time=600.0, state=SimpleNamespace(game_loop=0), buried=SimpleNamespace(spots={}))
    a._seen, a.detached = {u.tag: (u, 599.0) for u in [medivac, *theirs]}, {}
    a.mode, a.units, a.value = Mode.ATTACK, lambda: [], lambda us: STALKER * len(us)
    a.posts, a.prey = SimpleNamespace(behind=lambda group: 0.0), frozenset
    a.answer = SimpleNamespace(on=True, total=Answer(a).total)
    for alone, worth in ((True, STALKER + 400), (False, 21 * STALKER + 400)):
        a.drops = SimpleNamespace(brings=lambda e, alone=alone: alone, inside=lambda units: 400.0)
        a.bot.state.game_loop += 1
        assert a._raid_value([medivac]) == worth


def test_a_squad_keeps_its_raid_when_another_one_is_worth_the_same():
    def unit(tag, x, y):
        u = FakeUnit(tag, x, y)
        u.type_id, u.can_attack_air, u.can_attack_ground, u.is_flying = U.STALKER, True, True, True
        u._proto = SimpleNamespace(pos=u.position)      # what Units.center reads
        return u

    bot = SimpleNamespace(time=600.0, time_formatted="10:00", buried=SimpleNamespace(spots={}))
    army = SimpleNamespace(bot=bot, value=lambda units: STALKER * len(units), _seen={}, _micro=lambda *a, **k: None, _waits=lambda: False, drops=NO_DROPS)
    answer, memory = Answer(army), _Memory()
    ours = Units([unit(i, 50, 50) for i in range(4)], bot)                # enough for one of them
    raids = [[unit(100, 20, 50)], [unit(101, 80, 50)]]
    for groups in (raids, raids[::-1], raids, raids[::-1]):
        answer._squads(memory, ours, groups, [STALKER, STALKER], [{e.tag for e in g} for g in groups], None, 0.0, Point2((50, 50)))
        assert [theirs for theirs, _, _ in memory.squads] == [{100}]
    assert answer.squads_sent == 1


def test_before_six_thirty_a_few_stalkers_run_after_a_zergling_and_the_zealots_stay(monkeypatch):
    """Atlas, 5:47: all 19 of ours followed one zergling past three of our bases."""
    def unit(tag, x, type_id, cost):
        u = FakeUnit(tag, x, 50, type_id)
        u.can_attack_air, u.can_attack_ground, u.is_flying, u.cost = type_id is U.STALKER, True, False, cost
        u._proto = SimpleNamespace(pos=u.position)
        return u

    bot = SimpleNamespace(time=347.0, time_formatted="5:47", buried=SimpleNamespace(spots={}),
                          macro=SimpleNamespace(two_gates=SimpleNamespace(above=False)))
    hp = {U.STALKER: 160, U.ZEALOT: 150, U.ZERGLING: 35}
    army = SimpleNamespace(bot=bot, value=lambda units: sum(u.cost for u in units), _seen={}, _micro=lambda *a, **k: None, drops=NO_DROPS,
                           _side=lambda us, them: Side(10.0 * len(us), sum(hp[u.type_id] for u in us)))
    answer = Answer(army)
    ours = Units([*(unit(i, 50, U.ZEALOT, 100.0) for i in range(5)), *(unit(10 + i, 45, U.STALKER, 175.0) for i in range(9))], bot)
    assert answer.early(ours) and not answer.on and not answer.early(ours[:3])
    one = [unit(100, 60, U.ZERGLING, 25.0)]
    memory = _Memory()
    rest = answer._squads(memory, ours, [one], [25.0], [{100}], None, 0.0, Point2((50, 50)))
    assert rest.amount == 13 and memory.squads[0][1] == {10}                # one stalker, though the zealots are closer
    eight = [unit(100 + i, 60, U.ZERGLING, 25.0) for i in range(8)]
    memory = _Memory()
    answer._squads(memory, ours, [eight], [200.0], [{e.tag for e in eight}], None, 0.0, Point2((50, 50)))
    assert len(memory.squads[0][1]) == 6                                    # by their cost three would do, and lose
    bot.time = 400.0
    assert answer.on and not answer.early(ours)                             # from then on as before
    monkeypatch.setattr(config, "ANSWER_EARLY_UNITS", 0)
    bot.time = 347.0
    assert not answer.early(ours)


def test_no_squad_for_a_part_of_their_army():
    army = SimpleNamespace(bot=SimpleNamespace(time=600.0), value=lambda units: STALKER * len(units), _seen={}, drops=NO_DROPS)
    same = Answer(army)._same_army
    ours, main = [FakeUnit(i, 50 + i % 3, 50) for i in range(9)], [FakeUnit(20 + i, 62 + i % 3, 50) for i in range(9)]
    assert same(ours, main, [FakeUnit(40, 84, 50)], STALKER)                  # its tail: we would have to walk past the rest
    assert same(ours, main, [FakeUnit(40, 64, 62)], STALKER)                  # beside it, within reach of the same fight
    assert not same(ours, main, [FakeUnit(40, 42, 50)], STALKER)              # got past us, into the mineral line
    assert not same(ours, main, [FakeUnit(40, 100, 90)], STALKER)             # another base
    assert same(ours, main, [FakeUnit(40, 100, 90)], 12 * STALKER)            # the first one of many: nothing for a squad
    assert same(ours, None, [FakeUnit(40, 60, 50)], 12 * STALKER)             # also when none of the many is in sight
    assert not same(ours, None, [FakeUnit(40, 60, 50)], STALKER)


def test_once_they_are_upon_most_of_us_nobody_walks_back_to_the_base(monkeypatch):
    army = Army.__new__(Army)
    army.bot, army.judge, army._upon_us_at = SimpleNamespace(time=500.0), SimpleNamespace(on=True), -99.0
    ours = [SimpleNamespace(position=Point2((x, 0))) for x in range(0, 20, 2)]       # ten in a column
    push = [SimpleNamespace(position=Point2((-12, 0)))]
    assert not army._upon_us(ours, push)            # only the first two have it within 15
    push[0].position = Point2((-5, 0))
    assert army._upon_us(ours, push)
    push[0].position = Point2((-40, 0))
    army.bot.time += config.UPON_US_SECONDS - 1
    assert army._upon_us(ours, push)                # a step back doesn't turn the back rows round
    army.bot.time += 2
    assert not army._upon_us(ours, push)
    push[0].position = Point2((-5, 0))
    army.judge.on = False                           # the first six minutes: the same
    assert army._upon_us(ours, push)
    monkeypatch.setattr(config, "UPON_US_EARLY", False)
    assert not army._upon_us(ours, push)
    army.judge.on = True
    monkeypatch.setattr(config, "UPON_US", False)
    assert not army._upon_us(ours, push)


class Places(list):
    def closest_distance_to(self, spot):
        return min(spot.distance_to(p) for p in self)


def front(group, *, may=20 * STALKER, waits=True, time=600.0, nexus=(40, 50), building=(45, 50), drops=NO_DROPS, facing=False):
    """Is this group the front of an army? Ours is worth 30 stalkers and waits at (50, 50). may: what may come behind them.
    facing: a big group is in sight already."""
    bot = SimpleNamespace(time=time, townhalls=Places([Point2(nexus)]), structures=Places([Point2(nexus), Point2(building)]))
    army = SimpleNamespace(bot=bot, drops=drops, _waits=lambda: waits, judge=SimpleNamespace(may_be_here=lambda where: may))
    return Answer(army)._front(group, Point2((50, 50)), 30 * STALKER, facing)


@pytest.mark.parametrize("at, change, is_front", [
    ((66, 50), {}, True),                                    # three marines in front of our rows, and nobody knows where the others are
    ((66, 50), {"may": 10 * STALKER}, False),                # we just saw the others on the far side of the map
    ((80, 50), {}, False),                                   # not where our army stands...
    ((80, 50), {"facing": True}, True),                      # ...but these walk behind the big group that is here
    ((80, 50), {"facing": True, "nexus": (85, 58)}, False),  # they are at another base of ours
    ((44, 58), {}, False),                                   # among our probes
    ((66, 50), {"building": (60, 50)}, False),               # they shoot at a gateway
    ((66, 50), {"waits": False}, False),                     # tanks behind them: nobody waits
    ((66, 50), {"time": 300.0}, False),                      # before 6:30 other rules hold
])
def test_the_first_few_of_an_army_are_no_raid(at, change, is_front, monkeypatch):
    few = [FakeUnit(i, at[0] + i, at[1], U.MARINE) for i in range(3)]
    assert front(few, **change) is is_front
    monkeypatch.setattr(config, "ANSWER_FRONTS", False)
    assert not front(few, **change)


def test_a_drop_flyers_and_locusts_are_no_front():
    assert not front([FakeUnit(1, 66, 50, U.BANSHEE)])
    assert not front([FakeUnit(1, 66, 50, U.LOCUSTMP)])
    assert not front([FakeUnit(1, 66, 50, U.MARINE)], drops=SimpleNamespace(is_drop=lambda group: True))
    assert front([FakeUnit(1, 80, 50, U.MEDIVAC)], facing=True)      # it flies after their army


@pytest.mark.parametrize("may, sent", [(20 * STALKER, 0), (0.0, 3)])
def test_nobody_is_sent_at_the_front_of_an_army(may, sent):
    def unit(tag, x, y, type_id):
        u = FakeUnit(tag, x, y, type_id)
        u.can_attack_air, u.can_attack_ground, u._proto = True, True, SimpleNamespace(pos=u.position)
        return u

    bot = SimpleNamespace(time=600.0, time_formatted="10:00", townhalls=Places([Point2((40, 50))]), structures=Places([Point2((40, 50))]))
    army = SimpleNamespace(bot=bot, value=lambda units: STALKER * len(units), _seen={}, _micro=lambda *a, **k: None, _waits=lambda: True, drops=NO_DROPS,
                           judge=SimpleNamespace(may_be_here=lambda where: may))
    answer, memory = Answer(army), _Memory()
    ours = Units([unit(100 + i, 50, 40 + i, U.STALKER) for i in range(20)], bot)
    rest = answer._squads(memory, ours, [[unit(1, 66, 50, U.MARINE)]], [STALKER], [{1}], None, 0.0, Point2((50, 50)))
    assert rest.amount == 20 - sent and len(memory.squads) == (1 if sent else 0)


@pytest.mark.parametrize("waits, target", [(True, None), (False, Point2((50, 49.5)))])
def test_their_army_stepped_out_of_sight_a_moment_ago(waits, target, monkeypatch):
    monkeypatch.setattr("bot.answer.Units", lambda units, bot: Crowd(units))
    army = SimpleNamespace(bot=SimpleNamespace(time=600.0, buried=SimpleNamespace(spots={})), value=lambda units: STALKER * len(units), _seen={},
                           _waits=lambda: waits, prey=frozenset, posts=SimpleNamespace(behind=lambda group: 0.0), drops=NO_DROPS)
    answer = Answer(army)
    answer._memory[-1] = _Memory(main_value=20 * STALKER, main_seen=597.0)
    answer._squads = lambda mem, ours, *a: ours
    ours = Crowd(FakeUnit(100 + i, 50, 40 + i, U.STALKER) for i in range(20))
    answered = answer.send(ours, [FakeUnit(1, 66, 50, U.MARINE)], Point2((40, 50)), Point2((45, 50)))
    assert answered.target == target                         # None: everybody goes back to the place where we wait


class Crowd(list):
    center = property(lambda self: Point2.center([u.position for u in self]))
