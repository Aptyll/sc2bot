"""Which enemy do our stalkers shoot? (no game needed)"""

from types import SimpleNamespace

from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.units import Units

from bot.army import Army

# type -> (our stalker's damage per shot, its damage per shot against a stalker, seconds between its shots)
ENEMIES = {U.MARINE: (13, 5, 0.61), U.ZEALOT: (12, 14, 0.86), U.IMMORTAL: (17, 49, 1.04)}


def enemy(tag, type_id, hp):
    return SimpleNamespace(tag=tag, type_id=type_id, health=hp, shield=0, position=Point2((5, 0)),
                           attack_upgrade_level=0, armor_upgrade_level=0, has_buff=lambda buff: False,
                           calculate_damage_vs_target=lambda ours: (*ENEMIES[type_id][1:], 5))


def stalker(tag):
    return SimpleNamespace(tag=tag, type_id=U.STALKER, attack_upgrade_level=0, armor_upgrade_level=0,
                           distance_to=lambda e: 5.0,
                           calculate_damage_vs_target=lambda e: (ENEMIES[e.type_id][0], 1.34, 6))


class Fight:
    def __init__(self, *enemies):
        self.bot = SimpleNamespace(time=100.0)
        self.army = Army(self.bot)
        self.enemies = Units(enemies, self.bot)

    def shoot(self, tag):
        return self.army._stalker_target(stalker(tag), self.enemies).tag


def test_no_more_shots_at_one_marine_than_it_takes():
    fight = Fight(*(enemy(n, U.MARINE, 45) for n in range(3)))
    shots = [fight.shoot(100 + n) for n in range(12)]
    assert sorted(shots.count(n) for n in range(3)) == [4, 4, 4]


def test_shots_count_until_they_land():
    fight = Fight(enemy(0, U.MARINE, 13), enemy(1, U.MARINE, 45))
    assert fight.shoot(100) == 0
    fight.bot.time += 0.45            # the shot is still in the air
    assert fight.shoot(101) == 1
    fight.bot.time += 2.0             # it missed: the marine still stands there
    assert fight.shoot(102) == 0


def test_a_unit_keeps_its_target_while_the_shot_winds_up():
    fight = Fight(enemy(0, U.MARINE, 45), enemy(1, U.MARINE, 45))
    first = fight.shoot(100)
    fight.enemies[1 - first].health = 5
    fight.bot.time += 0.2
    assert fight.shoot(100) == first


def test_the_dangerous_unit_goes_before_the_weak_one():
    assert Fight(enemy(0, U.ZEALOT, 150), enemy(1, U.IMMORTAL, 300)).shoot(100) == 1


def test_a_nearly_dead_unit_goes_first():
    assert Fight(enemy(0, U.ZEALOT, 12), enemy(1, U.IMMORTAL, 300)).shoot(100) == 0
