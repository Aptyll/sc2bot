"""Which enemy do our stalkers shoot? (no game needed)"""

from types import SimpleNamespace

from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.units import Units

from bot import config
from bot.army import Army
from bot.shots import loaded
from tests.stand_ins import NO_DROPS

# type -> (our stalker's damage per shot, its damage per shot against a stalker, seconds between its shots)
ENEMIES = {U.MARINE: (13, 5, 0.61), U.ZEALOT: (12, 14, 0.86), U.IMMORTAL: (17, 49, 1.04), U.MEDIVAC: (17, 0, 0)}


def enemy(tag, type_id, hp):
    return SimpleNamespace(tag=tag, type_id=type_id, health=hp, shield=0, position=Point2((5, 0)),
                           attack_upgrade_level=0, armor_upgrade_level=0, has_buff=lambda buff: False,
                           calculate_damage_vs_target=lambda ours: (*ENEMIES[type_id][1:], 5))


def stalker(tag, cooldown=0.0):
    """cooldown: game loops until its weapon is ready."""
    return SimpleNamespace(tag=tag, type_id=U.STALKER, attack_upgrade_level=0, armor_upgrade_level=0, weapon_cooldown=cooldown,
                           distance_to=lambda e: 5.0,
                           calculate_damage_vs_target=lambda e: (ENEMIES[e.type_id][0], 1.34, 6))


class Fight:
    def __init__(self, *enemies):
        self.bot = SimpleNamespace(time=100.0)
        self.army = Army(self.bot)
        self.enemies = Units(enemies, self.bot)

    def shoot(self, tag, cooldown=0.0):
        return self.army._stalker_target(stalker(tag, cooldown), self.enemies).tag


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


def test_the_next_target_comes_a_little_early_and_stays():
    """The order needs two loops to arrive, and the unit has to turn around."""
    assert loaded(stalker(100, config.SHOT_LEAD)) and not loaded(stalker(100, config.SHOT_LEAD + 1))
    fight = Fight(enemy(0, U.MARINE, 45), enemy(1, U.MARINE, 45))
    first = fight.shoot(100, cooldown=config.SHOT_LEAD)
    fight.enemies[1 - first].health = 5
    fight.bot.time += config.STALKER_AIM_SECONDS + 0.5 * config.SHOT_LEAD / 22.4
    assert fight.shoot(100) == first              # the shot is not out yet


def test_the_dangerous_unit_goes_before_the_weak_one():
    assert Fight(enemy(0, U.ZEALOT, 150), enemy(1, U.IMMORTAL, 300)).shoot(100) == 1


def test_a_nearly_dead_unit_goes_first():
    assert Fight(enemy(0, U.ZEALOT, 12), enemy(1, U.IMMORTAL, 300)).shoot(100) == 0


def test_a_loaded_medivac_goes_before_those_who_are_out():
    fight = Fight(enemy(0, U.MARINE, 45), enemy(1, U.MEDIVAC, 150))
    fight.army.drops = SimpleNamespace(menace=lambda e: 95.0)
    assert fight.shoot(100) == 1
    fight = Fight(enemy(0, U.MARINE, 45), enemy(1, U.MEDIVAC, 150))
    fight.army.drops = SimpleNamespace(menace=lambda e: 0.0)          # nobody is inside any more
    assert fight.shoot(100) == 0


def order_near(*enemies, cooldown=0.0, ground=lambda p: True):
    """What a stalker at (0, 0) is told to do about (type, distance) enemies. None: this rule has nothing to say."""
    fight, given = Fight(), []
    near = Units([SimpleNamespace(tag=n, type_id=t, position=Point2((d, 0)), radius=1.0) for n, (t, d) in enumerate(enemies)], fight.bot)
    fight.bot.in_map_bounds, fight.bot.in_pathing_grid, fight.bot.get_terrain_z_height = lambda p: True, ground, lambda p: 10.0
    u = SimpleNamespace(tag=100, radius=0.6, air_range=6.0, position=Point2((0, 0)), weapon_cooldown=cooldown,
                        distance_to=lambda e: e.position.x, attack=lambda e: given.append(("attack", e.type_id)),
                        move=lambda p: given.append(("move", p.x)))
    fight.army._stalker_target = lambda u, in_range: in_range[0]
    fight.army._at_the_maker(u, near, near.filter(lambda e: e.position.x < 7.6))
    return given[0] if given else None


def test_nobody_follows_a_medivac_over_a_cliff():
    """It flies on along the edge of the main. They go where it wants to land, and shoot when they can."""
    flies, marine, orders = enemy(10, U.MEDIVAC, 150), enemy(11, U.MARINE, 45), []
    fight = Fight(flies)
    fight.army.drops = NO_DROPS
    fight.bot.enemy_units, fight.bot._distance_units_to_pos = Units([flies], fight.bot), lambda units, u: [5.0 for _ in units]
    u = SimpleNamespace(**vars(stalker(100)), shield=80, shield_max=80, health=80, health_max=80, is_flying=False, ground_range=6,
                        target_in_range=lambda e: e in reach, attack=orders.append, move=orders.append)
    go = lambda *near: fight.army._stalker(u, Units(near, fight.bot), Point2((50, 50)), Point2((9, 9)), False, close_in=True)
    reach = []
    go(flies)
    assert orders.pop() == Point2((50, 50))
    go(flies, marine)
    assert orders.pop() == marine.position
    reach = [flies]
    go(flies, marine)
    assert orders.pop() is flies


def test_stalkers_go_for_the_carrier_not_for_its_interceptors():
    assert order_near((U.INTERCEPTOR, 2), (U.CARRIER, 11)) == ("attack", U.CARRIER)            # walks until it can shoot it
    assert order_near((U.INTERCEPTOR, 2), (U.CARRIER, 7)) == ("attack", U.CARRIER)
    assert order_near((U.INTERCEPTOR, 2), (U.CARRIER, 7), cooldown=20) == ("move", 7)          # room for those behind
    assert order_near((U.BROODLING, 1), (U.BROODLORD, 3), cooldown=20) == ("attack", U.BROODLORD)


def test_nobody_runs_around_a_cliff_for_a_ship():
    assert order_near((U.INTERCEPTOR, 2), (U.CARRIER, 11), ground=lambda p: p.x < 3) is None
    assert order_near((U.INTERCEPTOR, 2), (U.CARRIER, 11), ground=lambda p: p.x > 5) == ("attack", U.CARRIER)


def test_they_walk_past_the_zealots_in_front_of_it():
    assert order_near((U.INTERCEPTOR, 2), (U.ZEALOT, 4), (U.CARRIER, 11)) == ("attack", U.CARRIER)
    assert order_near((U.INTERCEPTOR, 2)) is None                                              # no carrier in sight


def shield_wanted(*enemies):
    """Does a sentry at (0, 0) beside four stalkers cast Guardian Shield against (type, range, distance) enemies?"""
    fight = Fight()

    def unit(tag, type_id, x, reach=6.0):
        at = Point2((x, 0))
        return SimpleNamespace(tag=tag, type_id=type_id, position=at, position_tuple=(x, 0), radius=0.5, ground_range=reach, air_range=0.0,
                               has_buff=lambda buff: False, distance_to=lambda e: at.distance_to(getattr(e, "position", e)))

    sentry = unit(0, U.SENTRY, 0.0, 5.0)
    group = [unit(n, U.STALKER, float(n) / 2) for n in range(1, 5)]
    fight.bot._distance_units_to_pos = lambda units, p: [u.position.distance_to(p) for u in units]
    fight.bot._distance_squared_unit_to_unit = lambda a, b: a.position.distance_to(b.position) ** 2
    near = Units([unit(100 + n, t, d, r) for n, (t, r, d) in enumerate(enemies)], fight.bot)
    return fight.army._wants_shield(sentry, Units([sentry, *group], fight.bot), Units(group, fight.bot), near)


def test_a_guardian_shield_against_interceptors():
    """Their range reads 2.0, like a zealot that is not quite there, and a Carrier's reads 0."""
    assert shield_wanted(*[(U.STALKER, 6.0, 9.0)] * 3)
    assert not shield_wanted(*[(U.ZEALOT, 0.1, 4.0)] * 3)
    assert shield_wanted((U.CARRIER, 0.0, 9.0), *[(U.INTERCEPTOR, 2.0, 4.0)] * 4)
    assert not shield_wanted(*[(U.INTERCEPTOR, 2.0, 4.0)] * 2)


def test_a_stalker_that_is_still_warping_in_is_not_harmless_for_the_rest_of_the_game():
    """python-sc2 says 0 damage for whoever isn't finished. The first one to look decided for all until the next upgrade."""
    def ours(ready):
        u = stalker(100)
        u.is_ready, u.can_be_attacked, u.ground_dps = ready, True, 9.7
        if not ready:
            u.calculate_damage_vs_target = lambda e: (0, 0, 0)
        return u

    marine, army = enemy(0, U.MARINE, 45), Army(SimpleNamespace(time=100.0))
    marine.is_flying = False
    assert army._dps(ours(False), marine) > 5             # it counts as one of us all the same
    assert army._shot(ours(False), marine) == 0
    assert army._dps(ours(True), marine) == 13 / 1.34
    assert army._shot(ours(True), marine) == 13
