"""Probes that fight: through each other to the enemy, and out before the shot that kills them."""

import math
from types import SimpleNamespace

import pytest
from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId
from sc2.position import Point2

from bot import config
from bot.probe_fight import PATCH, ProbeFight, away_after, walk_into_reach, walk_until_touching

RADIUS = 0.375
REACH = RADIUS + 0.5 + config.PROBE_FIGHT_REACH


class Group(list):
    """As much of python-sc2's Units as is asked for."""

    def closer_than(self, distance, other):
        return Group(u for u in self if u.distance_to(other) < distance)

    def closest_to(self, other):
        return min(self, key=lambda u: u.distance_to(other))

    def tags_in(self, tags):
        return Group(u for u in self if u.tag in tags)

    def find_by_tag(self, tag):
        return next((u for u in self if u.tag == tag), None)

    @property
    def ready(self):
        return self


class Thing:
    def __init__(self, tag, x, y, radius=RADIUS, **more):
        self.tag, self.position, self.radius = tag, Point2((x, y)), radius
        self.__dict__.update(more)

    def distance_to(self, other):
        return self.position.distance_to(getattr(other, "position", other))


class Probe(Thing):
    def __init__(self, tag, x, y, health=20, shield=20, cargo=False, cooldown=0.0):
        super().__init__(tag, x, y, health=health, shield=shield, is_carrying_resource=cargo, order_target=None, sent=None,
                         weapon_cooldown=cooldown)

    def attack(self, foe):
        self.sent = ("attack", foe.tag)

    def gather(self, patch):
        self.sent = ("gather", patch.tag)

    def move(self, spot):
        self.sent = ("move", spot)

    def stop(self):
        self.sent = ("stop",)

    def __call__(self, ability):
        self.sent = (ability,)


def adept(x, y, kind=UnitTypeId.ADEPT, tag=900):
    return Thing(tag, x, y, radius=0.5, type_id=kind, ground_range=4.0, calculate_damage_vs_target=lambda _: (22.0, 1.6, 4.0))


@pytest.fixture
def line():
    """A nexus at (20, 20) and a column of patches at x = 27."""
    patches = Group(Thing(100 + i, 27, 16 + 2 * i, radius=1.1) for i in range(5))
    bot = SimpleNamespace(mineral_field=patches, townhalls=Group([Thing(1, 20, 20, radius=2.75)]), enemy_units=Group(), workers=Group(),
                          reserved_workers=set(), time=100.0)
    return SimpleNamespace(bot=bot, fight=ProbeFight(bot))


def test_a_walk_ends_where_the_building_begins():
    assert walk_until_touching((0, 0), (5, 0), PATCH, RADIUS) == pytest.approx(5 - 1 - RADIUS)
    assert walk_until_touching((0, 0), (0, 5), PATCH, RADIUS) == pytest.approx(5 - 0.5 - RADIUS)
    assert walk_until_touching((4.9, 0), (5, 0), PATCH, RADIUS) == 0.0


def test_a_walk_leads_to_an_enemy_on_the_way_and_not_to_one_behind_the_patch():
    assert walk_into_reach((0, 0), (3, 0), REACH, (6, 0), PATCH, RADIUS) == pytest.approx(3 - REACH)
    assert walk_into_reach((0, 0), (3, 0.9), REACH, (6, 0), PATCH, RADIUS) < 3       # it passes close by
    assert walk_into_reach((0, 0), (3, 2), REACH, (6, 0), PATCH, RADIUS) == math.inf
    assert walk_into_reach((0, 0), (-3, 0), REACH, (6, 0), PATCH, RADIUS) == math.inf
    assert walk_into_reach((0, 0), (8, 0), REACH, (6, 0), PATCH, RADIUS) == math.inf
    assert walk_into_reach((0, 0), (0.5, 0), REACH, (6, 0), PATCH, RADIUS) == 0.0


def test_a_walk_away_ends_at_the_patch_too():
    assert away_after((0, 0), (0, 0), (10, 0), PATCH, RADIUS, 4.0) == pytest.approx(4.0)
    assert away_after((0, 0), (0, 0), (3, 0), PATCH, RADIUS, 4.0) == pytest.approx(3 - 1 - RADIUS)


def test_probes_behind_others_walk_through_them_on_a_mining_order(line):
    foe = adept(24, 20)
    close, behind = Probe(10, 23.1, 20), Probe(11, 21.5, 20)
    line.fight.attack([close, behind], [foe])
    assert close.sent == ("attack", foe.tag)
    assert behind.sent == ("gather", 102)           # the patch right behind the adept


def test_a_probe_with_minerals_walks_home_past_the_enemy(line):
    foe = adept(23.5, 20)
    probe = Probe(10, 25.6, 20, cargo=True)
    line.fight.attack([probe], [foe])
    assert probe.sent == (AbilityId.HARVEST_RETURN,)
    empty = Probe(11, 25.6, 20)
    line.fight.attack([empty], [foe])
    assert empty.sent == ("attack", foe.tag)        # no patch on that side


def test_probes_do_not_crowd_together_in_front_of_a_baneling(line):
    foe = adept(24, 20, kind=UnitTypeId.BANELING)
    probe = Probe(10, 21.5, 20)
    line.fight.attack([probe], [foe])
    assert probe.sent == ("attack", foe.tag)


def zergling(tag, x, y, health=35.0, kind=UnitTypeId.ZERGLING):
    return Thing(tag, x, y, health=health, shield=0.0, type_id=kind, ground_range=0.1, calculate_damage_vs_target=lambda _: (5.0, 0.5, 0.1))


def swarm(x, y, n=6):
    return [zergling(900 + i, x, y + 0.75 * i) for i in range(n)]


def test_against_a_swarm_they_meet_at_the_middle_patch_before_they_fight(line):
    probes = [Probe(i, 21 + i, 15 + i) for i in range(6)]
    line.fight.attack(probes, swarm(10, 18), swarm=True)
    assert {w.sent for w in probes} == {("gather", 102)}
    line.bot.time += 0.1
    probes = [Probe(i, 25.6, 19 + 0.3 * i, cooldown=0.0 if i else 20.0) for i in range(6)]
    foes = swarm(24.7, 18)
    foes[3].health = 5.0
    line.fight.attack(probes, foes, swarm=True)              # here they are
    assert probes[0].sent == ("gather", 102)           # it has just hit: back into the bunch
    near = [w for w in probes[1:] if abs(w.position.y - foes[3].position.y) < 0.5]
    assert near and all(w.sent == ("attack", 903) for w in near)        # the weakest one in reach
    assert all(w.sent[0] == "attack" for w in probes[1:])


def test_a_swarm_that_bites_somebody_else_is_attacked_after_a_moment(line):
    probes, foes = [Probe(i, 25.6, 19 + 0.3 * i) for i in range(6)], swarm(22, 18)
    line.fight.attack(probes, foes, swarm=True)
    assert {w.sent for w in probes} == {("gather", 102)}
    for _ in range(5):
        line.bot.time += 0.25 * config.BUNCH_WAIT
        line.fight.attack(probes, foes, swarm=True)
    assert {w.sent for w in probes} != {("gather", 102)}


def test_the_bunch_goes_where_the_fight_is(line, monkeypatch):
    monkeypatch.setattr(config, "BUNCH_LEASH", 3.0)
    probes = [Probe(i, 25.6, 23 + 0.3 * i, cooldown=20.0) for i in range(6)]
    foes = [zergling(900 + i, 24.7, 23.5 + 0.5 * i) for i in range(6)]
    line.fight.attack(probes, foes, swarm=True)
    line.bot.time += 0.1
    line.fight.attack(probes, foes, swarm=True)
    assert {w.sent for w in probes} == {("gather", 104)}


def test_nobody_bunches_up_for_banelings_or_when_it_is_switched_off(line, monkeypatch):
    probes = [Probe(i, 25.6, 19 + 0.3 * i, cooldown=20.0) for i in range(6)]
    line.fight.attack(probes, [*swarm(24.7, 18), zergling(950, 23, 20, kind=UnitTypeId.BANELING)], swarm=True)
    assert all(w.sent[0] == "attack" for w in probes)
    monkeypatch.setattr(config, "PROBE_BUNCH", False)
    line.fight.attack(probes, swarm(24.7, 18), swarm=True)
    assert line.fight.bunch is None


def test_the_switch_turns_it_off(line, monkeypatch):
    monkeypatch.setattr(config, "PROBE_FIGHT", False)
    foe = adept(24, 20)
    behind, hurt = Probe(11, 21.5, 20), Probe(12, 23.1, 20, health=18, shield=0)
    line.fight.attack([behind], [foe])
    assert behind.sent == ("attack", foe.tag)
    assert not line.fight.in_danger(hurt, [foe])


def test_a_probe_leaves_before_the_shot_that_kills_it(line):
    foes = [adept(24, 20)]
    assert not line.fight.in_danger(Probe(10, 23.1, 20), foes)
    assert line.fight.in_danger(Probe(11, 23.1, 20, health=18, shield=0), foes)
    assert not line.fight.in_danger(Probe(12, 23.1, 30, health=18, shield=0), foes)      # out of its reach
    assert line.fight.in_danger(Probe(13, 23.1, 30, health=8, shield=0), foes)
    # Two adepts kill a fresh probe with one volley. If that counted, nobody would fight them.
    two = [adept(24, 20), adept(24, 21, tag=901)]
    assert not line.fight.in_danger(Probe(14, 23.1, 20), two)


def test_an_enemy_we_only_remember_is_measured_by_its_place(line):
    """python-sc2 looks the distance of two units up in a table of those in sight now. For any other it gives that of some
    other unit, or an IndexError: the army's step ended there, and its fight choices were off for the rest of the game."""
    class Worker(Probe):
        def distance_to(self, other):
            assert isinstance(other, Point2)
            return super().distance_to(other)

    remembered = [adept(24, 20)]
    assert line.fight.in_danger(Worker(11, 23.1, 20, health=18, shield=0), remembered)
    assert not line.fight.in_danger(Worker(12, 23.1, 30, health=18, shield=0), remembered)


def test_a_hurt_probe_keeps_away_until_the_raider_is_gone(line):
    bot, foe = line.bot, adept(24, 18)
    probe = Probe(10, 24, 19, health=18, shield=0)
    bot.enemy_units, bot.workers = Group([foe]), Group([probe])
    line.fight.step_out(probe, [foe])
    assert bot.reserved_workers == {10} and probe.sent == ("gather", 104)        # the patch furthest from it
    probe.sent = None
    line.fight.look_after_the_hurt()
    assert probe.sent[0] == "gather" and 10 in line.fight.resting
    bot.enemy_units = Group()
    line.fight.look_after_the_hurt()
    assert probe.sent == ("stop",) and not line.fight.resting and not bot.reserved_workers


def test_a_hurt_probe_works_again_after_a_while_even_if_the_raider_stays(line):
    bot, foe = line.bot, adept(24, 18)
    probe = Probe(10, 24, 19, health=18, shield=0)
    bot.enemy_units, bot.workers = Group([foe]), Group([probe])
    line.fight.step_out(probe, [foe])
    bot.time += config.PROBE_FIGHT_REST
    line.fight.look_after_the_hurt()
    assert not line.fight.resting and not bot.reserved_workers


def test_a_hurt_probe_that_dies_is_forgotten(line):
    probe = Probe(10, 24, 19, health=18, shield=0)
    line.fight.step_out(probe, [adept(24, 18)])
    line.fight.look_after_the_hurt()
    assert not line.fight.resting


def test_a_zealot_that_is_still_warping_in_is_not_harmless_for_the_rest_of_the_game():
    fight = ProbeFight(SimpleNamespace(bot=SimpleNamespace(time=100.0)))
    zealot, probe = SimpleNamespace(type_id=UnitTypeId.ZEALOT, calculate_damage_vs_target=lambda w: (0, 0, 0)), None
    assert fight._hit(zealot, probe) == 0
    zealot.calculate_damage_vs_target = lambda w: (16, 0.86, 0.1)
    assert fight._hit(zealot, probe) == 16
