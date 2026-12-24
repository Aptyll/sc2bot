"""An enemy pylon or worker on the spot of our second nexus: how many probes go, when they do, and when they don't."""

from types import SimpleNamespace as NS

from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import config
from bot.unblock import Unblock, overlaps, seconds_to_kill, team_size

SPOT = Point2((50.5, 50.5))
PYLON = 200 / 4 + 200 / 5                       # hits of a probe
BAY = 850 / 4


class Things(list):
    def of_type(self, types):
        return Things(t for t in self if t.type_id in types)

    def tags_in(self, tags):
        return Things(t for t in self if t.tag in tags)

    def find_by_tag(self, tag):
        return next((t for t in self if t.tag == tag), None)

    def closest_distance_to(self, where):
        return min(t.position.distance_to(where) for t in self)

    @property
    def amount(self):
        return len(self)

    @property
    def tags(self):
        return {t.tag for t in self}


class Thing(NS):
    def distance_to(self, other):
        return self.position.distance_to(getattr(other, "position", other))

    def attack(self, target):
        self.sent.append(target.tag)

    def move(self, where):
        self.sent.append(where)

    def stop(self):
        self.sent.append("stop")

    def __hash__(self):
        return self.tag


def thing(tag, type_id, x, y, **more):
    values = dict(tag=tag, type_id=type_id, position=Point2((x, y)), radius=0.375, health=20.0, shield=20.0, is_visible=True, is_ready=True,
                  is_flying=False, armor=1.0, health_max=200.0, shield_max=200.0, footprint_radius=1.0, build_progress=1.0,
                  is_carrying_resource=False, order_target=None)
    return Thing(**(values | more), sent=[])


def pylon(x=50.0, y=50.0, **more):
    return thing(900, U.PYLON, x, y, **(dict(health=200.0, shield=200.0) | more))


def game(structures=(), units=(), time=70.0, probes=19, covered=False, grouped=False, halls=((20.5, 50.5),), cannon_rush=False):
    workers = Things(thing(i, U.PROBE, 22.0 + 0.1 * i, 50.0) for i in range(1, probes + 1))
    fighters = [u for u in units if u.type_id is not U.SCV]
    army = NS(rush=NS(grouped=grouped, covered=lambda spot: covered, free_probes=lambda: [w for w in workers if w.tag not in bot.reserved_workers],
                      cannons=NS(rushed=cannon_rush, goal=None)),
              enemy_fighters=lambda: fighters, units=lambda: [], detached={})
    bot = NS(time=time, time_formatted="", natural=SPOT, workers=workers, reserved_workers=set(), army=army,
             enemy_structures=Things(structures), enemy_units=Things(units), can_afford=lambda what: True, macro=NS(saving_for=None),
             townhalls=Things(thing(700 + i, U.NEXUS, *at) for i, at in enumerate(halls)),
             game_data=NS(units={t.value: NS(cost=NS(time=s * 22.4)) for t, s in ((U.PYLON, 18), (U.HATCHERY, 71))}))
    return bot, Unblock(bot)


def look_and_step(bot, unblock, seconds=0.0):
    bot.time += seconds
    unblock.look()
    unblock.step()


def test_what_is_in_the_way_of_a_nexus():
    assert overlaps(SPOT, Point2((53.9, 50.5)), 1.0)            # a pylon that touches its edge
    assert not overlaps(SPOT, Point2((54.0, 50.5)), 1.0)
    assert overlaps(SPOT, Point2((53.0, 53.0)), 0.375)          # a worker in its corner
    assert not overlaps(SPOT, Point2((50.5, 47.5)), 0.375)


def test_as_many_probes_as_cost_us_least():
    assert team_size(11, PYLON) == 8
    assert team_size(12, BAY) > 8
    assert team_size(5, PYLON) == 5
    assert team_size(0, PYLON) == 0
    assert team_size(2, BAY) == 0                               # two of them would need two minutes
    assert 11 < seconds_to_kill(8, PYLON) < 13


def test_an_unfinished_building_gains_hit_points_while_they_hit_it():
    growing = 0.9 * BAY / 25                                    # more than eight probes take
    assert seconds_to_kill(8, 0.5 * BAY, growing, 14.0) == (0.5 * BAY + 14 * growing) / (8 / 1.07)     # finished first
    assert 40 < seconds_to_kill(11, 0.5 * BAY, growing, 60.0) < 45
    assert team_size(11, 0.9 * BAY, growing, 3.0) == 11


def test_eight_probes_kill_a_pylon_and_the_money_stays_for_the_nexus():
    bot, unblock = game([pylon()])
    look_and_step(bot, unblock)
    assert len(unblock.team) == 8 and unblock.team <= bot.reserved_workers
    assert unblock.team == set(range(12, 20))                   # the closest ones
    assert all(w.sent == [900] for w in bot.workers.tags_in(unblock.team))
    assert unblock.soon and unblock.times == 1
    assert unblock.handles(Point2((50.0, 50.0))) and not unblock.handles(Point2((58.0, 50.0)))


def test_back_to_the_minerals_once_it_is_gone():
    bot, unblock = game([pylon()])
    look_and_step(bot, unblock)
    team = set(unblock.team)
    bot.enemy_structures.clear()
    look_and_step(bot, unblock, 0.1)                            # at once: they are in the way of the nexus
    assert not unblock.team and not bot.reserved_workers and not unblock.soon and unblock.just_cleared
    assert all(w.sent[-1] == "stop" for w in bot.workers.tags_in(team))


def test_not_where_somebody_shoots_back():
    for danger in (dict(units=[thing(800, U.MARINE, 55.0, 50.0)]), dict(covered=True), dict(grouped=True), dict(probes=8),
                   dict(time=config.UNBLOCK_UNTIL + 1), dict(halls=((20.5, 50.5), (50.5, 50.5)))):
        bot, unblock = game([pylon()], **danger)
        look_and_step(bot, unblock)
        assert not unblock.team and not unblock.soon and not bot.reserved_workers
        assert not unblock.handles(Point2((50.0, 50.0)))         # then the pylon is a proxy
    assert not game([pylon(58.0, 50.0)])[1].clearing            # beside the spot


def test_in_a_cannon_rush_the_pylon_is_left_to_cannon_watch():
    bot, unblock = game([pylon()], [thing(800, U.PROBE, 50.0, 51.0)], cannon_rush=True)
    look_and_step(bot, unblock)
    assert not unblock.team and not unblock.handles(Point2((50.0, 50.0)))
    look_and_step(bot, unblock, 1.1)
    assert not unblock.team                                     # the worker that places cannons runs around there all the time
    bot.macro.saving_for = U.NEXUS
    look_and_step(bot, unblock, 0.5)
    look_and_step(bot, unblock, 1.1)
    assert len(unblock.team) == config.UNBLOCK_ON_WORKER        # only the worker is in the way of a nexus that we can pay for
    look_and_step(bot, unblock, 0.5)
    assert len(unblock.team) == config.UNBLOCK_ON_WORKER        # and they don't start on the pylon
    bot, unblock = game([pylon()])
    look_and_step(bot, unblock)
    assert len(unblock.team) == 8
    bot.army.rush.cannons.rushed = True                         # our scout has seen a forge
    unblock.look()
    assert not unblock.team and not bot.reserved_workers        # before the army takes the closest probes
    unblock.step()
    assert not unblock.team


def test_a_worker_that_stays_on_the_spot():
    scv = thing(800, U.SCV, 50.0, 51.0)
    bot, unblock = game(units=[scv])
    look_and_step(bot, unblock)
    assert not unblock.team                                     # it may just walk across
    look_and_step(bot, unblock, 1.1)
    assert len(unblock.team) == config.UNBLOCK_ON_WORKER and unblock.soon
    assert all(w.sent == [800] for w in bot.workers.tags_in(unblock.team))
    scv.position = Point2((56.0, 51.0))                         # it steps aside: the nexus can go down, and they stay on it
    look_and_step(bot, unblock, 0.5)
    assert len(unblock.team) == config.UNBLOCK_ON_WORKER and not unblock.soon
    bot.enemy_units.clear()                                     # out of sight: they wait beside the spot
    hunter = bot.workers.tags_in(unblock.team)[0]
    hunter.position = Point2((51.0, 50.5))
    look_and_step(bot, unblock, 0.5)
    assert overlaps(SPOT, hunter.position, 0.375) and not overlaps(SPOT, hunter.sent[-1], 0.375)
    look_and_step(bot, unblock, config.UNBLOCK_LINGER)
    assert not unblock.team


def test_the_scv_that_builds_comes_first():
    bay = pylon(health=300.0, shield=0.0, health_max=850.0, shield_max=0.0, footprint_radius=1.5)
    bot, unblock = game([bay], [thing(800, U.SCV, 52.0, 50.0)])
    look_and_step(bot, unblock)
    sent = [w.sent for w in bot.workers.tags_in(unblock.team)]
    assert sent.count([800]) == config.UNBLOCK_ON_WORKER and sent.count([900]) == len(sent) - config.UNBLOCK_ON_WORKER


def test_one_we_only_remember_counts_as_whole():
    bot, unblock = game([pylon(health=0.0, shield=0.0, is_visible=False)])
    look_and_step(bot, unblock)
    assert len(unblock.team) == 8
    assert all(w.sent[0].distance_to(SPOT) < 6 for w in bot.workers.tags_in(unblock.team))      # they walk there first
