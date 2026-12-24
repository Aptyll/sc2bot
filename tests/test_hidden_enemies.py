"""Enemies we can see but not shoot, because nothing near detects them (no game needed)."""

from types import SimpleNamespace

import pytest

from sc2.ids.effect_id import EffectId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.units import Units

from bot import config
from bot.army import Army
from bot.engage import Engage
from bot.scouting import Scouting
from bot.strike import Strike


class Thing:
    """Just enough of a unit. Hidden ones report no health and read as harmless, like in the game."""

    def __init__(self, type_id, x, y=20.0, hidden=False, dps=20.0):
        self.type_id, self.position, self.hidden, self.ground_dps, self.air_dps = type_id, Point2((x, y)), hidden, dps, 0.0
        self.tag = id(self)
        self.can_be_attacked = not hidden
        self.health, self.shield, self.health_max, self.shield_max = (0, 0, 0, 0) if hidden else (80, 80, 80, 80)
        self.ground_range, self.radius, self.is_flying = 0.1 if type_id is U.DARKTEMPLAR else 6.0, 0.5, False
        self.attack_upgrade_level = self.armor_upgrade_level = 0
        self.moved_to = None

    def distance_to(self, other):
        return self.position.distance_to(getattr(other, "position", other))

    def calculate_damage_vs_target(self, target):
        return (0, 0, 0) if self.hidden else (self.ground_dps, 1.0, self.ground_range)

    def move(self, where):
        self.moved_to = where


class Seen(list):
    def closer_than(self, distance, what):
        return [e for e in self if e.distance_to(what) < distance]


def army_with(enemies=(), observers=(), effects=()):
    bot = SimpleNamespace(
        time=600.0, in_map_bounds=lambda p: True, in_pathing_grid=lambda p: True,
        state=SimpleNamespace(effects=effects, game_loop=13440,
                              score=SimpleNamespace(killed_minerals_army=0, killed_vespene_army=0)),
        calculate_unit_value=lambda kind: SimpleNamespace(minerals=125, vespene=50))
    bot.units = lambda kinds: list(observers)
    bot.enemy_structures = Units([], bot)
    army = Army(bot)
    army.enemy_fighters = lambda: Units(enemies, bot)
    return army


def test_a_hidden_unit_is_dangerous_and_the_zero_is_not_remembered():
    dt, stalker, army = Thing(U.DARKTEMPLAR, 0, hidden=True, dps=37), Thing(U.STALKER, 1), army_with()
    assert army._dps(dt, stalker) == 37
    dt.hidden = False
    dt.can_be_attacked = True
    assert army._dps(dt, stalker) == 37


def test_units_walk_away_from_what_they_cannot_shoot():
    dt = Thing(U.DARKTEMPLAR, 20, hidden=True)
    army = army_with([dt])
    close, far = Thing(U.STALKER, 21), Thing(U.STALKER, 28)
    assert army._keep_away(close, [dt], Seen())
    assert close.moved_to.distance_to(dt) > 4
    assert not army._keep_away(far, [dt], Seen())


def test_they_fight_on_when_most_of_the_damage_comes_from_units_they_see():
    dt, seen = Thing(U.DARKTEMPLAR, 20, hidden=True), [Thing(U.STALKER, 25) for _ in range(5)]
    army = army_with([dt, *seen])
    assert not army._keep_away(Thing(U.STALKER, 21), [dt], Seen(seen))


def strike_group(n):
    return [Thing(U.STALKER, 50 + i % 5, 20 + i // 5) for i in range(n)]


def test_a_strike_leaves_hidden_enemies_alone_unless_an_observer_is_there():
    body, templar = strike_group(12), [Thing(U.DARKTEMPLAR, 55, hidden=True, dps=37) for _ in range(2)]
    middle = Point2((52, 21))
    assert "hidden" in Strike(army_with(templar))._blind(body, middle)
    assert Strike(army_with(templar, observers=[Thing(U.OBSERVER, 53)]))._blind(body, middle) is None


def test_a_big_strike_does_not_run_from_one_hidden_unit():
    one = [Thing(U.DARKTEMPLAR, 55, hidden=True, dps=37)]
    assert Strike(army_with(one))._blind(strike_group(27), Point2((52, 21))) is None


def test_spines_give_burrowed_lurkers_away():
    spines = [SimpleNamespace(id=EffectId.LURKERMP, positions={Point2((52, 20))}) for _ in range(2)]
    assert "hidden" in Strike(army_with(effects=spines))._blind(strike_group(14), Point2((52, 21)))


def test_in_a_fight_the_judge_decides_about_the_hidden_ones():
    spines = [SimpleNamespace(id=EffectId.LURKERMP, positions={Point2((52, 20))}) for _ in range(2)]
    strike, group, middle = Strike(army_with(effects=spines)), strike_group(14), Point2((52, 21))
    assert "LURKER" in strike._blind(group, middle)
    assert strike._blind(group, middle, judged=True) is None


def test_a_base_that_falls_in_seconds_is_worth_the_shots():
    mine = [Thing(U.WIDOWMINEBURROWED, 55, hidden=True)]
    strike, group, middle = Strike(army_with(mine)), strike_group(12), Point2((52, 21))
    assert "WIDOWMINEBURROWED" in strike._blind(group, middle)      # 20 seconds beside it for nothing
    hall = Thing(U.HATCHERY, 54)
    hall.health = 1500
    strike.bot.enemy_structures, strike.target = Units([hall], strike.bot), hall.position
    assert strike._seconds_left(group, middle) < 8
    assert strike._blind(group, middle) is None
    assert strike._seconds_left(group, Point2((52, 80))) > 15       # still has to walk there


def test_losing_units_to_nothing_we_can_see_ends_a_strike():
    strike = Strike(army_with())
    strike._start_value, strike._fell = 14 * 175.0, [(598.0, 175.0), (599.0, 175.0), (599.5, 175.0)]
    assert "can't see" in strike._blind(strike_group(11), Point2((52, 21)))
    strike._fell = [(590.0, 175.0)] * 3     # long ago
    assert strike._blind(strike_group(11), Point2((52, 21))) is None


def test_who_killed_as_much_as_it_lost_goes_on():
    strike, group, middle = Strike(army_with([Thing(U.MARINE, 55)])), strike_group(11), Point2((52, 21))
    strike._start_value = 14 * 175.0
    assert strike._blind(group, middle) is None
    strike.bot.time += 4
    strike._fell = [(strike.bot.time - 1, 175.0)] * 3
    strike.bot.state.score.killed_minerals_army = 900       # most of those who shot at us are dead
    assert strike._blind(group, middle) is None
    strike.bot.time += 7                                    # that is over, and now others die
    strike._fell = [(strike.bot.time - 1, 175.0)] * 3
    assert "can't see" in strike._blind(group, middle)


@pytest.mark.parametrize("killed, stays", [(300, True), (100, False)])
def test_who_lost_a_bit_more_than_it_killed_at_the_end_of_a_fight_goes_on(killed, stays):
    strike, group, middle = Strike(army_with([Thing(U.MARINE, 55)])), strike_group(11), Point2((52, 21))
    strike._start_value = 14 * 175.0
    assert strike._blind(group, middle) is None
    strike.bot.time += 4
    strike._fell = [(strike.bot.time - 1, 175.0)] * 3       # 525, and one enemy worth 175 is still here
    strike.bot.state.score.killed_minerals_army = killed
    assert (strike._blind(group, middle) is None) == stays


def fortress(x):
    fort = Thing(U.PLANETARYFORTRESS, x)
    fort.radius, fort.is_ready, fort.health, fort.health_max, fort.shield, fort.shield_max = 2.75, True, 1500, 1500, 0, 0
    return fort


def test_a_fortress_in_front_of_a_long_column_is_something_we_see():
    column = [Thing(U.STALKER, 40 + i) for i in range(14)]      # its middle is 16 away, its head 9
    strike = Strike(army_with())
    strike._start_value, strike._fell = 14 * 175.0, [(598.0, 175.0), (599.0, 175.0), (599.5, 175.0)]
    strike.bot.enemy_structures = Units([fortress(62)], strike.bot)
    assert strike._blind(column, Point2((46, 20))) is None


def test_the_crew_of_a_fortress_dies_first_and_the_front_row_makes_room():
    fort, scv, marine = fortress(60), Thing(U.SCV, 56.9), Thing(U.MARINE, 57)
    army = army_with()
    army.bot.enemy_structures = Units([fort], army.bot)
    army._stalker_target = lambda u, near: near[0]
    stalker = Thing(U.STALKER, 52)
    stalker.weapon_cooldown, stalker.target_in_range = 0, lambda e: stalker.distance_to(e) - stalker.radius - e.radius <= 6
    orders = []
    stalker.attack, stalker.move = lambda what: orders.append(("attack", what)), lambda where: orders.append(("move", where))
    near = lambda *units: Units(units, army.bot)
    assert not army._storm(stalker, near(marine, scv), close_in=True)       # soldiers first: that is the usual fight
    assert army._storm(stalker, near(scv), close_in=True) and orders.pop() == ("attack", scv)
    assert army._storm(stalker, near(), close_in=True) and orders.pop() == ("attack", fort)
    stalker.weapon_cooldown = 20
    assert army._storm(stalker, near(scv), close_in=True) and orders.pop() == ("move", fort.position)
    assert army._storm(stalker, near(scv), close_in=False) and orders.pop() == ("attack", fort)
    stalker.ground_range = 0.1      # as a zealot: walks up to the crew
    assert army._storm(stalker, near(scv), close_in=True) and orders.pop() == ("attack", scv)
    stalker.position = Point2((40, 20))
    assert not army._storm(stalker, near(), close_in=True)      # too far away to matter


def test_an_immortal_makes_room_while_it_reloads_only_when_we_go_in():
    army = army_with()
    army.bot._distance_units_to_pos = lambda units, p: [u.distance_to(p) for u in units]
    army._stalker_target = lambda u, near: near[0]
    immortal, stalker = Thing(U.IMMORTAL, 52), Thing(U.STALKER, 58.5)
    stalker.is_armored = True
    immortal.weapon_cooldown, immortal.target_in_range = 20, lambda e: immortal.distance_to(e) - immortal.radius - e.radius <= 6
    orders = []
    immortal.attack, immortal.move = lambda what: orders.append(("attack", what)), lambda where: orders.append(("move", where))

    def order(close_in: bool) -> tuple:
        army._robo_unit(immortal, Units([stalker], army.bot), Point2((90, 20)), close_in=close_in)
        return orders.pop()

    assert order(True) == ("move", stalker.position)
    assert order(False) == ("attack", stalker)      # an even fight: it holds its place
    immortal.weapon_cooldown = 0
    assert order(True) == ("attack", stalker)       # loaded: the shot comes first
    immortal.weapon_cooldown, immortal.position = 20, Point2((58.5 - config.CLOSE_IN_GAP - 0.9, 20))
    assert order(True) == ("attack", stalker)       # close enough


def test_the_margin_keeps_us_out_of_a_banshees_range():
    banshee = Thing(U.BANSHEE, 20, hidden=True)
    army = army_with([banshee])
    assert army._keep_away(Thing(U.STALKER, 20 + 6 + 1 + config.HIDDEN_MARGIN - 0.1), [banshee], Seen())


def tank_in_the_dark():
    """Shoots at us from ground we can't see: the game reveals it, python-sc2 calls it a snapshot."""
    return SimpleNamespace(tag=7, type_id=U.SIEGETANKSIEGED, position=Point2((60, 20)), is_snapshot=True,
                           is_hallucination=False, can_attack=True, is_structure=False, is_flying=False)


def test_a_tank_that_shoots_from_the_dark_is_an_enemy():
    bot = SimpleNamespace(time=600.0, state=SimpleNamespace(game_loop=0))
    bot.enemy_units = Units([tank_in_the_dark()], bot)
    assert Army(bot).enemy_fighters().amount == 1


def test_scouting_remembers_it():
    base = SimpleNamespace(closest_distance_to=lambda p: p.distance_to(Point2((45, 20))))
    scouting = Scouting(SimpleNamespace(time=600.0, enemy_units=[tank_in_the_dark()], townhalls=base))
    scouting._value = lambda kind: 275.0
    scouting._remember_units()
    assert [s.type_id for s in scouting.siege_threats()] == [U.SIEGETANKSIEGED]


def test_no_blink_to_ground_we_cannot_see():
    seen = [False]
    army = SimpleNamespace(bot=SimpleNamespace(in_pathing_grid=lambda p: True, is_visible=lambda p: seen[0]))
    stalker, tank = Thing(U.STALKER, 50), tank_in_the_dark()
    assert Engage(army).dive_spot(stalker, tank) is None
    seen[0] = True
    assert Engage(army).dive_spot(stalker, tank).distance_to(tank.position) < 2
