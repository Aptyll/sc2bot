import math
from types import SimpleNamespace

from sc2.ids.unit_typeid import UnitTypeId
from sc2.position import Point2

from bot import config
from bot.combat import Side
from bot.regroup import Packs, Part, Regroup, best_wait, fight, meeting_base, passes, reinforcements


def test_new_units_are_limited_by_gateways_money_and_supply():
    plenty = dict(minerals=10000, gas=10000, income_m=2000, income_g=1000, supply_left=100)
    assert reinforcements(46, 10, **plenty) == 30        # one round at once, one after 23 and one after 46 seconds
    assert reinforcements(0, 10, **plenty) == 0
    assert reinforcements(46, 10, **plenty | {"supply_left": 12}) == 6
    assert reinforcements(60, 10, minerals=250, gas=1000, income_m=1000, income_g=500, supply_left=100) == 10
    assert reinforcements(60, 10, minerals=5000, gas=0, income_m=1000, income_g=300, supply_left=100) == 6


def test_a_fight_favours_the_bigger_side_and_small_groups_still_kill_something():
    lost, killed = fight([(0.0, 0.3)])
    assert abs(lost - 0.3) < 1e-9 and 0.1 < killed < 0.15              # 0.45 per 1 lost, as measured near our bases
    lost, killed = fight([(0.0, 1.0)])
    assert abs(lost - 1) < 0.05 and abs(killed - 1) < 0.05
    lost, killed = fight([(0.0, 1.5)])
    assert lost < 0.7 and killed > 0.98
    in_parts, together = fight([(0.0, 0.5), (15.0, 0.5)]), fight([(0.0, 1.0)])
    assert in_parts[1] < 0.75 * together[1]                 # the same units, one half after the other
    assert fight([(0.0, 1.0)], growth=0.01)[1] < 1.0        # they get new units as well


def wait(parts, new=(), back=8.0, value=4000.0):
    seconds, gain = best_wait(parts, list(new), back, value, value)
    return seconds if gain > config.REGROUP_GAIN + config.REGROUP_DOUBT * seconds else 0


def rounds(strength):
    return [(8.0 + 12 * i, strength) for i in range(7)]


def test_waits_for_units_that_are_on_their_way():
    # Yenniku, 9:57: 11 units at home, 18 on the way back, together stronger than the 35 that attack.
    assert 8 <= wait([Part(0.46, 1, 8), Part(0.79, 11, 10)], rounds(0.09)) <= 16
    assert wait([Part(0.6, 1, 8), Part(0.6, 10, 5)]) == 8   # two halves of the army


def test_goes_at_once_when_waiting_changes_nothing():
    assert not wait([Part(1.2, 3, 8)])                      # everyone is there, and strong enough
    assert not wait([Part(0.9, 3, 8)])                      # everyone is there, and nobody else comes
    assert not wait([Part(0.46, 1, 8, engaged=True), Part(0.79, 11, 10)], rounds(0.09))    # the first half fights already
    assert not wait([Part(2.0, 3, 8), Part(0.1, 30, 30)])   # a few stragglers


def test_a_group_that_stands_together_goes():
    """23 units at the meeting point, some of them a few cells closer to the fight than others: "4 s more are worth 300"
    came out at every look, for 37 seconds (a game against the built-in Protoss on Torches)."""
    crowd = [Part(0.79 / 23, 8 + 4 * i / 22, 3 * i / 22) for i in range(23)]
    for new in ([], [(8.0, 0.1)], [(8.0, 0.1), (20.0, 0.1), (32.0, 0.1)]):
        assert best_wait(crowd, new, 10.0, 4200.0, 4900.0)[1] <= 0


def test_nobody_walks_away_from_a_lone_reaper():
    # 5:03 on Persephone: 12 units, 25 times as strong, met at another base for 8 s. "Later there are more of them to kill" was the gain.
    units = [Part(2.07, 3.0, 4.0)] * 2 + [Part(2.07, 8.0, 9.0)] * 10
    assert best_wait(units, [], 10.0, 100.0, 1900 / 24.87)[1] < 0
    few = [Part(1.0, 3.0, 4.0)] * 2 + [Part(1.0, 8.0, 9.0)] * 2             # eight marines, four of our units
    assert best_wait(few, [], 10.0, 400.0, 170.0)[1] < 0


def test_waits_for_new_units_only_when_they_come_fast():
    assert not wait([Part(0.15, 3, 6)], rounds(0.08), value=6000.0)      # they grow as fast as we do
    assert wait([Part(0.4, 3, 6)], rounds(0.2), value=6000.0) >= 40      # 12 gateways and a full bank


def test_passes_measures_to_the_way_and_not_beyond_its_ends():
    assert passes((0, 0), (10, 0), (5, 3)) == 3
    assert passes((0, 0), (10, 0), (14, 3)) == 5
    assert passes((2, 2), (2, 2), (2, 6)) == 4


ENEMY = [(50, 50), (52, 50)]


def test_gathers_at_a_base_out_of_their_reach():
    assert meeting_base([(55, 60), (50, 90), (40, 45)], ENEMY, [((50, 70), 1)]) == 1


def test_no_base_out_of_reach():
    assert meeting_base([(55, 60), (40, 45)], ENEMY, [((50, 70), 1)]) is None


def test_does_not_walk_past_the_enemy():
    assert meeting_base([(51, 10), (51, 80)], ENEMY, [((51, 75), 1)]) == 1
    assert meeting_base([(51, 10)], ENEMY, [((51, 75), 1)]) is None


def test_a_slightly_safer_base_is_not_worth_a_long_walk():
    assert meeting_base([(50, 90), (50, 140)], ENEMY, [((50, 85), 1)]) == 0


def test_meets_where_it_is_short_for_both_parts():
    # Enemy in the middle, 10 units to the right of it, 20 to the left: a base on the left, reached without passing them.
    bases = [(10, 80), (90, 80), (50, 95)]
    assert meeting_base(bases, ENEMY, [((65, 60), 10), ((15, 60), 20)]) in (0, 2)


class Someone:
    """One of our units or theirs, where it stands."""
    type_id = UnitTypeId.STALKER

    def __init__(self, tag, x, y):
        self.tag, self.position = tag, Point2((x, y))

    def distance_to(self, other):
        return self.position.distance_to(getattr(other, "position", other))


class Crowd(list):
    """Stand-in for python-sc2's Units."""
    amount = property(len)
    tags = property(lambda self: {u.tag for u in self})
    ready = property(lambda self: self)

    def filter(self, f):
        return Crowd(u for u in self if f(u))

    def tags_in(self, tags):
        return self.filter(lambda u: u.tag in tags)

    def tags_not_in(self, tags):
        return self.filter(lambda u: u.tag not in tags)

    def closer_than(self, d, p):
        return self.filter(lambda u: u.distance_to(p) < d)

    def closest_distance_to(self, p):
        return min(u.distance_to(p) for u in self)


def waiting(promises, joins=None):
    """Seconds a group of ten at the meeting point waits when every look promises `promises` = (seconds, gain) again.
    joins: at this second two more units come."""
    foes = [Someone(100 + i, 60, 10 + i) for i in range(10)]
    ours = Crowd(Someone(i, 11, 10 + i) for i in range(10))
    bot = SimpleNamespace(time=400.0, time_formatted="", townhalls=Crowd([Someone(900, 10, 10), Someone(901, 60, 14)]),
                          economy=SimpleNamespace(unsafe_bases=set()))
    army = SimpleNamespace(bot=bot, value=len, _enemies_around=lambda *a, **k: foes, _side=lambda us, them: None)
    r = Regroup(army)
    r._look, r._ratio, r._pick = (lambda *a: promises), (lambda *a: 0.8), (lambda *a: Point2((10, 13)))
    for i in range(400):
        bot.time = 400 + i / 4
        if joins is not None and i == 4 * joins:
            ours += [Someone(50, 11, 9), Someone(51, 11, 8)]
        before = r.times
        r.split(ours, foes)
        if before and not r.active:
            return bot.time - started
        if r.times and not before:
            started = bot.time
    return None


def test_nobody_waits_for_a_promise_that_is_never_kept():
    assert 8 <= waiting((4.0, 900.0)) <= 9                  # the time it said and a little more
    assert 24 <= waiting((20.0, 2000.0)) <= 25
    assert 10 <= waiting((4.0, 900.0), joins=4) <= 13       # two more did come: once more the same time
    assert waiting((4.0, 0.0)) is None                      # and without a promise it does not even begin


class Group(list):
    """Stand-in for python-sc2's Units: (tag, position) pairs."""
    tags = property(lambda self: {t for t, _ in self})
    amount = property(len)

    def tags_in(self, tags):
        return Group(u for u in self if u[0] in tags)

    def tags_not_in(self, tags):
        return Group(u for u in self if u[0] not in tags)

    def closer_than(self, d, p):
        return Group(u for u in self if math.dist(u[1], p) < d)


def test_new_units_follow_an_attack_in_packs():
    packs = Packs(SimpleNamespace(bot=SimpleNamespace(time_formatted="10:00")))
    front = [(i, (100, 100)) for i in range(20)]
    out, late = packs.split(Group(front), (10, 10))
    assert out.amount == 20 and not late                    # everyone who is there when it leaves
    new = [(100 + i, (10, 12)) for i in range(config.ATTACK_PACK - 1)]
    out, late = packs.split(Group(front + new), (10, 10))
    assert out.amount == 20 and late.amount == len(new)     # too few: they wait
    walking = [(200, (60, 60))]
    out, late = packs.split(Group(front + new + walking), (10, 10))
    assert late.amount == len(new) + 1                      # the one still on its way does not count
    new.append((300, (11, 10)))
    out, late = packs.split(Group(front + new + walking), (10, 10))
    assert out.amount == 20 + config.ATTACK_PACK and late.tags == {200}
    packs.end()
    out, late = packs.split(Group(front + new + walking), (10, 10))
    assert not late                                         # the next attack starts with everyone again


class Remembered:
    """An enemy seen in an earlier step: python-sc2 can no longer measure from it to another unit."""
    type_id = UnitTypeId.MARINE

    def __init__(self, x, y):
        self.position = Point2((x, y))

    def distance_to(self, other):
        assert not isinstance(other, Remembered), "index out of bounds"
        return self.position.distance_to(other)


def test_enemies_from_an_earlier_step_are_fine():
    r = Regroup.__new__(Regroup)
    foes = [Remembered(50 + i, 50) for i in range(6)] + [Remembered(90, 90)]
    r._focus = None
    r.army = SimpleNamespace(value=len, _enemies_around=lambda p: [e for e in foes if e.distance_to(p) < 16])
    assert len(r._foes(foes)) == 6
    assert r._focus.distance_to(Point2((52.5, 50))) < 0.1


def test_nobody_waits_for_the_rest_when_nobody_there_can_hurt_us():
    # Swarm Hosts whose locusts are out: 29 units turned round in the middle of a salvo "to meet first".
    hosts, ours = [Someone(100 + i, 60, 10) for i in range(8)], Crowd(Someone(i, 11, 10 + i) for i in range(10))
    army = SimpleNamespace(bot=None, value=len, strike=SimpleNamespace(going_home=False),
                           _side=lambda us, them: Side(0.0 if us is hosts else 100.0, 1000.0))
    assert Regroup(army)._look(ours, hosts, Point2((10, 13))) == (0.0, 0.0)
