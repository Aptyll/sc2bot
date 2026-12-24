"""Enemies we can see but not shoot, because nothing near detects them (no game needed)."""

from types import SimpleNamespace

from sc2.ids.effect_id import EffectId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.units import Units

from bot import config
from bot.army import Army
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
        time=600.0, in_map_bounds=lambda p: True, in_pathing_grid=lambda p: True, state=SimpleNamespace(effects=effects),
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


def test_losing_units_to_nothing_we_can_see_ends_a_strike():
    strike = Strike(army_with())
    strike._start_value, strike._fell = 14 * 175.0, [(598.0, 175.0), (599.0, 175.0), (599.5, 175.0)]
    assert "can't see" in strike._blind(strike_group(11), Point2((52, 21)))
    strike._fell = [(590.0, 175.0)] * 3     # long ago
    assert strike._blind(strike_group(11), Point2((52, 21))) is None


def test_the_margin_keeps_us_out_of_a_banshees_range():
    banshee = Thing(U.BANSHEE, 20, hidden=True)
    army = army_with([banshee])
    assert army._keep_away(Thing(U.STALKER, 20 + 6 + 1 + config.HIDDEN_MARGIN - 0.1), [banshee], Seen())
