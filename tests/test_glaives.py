"""The Adept attack that is only played against the opponents we have it for (bot/glaives.py)."""

from collections import Counter
from types import SimpleNamespace as NS

from sc2.data import Race
from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import config
from bot.build_read import EnemySnapshot, Signal
from bot.glaives import Glaives, is_greedy

ATLAS = next(iter(config.FOUR_GATE_AGAINST))
THIRD, NATURAL, MAIN = Point2((90, 30)), Point2((120, 30)), Point2((140, 40))
HOME, DOOR = Point2((20, 100)), Point2((28, 92))


class Some(list):
    """Units, with the few questions that are asked about a group of them."""

    def of_type(self, kinds):
        return Some(u for u in self if u.type_id in kinds)

    def closer_than(self, reach, where):
        return Some(u for u in self if u.distance_to(where) < reach)

    def tags_in(self, tags):
        return Some(u for u in self if u.tag in tags)

    @property
    def amount(self):
        return len(self)

    @property
    def center(self):
        return Point2.center([u.position for u in self])


class Built(list):
    """Our buildings, asked for by kind."""

    def __init__(self, *kinds):
        super().__init__(kinds)

    def __call__(self, kinds):
        return [k for k in self if k is kinds or isinstance(kinds, set) and k in kinds]


class Thing(NS):
    """A unit that writes down what it is told."""

    def __init__(self, tag, kind, at):
        super().__init__(tag=tag, type_id=kind, position=Point2(at), health=70, shield=70, health_max=70, shield_max=70, told=[], is_moving=False,
                         order_target=None, ground_range=0.1, is_flying=False, is_light=kind in (U.ADEPT, U.DRONE, U.ZERGLING))

    def distance_to(self, other):
        return self.position.distance_to(getattr(other, "position", other))

    def __call__(self, ability, target=None):
        self.told.append((ability, target))

    def move(self, to):
        self.told.append(("move", to))


def drones_at(*places):
    return Some(Thing(900 + i, U.DRONE, p) for i, p in enumerate(places))


class Bot(NS):
    """Just enough of the bot: a clock, how far the upgrade is, which drones and which places we see."""

    def __init__(self, time=300.0, upgrade=1.0, drones=(), visible=()):
        far = lambda start, ends: [Point2(start).distance_to(Point2(e)) for e in ends]
        ground = NS(walks=far, walks_from=lambda start: lambda end: Point2(start).distance_to(Point2(end)))
        super().__init__(time=time, time_formatted="05:00", opponent_id=ATLAS, enemy_race=Race.Zerg, enemy_start_locations=[MAIN],
                         already_pending_upgrade=lambda up: upgrade, is_visible=lambda p: p in visible,
                         enemy_units=drones_at(*drones), mineral_field=Some(), in_pathing_grid=lambda p: True, shades=Some(), enemy_structures=[],
                         townhalls=[Thing(1, U.NEXUS, HOME)],
                         army=NS(posts=NS(ground=ground), fighters=[], enemy_fighters=lambda: self.army.fighters, detached={}))

    def units(self, kind):
        return self.shades


def plan(**about):
    it = Glaives(Bot(**about))
    it.on_start()
    it.thirds, it.natural, it.home_door = [THIRD], NATURAL, DOOR
    return it


def test_it_is_a_plan_of_its_own():
    it = plan()
    assert it.on and it.opening and it.attacking and it.chooses
    assert it.steal.over                        # nobody goes for their geysers
    it._grow("test")
    assert it.attacking and not it.opening and not it.chooses    # the attack goes on, gateways make our normal units again


def test_our_normal_units_stay_with_the_army():
    it = plan()
    assert it._joins(NS(type_id=U.ADEPT)) and not it._joins(NS(type_id=U.STALKER))
    it._grow("test")
    assert not it._joins(NS(type_id=U.ADEPT))


def test_nobody_waits_at_home_for_a_group_that_never_gets_full():
    def left(many, opening):
        it, group = plan(), Some(Thing(10 + i, U.ADEPT, DOOR) for i in range(many))
        it.gone, it.opening = True, opening
        it.bot.army.detached = {u.tag: "attack" for u in group}
        return len(it._at_home(group)), len(it._sent), len(it.bot.army.detached)
    assert left(7, opening=True) == (7, 0, 7)           # the eighth is being made
    assert left(7, opening=False) == (0, 7, 7)          # no more are made: these leave
    assert left(3, opening=False) == (0, 0, 0)          # too few to go alone: they belong to our army now


def test_those_at_home_defend_our_bases():
    it = plan()
    assert it._raid() is None
    it.bot.army.fighters = [Thing(50, U.ZERGLING, HOME.offset((5, 0)))]
    assert it._raid() is None                           # one is a scout
    it.bot.army.fighters += [Thing(51, U.ZERGLING, HOME.offset((9, 0))), Thing(52, U.ZERGLING, HOME.offset((60, 0)))]
    assert it._raid() == HOME.offset((5, 0))


def test_the_first_group_waits_for_the_upgrade():
    assert plan(upgrade=0.5)._enough_to_leave()[0] > 50
    assert plan(upgrade=config.GLAIVES_LEAVE_WITH, time=260)._enough_to_leave() == (config.GLAIVES_LEAVE, config.GLAIVES_PACK)
    assert plan(time=config.GLAIVES_LEAVE_AT)._enough_to_leave() == (config.GLAIVES_LEAVE_LATE, config.GLAIVES_PACK)     # late: with fewer


def test_an_adept_is_worth_more_with_the_upgrade():
    adepts = [NS(type_id=U.ADEPT, health=70, shield=70, health_max=70, shield_max=70)] * 10
    assert plan(upgrade=0.9)._ours(adepts) < plan(upgrade=1.0)._ours(adepts) == 10 * config.GLAIVES_HOLDS


def test_it_goes_where_the_drones_are():
    # On the way to their third base nothing changes the goal.
    it = plan(drones=[THIRD.offset((12, k)) for k in range(4)])
    assert it._next_hall(Point2((40, 40))) == THIRD
    assert it._next_hall(THIRD) == THIRD        # there are drones here
    # They are gone: after a moment it goes on to the next base, and doesn't come back at once.
    it.bot.enemy_units = Some()
    assert it._next_hall(THIRD) == THIRD
    it.bot.time += config.GLAIVES_QUIET + 0.1
    assert it._next_hall(THIRD) == NATURAL
    it._next_hall(NATURAL)
    it.bot.time += config.GLAIVES_QUIET + 0.1
    assert it._next_hall(NATURAL) == MAIN
    it._next_hall(MAIN)
    it.bot.time += config.GLAIVES_QUIET + 0.1
    # We have been everywhere: their pool, then one hatchery after the other.
    pool = Thing(70, U.SPAWNINGPOOL, MAIN.offset((9, 3)))
    it.bot.enemy_structures = [Thing(71, U.HATCHERY, MAIN), pool]
    assert it._next_hall(MAIN) == pool.position == it._spot_at(pool.position, MAIN)
    it.bot.enemy_structures = [Thing(71, U.HATCHERY, MAIN)]
    assert it._next_hall(MAIN) == MAIN == it._spot_at(MAIN, MAIN)
    it.bot.enemy_structures, it._gone = [], {MAIN}
    assert it._next_hall(MAIN) == NATURAL == it._next_hall(THIRD)       # and not another one on the way
    it.bot.enemy_units = drones_at(*(NATURAL.offset((3, k)) for k in range(4)))
    assert it._spot_at(NATURAL, NATURAL).distance_to(NATURAL.offset((3, 1.5))) < 1        # drones that come back are hunted first


def test_other_zergs_have_their_drones_at_the_natural_and_in_the_main():
    it = plan()
    it.late = True                              # our scout decided it: not Atlas
    assert it._next_hall(Point2((40, 40))) == NATURAL == it._first_base()
    third = it.thirds[0] = NATURAL.offset((-18, 0))     # closer than their main, with half as many drones
    seen = [it._next_hall(NATURAL)]
    for _ in range(2):
        it._next_hall(it.target)
        it.bot.time += config.GLAIVES_QUIET + 0.1
        seen.append(it._next_hall(it.target))
    assert seen == [NATURAL, MAIN, third]


def test_their_pool_dies_before_we_leave_their_main():
    it = plan(time=350.0)
    it.target = MAIN
    it.bot.enemy_structures = [Thing(70, U.SPAWNINGPOOL, MAIN.offset((9, 3)))]
    it._next_hall(MAIN)
    it.bot.time += config.GLAIVES_QUIET + 0.1
    assert it._next_hall(MAIN) == MAIN.offset((9, 3))
    it.bot.enemy_structures = []
    assert it._next_hall(MAIN) == NATURAL and it._razing is None        # nobody has been there yet


def test_it_looks_for_bases_that_nobody_has_seen():
    far = [Point2((60, 10)), Point2((100, 90))]
    it = plan(visible=[THIRD, NATURAL, MAIN])
    it.thirds = [THIRD, *far]
    assert it._their_bases() == far and not it._no_base_left()
    it.bot.is_visible = lambda p: p != far[1]
    assert it._next_hall(MAIN) == far[1]
    it._hall_spots = [far[0]]                           # there is one after all
    assert it._their_bases() == [far[0]]
    it._hall_spots, it.bot.is_visible = [], lambda p: True
    assert it._no_base_left()


def test_a_place_without_a_base_is_no_goal():
    it = plan(visible=[THIRD])
    assert it._next_hall(Point2((40, 40))) == NATURAL
    it = plan(visible=[THIRD, NATURAL, MAIN])
    assert it._next_hall(Point2((40, 40))) is None
    it._hall_spots = [Point2((20, 90))]         # one that a scout has seen elsewhere
    assert it._next_hall(Point2((40, 40))) == Point2((20, 90))


def test_the_attack_goes_on_when_only_their_third_base_is_dead():
    # Match 5231610: the others had not been seen yet, so with 23 Adepts over there we went home.
    it = plan(visible=[THIRD])
    it.halls_killed = 1
    it.bot.scouting = NS(army_book={})
    group = [Thing(i, U.ADEPT, THIRD) for i in range(12)]
    assert it._hall_spots == [] and not it._over(group)
    it = plan(visible=[THIRD, NATURAL, MAIN])
    it.halls_killed = 3
    it.bot.scouting = NS(army_book={})
    assert it._over(group)


def test_the_group_goes_for_the_crowd_of_drones():
    crowd = [THIRD.offset((11, k)) for k in range(5)]
    it = plan(drones=crowd + [THIRD.offset((-5, 0)), THIRD.offset((-5, 1))])
    assert it._spot_at(THIRD, THIRD).distance_to(Point2.center(crowd)) < 0.1
    assert it._crowd(THIRD, 18)[1] == 5
    it.bot.enemy_units = drones_at(THIRD, THIRD)               # two are no crowd
    assert it._crowd(THIRD, 18) is None and it._spot_at(THIRD, THIRD) == THIRD


def test_shades_go_ahead_to_the_drones_and_the_group_jumps():
    crowd = [THIRD.offset((14, k)) for k in range(6)]
    it = plan(drones=crowd)
    ball = [Thing(i, U.ADEPT, THIRD.offset((0, i / 4))) for i in range(12)]
    assert it._shades(ball, THIRD, THIRD, []) == {u.tag for u in ball}
    ability, to = ball[0].told[-1]
    assert ability == AbilityId.ADEPTPHASESHIFT_ADEPTPHASESHIFT and to.distance_to(Point2.center(crowd)) < 0.1
    # Nobody casts again while they are on their way. They follow the drones.
    it.bot.shades = Some(Thing(500 + i, U.ADEPTPHASESHIFT, THIRD) for i in range(12))
    it.bot.time += 0.5
    it.bot.enemy_units = drones_at(*[THIRD.offset((3, 14 + k)) for k in range(6)])
    assert it._shades(ball, THIRD, THIRD, []) == set()
    assert it.bot.shades[0].told[-1][1].distance_to(THIRD.offset((3, 16.5))) < 0.1
    # At the end there are drones where they are, and nobody else: the group jumps, nobody is told to cancel.
    it.bot.time += config.GLAIVES_SHADE_LIFE - 0.7
    for s in it.bot.shades:
        s.position = THIRD.offset((3, 16))
    it._shades(ball, THIRD, THIRD, [])
    assert all(u.told[-1][0] == AbilityId.ADEPTPHASESHIFT_ADEPTPHASESHIFT for u in ball)
    it.bot.time += 1
    it._shades(ball, THIRD, THIRD, [])
    assert not it._jumps


def test_the_group_waits_once_for_those_behind_it():
    it = plan()
    middle = THIRD.offset((-40, 0))
    ball = [Thing(i, U.ADEPT, middle) for i in range(12)]
    late = [Thing(20 + i, U.ADEPT, middle.offset((-12, 0))) for i in range(4)]
    assert it._wait_for_the_last(ball, ball + late, middle)
    assert late[0].told[-1] == ("move", middle) and not ball[0].told
    it.bot.time += config.GLAIVES_WAIT + 0.1
    assert not it._wait_for_the_last(ball, ball + late, middle)       # not longer than that
    # Nobody waits while there are zerglings, without anybody behind, or far from their bases.
    assert not plan()._wait_for_the_last(ball, ball, middle)
    assert not plan()._wait_for_the_last(ball, ball + late, THIRD.offset((-70, 0)))
    it = plan()
    it.bot.army.fighters = [Thing(100, U.ZERGLING, middle.offset((5, 0)))]
    assert not it._wait_for_the_last(ball, ball + late, middle)


def test_no_jump_into_a_crowd_of_zerglings():
    it = plan(drones=[THIRD.offset((14, k)) for k in range(6)])
    ball = [Thing(i, U.ADEPT, THIRD.offset((0, i / 4))) for i in range(12)]
    it._shades(ball, THIRD, THIRD, [])
    it.bot.shades = Some(Thing(500 + i, U.ADEPTPHASESHIFT, THIRD) for i in range(12))
    it.bot.time += 0.5
    it._shades(ball, THIRD, THIRD, [])
    for s in it.bot.shades:
        s.position = THIRD.offset((14, 3))
    it.bot.army.fighters = [Thing(100 + i, U.ZERGLING, THIRD.offset((14, 3))) for i in range(70)]
    it.bot.time += config.GLAIVES_SHADE_LIFE - 0.7
    it._shades(ball, THIRD, THIRD, [])
    assert all(u.told[-1][0] == AbilityId.CANCEL_ADEPTPHASESHIFT for u in ball)


def test_away_from_many_zerglings_when_no_drones_are_near():
    it = plan()
    ball = [Thing(i, U.ADEPT, (60, 60)) for i in range(12)]
    foes = [Thing(100 + i, U.ZERGLING, (66, 60)) for i in range(20)]
    it._shades(ball, Point2((60, 60)), Point2((60, 60)), foes)
    assert ball[0].told[-1][1].x < 52
    assert it._where_to(Point2((60, 60)), Point2((60, 60)), foes[:3]) is None       # a few are no reason


def test_drones_first_while_there_are_few_zerglings():
    it = plan()
    it._bold = True
    adept = Thing(1, U.ADEPT, THIRD)
    adept.target_in_range = lambda e: True
    it._damage = lambda u, e: 20
    drone, ling = Thing(2, U.DRONE, THIRD.offset((3, 0))), Thing(3, U.ZERGLING, THIRD.offset((1, 0)))
    assert it._pick(adept, [ling], [drone], [], [], {}) is drone
    it._bold = False
    assert it._pick(adept, [ling], [drone], [], [], {}) is ling


def test_a_roach_is_shot_when_no_drone_is_in_range():
    it = plan()
    adept = Thing(1, U.ADEPT, THIRD)
    adept.target_in_range = lambda e: True
    it._damage = lambda u, e: 20 if e.is_light else 9
    drone, roach = Thing(2, U.DRONE, THIRD.offset((3, 0))), Thing(3, U.ROACH, THIRD.offset((1, 0)))
    assert it._pick(adept, [roach], [drone], [], [], {}) is drone
    assert it._pick(adept, [roach], [], [], [], {}) is roach


def zerg(bases, counted=0.0, signals=(), **has):
    """What we know of him at 3:10: his bases, how much of his main our scout has searched for zerglings, and what stands there."""
    things = {U[k]: n for k, n in has.items()}
    built = {k: n for k, n in things.items() if k in (U.ROACHWARREN, U.BANELINGNEST)}
    s = EnemySnapshot(race="Zerg", time=190.0, structures=Counter(built), units=Counter({k: n for k, n in things.items() if k not in built}), bases=bases,
                      main_share_since=lambda t: counted)
    return is_greedy(s, set(signals))


def test_whom_we_attack_early():
    assert zerg(bases=3, ZERGLING=4, signals=[Signal.GREEDY])
    assert not zerg(bases=2, ZERGLING=4)                        # nobody has looked how many there are
    assert zerg(bases=2, counted=0.6, ZERGLING=6) and not zerg(bases=2, counted=0.4, ZERGLING=6)
    assert not zerg(bases=2, counted=0.9, ZERGLING=10)
    assert not zerg(bases=1, counted=0.9)
    assert not zerg(bases=3, ROACHWARREN=1) and not zerg(bases=3, ROACH=1) and not zerg(bases=3, BANELINGNEST=1)
    assert not zerg(bases=3, signals=[Signal.GREEDY, Signal.LING_FLOOD])


def test_the_choice_waits_for_our_scout():
    it = plan(time=150.0)
    it.on = it.opening = it.attacking = False
    bot = it.bot
    bot.macro, bot.structures = NS(bases=2), Built(U.CYBERNETICSCORE)
    known = EnemySnapshot(race="Zerg", time=150.0, bases=2)
    bot.scouting = NS(snapshot=lambda: known, read=NS(signals=set()), structures={})
    it._look_for_greed()
    assert not it.on
    known.bases = 3
    bot.time = config.GLAIVES_GREEDY_UNTIL + 1
    it._look_for_greed()
    assert not it.on                            # too late
    bot.time = 150.0
    bot.structures = Built(U.CYBERNETICSCORE, U.STARGATE)
    it._look_for_greed()
    assert not it.on                            # the money went elsewhere
    bot.structures = Built(U.CYBERNETICSCORE)
    it._look_for_greed()
    assert it.on and it.late and it.opening and it.attacking


def test_no_attack_with_adepts_when_a_crowd_of_roaches_is_known_before_we_left():
    it = plan(time=270.0)
    it.gone, it.halls_killed = False, 0
    it.bot.scouting = NS(army_book={i: NS(type_id=U.ROACH) for i in range(config.GLAIVES_ROACHES - 1)}, structures={})
    assert not it._over([])
    it.bot.scouting.army_book[99] = NS(type_id=U.RAVAGER)
    assert it._over([])
    it.gone = True                              # once we are on our way, drones die faster than we do
    assert not it._over([])
