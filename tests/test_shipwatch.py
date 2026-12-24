"""Battlecruisers over our bases: how many Stalkers we want, when they go in, which ship they shoot, and who stays out of it."""

from types import SimpleNamespace as NS

import pytest
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import config, shipwatch
from bot.army import Mode
from bot.shipwatch import ROLE, ShipWatch, pick, stalkers_for, strong_enough
from tests import test_airwatch

MAIN, FRONT = Point2((20, 20)), Point2((60, 58))
VALUE = {U.STALKER: 175.0, U.VOIDRAY: 400.0, U.ZEALOT: 100.0, U.BATTLECRUISER: 700.0, U.MARINE: 50.0}


def test_as_many_stalkers_as_the_ships_need():
    assert [stalkers_for(n) for n in (0, 1, 2, 5)] == [0, 5, 10, 25]
    assert stalkers_for(20) == config.SHIP_STALKERS_MOST


def test_nobody_goes_in_before_there_are_enough():
    assert not strong_enough(7.0, 2.0, going=False, waited=1.0)
    assert strong_enough(8.0, 2.0, going=False, waited=0.0)
    assert strong_enough(7.0, 2.0, going=False, waited=config.SHIP_PATIENCE)       # nobody else is on the way
    assert not strong_enough(5.0, 2.0, going=False, waited=60.0)
    assert strong_enough(5.0, 2.0, going=True, waited=0.0)                         # half of them died, but so did half a ship
    assert not strong_enough(2.0, 2.0, going=True, waited=0.0)


def test_all_shoot_the_ship_that_is_down_first():
    ours = [(20.0, 20.0)] * 8
    assert pick(ours, [(25, 20, 550), (15, 20, 200)], None) == 1
    assert pick(ours, [(25, 20, 550), (60, 20, 400)], None) == 0                    # nine seconds of walking for two of shooting
    assert pick(ours, [(25, 20, 300), (15, 20, 280)], 0) == 0                       # not clearly better: go on with this one
    assert pick(ours, [(25, 20, 500), (15, 20, 100)], 0) == 1


# --------------------------------------------------------------- the watch --
class Things(test_airwatch.Things):
    @property
    def amount(self):
        return len(self)

    def find_by_tag(self, tag):
        return next((t for t in self if t.tag == tag), None)

    def of_type(self, kind):
        return Things(super().of_type(kind))

    def filter(self, keep):
        return Things(super().filter(keep))

    def tags_not_in(self, tags):
        return Things(super().tags_not_in(tags))


class Ship(test_airwatch.Thing):
    def __init__(self, tag, kind, x, y, health=None):
        super().__init__(tag, kind, x, y)
        self.is_flying = kind in (U.BATTLECRUISER, U.VOIDRAY)
        self.health_max, self.shield_max = (550, 0) if kind is U.BATTLECRUISER else (80, 80)
        self.health, self.shield = self.health_max if health is None else health, self.shield_max
        self.weapon_cooldown, self.moves, self.stops = 0.0, [], 0

    def target_in_range(self, other):
        return self.distance_to(other) <= config.SHIP_REACH

    def move(self, where):
        self.moves.append(where)

    def stop(self):
        self.stops += 1


@pytest.fixture(autouse=True)
def plain_lists(monkeypatch):
    monkeypatch.setattr(shipwatch, "Units", lambda units, bot: Things(units))


def watch(ours, ships=(), ground=(), known=None, fusion_core=False, pending=0, attacking=False):
    """Our main at (20, 20), its waiting place at (20, 14); ships: (x, y) or (x, y, health)."""
    ours = Things(Ship(100 + i, *u) for i, u in enumerate(ours))
    ships = [Ship(300 + i, U.BATTLECRUISER, *s) for i, s in enumerate(ships)]
    ground = [Ship(400 + i, U.MARINE, x, y) for i, (x, y) in enumerate(ground)]
    known = len(ships) if known is None else known
    bot = NS(time=520.0, time_formatted="08:40", state=NS(game_loop=0), start_location=MAIN, townhalls=Things([Ship(1, U.NEXUS, *MAIN)]),
             scouting=NS(army_book={i: NS(type_id=U.BATTLECRUISER) for i in range(known)}, first_seen={U.FUSIONCORE: 400.0} if fusion_core else {}),
             already_pending_upgrade=lambda upgrade: 0, air=NS(fight=lambda *a: None), early=NS(guards=set()))
    army = NS(bot=bot, detached={}, units=lambda: ours, value=lambda us: sum(VALUE[u.type_id] for u in us), pending=lambda t: pending if t is U.STALKER else 0,
              airwatch=NS(waiting_place=lambda halls: Point2((20, 14)), front=lambda g: sum(VALUE[u.type_id] for u in g)),
              _each=lambda team, control, target: [control(u) for u in team], _way_out=lambda u, danger, distance: Point2((1, 1)),
              _stalker_target=lambda u, near: near[0], blink_ready=lambda u: False, mode=Mode.DEFEND, strike=NS(attacking=attacking))
    return ShipWatch(army), army, Things([*ships, *ground])


def stalkers(n, where=FRONT):
    return [(U.STALKER, where.x + i % 4, where.y) for i in range(n)]


def test_stalkers_come_first_from_the_first_ship_on():
    assert watch(stalkers(4))[0].wanted() == 0
    w = watch(stalkers(4), known=1, pending=2)[0]
    assert (w.wanted(), w.short()) == (10, 4)
    assert watch(stalkers(4), fusion_core=True)[0].wanted() == 10        # none seen yet, but they are being built
    assert watch([*stalkers(4), (U.VOIDRAY, 20, 20)], known=1)[0].short() == 4
    assert watch(stalkers(12), known=1)[0].short() == 0


def test_a_part_of_them_waits_in_the_main():
    w, army, threats = watch(stalkers(12), known=1)
    assert w.step(threats) == []
    assert sorted(army.detached.values()) == [ROLE] * 5
    assert all(u.orders == [Point2((20, 14))] for u in army.units() if u.tag in army.detached)
    w, army, threats = watch(stalkers(6), known=2)
    w.step(threats)
    assert len(army.detached) == 3                                       # never more than half of them


def test_too_few_wait_out_of_reach_and_enough_go_in_together():
    ships = [(20, 8), (24, 8)]
    w, army, threats = watch([(U.STALKER, 20 + i, 18.5) for i in range(5)], ships)
    assert w.step(threats) == [] and w.prey == {300, 301}                # nobody else walks under them either
    assert all(u.stops == 1 and not u.orders for u in army.units())
    w, army, threats = watch([(U.STALKER, 18 + i % 6, 15.0) for i in range(9)], ships)
    assert w.step(threats) == [] and w.prey == {300, 301}
    aimed = {u.orders[0].tag for u in army.units() if u.orders}
    assert len(aimed) == 1 and all(u.orders or u.moves for u in army.units())       # one ship, and who can't reach it walks up


def test_too_few_while_the_others_are_at_his_base_call_them_back():
    ours, ships = [(U.STALKER, 20 + i, 18.5) for i in range(5)], [(20, 8), (24, 8)]
    w, _, threats = watch(ours, ships, attacking=True)
    assert w.step(threats) == threats and w.prey == frozenset()
    w, _, threats = watch(ours * 2, ships, attacking=True)
    assert w.step(threats) == [] and w.prey == {300, 301}


def test_who_is_too_close_too_early_steps_back_and_who_is_far_walks_up():
    w, army, threats = watch([(U.STALKER, 20, 15), (U.STALKER, 50, 40)], [(20, 8), (24, 8)])
    w.step(threats)
    close, far = army.units()
    assert close.moves == [Point2((1, 1))] and far.moves == [Point2((24, 8))]


def test_ships_with_their_army_are_a_matter_for_all_of_us():
    w, army, threats = watch(stalkers(20), [(60, 50), (62, 50)], ground=[(60 + i % 5, 48) for i in range(20)])
    assert w.step(threats) == threats and not army.detached


def test_the_front_needs_everybody():
    w, army, threats = watch(stalkers(10), [(20, 8)], ground=[(60 + i % 5, 66) for i in range(40)])
    assert w.step(threats) == threats and not army.detached


def test_only_as_many_as_needed_while_a_ground_army_is_at_another_base():
    w, army, threats = watch(stalkers(24), [(20, 8), (24, 8)], ground=[(60 + i % 5, 66) for i in range(20)])
    left = w.step(threats)
    assert len(army.detached) == 10 and {e.type_id for e in left} == {U.MARINE}


def later(w, army, seconds, known):
    """The next look: nothing over our bases, and so many ships we know of."""
    army.bot.time, army.bot.state.game_loop = army.bot.time + seconds, army.bot.state.game_loop + round(22.4 * seconds)
    army.bot.scouting.army_book = {i: NS(type_id=U.BATTLECRUISER) for i in range(known)}
    w.step(Things())


def test_who_has_sent_a_ship_sends_the_next():
    w, army, threats = watch(stalkers(12), [(20, 8)])
    w.step(threats)
    assert len(army.detached) == 12
    later(w, army, 5, known=0)
    assert len(army.detached) == 5 and w.wanted() == 10                  # the next one jumps in the moment it is built
    w, army, _ = watch(stalkers(12), known=1)
    w.step(Things())
    later(w, army, 5, known=0)
    assert not army.detached and w.wanted() == 0                         # we only thought he had one


def test_the_watch_does_not_run_to_and_fro():
    w, army, threats = watch(stalkers(10), [(20, 8)], ground=[(60 + i % 5, 66) for i in range(40)])
    w.step(threats)
    assert not army.detached
    ships = Things([e for e in threats if e.is_flying])
    army.bot.time += 1
    assert w.step(ships) == ships and not army.detached
    army.bot.time += config.SHIP_BUSY
    assert w.step(ships) == [] and len(army.detached) == 10


def test_the_off_switch(monkeypatch):
    monkeypatch.setattr(config, "SHIPWATCH", False)
    w, army, threats = watch(stalkers(12), [(20, 8)])
    assert w.step(threats) == threats and not army.detached and w.short() == 0
