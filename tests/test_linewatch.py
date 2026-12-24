"""Banshees over our mineral lines: an Observer and two Stalkers for each line, and who takes no notice of them."""

from types import SimpleNamespace as NS

import pytest
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import config, linewatch
from bot.linewatch import ROLE, LineWatch, pairs
from tests.test_shipwatch import Ship, Things

MAIN, NATURAL = Point2((20, 20)), Point2((60, 20))
VALUE = {U.STALKER: 175.0, U.ZEALOT: 100.0, U.BANSHEE: 250.0, U.CYCLONE: 250.0, U.REAPER: 100.0, U.SENTRY: 150.0}


def test_two_for_each_line_and_a_single_one_only_where_it_is_safe():
    assert pairs(6, [0, 0]) == [2, 2]
    assert pairs(3, [0, 0]) == [2, 1]           # the line with the most probes comes first
    assert pairs(3, [0, 1]) == [1, 2]           # unless he is over the other one
    assert pairs(8, [2, 0]) == [4, 2]
    assert pairs(3, [2, 0]) == [3, 0]
    assert pairs(1, [1, 0]) == [0, 1]           # one alone would only be shot by a healthy Banshee
    assert pairs(3, [0.25, 0.4]) == [1, 1]      # both nearly dead
    assert pairs(3, [1, 0.25]) == [2, 1]


# --------------------------------------------------------------- the watch --
class Foe(Ship):
    def __init__(self, tag, kind, x, y, seen=True):
        super().__init__(tag, kind, x, y)
        self.is_flying, self.can_be_attacked, self.is_hallucination = kind is U.BANSHEE, seen, False


class Group(Things):
    def closer_than(self, distance, other):
        return Group(u for u in self if u.distance_to(other) < distance)

    def of_type(self, kind):
        return Group(super().of_type(kind))

    def tags_not_in(self, tags):
        return Group(super().tags_not_in(tags))


@pytest.fixture(autouse=True)
def plain_lists(monkeypatch):
    monkeypatch.setattr(linewatch, "Units", lambda units, bot: Group(units))


def watch(ours, foes=(), known=1, probes=(16, 12)):
    """Our main at (20, 20) and our natural at (60, 20), the middle of each mineral line 4 above it. ours: (kind, x, y), foes: the same,
    with False at the end for one that nobody can see."""
    ours = Group(Ship(100 + i, *u) for i, u in enumerate(ours))
    foes = Group(Foe(300 + i, *f) for i, f in enumerate(foes))
    halls = Group([Ship(1, U.NEXUS, *MAIN), Ship(2, U.NEXUS, *NATURAL)])
    workers = Group(Ship(500 + 50 * h + i, U.PROBE, hall.position.x, hall.position.y + 4) for h, hall in enumerate(halls) for i in range(probes[h]))
    attacks = {}
    bot = NS(time=300.0, time_formatted="05:00", state=NS(game_loop=0), start_location=MAIN, townhalls=NS(ready=halls), workers=workers, enemy_units=foes,
             safety=NS(lines={}), scouting=NS(army_book={i: NS(type_id=U.BANSHEE, last_seen=280.0) for i in range(known)}), early=NS(guards={100}))
    army = NS(bot=bot, detached={}, units=lambda: ours, value=lambda us: sum(VALUE[u.type_id] for u in us),
              airwatch=NS(mined=lambda h: True, line=lambda h: Point2((h.position.x, h.position.y + 4)), front=lambda g: sum(VALUE[u.type_id] for u in g)),
              guard_attack=lambda u, enemies, home: attacks.update({u.tag: {e.tag for e in enemies}}), attacks=attacks,
              _each=lambda team, control, target: [control(u) for u in team], _way_out=lambda u, danger, distance: Point2((1, 1)))
    return LineWatch(army), army, foes


def stalkers(n, x=60, y=10):
    return [(U.STALKER, x + i, y) for i in range(n)]


def test_nobody_stands_there_while_he_has_no_banshee():
    line, army, foes = watch(stalkers(6), known=0)
    assert line.step(foes) == foes and not army.detached and line.eyes_wanted() == 0


def test_a_pair_for_each_line_and_the_others_stay_with_the_army():
    line, army, foes = watch(stalkers(6))
    line.step(foes)
    assert list(army.detached.values()) == [ROLE] * 4
    assert [line.at(h) for h in line.lines()] == [2, 2] and line.eyes_wanted() == 2
    assert 100 not in army.bot.early.guards


def test_a_line_with_few_probes_is_left_alone():
    line, army, foes = watch(stalkers(6), probes=(16, 3))
    line.step(foes)
    assert len(army.detached) == 2 and line.eyes_wanted() == 1


def test_a_line_whose_probes_fled_keeps_its_guards():
    line, army, foes = watch(stalkers(6), probes=(0, 28))
    line.bot.safety.lines[1] = NS(crew=16)
    line.step(foes)
    assert [h.tag for h in line.lines()] == [2, 1] and len(army.detached) == 4


def test_sentries_go_where_stalkers_are_missing():
    line, army, foes = watch([*stalkers(3), (U.SENTRY, 60, 12), (U.SENTRY, 61, 12)])
    line.step(foes)
    assert set(army.detached) & {100, 101, 102} == {100, 101, 102} and len(army.detached) == 4 and not line.short
    line, army, foes = watch(stalkers(3))
    line.step(foes)
    assert len(army.detached) == 3 and line.short


def test_hurt_ones_are_not_sent():
    line, army, foes = watch(stalkers(4))
    for u in army.units()[:2]:
        u.health, u.shield = 30, 0
    line.step(foes)
    assert set(army.detached) == {102, 103} and line.short


def test_nobody_else_cares_about_a_banshee_near_a_guarded_line():
    line, army, foes = watch(stalkers(4), [(U.BANSHEE, 20, 34), (U.CYCLONE, 75, 24)])
    assert [e.tag for e in line.step(foes)] == [301]
    assert line.prey == {300}
    line, army, foes = watch([], [(U.BANSHEE, 20, 34)])
    assert [e.tag for e in line.step(foes)] == [300] and not line.prey          # no Stalkers: the old rules


def test_the_pair_shoots_what_comes_near_and_follows_nobody():
    line, army, foes = watch(stalkers(2, x=20, y=24), [(U.BANSHEE, 20, 34), (U.REAPER, 26, 24), (U.BANSHEE, 20, 38), (U.CYCLONE, 32, 24)])
    line.step(foes)
    assert army.attacks == {100: {300, 301}, 101: {300, 301}}


def test_they_keep_away_from_a_banshee_nobody_can_see():
    line, army, foes = watch([(U.STALKER, 20, 24), (U.STALKER, 30, 24)], [(U.BANSHEE, 20, 30, False)])
    line.step(foes)
    near, far = army.units()
    assert near.moves == [Point2((1, 1))] and not far.moves and not army.attacks


def test_they_walk_to_the_middle_of_the_line():
    line, army, foes = watch(stalkers(2, x=20, y=10))
    line.step(foes)
    assert [u.moves for u in army.units()] == [[Point2((20, 24))]] * 2


def test_the_pairs_help_a_front_that_would_lose_except_where_a_banshee_is():
    line, army, foes = watch(stalkers(5), [(U.CYCLONE, 80 + i, 24) for i in range(3)])
    line.step(foes)
    assert not army.detached
    line, army, foes = watch(stalkers(5), [(U.BANSHEE, 20, 34), *((U.CYCLONE, 80 + i, 24) for i in range(3))])
    line.step(foes)
    assert [line.at(h) for h in line.lines()] == [2, 0]


# ---------------------------------------------------------------- the eyes --
def test_every_line_gets_an_observer_of_its_own():
    line, army, _ = watch(())
    eyes = Group([Ship(700, U.OBSERVER, 22, 20), Ship(701, U.OBSERVER, 40, 20), Ship(702, U.OBSERVER, 62, 24)])
    left = line.eyes(eyes)
    assert [o.tag for o in left] == [701]
    assert eyes[0].moves == [Point2((20, 24))] and eyes[2].moves == [Point2((60, 24))]


def test_a_single_one_is_left_to_the_old_rules():
    line, army, _ = watch(())
    eyes = Group([Ship(700, U.OBSERVER, 22, 20)])
    assert line.eyes(eyes) is eyes and not eyes[0].moves


def test_an_observer_stays_with_its_line():
    line, army, _ = watch(())
    eyes = Group([Ship(700, U.OBSERVER, 20, 24), Ship(701, U.OBSERVER, 60, 24)])
    line.eyes(eyes)
    eyes[0].position, eyes[1].position = Point2((42, 24)), Point2((40, 24))       # both have been drawn to the middle
    line.eyes(eyes)
    assert eyes[0].moves == [Point2((20, 24))] and eyes[1].moves == [Point2((60, 24))]


def test_two_lines_are_enough_reason_for_two_observers():
    assert config.LINE_EYES >= 2
