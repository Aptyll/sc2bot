"""Tempests that keep their distance: when our Stalkers gather, when they go in, how long they stay on their heels, and what else ends it."""

from types import SimpleNamespace as NS

import numpy as np
import pytest
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import config
from bot.army import Mode
from bot.combat import Side
from bot.tempests import ROLE, TempestHunt, go_in

VALUE = {U.STALKER: 175.0, U.ZEALOT: 100.0, U.ARCHON: 400.0, U.TEMPEST: 425.0}
STRENGTH = {U.STALKER: 1.0, U.ZEALOT: 1.0, U.ARCHON: 2.5, U.TEMPEST: 2.5, U.PHOTONCANNON: 2.0}


class Thing:
    def __init__(self, tag, kind, x, y, cooldown=0.0, hp=1.0):
        self.tag, self.type_id, self.position = tag, kind, Point2((x, y))
        self.health_max, self.shield_max = (200, 100) if kind is U.TEMPEST else (80, 80)
        self.health, self.shield, self.weapon_cooldown, self.energy = self.health_max * min(1, hp), self.shield_max * max(0, hp - 0.5) * 2, cooldown, 0
        self.shots, self.moves, self.blinks, self.stops = [], [], [], 0

    def distance_to(self, other):
        return self.position.distance_to(getattr(other, "position", other))

    def target_in_range(self, other):
        return self.distance_to(other) <= config.TEMPEST_SHOT

    def attack(self, what, queue=False):
        self.shots.append(what)

    def move(self, where):
        self.moves.append(where)

    def stop(self):
        self.stops += 1

    def __call__(self, ability, where):
        self.blinks.append(where)


class Things(list):
    @property
    def amount(self):
        return len(self)

    @property
    def tags(self):
        return {t.tag for t in self}

    @property
    def ready(self):
        return self

    @property
    def center(self):
        return Point2.center([t.position for t in self])

    def filter(self, keep):
        return Things(filter(keep, self))

    def of_type(self, kinds):
        return self.filter(lambda t: t.type_id in (kinds if isinstance(kinds, set) else {kinds}))

    def tags_in(self, tags):
        return self.filter(lambda t: t.tag in tags)

    def tags_not_in(self, tags):
        return self.filter(lambda t: t.tag not in tags)

    def closer_than(self, distance, other):
        return self.filter(lambda t: t.distance_to(other) < distance)

    def closest_to(self, other):
        return min(self, key=lambda t: t.distance_to(other))

    def closest_distance_to(self, other):
        return min(t.distance_to(other) for t in self)


def on_foot(cliff):
    """Walking distances from a point: straight ones, and 30 more for everything right of the cliff."""
    ys, xs = np.mgrid[:100, :100] + 0.5
    return lambda p: np.hypot(xs - p.x, ys - p.y) + 30.0 * (xs >= cliff)


def hunt(ours, tempests, others=(), remembered=(), guns=(), roles=None, blink=False, cliff=999):
    """Our base at (20, 20). ours, others: (type, x, y); tempests, remembered (seen 10 s ago), guns: (x, y)."""
    ours = Things(Thing(100 + i, *u) for i, u in enumerate(ours))
    ships = [Thing(300 + i, U.TEMPEST, *s) for i, s in enumerate(tempests)]
    others = [Thing(400 + i, *o) for i, o in enumerate(others)]
    gone = [Thing(500 + i, U.TEMPEST, *s) for i, s in enumerate(remembered)]
    seen = Things([*ships, *others])
    bot = NS(time=400.0, time_formatted="06:40", structures=Things([Thing(1, U.NEXUS, 20, 20)]), enemy_units=seen,
             enemy_structures=Things(Thing(600 + i, U.PHOTONCANNON, *g) for i, g in enumerate(guns)), early=NS(guards=set()), templar=NS(busy=lambda u: False),
             scouting=NS(army_book={u.tag: u for u in [*seen, *gone]}), already_pending_upgrade=lambda upgrade: float(blink), in_pathing_grid=lambda p: True, is_visible=lambda p: True)
    army = NS(bot=bot, detached=dict(roles or {}), units=lambda: ours, mode=Mode.DEFEND, value=lambda us: sum(VALUE[u.type_id] for u in us),
              posts=NS(ground=NS(map=NS(distance=on_foot(cliff)))), _seen={**{u.tag: (u, 400.0) for u in seen}, **{u.tag: (u, 390.0) for u in gone}}, _blink_ready={},
              _side=lambda units, targets: Side(*[sum(STRENGTH[u.type_id] for u in units)] * 2),
              _each=lambda team, control, target: [control(u) for u in team], blink_ready=lambda u: u.tag not in army._blink_ready,
              _stalker_target=lambda u, near: near[0], _blink_escape=lambda u, ships: Point2((1, 1)), _way_out=lambda u, ships, far: Point2((1, 1)))
    army._enemies_around = lambda where, radius: [u for u, at in army._seen.values() if bot.time - at < 5 and u.distance_to(where) < radius]
    return TempestHunt(army), army, seen


def later(army, seconds, move=(0, 0)):
    """The next look: those in sight are still in sight, and flew on."""
    army.bot.time += seconds
    for u in army.bot.enemy_units:
        u.position = u.position.offset(move)
        army._seen[u.tag] = (u, army.bot.time)


def stalkers(n, x=30, y=30):
    return [(U.STALKER, x + i % 5, y + i // 5) for i in range(n)]


FOUR = [(40 + i, 38) for i in range(4)]         # 27 to 29 from our base, about 10 from the Stalkers


def test_go_in_when_clearly_stronger_and_go_on_when_even():
    assert go_in(1.9, going=False, waited=False) and not go_in(1.5, going=False, waited=False)
    assert go_in(1.5, going=False, waited=True) and not go_in(1.1, going=False, waited=True)       # nobody else is coming
    assert go_in(1.1, going=True, waited=False) and not go_in(0.5, going=True, waited=True)


def test_who_is_there_first_waits_out_of_their_reach_for_the_others():
    first, last = [(U.STALKER, 36, 32 + i) for i in range(4)], [(U.STALKER, 12 + i, 12) for i in range(12)]
    w, army, threats = hunt([*first, *last], FOUR)
    assert w.step(threats) == [] and w.hunting and not w.going
    assert all(u.moves == [Point2((1, 1))] and not u.shots for u in army.units()[:4])       # back, 7 to 10 from the closest one
    assert all(u.moves == [Point2(FOUR[0])] for u in army.units()[4:])
    for i, u in enumerate(army.units()):
        u.position, u.moves = Point2((30 + i % 5, 28 + i // 5)), []
    w.step(threats)
    assert w.going and all(u.moves or u.shots for u in army.units())


def test_after_a_while_they_go_in_without_the_last_ones():
    w, army, threats = hunt([*stalkers(8, 34, 28), *stalkers(4, 10, 10)], FOUR[:2])
    army.bot.structures[0].position = Point2((30, 20))
    w.step(threats)
    assert w.hunting and not w.going                                # 1.6 times as strong, and four are on the way
    later(army, config.TEMPEST_WAIT + 1)
    w.step(threats)
    assert w.going


def test_all_free_stalkers_go_and_nobody_else_cares():
    w, army, threats = hunt([*stalkers(15), (U.ZEALOT, 30, 34)], FOUR, roles={100: "homeguard", 101: "prism"})
    assert w.step(threats) == [] and w.prey == {300, 301, 302, 303}
    *team, zealot = army.units()
    assert {t for t, role in army.detached.items() if role == ROLE} == {u.tag for u in team} - {101}
    assert not zealot.moves and not zealot.shots and not team[1].moves
    assert all(u.moves or u.shots for u in team if u.tag != 101)


def test_they_stay_on_their_heels_far_from_home_until_all_are_dead():
    w, army, threats = hunt(stalkers(15), FOUR)
    w.step(threats)
    for _ in range(5):                                      # out to 60 cells from our base
        later(army, 3, move=(6, 6))
        for u in army.units():
            u.position = u.position.offset((6, 6))
        for ship in threats:
            ship.health -= 30
        assert w.step(threats) == [] and w.hunting
    army._seen.clear()
    assert w.step(Things()) == [] and not w.hunting and not army.detached


def test_the_same_tempests_far_from_us_are_left_alone():
    w, army, threats = hunt(stalkers(15, 20, 20), [(70 + i, 70) for i in range(4)])
    assert w.step(threats) == threats and not army.detached and w.prey == frozenset()


def test_too_few_do_not_go_and_those_out_of_sight_count():
    w, army, threats = hunt(stalkers(8), FOUR)
    assert w.step(threats) == threats and not army.detached
    w, army, threats = hunt(stalkers(8), FOUR[:1])
    assert w.step(threats) == [] and w.going
    w, army, threats = hunt(stalkers(8), FOUR[:1], remembered=FOUR[1:])
    assert w.step(threats) == threats and not army.detached         # one in sight, and four are there


def test_those_we_saw_long_ago_are_probably_right_behind():
    w, army, threats = hunt(stalkers(8), FOUR[:1])
    army.bot.scouting.army_book |= {500 + i: Thing(500 + i, U.TEMPEST, 90, 90) for i in range(3)}
    assert w.step(threats) == threats and not army.detached


def test_two_do_not_go_for_the_first_in_sight():
    w, army, threats = hunt(stalkers(3), FOUR[:1])
    assert w.step(threats) == threats and not army.detached


def test_it_ends_when_they_become_too_strong_and_starts_again_once_enough_are_there():
    w, army, threats = hunt(stalkers(5), FOUR[:1])
    w.step(threats)
    assert w.going
    for u in (Thing(500 + i, U.TEMPEST, *s) for i, s in enumerate(FOUR)):
        army._seen[u.tag] = (u, army.bot.time)
    w.step(threats)
    assert not w.hunting and not w.going and not army.detached
    army.units().extend(Thing(200 + i, *u) for i, u in enumerate(stalkers(15)))
    w.step(threats)
    assert w.hunting


def test_cannons_beside_them_count():
    assert hunt(stalkers(15), FOUR)[0].step(Things()) == []
    w, army, threats = hunt(stalkers(15), FOUR, guns=[(42, 42)] * 3)
    assert w.step(threats) == threats and not army.detached


def test_with_their_army_beside_them_all_of_ours_meet_it():
    beside = [(U.ZEALOT, 40 + i % 5, 36) for i in range(12)]
    w, army, threats = hunt(stalkers(25), FOUR, others=beside)
    assert w.step(threats) == threats and not army.detached
    w, army, threats = hunt(stalkers(25), FOUR)
    w.step(threats)
    for u in (Thing(400 + i, *o) for i, o in enumerate(beside)):    # 1,200 beside 1,700 of Tempests: go on with it
        army._seen[u.tag] = (u, army.bot.time)
    w.step(threats)
    assert w.hunting


def test_nobody_leaves_while_others_attack_somewhere_else():
    w, army, threats = hunt(stalkers(15), FOUR, others=[(U.ZEALOT, 10 + i % 5, 8) for i in range(10)])
    assert w.step(threats) == threats and not army.detached


def test_it_ends_when_nobody_hits_one_and_does_not_start_again_at_once():
    w, army, threats = hunt(stalkers(15), FOUR)
    w.step(threats)
    later(army, config.TEMPEST_PATIENCE - 1)
    w.step(threats)
    assert w.hunting
    later(army, 2)
    assert w.step(threats) == threats and not w.hunting and not army.detached
    later(army, 1)
    assert w.step(threats) == threats and not w.hunting
    later(army, config.TEMPEST_REST)
    assert w.step(threats) == [] and w.hunting


def test_no_hunt_while_everybody_attacks():
    w, army, threats = hunt(stalkers(15), FOUR)
    army.mode = Mode.ATTACK
    assert w.step(threats) == threats and not army.detached


def one(at, cooldown=0.0, hp=1.0, blink=False):
    """What the first of 15 Stalkers does. The Tempest it goes for is at (40, 38)."""
    w, army, threats = hunt([(U.STALKER, *at, cooldown, hp), *stalkers(14)], FOUR, blink=blink)
    w.step(threats)
    assert w.hunting
    return army.units()[0]


def test_shoot_when_loaded_and_walk_on_while_the_weapon_cools_down():
    u = one((36, 36))
    assert u.shots and not u.moves
    u = one((36, 33), cooldown=20.0)
    assert u.moves and not u.shots
    u = one((28, 28))
    assert u.moves and not u.shots


def test_blink_closes_the_gap_and_saves_the_hurt_ones():
    u = one((28, 30), blink=True)
    assert len(u.blinks) == 1 and u.blinks[0].distance_to(Point2((40, 38))) < config.TEMPEST_SHOT
    u = one((36, 36), hp=0.4, blink=True)
    assert u.blinks == [Point2((1, 1))]


def test_nobody_goes_in_while_a_cliff_is_in_between():
    w, army, threats = hunt(stalkers(15), FOUR, cliff=31)
    assert w.step(threats) == [] and w.hunting and not w.going                              # but nobody else goes there either
    assert not any(u.shots for u in army.units())
    w, army, threats = hunt(stalkers(15), FOUR, cliff=31, blink=True)
    w.step(threats)
    assert w.going
    w, army, threats = hunt(stalkers(15), FOUR)
    w.step(threats)
    assert w.going
    army.posts.ground.map.distance = on_foot(31)
    later(army, 1)
    w.step(threats)
    assert w.hunting and not w.going


def test_one_on_this_side_of_the_cliff_first():
    w, army, threats = hunt(stalkers(15, 36, 24), [(50, 30), (38, 37)], cliff=42)
    w.step(threats)
    assert w.going and w._detour[300] > 25 > 5 > w._detour[301]
    assert {w._closest(u, threats, blink=False).tag for u in army.units()} == {301}
    assert 300 in {w._closest(u, threats, blink=True).tag for u in army.units()}


def test_archons_come_along():
    w, army, threats = hunt([*stalkers(12), (U.ARCHON, 32, 30)], FOUR)
    w.step(threats)
    archon = army.units()[-1]
    assert army.detached[archon.tag] == ROLE and archon.shots


def test_the_off_switch(monkeypatch):
    monkeypatch.setattr(config, "TEMPEST_HUNT", False)
    w, army, threats = hunt(stalkers(15), FOUR)
    assert w.step(threats) == threats and not army.detached


@pytest.mark.parametrize("role", ["strike", "runby", "worm"])
def test_who_has_a_job_far_away_keeps_it(role):
    w, army, threats = hunt(stalkers(16), FOUR, roles={100: role})
    w.step(threats)
    assert army.detached[100] == role and w.hunting
