import math
from types import SimpleNamespace

from bot import config
from bot.regroup import Packs, meeting_base, passes, reinforcements, worth_waiting


def test_new_units_are_limited_by_gateways_money_and_supply():
    plenty = dict(minerals=10000, gas=10000, income_m=2000, income_g=1000, supply_left=100)
    assert reinforcements(46, 10, **plenty) == 30        # one round at once, one after 23 and one after 46 seconds
    assert reinforcements(0, 10, **plenty) == 0
    assert reinforcements(46, 10, **plenty | {"supply_left": 12}) == 6
    assert reinforcements(60, 10, minerals=250, gas=1000, income_m=1000, income_g=500, supply_left=100) == 10
    assert reinforcements(60, 10, minerals=5000, gas=0, income_m=1000, income_g=300, supply_left=100) == 6


def test_waits_only_when_that_turns_the_fight_around():
    assert worth_waiting(0.5, [0.8, config.REGROUP_GO])
    assert not worth_waiting(0.5, [0.7, 0.9])            # we stay behind: every unit helps now
    assert not worth_waiting(0.9, [1.2, 1.5])            # good enough: fight
    assert not worth_waiting(0.5, [])


def test_passes_measures_to_the_way_and_not_beyond_its_ends():
    assert passes((0, 0), (10, 0), (5, 3)) == 3
    assert passes((0, 0), (10, 0), (14, 3)) == 5
    assert passes((2, 2), (2, 2), (2, 6)) == 4


ENEMY = [(50, 50), (52, 50)]


def test_gathers_at_a_base_out_of_their_reach():
    assert meeting_base([(55, 60), (50, 90), (40, 45)], ENEMY, (50, 70)) == 1


def test_no_base_out_of_reach():
    assert meeting_base([(55, 60), (40, 45)], ENEMY, (50, 70)) is None


def test_does_not_walk_past_the_enemy():
    assert meeting_base([(51, 10), (51, 80)], ENEMY, (51, 75)) == 1
    assert meeting_base([(51, 10)], ENEMY, (51, 75)) is None


def test_a_slightly_safer_base_is_not_worth_a_long_walk():
    assert meeting_base([(50, 90), (50, 140)], ENEMY, (50, 85)) == 0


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
