"""Stepping out of storms and shots (bot/dodge.py)."""

import math
from types import SimpleNamespace as NS

import pytest
from sc2.ids.effect_id import EffectId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import config
from bot.dodge import Danger, Dodge, has_time, way_out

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

    def closer_than(self, reach, unit):
        return _Units(u for u in self if u.position.distance_to(unit.position) < reach)


def _stalker(x, y, tag=1, cooldown=10):
    """Remembers where it was sent."""
    u = NS(tag=tag, type_id=U.STALKER, position=Point2((x, y)), radius=STALKER, is_ready=True, is_hallucination=False,
           is_flying=False, weapon_cooldown=cooldown, can_attack=True, can_be_attacked=True, real_speed=4.13, sent=[])
    u.move = u.sent.append
    u.target_in_range = lambda e: u.position.distance_to(e.position) < 7
    return u


def _game(units, effects=(), enemies=(), casting=None):
    bot = NS(time=100.0, time_formatted="01:40", units=_Units(units), enemy_units=_Units(enemies),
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
