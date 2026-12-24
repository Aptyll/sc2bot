"""A Protoss who starts two gateways early and stays on one base: units first, our second base later (bot/two_gates.py)."""

from types import SimpleNamespace

import pytest
from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import config
from bot.build_read import EnemySnapshot, read_build
from bot.two_gates import TwoGates, base_due, one_base_army


MAIN, NATURAL = Point2((30, 30)), Point2((50, 80))


def read(starts, time=70, bases=1, race="Protoss"):
    return read_build(EnemySnapshot(race=race, time=time, bases=bases, starts=[(U.GATEWAY, s) for s in starts]))


@pytest.mark.parametrize("starts, time, bases, first", [
    ([33, 52], 60, 1, True),            # negativeZero and Deimos on the ladder
    ([33, 70], 75, 1, True),            # what most strong humans do
    ([33, 52], 130, 2, False),          # they have taken their second base
    ([33, 90], 95, 1, False),           # the second gateway of a normal opening
    ([33], 60, 1, False),
    ([33, 52], config.TWO_GATES_ABOVE_UNTIL + 1, 1, False)])
def test_two_early_gateways_and_no_second_base(starts, time, bases, first):
    assert read(starts, time, bases).response.gates_first is first
    assert not read(starts, time, bases, race="Terran").response.gates_first


def test_one_switch_turns_it_off(monkeypatch):
    monkeypatch.setattr(config, "TWO_GATES", False)
    assert not read([33, 52]).response.gates_first


@pytest.mark.parametrize("ours, theirs, due", [
    (1500, 1400, True), (1500, 1900, False),
    (1800, 2900, True),                 # our guess is too high: nobody makes that much from one base by 4:10
    (1700, 2900, False)])
def test_after_their_attack_the_second_base_waits_for_an_army_as_big_as_theirs(ours, theirs, due):
    assert base_due(250, ours, theirs) is due


def test_what_one_base_can_make():
    assert one_base_army(240) == config.ONE_BASE_ARMY[0] and one_base_army(300) > one_base_army(240) and one_base_army(0) == 0


class Crowd(list):
    @property
    def amount(self):
        return len(self)

    def filter(self, keep):
        return Crowd(u for u in self if keep(u))

    def of_type(self, t):
        return self.filter(lambda u: u.type_id is t)

    def exclude_type(self, t):
        return self.filter(lambda u: u.type_id is not t)


class Buildings(Crowd):
    @property
    def ready(self):
        return self.filter(lambda b: b.build_progress >= 1)


class Nexus(SimpleNamespace):
    def __call__(self, ability):
        self.orders.append(ability)

    def distance_to(self, p):
        return self.position.distance_to(p)


def game(gates=(1.0,), minerals=0, vespene=0, time=210, on=True, imminent=False, worth=1500.0, estimate=1500.0, here=0.0, near=99.0, coming=None,
         immortals=1, nexus=None, units=(), saving_for=None, immortal_due=None, had=1, seen=0.0, ago=0, elsewhere=True):
    """Our side of it: these gateways are built so far, our army is worth this much, theirs about that much. nexus: how far our second one is.
    had: the most bases we had at one time. seen: what we saw of them so many seconds ago that can be at our second base by now.
    elsewhere: a moment ago most of them stood on their half of the map."""
    army = SimpleNamespace(rush=SimpleNamespace(imminent=imminent, near_ratio=near), units=lambda: Crowd(units or [worth]),
                           threats=lambda: [here], value=lambda group: worth if units else sum(group), pending=lambda t: 0,
                           rally_point=lambda: Point2((50, 50)))
    second = [] if nexus is None else [Nexus(tag=2, position=NATURAL, build_progress=nexus, orders=[])]
    halls = Buildings([Nexus(tag=1, position=MAIN, build_progress=1, orders=[]), *second])
    halls.not_ready = halls.filter(lambda n: n.build_progress < 1)
    bot = SimpleNamespace(
        time=time, time_formatted="3:30", state=SimpleNamespace(game_loop=0), minerals=minerals, vespene=vespene, army=army,
        layout=SimpleNamespace(main={(40, 40)}), townhalls=halls, start_location=MAIN, economy=SimpleNamespace(unsafe_bases=set()),
        structures=lambda t: Buildings(SimpleNamespace(build_progress=g) for g in gates),
        scouting=SimpleNamespace(read=SimpleNamespace(response=SimpleNamespace(gates_first=on)), army_estimate=lambda: estimate,
                                 incoming_army=lambda: coming and SimpleNamespace(value=coming),
                                 could_be_at=lambda where, seconds: seen if where == NATURAL and ago <= seconds else 0.0,
                                 army_located=lambda: elsewhere is not None, army_over_there=lambda: bool(elsewhere)))
    macro = SimpleNamespace(bot=bot, bases=len(halls), most_bases=max(had, halls.ready.amount), count=lambda t: len(gates), immortals=lambda: immortals,
                            saving_for=saving_for, immortal_due=lambda: immortal_due)
    plan = TwoGates(macro)
    plan.waited = True
    return plan


@pytest.mark.parametrize("gates, minerals, now", [
    ((0.45,), 30, True),                # 25 seconds bring what the core costs
    ((0.45,), 10, False),
    ((0.9,), 160, False),               # the core has to be paid for in five seconds
    ((0.9,), 260, True),
    ((0.9, 0.1), 900, False),
    ((), 900, False)])
def test_the_second_gateway_leaves_the_money_for_the_core(gates, minerals, now):
    assert game(gates=gates, minerals=minerals).second_gateway() is now


def test_our_second_base_comes_before_more_units_once_they_have_theirs():
    plan = game(time=140, worth=400.0)
    plan.waited = False
    assert plan.on and plan.above and not plan.over()
    plan.bot.scouting.read.response.gates_first = False         # the scout has seen theirs
    plan.bot.state.game_loop += 1
    assert not plan.on and not plan.above and plan.over()
    plan.bot.state.game_loop, plan.macro.most_bases = 2, 2      # we have two
    assert not plan.over()
    assert game(time=250, had=2).over() and not game(time=250, had=2, worth=1000.0).over()      # they shot it down: first an army as big as theirs
    quiet = game(on=False)
    quiet.waited = False
    assert not quiet.on and not quiet.over()                    # we never waited: the usual order


@pytest.mark.parametrize("options, over", [
    ({}, True), ({"time": 170}, False), ({"imminent": True}, False),
    ({"time": 170, "minerals": 260}, True), ({"time": 140, "minerals": 460}, False),    # the money for it lies there
    ({"immortals": 0}, False), ({"immortals": 0, "time": 220}, True),       # the first immortal comes before it, but not forever
    ({"here": 600.0}, False),                                   # they stand in front of it
    ({"near": 1.3}, False)])                                    # they are on their way, and we beat them only just
def test_the_wait_ends_after_the_first_immortal(options, over):
    plan = game(**options)
    assert plan.on is not options.get("imminent", False)
    assert plan.over() is over


def test_after_an_attack_we_look_at_the_armies_first():
    for worth, time, over in ((1400.0, 240, False), (1550.0, 240, True), (1400.0, config.TWO_GATES_BASE_ANYWAY, True)):
        plan = game(worth=worth, estimate=1500.0, time=time)
        plan.met = True
        assert plan.over() is over


@pytest.mark.parametrize("options, cancelled", [
    ({"coming": 900.0}, True), ({"coming": 350.0}, False), ({}, False),
    ({"coming": 900.0, "nexus": 0.97}, False),                  # nearly finished
    ({"coming": 900.0, "worth": 2200.0}, False),                # we beat them anyway
    ({"coming": 900.0, "on": False}, False)])                   # they have a second base too: no attack with everything
def test_our_second_nexus_is_cancelled_when_their_army_comes(options, cancelled):
    plan = game(**{"nexus": 0.5, "time": 235, **options})
    plan.call_off()
    assert plan.bot.townhalls.not_ready[0].orders == ([AbilityId.CANCEL_BUILDINPROGRESS] if cancelled else [])
    assert plan.met is cancelled


def test_no_more_probes_than_one_base_needs_until_the_second_one_is_nearly_finished():
    for options, most in (({}, config.TWO_GATES_PROBES), ({"nexus": 0.3}, config.TWO_GATES_PROBES), ({"nexus": 0.7}, config.MAX_WORKERS),
                          ({"nexus": 0.3, "on": False}, config.MAX_WORKERS), ({"nexus": 1}, config.MAX_WORKERS),
                          ({"nexus": 0.7, "worth": 1200.0}, config.TWO_GATES_PROBES_WEAKER)):      # they are stronger
        assert game(**options).most_probes() == most
    besieged = game(nexus=1, worth=1200.0)
    besieged.bot.economy.unsafe_bases = {2}                 # none for a base that they stand in front of
    assert besieged.most_probes() == config.TWO_GATES_PROBES


def test_the_army_stays_on_the_ramp_when_our_second_base_is_finished_before_theirs():
    assert game(nexus=1).above and not game(nexus=1, on=False).above and not game(nexus=1, imminent=True).above
    few, many, elsewhere = Crowd([enemy(50, 70, 600.0)]), Crowd([enemy(50, 70, 900.0)]), Crowd([enemy(20, 90, 900.0)])
    assert game(nexus=0.8, worth=1500.0).who_comes_up(few) == []        # nothing to lose down there yet: we take the money back
    for threat, ours, given_up in ((few, few, set()), (many, [], {2}), (elsewhere, [], set())):
        plan = game(nexus=1, worth=1500.0)
        assert plan.who_comes_up(threat) == ours and plan.bot.economy.unsafe_bases == given_up      # its probes mine in the main then


def test_the_first_few_of_many_are_not_met_below_our_ramp():
    few = Crowd([enemy(50, 70, 600.0)])
    for elsewhere, ours, given_up in ((True, few, set()), (False, [], {2}), (None, [], {2})):       # None: we have not seen the others lately
        plan = game(nexus=1, worth=1500.0, elsewhere=elsewhere)
        assert plan.who_comes_up(few) == ours and plan.bot.economy.unsafe_bases == given_up
    strong = game(nexus=1, worth=2100.0, estimate=1500.0, elsewhere=False)
    assert strong.who_comes_up(few) == few and not strong.bot.economy.unsafe_bases


def test_no_probes_go_where_many_of_them_stood_a_moment_ago():
    for ago, given_up in ((10, {2}), (20, set())):
        plan = game(nexus=1, worth=1500.0, seen=900.0, ago=ago, elsewhere=False)
        assert plan.who_comes_up(Crowd()) == [] and plan.bot.economy.unsafe_bases == given_up


def test_late_in_the_game_the_army_goes_down_once_it_is_as_strong_as_theirs():
    late = config.TWO_GATES_UNTIL + 5
    plan = game(nexus=1, time=late, worth=2000.0, estimate=3000.0)
    assert plan.above and not game(time=late).on
    plan.bot.scouting.army_estimate = lambda: 1900.0
    assert not plan.above
    plan.bot.scouting.army_estimate = lambda: 3000.0
    assert not plan.above                       # and stays there
    assert game(nexus=1, time=late - 60, worth=2000.0, estimate=1900.0).above


@pytest.mark.parametrize("options, due", [
    ({"vespene": 120, "saving_for": U.NEXUS}, True), ({"vespene": 90, "saving_for": U.NEXUS}, False), ({"vespene": 120}, False),
    ({"vespene": 260}, True), ({"vespene": 150, "saving_for": U.NEXUS, "immortal_due": U.IMMORTAL}, False),
    ({"vespene": 260, "units": [U.STALKER] * 5 + [U.SENTRY]}, False), ({"vespene": 260, "units": [U.STALKER] * 6 + [U.SENTRY]}, True),
    ({"vespene": 260, "units": [U.STALKER] * 9 + [U.SENTRY] * 2}, False), ({"vespene": 260, "on": False}, False)])
def test_sentries_from_gas_that_nothing_else_needs(options, due):
    options.setdefault("units", [U.STALKER] * 4)
    options["units"] = [SimpleNamespace(type_id=t) for t in options["units"]]
    assert game(**options).sentry_due() is due


def enemy(x, y, value=300.0, flying=False):
    class Enemy(float):
        position, is_flying = Point2((x, y)), flying
    return Enemy(value)


def test_nobody_walks_down_to_an_army_that_is_not_much_smaller():
    below, close, inside, above = enemy(50, 70), enemy(50, 58), enemy(40, 40), enemy(50, 80, flying=True)
    known = Crowd([below, close, inside, above])
    assert game(worth=1500.0, estimate=1500.0).who_comes_up(known) == [close, inside, above]
    assert game(worth=2100.0, estimate=1500.0).who_comes_up(known) == known             # clearly stronger: everybody goes
    assert game(worth=2100.0, estimate=500.0).who_comes_up(Crowd([enemy(50, 70, 1600.0)])) == []        # what we see counts too
    assert game().who_comes_up(Crowd()) == []
