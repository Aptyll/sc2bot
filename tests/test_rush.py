"""Decisions of the early rush defense (bot/rush.py) that need no running game."""

from types import SimpleNamespace

from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import config
from bot.build_read import Signal
from bot.combat import Side
from bot.rush import (ZEALOT, RushDefense, all_workers, brings_roaches, group_up, mostly_melee, on_its_way_to_build, on_our_half,
                      on_our_side, only_an_opening, out_of_reach, probes_to_win, ratio_at_proxy, stays_home, worth_cancelling)


def test_zerglings_and_zealots_are_melee_rushes():
    assert mostly_melee({U.ZERGLING: 500})
    assert mostly_melee({U.ZEALOT: 300, U.STALKER: 100})
    assert not mostly_melee({U.ZERGLING: 100, U.ROACH: 300})
    assert not mostly_melee({U.MARINE: 400})
    assert not mostly_melee({})


def test_workers_come_along_with_both_kinds():
    assert mostly_melee({U.ZERGLING: 150, U.DRONE: 400})    # an early pool with its drones
    assert mostly_melee({U.PROBE: 600})                     # a worker rush
    assert not mostly_melee({U.MARINE: 150, U.SCV: 550})    # marines behind SCVs


def test_probes_bunch_up_only_against_a_worker_rush(monkeypatch):
    def attackers(**counts):
        return [SimpleNamespace(type_id=U[name]) for name, n in counts.items() for _ in range(n)]

    assert all_workers(attackers(SCV=5))
    assert not all_workers(attackers(SCV=4))                # the last ones are chased
    assert not all_workers(attackers(SCV=11, MARINE=1))
    assert not all_workers([])
    monkeypatch.setattr(config, "BUNCH_WORKERS", False)
    assert not all_workers(attackers(SCV=12))


def test_a_flood_with_roaches_is_met_with_stalkers():
    # Known at 4:19 of a roach and ravager attack: 18 zerglings, 4 roaches. It read as a flood, and the bot made ten zealots.
    assert brings_roaches({U.ZERGLING: 18 * 25, U.ROACH: 4 * 100})
    assert brings_roaches({U.ZERGLING: 26 * 25, U.ROACH: 200, U.RAVAGER: 200, U.DRONE: 2000})
    assert not brings_roaches({U.ZERGLING: 24 * 25, U.ROACH: 100})
    assert not brings_roaches({U.ZERGLING: 24 * 25})
    assert not brings_roaches({})
    rush = SimpleNamespace(roaches=False)
    assert RushDefense.flood_mix.fget(rush)["zealot"] > 0.5
    rush.roaches = True
    assert RushDefense.flood_mix.fget(rush)["stalker"] > 0.5


def test_the_group_does_not_form_and_break_up_around_one_number():
    between = (config.RUSH_GROUP_BELOW + config.RUSH_GROUP_UNTIL) / 2
    assert not group_up(between, before=False)
    assert group_up(between, before=True)
    assert group_up(config.RUSH_GROUP_BELOW - 0.1, before=False)
    assert not group_up(config.RUSH_GROUP_UNTIL + 0.1, before=True)


def test_one_zergling_far_from_our_army_does_not_call_everybody():
    # 4:47 on Torches: it was in our main, all 14 units stood at the natural, so nobody near counted as nobody at all.
    assert group_up(0.0, before=False, everybody=1.1)            # 36 zerglings: a real rush
    assert not group_up(0.0, before=False, everybody=40.0)
    assert group_up(0.0, before=True, everybody=config.RUSH_CRUSH + 0.1)
    assert not group_up(0.0, before=True, everybody=config.RUSH_CRUSH * config.RUSH_CRUSH_UNTIL + 0.1)


def test_only_as_many_probes_as_needed():
    army, probe, enemy = Side(20.0, 320.0), Side(4.7, 40.0), Side(56.0, 450.0)
    few = probes_to_win(army, probe, enemy, 30, 1.0)
    many = probes_to_win(army, probe, enemy, 30, 1.4)
    assert few is not None and many is not None and 0 < few < many
    assert probes_to_win(army, probe, enemy, few - 1, 1.0) is None


def test_no_probes_when_the_army_wins_alone():
    assert probes_to_win(Side(100.0, 2000.0), Side(4.7, 40.0), Side(20.0, 200.0), 20, 1.6) == 0


def test_proxies_and_hatcheries_next_to_us_are_on_our_side():
    assert on_our_side(0, 120, hall=True)          # a hatchery on our natural
    assert on_our_side(35, 90, hall=False)         # barracks on the way to our natural
    assert not on_our_side(45, 110, hall=True)     # their third on a small map
    assert not on_our_side(50, 60, hall=False)     # half way between us
    assert not on_our_side(100, 5, hall=False)


def zealots(n: int) -> Side:
    return Side(ZEALOT.dps * n, ZEALOT.hp * n)


def test_units_from_gateways_come_out_one_at_a_time():
    """Three zealots and four gateways are not seven zealots: the group goes on instead of turning around."""
    assert ratio_at_proxy(zealots(9), zealots(3), 4) > config.CLEAR_START
    assert config.CLEAR_STOP < ratio_at_proxy(zealots(7), zealots(3), 4) < config.CLEAR_START    # stays, but would not go
    assert ratio_at_proxy(zealots(7), zealots(7), 0) == 1.0
    assert ratio_at_proxy(zealots(7), zealots(7), 4) < config.CLEAR_STOP
    assert ratio_at_proxy(zealots(2), Side(), 4) < config.CLEAR_STOP      # two units don't walk into four gateways


def test_only_a_dying_building_is_cancelled():
    assert worth_cancelling(0.5, 100, 2000)
    assert not worth_cancelling(0.5, 900, 2000)
    assert not worth_cancelling(0.02, 110, 2000)   # just placed


def test_an_early_pool_is_over_once_its_zerglings_are_beaten():
    clear, supply = config.POOL_OVER_RATIO + 0.1, config.POOL_OVER_SUPPLY
    assert only_an_opening(clear, supply, expanded=True, before=False)
    assert not only_an_opening(clear, supply, expanded=False, before=False)      # no second base seen: a bit more army first
    assert only_an_opening(clear, config.POOL_OVER_SUPPLY_BLIND, expanded=False, before=False)
    assert not only_an_opening(config.POOL_OVER_RATIO - 0.1, 20, expanded=True, before=False)
    assert only_an_opening(config.POOL_OVER_RATIO - 0.1, 2, expanded=False, before=True)    # one more zergling: no way back
    assert not only_an_opening(config.POOL_OVER_UNTIL_RATIO - 0.1, 20, expanded=True, before=True)


def test_an_early_pool_that_stays_at_home_is_over_sooner(monkeypatch):
    seen = dict(time=config.POOL_AT_HOME_FROM, supply=4, expanded=True, fighters=6, coming=0)
    assert stays_home(**seen)
    assert stays_home(**{**seen, "coming": 1})                    # it only looks around
    assert not stays_home(**{**seen, "coming": 6})                # here they come
    assert not stays_home(**{**seen, "expanded": False})          # what else did the money go into?
    assert not stays_home(**{**seen, "fighters": 12})
    assert not stays_home(**{**seen, "supply": 2})
    assert not stays_home(**{**seen, "time": 100})                # nobody could have started a second base yet
    monkeypatch.setattr(config, "POOL_AT_HOME", False)
    assert not stays_home(**seen)


def test_the_army_waits_where_no_cannon_reaches():
    natural, ramp, main = Point2((40, 40)), Point2((40, 60)), Point2((40, 80))
    assert out_of_reach([natural, ramp, main], []) == natural
    assert out_of_reach([natural, ramp, main], [Point2((44, 40))]) == ramp
    assert out_of_reach([natural, ramp, main], [Point2((44, 40)), Point2((42, 66)), Point2((40, 78))]) == ramp


def test_a_probe_with_a_building_order_is_left_alone():
    def probe(*names):
        return SimpleNamespace(orders=[SimpleNamespace(ability=SimpleNamespace(id=AbilityId[n])) for n in names])
    assert on_its_way_to_build(probe("PROTOSSBUILD_NEXUS"))
    assert not on_its_way_to_build(probe("HARVEST_GATHER"))
    assert not on_its_way_to_build(probe())


def test_an_army_on_its_way_is_on_our_half():
    ours, theirs = [Point2((30, 30)), Point2((30, 55))], [Point2((150, 130)), Point2((150, 105))]
    assert on_our_half(Point2((70, 60)), ours, theirs)
    assert not on_our_half(Point2((140, 100)), ours, theirs)     # a stalker in front of their natural


def test_probes_do_not_gather_for_banelings():
    def crowd(banelings, zerglings=30):
        foes = [SimpleNamespace(tag=i, type_id=U.BANELING if i < banelings else U.ZERGLING) for i in range(banelings + zerglings)]
        rush = SimpleNamespace(bot=SimpleNamespace(start_location=None), army=SimpleNamespace(_enemies_around=lambda *_, **__: foes),
                               _worth=lambda units: {U.ZERGLING: 25 * zerglings, U.BANELING: 75 * banelings})
        return RushDefense._melee(rush, foes[:2])
    assert crowd(0) and crowd(config.RUSH_BANELINGS - 1)
    assert not crowd(config.RUSH_BANELINGS)


def test_flyers_in_a_rush_need_stalkers():
    def air(signal, early=True):
        return RushDefense.air.fget(SimpleNamespace(early=early, bot=SimpleNamespace(
            scouting=SimpleNamespace(read=SimpleNamespace(has=lambda s: s is signal)))))
    assert air(Signal.AIR)
    assert not air(Signal.PROXY)
    assert not air(Signal.AIR, early=False)


def test_two_units_at_our_natural_do_not_press_us_because_their_army_is_big():
    """What stops tech and gas is an attack that is a match for our army, not a poke in front of an army that stays at home."""
    def pressed(visitors, at_home, our_army=3.0):
        near = [SimpleNamespace(type_id=t, position=Point2((60, 60))) for t in visitors]
        far = [SimpleNamespace(type_id=U.STALKER, position=Point2((150, 130)))] * at_home
        rush = RushDefense.__new__(RushDefense)
        rush.bot = SimpleNamespace(time=240.0, scouting=SimpleNamespace(pool_over=False, read=SimpleNamespace(has=lambda s: False)))
        rush.army = SimpleNamespace(units=list, enemy_fighters=list)
        rush.cannons, rush.nest = SimpleNamespace(step=lambda: None), SimpleNamespace(look=lambda threats: None)
        rush.under_attack_at, rush.weaker_at, rush._alive, rush._find_guns, rush.foothold = -999.0, 0.0, {}, list, lambda: None
        rush._watch_workers, rush.known_enemies = lambda: None, lambda: near + far
        rush._on_their_way, rush._pool_is_over = lambda known: [e for e in known if e.position.x < 100], lambda: False
        rush._against, rush._worth = (lambda foes: our_army / len(foes)), lambda foes: {}
        for i, e in enumerate(near):
            e.tag = i
        far and setattr(far[0], "tag", 99)
        rush.look(near)
        return rush.pressed

    assert not pressed([], at_home=6)
    assert not pressed([U.ADEPT], at_home=6)
    assert pressed([U.STALKER] * 3, at_home=0)
    assert pressed([U.STALKER] * 3, at_home=6)
    assert not pressed([U.PHOENIX] * 3, at_home=6)          # a look at our base is no attack


def test_a_rush_is_beaten_when_nobody_is_here_and_those_that_are_left_are_no_match():
    def beaten(quiet=20.0, supply=14, ratio=6.0, alive=3, proxy=None, flood=False, attacked=True):
        rush = RushDefense.__new__(RushDefense)
        rush.bot = SimpleNamespace(time=250.0, time_formatted="04:10")
        rush.army = SimpleNamespace(army_supply=lambda: supply)
        rush.under_attack_at, rush.beaten, rush._beaten_at = 250.0 - quiet if attacked else -999.0, False, -999.0
        rush._proxy, rush._alive = proxy, {i: i for i in range(alive)}
        rush.flood_read, rush._against = lambda: flood, lambda foes: ratio
        return rush._is_beaten()
    assert beaten()
    assert beaten(alive=0, ratio=0.0)
    assert not beaten(attacked=False)           # they are still at home, or on their way
    assert not beaten(quiet=config.RUSH_BEATEN_QUIET - 1)
    assert not beaten(supply=config.RUSH_BEATEN_SUPPLY - 2)
    assert not beaten(ratio=config.RUSH_BEATEN_RATIO - 0.1)
    assert not beaten(proxy=Point2((40, 40)))   # hidden gateways go on making zealots
    assert not beaten(flood=True)               # a flood comes again and again: bot/gate.py
