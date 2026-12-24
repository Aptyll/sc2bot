"""Who is in the grip of a Cyclone walks away from it (bot/lockon.py)."""

from types import SimpleNamespace

from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot.lockon import walks_away, way_out

HOME = Point2((0, 0))


class Ours:
    radius = 0.6

    def __init__(self, x, kind=U.STALKER, held=True, cooldown=20):
        self.position, self.type_id, self.held, self.weapon_cooldown, self.order = Point2((x, 0)), kind, held, cooldown, None

    def has_buff(self, _):
        return self.held

    def target_in_range(self, e):
        return abs(e.position.x - self.position.x) <= 7

    def move(self, spot):
        self.order = round(spot.x), round(spot.y)

    def attack(self, e):
        self.order = e


class Seen(list):
    def closer_than(self, distance, u):
        return Seen(e for e in self if e.position.distance_to(u.position) < distance)

    def of_type(self, kind):
        return Seen(e for e in self if e.type_id == kind)

    def filter(self, keep):
        return Seen(e for e in self if keep(e))


def order(u, *cyclones):
    enemies = Seen(SimpleNamespace(type_id=U.CYCLONE, position=Point2((x, 0)), health=120) for x in cyclones)
    bot = SimpleNamespace(start_location=HOME, in_pathing_grid=lambda p: True, scouting=SimpleNamespace(enemy_main_guess=Point2((90, 0))))
    return walks_away(bot, u, enemies) and u.order


def test_who_is_locked_on_goes_home_until_it_is_free():
    assert order(Ours(40), 48) == (0, 0)
    assert order(Ours(40)) == (0, 0)                                    # it stands in the fog
    assert not order(Ours(40, held=False), 48)
    assert not order(Ours(40, kind=U.IMMORTAL), 48)                     # too slow to get away


def test_a_stalker_with_blink_blinks_out_of_it():
    done = []
    u = type("Blinks", (Ours,), {"__call__": lambda self, ability, spot: done.append((ability, round(spot.x)))})(40)
    army = SimpleNamespace(blink_ready=lambda u: u.tag not in army._blink_ready, _blink_ready={})
    bot = SimpleNamespace(start_location=HOME, in_pathing_grid=lambda p: True, army=army, time=600.0)
    u.tag = 7
    enemies = Seen([SimpleNamespace(type_id=U.CYCLONE, position=Point2((48, 0)), health=120)])
    assert walks_away(bot, u, enemies, blink=True) and done == [(AbilityId.EFFECT_BLINK_STALKER, 32)]
    assert walks_away(bot, u, enemies, blink=True) and u.order == (0, 0) and len(done) == 1     # then on foot


def test_not_towards_the_cyclones_and_with_a_last_shot():
    assert way_out(Point2((40, 0)), [Point2((32, 0))], HOME) == Point2((46, 0))
    assert order(Ours(40), 32) == (46, 0)                               # it stands between us and our base
    assert order(Ours(40, cooldown=0), 46).type_id is U.CYCLONE         # loaded, and in range
