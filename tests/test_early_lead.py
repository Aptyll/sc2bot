"""Attacking before the usual time because their army is far smaller than ours."""

from types import SimpleNamespace as NS

import pytest
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import config
from bot.scouting import estimate_army
from bot.strike import Phase, Strike, early_lead
from tests.stand_ins import OPEN_GATE


class _Units(list):
    amount = property(len)
    tags = property(lambda self: {u.tag for u in self})

    def tags_not_in(self, tags):
        return _Units(u for u in self if u.tag not in tags)

    def tags_in(self, tags):
        return _Units(u for u in self if u.tag in tags)

    def of_type(self, types):
        return _Units(u for u in self if u.type_id in types)

    def exclude_type(self, types):
        return _Units(u for u in self if u.type_id not in types)

    def filter(self, keep):
        return _Units(u for u in self if keep(u))


def _army(stalkers, sentries=0, shield=80, time=360.0, estimate=1000.0, fresh=True, located=True, proxy=False, holding=False):
    """Just enough of a game for Strike to decide whether it may leave early."""
    units = _Units(NS(tag=i, type_id=U.STALKER if i < stalkers else U.SENTRY, shield=shield, shield_max=80,
                      distance_to=lambda _: 0.0) for i in range(stalkers + sentries))
    bot = NS(time=time, time_formatted="06:00", state=NS(upgrades=set()), pvp=None, pvt=None, macro=NS(holding=lambda: holding), gate=OPEN_GATE,
             scouting=NS(army_info_fresh=lambda: fresh, army_located=lambda: located, army_estimate=lambda: estimate, army_seen=lambda: estimate,
                         first_seen={}))
    return Strike(NS(bot=bot, units=lambda: units, detached={}, posts=NS(active=False), rally_point=lambda: None,
                     flak=NS(keep=lambda home, most: set()), march=NS(lures=lambda name, group, enemies, hall=None: {}),
                     rush=NS(unfinished=proxy), closing_out=lambda: False, second_front=False,
                     value=lambda group: sum(175 if u.type_id is U.STALKER else 150 for u in group)))


@pytest.fixture(autouse=True)
def switched_on(monkeypatch):
    monkeypatch.setattr(config, "EARLY_LEAD", True)


def test_yenniku_at_6_50():
    # Ladder loss of 2026-12-23: our phoenix had just seen all of their 425 of army. We had 2,800 and stayed home.
    assert early_lead(group=2100, theirs=estimate_army([(425, 0)]))


def test_goes_when_far_ahead():
    assert _army(stalkers=15)._ahead_early()


def test_against_protoss_a_smaller_lead_is_enough():
    # Practice Protoss on World of Sleepers: 5,325 against 3,453 as we thought (really about 2,750) at 6:22, and nobody went until 10:00.
    strike = _army(stalkers=33, estimate=3450.0)        # two stay home: 5,425 against 4,125 on arrival
    assert not strike._ahead_early()
    strike.bot.pvp = object()
    assert strike._ahead_early()
    even = _army(stalkers=33, estimate=4300.0)
    even.bot.pvp = object()
    assert not even._ahead_early()


def test_the_entrance_opens_before_it_goes():
    strike = _army(stalkers=15)
    strike.bot.gate = NS(shut=True, asked_at=-99.0)
    assert not strike._ahead_early() and strike.bot.gate.asked_at == 360.0
    strike.bot.gate.shut = False
    assert strike._ahead_early()


def test_their_army_counts_as_it_will_be_when_we_get_there(monkeypatch):
    # Ladder game against Enyo: 2,357 against about 1,300 at 5:58, against 3,575 when we would have arrived.
    enyo = {"stalkers": 15, "estimate": 1300.0}
    assert not _army(**enyo)._ahead_early()
    monkeypatch.setattr(config, "EARLY_LEAD_WALK", 0)
    assert _army(**enyo)._ahead_early()


def test_hidden_gateways_next_to_us_come_first():
    assert not _army(stalkers=11, proxy=True)._ahead_early()


def test_stays_while_an_attack_from_two_bases_is_on_its_way():
    assert not _army(stalkers=15, holding=True)._ahead_early()


def test_stays_against_a_normal_army():
    assert not _army(stalkers=11, estimate=1600)._ahead_early()


@pytest.mark.parametrize("why", [{"fresh": False}, {"located": False}, {"time": config.EARLY_LEAD_FROM - 1},
                                 {"time": config.STRIKE_FROM}])
def test_never_on_a_guess_or_outside_its_time(why):
    assert not _army(stalkers=20, **why)._ahead_early()


def test_too_few_or_hurt_units_stay_home():
    few = config.EARLY_LEAD_UNITS + config.EARLY_LEAD_KEEP - 1
    assert not _army(stalkers=few, estimate=100)._ahead_early()
    assert _army(stalkers=few + 1, estimate=100)._ahead_early()
    assert not _army(stalkers=20, estimate=100, shield=10)._ahead_early()


def test_sentries_guard_home_when_not_everyone_goes(monkeypatch):
    monkeypatch.setattr(config, "EARLY_LEAD_ALL", False)
    strike = _army(stalkers=9, sentries=3)
    strike.early = True
    assert {u.type_id for u in strike._spare(config.EARLY_LEAD_UNITS)} == {U.STALKER}
    assert len(strike._spare(config.EARLY_LEAD_UNITS)) == 9


def test_everyone_goes_except_two(monkeypatch):
    monkeypatch.setattr(config, "EARLY_LEAD_ALL", True)
    strike = _army(stalkers=9, sentries=3)
    strike.early = True
    group = strike._spare(config.EARLY_LEAD_UNITS)
    assert len(group) == 12 - config.EARLY_LEAD_KEEP
    assert sum(u.type_id is U.SENTRY for u in group) == 3


def _with_lookouts(stalkers, **roles):
    """roles: how many of them are out as what, e.g. picket=3."""
    strike = _army(stalkers=stalkers, estimate=900)
    tags = iter(range(stalkers))
    strike.army.detached.update({next(tags): role for role, n in roles.items() for _ in range(n)})
    return strike


def test_lookouts_go_along(monkeypatch):
    # 6:00 against a copy of yenniku: 3,175 of army against 1,400, and only 1,850 counted because the rest watched the map.
    strike = _with_lookouts(18, picket=3, rover=2, tower=1)
    assert strike._ahead_early()
    assert len(strike._spare(config.EARLY_LEAD_UNITS)) == 18 - config.EARLY_LEAD_KEEP
    monkeypatch.setattr(config, "EARLY_EVERYONE", False)
    assert not strike._ahead_early()


def test_the_guard_of_the_mineral_line_stays_and_counts():
    strike = _with_lookouts(12, picket=3, guard=1)
    strike.early = True
    group = strike._spare(config.EARLY_LEAD_UNITS)
    guard = next(t for t, role in strike.army.detached.items() if role == "guard")
    assert guard not in {u.tag for u in group}
    assert len(group) == 12 - config.EARLY_LEAD_KEEP


def test_later_attacks_leave_the_lookouts_where_they_are():
    strike = _with_lookouts(30, picket=3)
    pickets = {t for t, role in strike.army.detached.items() if role == "picket"}
    assert not pickets & {u.tag for u in strike._spare(config.STRIKE_MIN_UNITS)}


def test_nobody_is_sent_out_to_watch_while_an_early_attack_lasts():
    strike = _army(stalkers=12)
    strike.early = True
    for phase in Phase:
        strike.phase = phase
        assert strike.takes_everyone == (phase in (Phase.GATHER, Phase.ATTACK))
    strike.early, strike.phase = False, Phase.ATTACK
    assert not strike.takes_everyone


def test_turns_back_when_the_scouts_find_more():
    strike = _army(stalkers=10, estimate=1500)
    assert strike._still_ahead(strike.army.units())
    strike.bot.scouting.army_estimate = lambda: 2500        # only the clock: nobody saw more of them
    assert strike._still_ahead(strike.army.units())
    strike.bot.scouting.army_seen = lambda: 2500
    assert not strike._still_ahead(strike.army.units())


def test_gathering_is_no_waiting_for_stragglers():
    # 27 units gathered for 10 s. The first look on the way counted these as waiting, more than the 8 s allowed, and left 11 behind.
    strike = _army(stalkers=9)
    spot = Point2((50, 50))
    strike.army.rally_point = lambda: spot
    strike.army.judge = NS(on=False)
    strike.army.gathered = lambda group, where: all(u.position.distance_to(where) < 12 for u in group)
    group = [NS(position=spot) for _ in range(9)]
    strike.phase, strike._since, strike._stepped = Phase.GATHER, strike.bot.time - 10, strike.bot.time - 10
    strike._gather(group)
    assert strike.phase is Phase.ATTACK and strike._stepped == strike.bot.time


def test_a_small_attack_can_call_it_home():
    strike = _army(stalkers=10)
    assert strike._recall_value() == config.STRIKE_RECALL_VALUE
    strike.early = True
    assert strike._recall_value() < config.STRIKE_RECALL_VALUE


# ------------------------------------------------------------- the same rule later in the game --
def _later(stalkers, supply=150, seen=0.0, lead=False, protoss=False, **about):
    """After 10:00 with a base of theirs known. seen: what we saw of their army in the last minute. lead: full and ahead."""
    strike = _army(stalkers=stalkers, **{"time": config.STRIKE_FROM + 60, **about})
    bot, army = strike.bot, strike.army
    bot.supply_used, bot.townhalls, bot.pvp = supply, NS(ready=NS(amount=3)), object() if protoss else None
    bot.scouting.units = {1: NS(type_id=U.MARINE, value=seen)}
    bot.scouting.incoming_army = lambda: None
    bot.state.score = NS(killed_value_units=0, killed_value_structures=0)
    army.has_lead, army.worms = lambda ours: lead, NS(here=lambda: False)
    army.judge = NS(damage_done=lambda: 0.0)
    strike._bases = lambda: [NS(position=Point2((100, 100)))]
    strike._next_target = lambda bases, middle=None: bases[0]
    strike._maybe_launch(_Units())
    return strike


def _left(strike):
    return sum(role == "strike" for role in strike.army.detached.values())


def test_everyone_goes_when_far_ahead_also_below_full_supply():
    # TYPHON on the ladder, 11:43: 7,225 of army against 3,750, and 2,100 left. Everyone went at 12:45 and won.
    strike = _later(stalkers=41, estimate=3750, seen=3000)
    assert strike.phase is Phase.GATHER and strike.pressing
    assert _left(strike) == 41 - config.PRESS_HOME_MIN


def test_a_part_stays_home_when_everyone_would_be_too_few(monkeypatch):
    about = {"stalkers": 41, "estimate": 5500, "seen": 3000}
    assert _later(**about).phase is Phase.IDLE
    full = _later(supply=config.PRESS_SUPPLY, **about)
    assert full.phase is Phase.GATHER and not full.pressing and 20 < _left(full) < 35      # we can't grow: a part goes
    # Double-income Protoss, 11:19: a second after "not enough" the last look was too old, and 19 units left all the same.
    assert _later(located=False, **about).phase is Phase.IDLE
    monkeypatch.setattr(config, "ALL_OR_NOBODY", False)
    assert _later(**about).phase is Phase.GATHER


def test_against_protoss_no_part_goes_at_full_supply_either(monkeypatch):
    # Practice Protoss on Disco Bloodbath at 9:41: 28 units met all of theirs and lost 4,225 for 1,475.
    about = {"stalkers": 41, "estimate": 6500, "seen": 6000, "supply": config.PRESS_SUPPLY}
    assert _later(**about).phase is Phase.GATHER
    waits = _later(protoss=True, **about)
    assert waits.phase is Phase.IDLE and waits.outnumbered      # so the Zealots raid instead once the bank is full (bot/runby.py)
    everyone = _later(protoss=True, lead=True, **about)
    assert everyone.pressing and _left(everyone) == 41 - config.PRESS_HOME_MIN
    monkeypatch.setattr(config, "PVP_EVERYONE", False)
    assert _later(protoss=True, **about).phase is Phase.GATHER


def test_outnumbered_means_that_only_their_army_keeps_us_home():
    # Then, full and rich, the Zealots raid their bases instead (bot/runby.py).
    full = config.PRESS_SUPPLY
    assert _later(stalkers=41, estimate=9000, seen=9000, supply=full).outnumbered
    assert not _later(stalkers=41, estimate=5500, seen=3000, supply=full).outnumbered      # it left
    resting = _later(stalkers=41, estimate=9000, seen=9000, supply=full)
    resting.next_at = resting.bot.time + 30             # the last one just came home
    resting._maybe_launch(_Units())
    assert not resting.outnumbered


def test_a_part_looks_for_an_army_we_should_beat_but_lost_sight_of():
    strike = _later(stalkers=41, estimate=3750, seen=3000, located=False)
    assert strike.phase is Phase.GATHER and not strike.pressing and 20 < _left(strike) < 35


def test_full_and_ahead_is_still_enough():
    strike = _later(stalkers=41, supply=190, estimate=5000, seen=5000, lead=True)
    assert strike.pressing and _left(strike) == 41 - config.PRESS_HOME_MIN


def test_an_early_attack_goes_on_with_everyone_after_ten_minutes():
    strike = _army(stalkers=20, time=config.STRIKE_FROM)
    strike.phase, strike.early, strike.army.mode = Phase.RETREAT, True, None
    strike.units = lambda: strike.army.units()
    strike.bot.calculate_unit_value = lambda _: NS(minerals=125, vespene=50)
    strike._retreat = lambda group: None
    strike.step(_Units())
    assert strike.pressing and not strike.early


# ---------------------------------------------------------------- what they hit --
def _on_the_way(early=True, **bases):
    """A group on its way to a main at (150, 50). bases: name -> (x, y) of their other town halls we know of."""
    strike = _army(stalkers=9)
    strike.early, strike.target = early, Point2((150, 50))
    halls = {"main": (150, 50), **bases}
    strike.bot.scouting.structures = {i: NS(type_id=U.NEXUS, position=Point2(p)) for i, p in enumerate(halls.values())}
    return strike


def test_a_base_on_the_way_comes_first():
    strike = _on_the_way(natural=(125, 60))
    strike._turn_to_closer_base(Point2((80, 50)))
    assert strike.target == Point2((150, 50))            # still far from both
    strike._turn_to_closer_base(Point2((115, 52)))
    assert strike.target == Point2((125, 60))            # 13 away, their main is 35 away
    strike._turn_to_closer_base(Point2((140, 52)))
    assert strike.target == Point2((125, 60))            # and it stays that one


def test_later_attacks_keep_the_base_they_chose():
    strike = _on_the_way(early=False, natural=(125, 60))
    strike._turn_to_closer_base(Point2((115, 52)))
    assert strike.target == Point2((150, 50))


def _spots(kind, *points):
    units = [NS(tag=(kind, p), type_id=kind, position=Point2(p), can_be_attacked=True) for p in points]
    for u in units:
        u.distance_to = lambda o, u=u: u.position.distance_to(getattr(o, "position", o))
        u.target_in_range = lambda o, bonus=0.0, u=u: u.distance_to(o) <= 7 + bonus
    return units


class _Field(_Units):
    def filter(self, keep):
        return _Field(u for u in self if keep(u))

    def closer_than(self, radius, where):
        return _Field(u for u in self if u.distance_to(where) < radius)

    def of_type(self, types):
        return _Field(u for u in self if u.type_id in types)

    def exclude_type(self, types):
        return _Field(u for u in self if u.type_id not in types)


def test_a_probe_far_off_draws_nobody_away_from_the_group():
    strike = _on_the_way()
    group = _Field(_spots(U.STALKER, (100, 50), (103, 50)))
    probe = _spots(U.PROBE, (111, 50))
    strike.army.enemy_fighters = lambda: _Field(probe)
    assert not strike._fighting(group)                   # 11 and 8 away
    probe[0].position = Point2((110, 50))
    assert list(strike._fighting(group)) == [group[1]]   # 7 away: shoot it
    strike.army.enemy_fighters = lambda: _Field(_spots(U.STALKER, (111, 50)))
    assert len(strike._fighting(group)) == 2             # a soldier that close is a fight
    strike.early = False
    strike.army.enemy_fighters = lambda: _Field(_spots(U.PROBE, (111, 50)))
    assert len(strike._fighting(group)) == 2             # as before in later attacks
    # A single enemy that somebody else goes for (bot/march.py) is no fight for those who don't reach it.
    zealot = _spots(U.ZEALOT, (111, 50))
    strike.army.enemy_fighters = lambda: _Field(zealot)
    strike.army.march.lures = lambda name, group, enemies, hall=None: {zealot[0].tag: {group[0].tag}}
    assert list(strike._fighting(group)) == [group[0]]


def test_past_lookouts_only_who_has_one_in_range_shoots():
    strike = _on_the_way()
    group = _Field(_spots(U.STALKER, (100, 50), (103, 50)))
    strike.army.enemy_fighters = lambda: _Field(_spots(U.STALKER, (110, 50)))
    assert len(strike._fighting(group)) == 2
    assert list(strike._in_range(strike._fighting(group))) == [group[1]]      # the other one walks on with everybody else


def test_new_units_follow_in_small_packs_and_nearly_all_of_them():
    strike = _army(stalkers=15)
    strike.phase, strike.early, strike._raid = Phase.ATTACK, True, 0.0
    strike.bot.templar = NS(busy=lambda u: False)
    strike.army.detached.update({i: "strike" for i in range(9)})
    group = strike.units()
    assert group.amount == 9
    assert strike._reinforce(group)
    assert sum(1 for r in strike.army.detached.values() if r == "strike") == 9 + 4      # two stay home
    assert not strike._reinforce(strike.units())                                       # not one by one
