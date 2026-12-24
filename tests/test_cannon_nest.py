"""Finished cannons beside us: who stays out of their reach, and when everybody goes in (bot/cannon_nest.py). No game needed."""

from types import SimpleNamespace as NS

import numpy as np
import pytest
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import config
from bot.army import Army
from bot.cannon_nest import CannonNest, passes
from bot.cannon_watch import Piece
from bot.combat import Side
from bot.economy import Economy
from bot.rush import RushDefense

MAIN, NATURAL, NEST = Point2((40, 60)), Point2((100, 60)), Point2((58, 60))


class Few(list):
    amount = property(len)
    empty = property(lambda self: not self)
    center = property(lambda self: Point2.center([u.position for u in self]))
    ready = property(lambda self: self)

    def filter(self, keep):
        return Few(u for u in self if keep(u))

    def of_type(self, kinds):
        return self.filter(lambda u: u.type_id in (kinds if isinstance(kinds, set) else {kinds}))

    def closer_than(self, d, where):
        return self.filter(lambda u: u.position.distance_to(getattr(where, "position", where)) < d)

    def closest_to(self, where):
        return min(self, key=lambda u: u.position.distance_to(getattr(where, "position", where)))

    def closest_distance_to(self, where):
        return min(u.position.distance_to(getattr(where, "position", where)) for u in self)

    def tags_not_in(self, tags):
        return self.filter(lambda u: u.tag not in tags)

    def find_by_tag(self, tag):
        return next((u for u in self if u.tag == tag), None)


class Thing(NS):
    def __hash__(self):
        return self.tag

    def distance_to(self, other):
        return self.position.distance_to(getattr(other, "position", other))

    def target_in_range(self, e, bonus=0.0):
        return self.distance_to(e) - self.radius - e.radius <= self.ground_range + bonus

    def attack(self, target):
        self.did = "attack", target

    def move(self, target):
        self.did = "move", target

    def hold_position(self):
        self.did = "hold", None


def unit(tag, x, y, kind=U.STALKER, reach=6.0, **more):
    return Thing(tag=tag, type_id=kind, position=Point2((x, y)), radius=0.6, ground_range=reach, ground_dps=10.0, is_flying=False, is_mine=False,
                 can_be_attacked=True, weapon_cooldown=0.0, health=80, shield=80, vespene_contents=0, order_target=None, did=None, **more)


def nest(cannons=((58, 60),), ours=(), theirs=(), makers=True, dark=False):
    """Our nexus is at MAIN, their cannons are to the right of it. Everybody is as strong as its health, a cannon like two of ours."""
    nexus = unit(1, *MAIN, kind=U.NEXUS)
    fields = Few([unit(10 + i, 46, 54 + 2 * i, kind=U.MINERALFIELD) for i in range(4)] + [unit(20 + i, 33, 54 + 2 * i, kind=U.MINERALFIELD) for i in range(4)])
    ground = np.ones((130, 130), dtype=bool)
    guns = [unit(500 + i, x, y, kind=U.PHOTONCANNON) for i, (x, y) in enumerate(cannons)]
    behind = [unit(600, 64, 60, kind=U.GATEWAY)] if makers else []
    bot = NS(time=200.0, time_formatted="03:20", state=NS(game_loop=0), start_location=MAIN, natural=NATURAL, townhalls=Few([nexus]),
             structures=Few([nexus]), mineral_field=fields, gas_buildings=Few([unit(30, 40, 68, kind=U.ASSIMILATOR)]),
             enemy_structures=Few([*guns, *behind]), enemy_units=Few(theirs), actions=[],
             get_terrain_z_height=lambda p: 10.0 if p.x < 80 else 8.0, in_map_bounds=lambda p: True, in_pathing_grid=lambda p: True,
             game_info=NS(pathing_grid=NS(data_numpy=ground)), main_base_ramp=NS(top_center=Point2((20, 60))))

    def side(units, targets):
        return Side(sum(20.0 if u.type_id is U.PHOTONCANNON else 10.0 for u in units), sum(320.0 if u.type_id is U.PHOTONCANNON else 160.0 for u in units))

    army = NS(units=lambda: Few(ours), enemy_fighters=lambda: bot.enemy_units, detached={}, _seen={e.tag: (e, bot.time) for e in theirs}, _side=side,
              rally_point=lambda: MAIN, value=lambda units: 175.0 * len(units))
    pieces = [(g, Piece(U.PHOTONCANNON, g.position, 300.0, dark=dark)) for g in guns]
    rush = NS(bot=bot, army=army, cannons=NS(pieces=lambda: pieces, goal=None))
    n = rush.nest = CannonNest(rush)

    def look(elsewhere=()):
        bot.time += 1.0
        bot.state.game_loop += 1
        n.look(Few(elsewhere))
        return n.storming
    n.see = look
    return n


def test_a_way_past_them_counts_and_one_that_ends_before_them_does_not():
    gun = [Point2((50, 50))]
    assert passes(Point2((30, 52)), Point2((70, 52)), gun, 8.0)
    assert not passes(Point2((30, 60)), Point2((70, 60)), gun, 8.0)
    assert not passes(Point2((30, 50)), Point2((40, 50)), gun, 8.0)
    assert passes(Point2((45, 50)), Point2((45, 50)), gun, 8.0)


def test_probes_leave_the_fields_that_a_cannon_reaches_and_keep_the_others():
    # Torches, 2:36 to 4:01: two of eight fields were in the reach of one cannon, and fifteen probes died there one after the other.
    hit = nest(cannons=[(51, 53)]).fields()
    assert {10, 11} <= hit and not {13, 20, 21, 22, 23} & hit
    assert not nest(cannons=[(51, 53)], dark=True).fields()       # no power, no shots


def test_the_long_way_is_better_than_no_field():
    n = nest()
    eco = Economy(n.bot)
    n.bot.reserved_workers, n.bot.workers, n.bot.safety = set(), Few(), NS(steered=set())
    n.bot.minerals, n.bot.vespene, n.bot.midgame_tech, n.bot.pvz = 0, 0, False, None
    n.bot.mineral_field.append(unit(40, 107, 60, kind=U.MINERALFIELD))       # at our natural, where no nexus stands yet
    eco.under_guns = {10, 11}
    eco.step()
    assert set(eco._base_of_patch) == {12, 13, 20, 21, 22, 23}
    eco.under_guns = {10, 11, 12, 13, 20, 21, 22, 23}
    eco.step()
    assert set(eco._base_of_patch) == {40} and eco._base_of_patch[40].tag == 1


def test_whoever_stands_beside_the_cannons_is_left_alone_until_we_are_strong_enough_for_all_of_it():
    guard = unit(90, 56, 60)
    n = nest(ours=[unit(i, 47, 60) for i in range(2)], theirs=[guard])
    assert not n.see() and n.sheltered(guard)
    assert not n.sheltered(unit(91, 45, 60))                      # that one came out
    many = nest(ours=[unit(i, 47, 60) for i in range(6)], theirs=[guard])
    assert many.see() and not many.sheltered(guard)
    assert many.covers(guard.position)                            # probes still keep out
    busy = nest(ours=[unit(i, 47, 60) for i in range(6)], theirs=[guard])
    assert not busy.see(elsewhere=[unit(95 + i, 100, 62) for i in range(3)])      # three more at our second base


def test_once_in_there_they_finish_it():
    ours, guard = [unit(i, 47, 60) for i in range(6)], unit(90, 56, 60)
    n = nest(ours=ours, theirs=[guard])
    assert n.see()
    n.rush.army._seen.clear()                                     # he is dead, the cannon still stands
    assert n.see()
    del ours[1:]                                                  # five of six died
    assert not n.see()


def test_without_units_there_nobody_storms_and_the_sums_for_each_building_decide():
    assert not nest(ours=[unit(i, 47, 60) for i in range(6)]).see()


def test_the_army_waits_between_them_and_our_nexus_out_of_their_reach():
    n = nest(cannons=[(62, 60)], theirs=[unit(90, 60, 60)])
    spot = n.place()
    assert not n.covers(spot, 1.0)
    assert spot.distance_to(NEST) < MAIN.distance_to(NEST)
    assert all(spot.distance_to(f) > 2.5 for f in n.bot.mineral_field)


@pytest.mark.parametrize("change", ["only cannons", "down at our natural", "nothing of ours there"])
def test_it_waits_there_only_while_they_make_units_in_our_main(change):
    n = nest(cannons=[(95, 60)] if change == "down at our natural" else [(62, 60)], makers=change != "only cannons")
    if change == "nothing of ours there":
        n.bot.structures[0].position = NATURAL
    assert n.place() is None


def test_an_order_that_leads_in_there_is_taken_back():
    guard, came_out = unit(90, 58, 60), unit(91, 44, 40)
    ours = [unit(1, 47, 60), unit(2, 47, 45), unit(3, 54, 60), unit(4, 46, 47)]
    n = nest(ours=ours, theirs=[guard, came_out])
    told = {1: guard, 2: came_out, 3: guard, 4: Point2((70, 66))}
    n.bot.actions = [NS(unit=u, target=told[u.tag]) for u in ours]
    n.step()
    assert ours[0].did == ("hold", None)
    assert ours[1].did is None                                    # he came out: go on
    assert ours[2].did[0] == "move"                               # in their reach: out of there
    assert ours[3].did is not None                                # the straight way to that place leads past them
    for u in ours:
        u.did = None
    n.storming = True
    n.step()
    assert all(u.did is None for u in ours)


def test_who_waits_shoots_only_as_long_as_we_are_the_stronger_ones():
    one, guard = unit(1, 47, 60), unit(90, 53, 60)
    n = nest(cannons=[(59, 60)], ours=[one], theirs=[guard])
    n.stronger = True
    n.hold(Few([one]), one.position)
    assert one.did == ("attack", guard)
    n.stronger, one.weapon_cooldown = False, 10.0
    n.hold(Few([one]), one.position)
    assert one.did[0] == "move" and one.did[1].x < 47


def test_probes_do_not_fight_beside_a_cannon():
    # Persephone, 3:17 to 3:23: seven of them after one Zealot, 2 to 4 cells from a finished cannon.
    zealot = unit(90, 50, 60, kind=U.ZEALOT, reach=0.1)
    n = nest(theirs=[zealot])
    rush = RushDefense.__new__(RushDefense)
    rush.bot, rush.army, rush.nest, rush.grouped = n.bot, n.rush.army, n, False
    rush._melee, rush._fight_at, rush._stop = lambda threats: True, -999.0, lambda: None
    assert not rush.fight(Few(), Few([zealot]))
    army = Army.__new__(Army)
    army.bot, army.rush, army.worker_defenders = n.bot, NS(nest=n, small_jobs=lambda: False), set()
    asked = []
    army._probes_to_win = lambda enemies, units: asked.append(enemies) or 0
    n.bot.economy, n.bot.safety, n.bot.workers = NS(closed=set()), NS(stand=None), Few()
    army._worker_defense(Few([unit(91, 49.8, 60, kind=U.ZEALOT)]), Few())
    assert not asked
    n.cannons.pieces = list
    n.bot.state.game_loop += 1
    army._worker_defense(Few([unit(91, 49.8, 60, kind=U.ZEALOT)]), Few())
    assert asked and config.CANNON_NEST
