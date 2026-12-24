"""Flyers over our probes: who counts against them, who comes, and what the gateways make."""

from types import SimpleNamespace as NS

import pytest
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.units import Units

from bot import config
from bot.answer import Answer
from bot.army import Army, Mode
from bot.flak import Flak
from bot.scouting import ComingArmy
from bot.strike import Strike
from tests.stand_ins import NO_DROPS, NO_LINES, NO_SHIPS, NO_TEMPESTS

VALUE = {U.BANSHEE: 250.0, U.STALKER: 175.0, U.ZEALOT: 100.0, U.IMMORTAL: 375.0, U.MARINE: 50.0}
BASE, THEIRS = Point2((20, 20)), Point2((120, 120))


class Fake:
    is_ready, health, shield, health_max, shield_max, is_flying = True, 80, 80, 80, 80, False

    def __init__(self, tag, kind, at):
        self.tag, self.type_id, self.position = tag, kind, at
        self.is_flying = kind is U.BANSHEE

    def distance_to(self, other):
        return self.position.distance_to(getattr(other, "position", other))


def crowd(kind, n, at, first):
    return [Fake(first + i, kind, at) for i in range(n)]


def an_army(units, raid, mode=Mode.DEFEND, since=10.0):
    """Our units, and flyers (or others) at our bases for `since` seconds."""
    army = Army.__new__(Army)
    army.bot = NS(time=500.0, time_formatted="08:20", state=NS(game_loop=0), townhalls=NS(closest_distance_to=lambda u: u.distance_to(BASE)),
                  scouting=NS(army_book={}))
    ours = Units(units, army.bot)
    army.units, army.threats = lambda: ours, lambda: Units(raid, army.bot)
    army.value = lambda group: sum(VALUE[u.type_id] for u in group)
    army.pending = lambda t: 0
    army.detached, army.mode, army._raid_at, army.guarded, army._seen = {}, mode, 0.0, None, {}
    army.strike = NS(attacking=mode is Mode.DEFEND)
    army._raid_value, army.rally_point = army.value, lambda: BASE
    army.flak, army.drops, army.answer = Flak(army), NO_DROPS, NS(on=True)
    army.flak._since = army.flak._last = army.bot.time
    army.bot.time += min(since, config.FLAK_BREAK)
    army.flak._since = army.bot.time - since
    army._send_home = lambda guard, spot, raided, enough: guard
    army.sent = []
    army._micro = lambda group, *a, **k: army.sent.extend(group)
    return army


def test_units_that_cannot_shoot_up_do_not_count():
    # The ladder win over Reynard: 8 zealots and an immortal below a Banshee, all stalkers at the enemy's base.
    banshee = crowd(U.BANSHEE, 1, BASE, 900)
    below = crowd(U.ZEALOT, 8, BASE, 0) + crowd(U.IMMORTAL, 1, BASE, 50)
    assert an_army(below + crowd(U.STALKER, 12, THEIRS, 100), banshee).flak.short() == 250 * config.GUARD_RATIO
    assert an_army(below + crowd(U.STALKER, 3, BASE, 100), banshee).flak.short() < 0
    army = an_army(below, banshee)
    assert army.flak.wanted()
    army.pending = lambda t: 3
    assert not army.flak.wanted()       # those are on their way, also when they were ordered a moment ago in the same step
    assert an_army(below, crowd(U.MARINE, 8, BASE, 900)).flak.short() == 0      # marines are everybody's business


def test_off_switch(monkeypatch):
    monkeypatch.setattr(config, "FLAK", False)
    army = an_army(crowd(U.STALKER, 12, THEIRS, 0), crowd(U.BANSHEE, 2, BASE, 900))
    assert not army.flak.wanted() and army.flak.spot() is None and army.flak.keep(army.units(), 5) == set()


@pytest.mark.parametrize("since, called", [(1.0, 0), (10.0, 3)])
def test_stalkers_come_home_when_the_gateways_are_not_enough(since, called):
    army = an_army(crowd(U.ZEALOT, 8, BASE, 0) + crowd(U.ZEALOT, 5, Point2((60, 60)), 20) + crowd(U.STALKER, 12, THEIRS, 100),
                   crowd(U.BANSHEE, 1, BASE, 900), since=since)
    army.detached = {t: "strike" for t in [*range(20, 25), *range(100, 112)]}
    left = army._home_guard(army.threats())
    guard = [t for t, role in army.detached.items() if role == "homeguard"]
    assert len(guard) == called and all(t >= 100 for t in guard)
    assert not left         # the rest of the attack goes on


def test_a_raid_on_the_ground_still_takes_whoever_is_closest():
    army = an_army(crowd(U.ZEALOT, 10, Point2((60, 60)), 20) + crowd(U.STALKER, 12, THEIRS, 100), crowd(U.MARINE, 10, BASE, 900))
    army.detached = {t: "strike" for t in [*range(20, 30), *range(100, 112)]}
    army._home_guard(army.threats())
    guard = [t for t, role in army.detached.items() if role == "homeguard"]
    assert len(guard) == 8 and all(t < 30 for t in guard)


def test_a_mixed_raid_gets_both():
    raid = crowd(U.MARINE, 10, BASE, 900) + crowd(U.BANSHEE, 2, BASE, 950)
    army = an_army(crowd(U.ZEALOT, 10, Point2((60, 60)), 20) + crowd(U.STALKER, 20, THEIRS, 100), raid)
    army.detached = {t: "strike" for t in [*range(20, 30), *range(100, 120)]}
    army._home_guard(army.threats())
    guard = [t for t, role in army.detached.items() if role == "homeguard"]
    # Stalkers for the Banshees first, and they fight the marines too. Zealots alone used to be sent, the closest ones.
    assert sum(t >= 100 for t in guard) == 5 and len(guard) == 5


def test_when_everyone_attacks_the_units_at_home_join_the_guard():
    """They counted as enough, and then nobody gave them an order against the raid."""
    army = an_army(crowd(U.STALKER, 8, BASE, 0) + crowd(U.STALKER, 20, THEIRS, 100), crowd(U.MARINE, 10, BASE, 900), mode=Mode.ATTACK)
    army._home_guard(army.threats())
    assert {u.tag for u in army.sent} == {0, 1, 2, 3, 4}


def test_some_who_can_shoot_up_stay_when_we_know_of_flyers():
    army = an_army(crowd(U.STALKER, 10, BASE, 0) + crowd(U.ZEALOT, 4, BASE, 50), [])
    assert army.flak.keep(army.units(), 4) == set()
    army.bot.scouting.army_book = {1: NS(type_id=U.BANSHEE, value=250.0), 2: NS(type_id=U.MARINE, value=50.0)}
    assert len(army.flak.keep(army.units(), 4)) == 3
    assert len(army.flak.keep(army.units(), 2)) == 2        # never more than would stay anyway
    army.bot.scouting.army_book = {}        # those are dead, but he came once and will come again
    army.threats = lambda: Units(crowd(U.BANSHEE, 2, BASE, 900), army.bot)
    army.bot.time += 1
    army.flak.raiders()
    army.threats = lambda: Units([], army.bot)
    army.bot.time += 60
    assert len(army.flak.keep(army.units(), 9)) == 5


@pytest.mark.parametrize("stalkers", [0, 2])
def test_nobody_walks_under_what_he_cannot_hit(stalkers):
    stayed = []
    units = crowd(U.ZEALOT, 8, BASE, 0) + crowd(U.STALKER, stalkers, BASE, 50)
    raid = crowd(U.BANSHEE, 6, Point2((30, 20)), 900)
    for u in units + raid:
        u._proto, u.position_tuple = NS(pos=u.position), tuple(u.position)
    bot = NS(time=600.0, time_formatted="10:00", buried=NS(spots={}),
             _distance_units_to_pos=lambda units, p: [u.distance_to(p) for u in units])
    army = NS(bot=bot, value=lambda group: sum(VALUE[u.type_id] for u in group), _seen={}, _micro=lambda *a, **k: None,
              stay=lambda units, where, **k: stayed.extend(units), posts=NS(behind=lambda group: 0.0), drops=NO_DROPS, prey=frozenset)
    answered = Answer(army).send(Units(units, bot), raid, BASE, BASE)
    assert len(stayed) == 8 and all(u.type_id is U.ZEALOT for u in stayed)
    assert answered.rest.amount == stalkers and (answered.target is None) == (stalkers == 0)


def test_a_raid_the_guard_deals_with_does_not_turn_the_attack_around():
    # Six Mutalisks at our third base: 14 units turned back as a guard, and then the 34 others too, because "their army is
    # heading for us". 25 probes died while everybody was on the road.
    army = an_army(crowd(U.STALKER, 40, THEIRS, 0), crowd(U.BANSHEE, 5, BASE, 900))
    army.detached = {t: "strike" for t in range(40)}
    left = army._home_guard(army.threats())
    assert not left and army.guarded == (BASE, 1250.0)
    strike = Strike(army)
    army.bot.scouting.incoming_army = lambda: coming
    coming = ComingArmy(BASE, BASE.offset((5, 0)), 1250.0, army.bot.time)
    assert strike._home_in_trouble(left) is None
    coming = ComingArmy(BASE, BASE.offset((5, 0)), 4000.0, army.bot.time)       # the raid was only the front of an army
    assert "heading for us" in strike._home_in_trouble(left)
    coming = ComingArmy(BASE, BASE.offset((40, 0)), 1250.0, army.bot.time)      # somebody else, at another base
    assert "heading for us" in strike._home_in_trouble(left)
    army.guarded, coming = None, ComingArmy(BASE, BASE, 1250.0, army.bot.time)  # nobody turned back for it
    assert "heading for us" in strike._home_in_trouble(left)


def test_an_attack_does_not_turn_round_for_the_army_it_is_fighting():
    # They came out to meet us: 3,425 "heading for our bases", right in front of 37 of ours that had just killed 900 for 200.
    between = Point2((100, 20))
    army = an_army(crowd(U.STALKER, 40, between, 0), [])
    army.detached = {t: "strike" for t in range(40)}
    army._seen = {e.tag: (e, army.bot.time) for e in crowd(U.BANSHEE, 16, between.offset((8, 0)), 900)}
    strike = Strike(army)
    coming = ComingArmy(BASE, between.offset((8, 0)), 4000.0, army.bot.time)
    army.bot.scouting.incoming_army = lambda: coming
    assert strike._home_in_trouble([]) is None
    coming = ComingArmy(BASE, between.offset((8, 0)), 9000.0, army.bot.time)     # most of them are somewhere else already
    assert "heading for us" in strike._home_in_trouble([])
    coming = ComingArmy(BASE, between.offset((-40, 0)), 4000.0, army.bot.time)   # another group, past us
    assert "heading for us" in strike._home_in_trouble([])


@pytest.mark.parametrize("raided", [False, True])
def test_no_attack_starts_while_a_big_raid_is_at_home(raided):
    # It was called off in the same second, and the next one had to wait for a minute.
    army = an_army(crowd(U.STALKER, 40, BASE, 0), crowd(U.BANSHEE, 4, BASE, 900))
    army.closing_out, army.army_supply, army._attack_cooldown_until = lambda: True, lambda: 80, 0.0
    army.strike = NS(attacking=False, level=2)
    army._choose_mode(army.units(), raided)
    assert army.mode is (Mode.DEFEND if raided else Mode.ATTACK) and army._attack_cooldown_until == 0.0


def test_a_raid_without_walkers_is_worth_nothing_on_the_ground():
    # Found in a staged raid: six Mutalisks and nobody else, with some of their army seen a moment ago somewhere else.
    army = an_army([], [])
    army.bot.buried, army._seen = NS(spots={}), {7: (Fake(7, U.MARINE, THEIRS), army.bot.time)}
    army.answer, army._fought, army.posts = Answer(army), lambda: [], NS(behind=lambda group: 0.0)
    army.airwatch, army.shipwatch, army.tempests, army.linewatch = NS(prey=frozenset()), NO_SHIPS, NO_TEMPESTS, NO_LINES
    assert Army._raid_value(army, []) == 0.0
    assert Army._raid_value(army, crowd(U.BANSHEE, 2, BASE, 900)) == 500.0
