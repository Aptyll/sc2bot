"""Stepping out of storms and shots (bot/dodge.py)."""

import math
from types import SimpleNamespace as NS

import pytest
from sc2.ids.effect_id import EffectId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import config
from bot.dodge import BANELING, Danger, Dodge, has_time, run_from, way_out

STALKER = 0.625
OPEN = lambda *_: True      # noqa: E731


def clear(spot, dangers, size=STALKER):
    return all(math.hypot(spot[0] - d.x, spot[1] - d.y) > d.radius + size for d in dangers)


@pytest.mark.parametrize("x,y", [(10.0, 10.0), (10.5, 10.0), (11.4, 10.2)])
def test_leaves_a_storm_by_a_short_way(x, y):
    storm = Danger(10, 10, 1.5)
    spot = way_out(x, y, STALKER, [storm], OPEN)
    assert clear(spot, [storm])
    assert math.hypot(spot[0] - x, spot[1] - y) <= storm.depth(x, y, STALKER) + config.DODGE_MARGIN + 0.75


def test_does_not_walk_into_the_next_storm():
    storms = [Danger(10, 10, 1.5), Danger(13, 10, 1.5)]
    assert clear(way_out(11, 10, STALKER, storms, OPEN), storms)


def test_does_not_walk_through_a_cliff():
    storm = Danger(10, 10, 1.5)
    spot = way_out(10.8, 10, STALKER, [storm], lambda px, py: px < 11.5)      # the short way is blocked
    assert spot[0] < 11.5 and clear(spot, [storm])


def test_away_from_the_enemy_when_both_ways_are_as_short():
    storm = Danger(10, 10, 1.5)
    spot = way_out(10, 10, STALKER, [storm], OPEN, foes=[(16, 10)])
    assert spot[0] < 9


def test_no_way_out():
    assert way_out(10, 10, STALKER, [Danger(10, 10, 1.5)], lambda *_: False) is None


def test_depth_says_who_is_hit():
    storm = Danger(0, 0, 1.5)
    assert storm.depth(2.0, 0, STALKER) > 0          # its edge is still in there
    assert storm.depth(2.2, 0, STALKER) < 0


def test_fires_first_only_when_there_is_time():
    assert has_time(age=0.0, depth=0.5, speed=4.13)
    assert not has_time(age=1.0, depth=0.5, speed=4.13)
    assert not has_time(age=0.0, depth=8.0, speed=4.13)


class _Units(list):
    def __call__(self, kind):
        return _Units(u for u in self if u.type_id is kind)

    def closest_distance_to(self, unit):
        return min(u.position.distance_to(unit.position) for u in self)

    def closer_than(self, reach, unit):
        return _Units(u for u in self if u.position.distance_to(unit.position) < reach)


def _stalker(x, y, tag=1, cooldown=10):
    """Remembers where it was sent."""
    u = NS(tag=tag, type_id=U.STALKER, position=Point2((x, y)), radius=STALKER, is_ready=True, is_hallucination=False,
           is_flying=False, weapon_cooldown=cooldown, can_attack=True, can_be_attacked=True, real_speed=4.13, sent=[])
    u.move = u.sent.append
    u.target_in_range = lambda e: u.position.distance_to(e.position) < 7
    return u


def _game(units, effects=(), enemies=(), casting=None, halls=()):
    bot = NS(time=100.0, time_formatted="01:40", units=_Units(units), enemy_units=_Units(enemies),
             townhalls=_Units(NS(position=Point2(p)) for p in halls),
             state=NS(effects=list(effects), upgrades=set()), templar=NS(_cast_until=casting or {}, _merging={}),
             army=NS(blink_ready=lambda u: True, _blink_ready={}), in_map_bounds=lambda _: True, in_pathing_grid=lambda _: True)
    return Dodge(bot)


def _effect(kind, x, y, radius=0.0, mine=False):
    return NS(id=kind, positions={Point2((x, y))}, radius=radius, is_mine=mine)


def test_only_the_units_in_the_storm_move():
    inside, outside = _stalker(10.5, 10), _stalker(14, 10, tag=2)
    _game([inside, outside], [_effect(EffectId.PSISTORMPERSISTENT, 10, 10, 1.5)]).step()
    assert len(inside.sent) == 1 and inside.sent[0].distance_to(Point2((10, 10))) > 1.5 + STALKER
    assert not outside.sent


def test_our_own_storm_burns_too_but_our_own_ravager_shot_is_no_reason_to_run():
    u = _stalker(10, 10)
    _game([u], [_effect(EffectId.PSISTORMPERSISTENT, 10, 10, 1.5, mine=True)]).step()
    assert len(u.sent) == 1
    u = _stalker(10, 10)
    _game([u], [_effect(EffectId.RAVAGERCORROSIVEBILECP, 10, 10, 0.5, mine=True)]).step()
    assert not u.sent


def test_a_loaded_stalker_fires_before_it_leaves_a_fresh_ravager_spot():
    enemy, spot = _stalker(14, 10, tag=9), _effect(EffectId.RAVAGERCORROSIVEBILECP, 10, 10, 0.5)
    loaded, reloading = _stalker(10.5, 10, cooldown=0), _stalker(10.5, 10, tag=2)
    dodge = _game([loaded, reloading], [spot], [enemy])
    dodge.step()
    assert not loaded.sent and len(reloading.sent) == 1
    dodge.bot.time += config.BILE_SECONDS - 0.3
    dodge.step()
    assert len(loaded.sent) == 1


def test_a_templar_that_casts_is_left_alone():
    u = _stalker(10, 10)
    _game([u], [_effect(EffectId.PSISTORMPERSISTENT, 10, 10, 1.5)], casting={u.tag: 100.4}).step()
    assert not u.sent


def test_runs_from_a_disruptor_shot():
    ball = NS(type_id=U.DISRUPTORPHASED, position=Point2((8, 10)), can_attack=False)
    near, far = _stalker(10, 10), _stalker(16, 10, tag=2)
    _game([near, far], enemies=[ball]).step()
    assert near.sent and near.sent[0].x > 12 and not far.sent


def test_switched_off(monkeypatch):
    monkeypatch.setattr(config, "DODGE", False)
    u = _stalker(10, 10)
    _game([u], [_effect(EffectId.PSISTORMPERSISTENT, 10, 10, 1.5)]).step()
    assert not u.sent


def _probe(x, y, tag):
    u = _stalker(x, y, tag)
    u.type_id, u.radius = U.PROBE, 0.375
    return u


def test_probes_run_from_banelings_and_the_army_does_not():
    ball = NS(type_id=U.BANELING, position=Point2((8, 10)), can_attack=True)
    near, far, stalker = _probe(11, 10, 1), _probe(20, 10, 2), _stalker(11, 11, 3)
    _game([near, far, stalker], enemies=[ball], halls=[(14, 10)]).step()
    assert near.sent and near.sent[0].x > 13
    assert not far.sent and not stalker.sent


def test_banelings_far_from_our_bases_are_the_army_s_business():
    ball = NS(type_id=U.BANELING, position=Point2((8, 10)), can_attack=True)
    scout = _probe(11, 10, 1)
    _game([scout], enemies=[ball], halls=[(60, 10)]).step()
    assert not scout.sent


def test_runs_between_two_banelings_not_past_one():
    left, right = Danger(6, 10, 2.2, BANELING), Danger(14, 10, 2.2, BANELING)
    x, y = run_from(10, 10, [left, right], OPEN)
    assert abs(y - 10) > 2.5 and abs(x - 10) < 1.5
    x, y = run_from(10, 10, [left, right], lambda px, py: py <= 10.5)        # minerals above: the other way
    assert y < 7.5
    assert run_from(10, 10, [left], lambda *_: False) is None
