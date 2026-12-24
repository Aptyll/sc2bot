"""Loaded transports on their way into our bases: which ones count, what they still carry, and who reacts to them."""

import math
from types import SimpleNamespace as NS

import pytest
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.units import Units

from bot import config
from bot.answer import Answer
from bot.drops import Drops, closest_pass, lands_at

VALUE = {U.MEDIVAC: 200.0, U.WARPPRISM: 250.0, U.MARINE: 50.0, U.MARAUDER: 125.0, U.STALKER: 175.0, U.ZEALOT: 100.0}
MAIN, NATURAL = Point2((20, 20)), Point2((60, 20))
LINE = Point2((20, 16))            # the middle of the main's minerals


# -------------------------------------------------------------------- pure --
def test_how_close_it_passes():
    assert closest_pass((0, 0), (5, 0), (10, 3), 4) == 3                       # flies past
    assert closest_pass((0, 0), (5, 0), (30, 0), 4) == 10                      # not there yet
    assert closest_pass((0, 0), (-5, 0), (10, 0), 4) == 10                     # on its way out
    assert closest_pass((0, 0), (0, 0), (3, 4), 4) == 5


@pytest.mark.parametrize("at, speed, lands", [
    ((30, 16), (-3.5, 0), True),           # on its way in, two seconds away
    ((36, 16), (-3.5, 0), False),          # further out: the probes can still mine
    ((36, 16), (-5.9, 0), True),           # the same with its boost
    ((21, 16), (0, 0), True),              # it hangs over the minerals
    ((24, 16), (3.5, 0), False),           # it leaves
    ((30, 5), (-3.5, 0), False),           # it flies past
])
def test_the_probes_go_when_it_is_nearly_there(at, speed, lands):
    assert lands_at(at, speed, LINE) is lands


# ------------------------------------------------------------ who is a drop --
class Thing:
    def __init__(self, tag, type_id, x, y):
        self.tag, self.type_id, self.position = tag, type_id, Point2((x, y))
        self.is_flying = type_id in (U.MEDIVAC, U.WARPPRISM)
        self.is_hallucination = False
        self.can_attack_air, self.can_attack_ground = type_id is U.STALKER, not self.is_flying
        self._proto, self.position_tuple = NS(pos=self.position), (x, y)

    def distance_to(self, other):
        return self.position.distance_to(getattr(other, "position", other))


class Things(list):
    @property
    def ready(self):
        return self

    def of_type(self, kinds):
        return Things(t for t in self if t.type_id in kinds)

    def closest_distance_to(self, where):
        return min(t.distance_to(where) for t in self)


class Sky:
    """Main at (20, 20), natural at (60, 20), their transports, and whoever is on the ground."""

    def __init__(self, *transports, ground=()):
        halls = Things([Thing(1, U.NEXUS, *MAIN), Thing(2, U.NEXUS, *NATURAL)])
        self.bot = NS(time=600.0, time_formatted="10:00", state=NS(game_loop=0), structures=halls, townhalls=halls,
                      buried=NS(spots={}), _distance_units_to_pos=lambda units, p: [u.distance_to(p) for u in units])
        self.army = NS(bot=self.bot, _seen={}, value=lambda units: sum(VALUE[u.type_id] for u in units), sent=[],
                       airwatch=NS(line=lambda h: h.position.offset((0, -4)), mined=lambda h: True, prey=frozenset()),
                       posts=NS(behind=lambda group: 0.0), stay=lambda *a, **k: None)
        self.army._micro = lambda team, target, rally, name: self.army.sent.append((len(team), target))
        self.army.drops = self.drops = Drops(self.army)
        self.transports, self.ground = list(transports), list(ground)
        self.look()

    def look(self, seconds=0.1):
        """The next look at them, so much later."""
        self.bot.time += seconds
        self.bot.state.game_loop += 1
        self.bot.enemy_units = Things([*self.transports, *self.ground])
        self.army._seen.update({u.tag: (u, self.bot.time) for u in self.ground})
        return self.drops.coming()

    def fly(self, dx, dy, seconds):
        for _ in range(round(seconds * 10)):
            for t in self.transports:
                t.position = t.position.offset((dx / 10, dy / 10))
            self.look()
        return self.drops


def medivac(tag=7, x=30.0, y=5.0):
    return Thing(tag, U.MEDIVAC, x, y)


def marines(n, x, y, first=100):
    return [Thing(first + i, U.MARINE, x + i % 4, y + i // 4) for i in range(n)]


def test_one_without_its_army_is_a_drop():
    sky = Sky(medivac(), medivac(8, 31))
    assert [e.tag for e in sky.look()] == [7, 8]
    assert sky.drops.inside(sky.transports) == 2 * config.DROP_LOAD and sky.drops.count == 1
    assert not Sky(medivac(x=20, y=60)).look()                       # far from everything we have
    assert Sky(medivac(), ground=marines(8, 28, 5)).look()           # they just got out of it


def test_one_that_heals_their_army_is_not():
    sky = Sky(medivac(), ground=marines(20, 28, 5))
    assert not sky.look()
    sky.ground, sky.army._seen = [], {}                              # the army died, and it flies home
    assert not sky.look(config.DROP_AFTER_ARMY - 1.0)
    assert sky.look(2.0)
    sky.drops.on = False
    assert not sky.look()


def test_one_that_only_hangs_around_is_not():
    sky = Sky(medivac())
    sky.fly(0, 0, config.DROP_IDLE - 1.0)
    assert sky.look()
    sky.fly(0, 0, 2.0)
    assert not sky.look()
    sky.transports[0].position = Point2((30 - config.DROP_HANGS - 1, 5))      # there it comes
    assert sky.look()


def test_a_prism_brings_more_than_it_carries():
    zealots = [Thing(100 + i, U.ZEALOT, 28 + i % 4, 6) for i in range(8)]
    assert Sky(Thing(7, U.WARPPRISM, 30, 5), ground=zealots).look()
    assert not Sky(medivac(), ground=zealots).look()


def test_who_is_out_and_who_is_dead_is_not_inside():
    sky = Sky(medivac(x=20, y=16))
    out = marines(8, 19, 15)
    sky.ground = out[:3]
    sky.look()
    assert sky.drops.inside(sky.transports) == config.DROP_LOAD - 150
    assert sky.drops.menace(sky.transports[0]) == pytest.approx(config.DROP_LOAD_DPS * 250 / config.DROP_LOAD)
    sky.ground = out
    sky.look()
    assert sky.drops.inside(sky.transports) == 0
    for u in out[:5]:
        sky.drops.on_unit_destroyed(u.tag)
        del sky.army._seen[u.tag]
    sky.ground = out[5:]
    sky.look()
    assert sky.drops.inside(sky.transports) == 0                     # five dead, three on the ground
    sky.ground = []
    sky.look(config.DROP_ESCORT_SECONDS + 1)
    assert sky.drops.inside(sky.transports) == 150                   # three went back on board
    sky.look(config.DROP_REFILL + 1)
    assert sky.drops.inside(sky.transports) == config.DROP_LOAD      # it went home for more


# ---------------------------------------------------------------- the probes --
def test_the_line_it_flies_to():
    sky = Sky(medivac(x=44, y=14))
    assert sky.drops.speed(sky.transports[0]) is None and not sky.drops.landings()
    drops = sky.fly(-3.5, 0, 0.5)
    assert drops.speed(sky.transports[0]) == pytest.approx((-3.5, 0))
    assert drops.goal(sky.transports) == LINE and not drops.landings()
    landing, = sky.fly(-3.5, 0, 3.0).landings()
    assert landing == LINE and landing.share == 1.0 and landing.dps == config.DROP_LOAD_DPS
    assert drops.goal([*sky.transports, *marines(1, 20, 16)]) is None          # go for whoever is out


def test_an_empty_one_frightens_nobody():
    sky = Sky(medivac(x=22, y=14), ground=marines(7, 20, 15))
    sky.fly(0, 0, 0.5)
    assert not sky.drops.landings()


# ------------------------------------------------------------------ the army --
def test_enough_leave_before_anybody_is_out():
    sky = Sky(medivac(), medivac(8, 31))
    ours = Units([Thing(200 + i, U.STALKER, 60, 40) for i in range(25)], sky.bot)
    sky.fly(-3.5, 0, 0.5)
    answered = Answer(sky.army).send(ours, sky.drops.coming(), MAIN, NATURAL)
    (sent, target), = sky.army.sent
    worth = 2 * (VALUE[U.MEDIVAC] + config.DROP_LOAD)
    assert sent * VALUE[U.STALKER] >= config.ANSWER_SQUAD * worth
    assert target == LINE                                             # not where it is now: where it will be
    assert answered.rest.amount == 25 - sent and answered.spot is None


def test_the_whole_army_goes_if_it_has_to():
    sky = Sky(medivac(), medivac(8, 31), medivac(9, 32))
    ours = Units([Thing(200 + i, U.STALKER, 60, 40) for i in range(12)], sky.bot)
    answered = Answer(sky.army).send(ours, sky.look(), MAIN, NATURAL)
    assert not sky.army.sent and answered.rest.amount == 12 and answered.target is not None


def test_their_army_with_a_medivac_is_no_drop():
    sky = Sky(medivac())
    army = marines(30, 45, 5)
    assert sky.drops.is_drop(sky.transports) and not sky.drops.is_drop([*sky.transports, *army])
    assert math.isclose(sky.drops.inside([*sky.transports, *army]), config.DROP_LOAD)
