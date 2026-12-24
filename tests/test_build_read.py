from collections import Counter

import pytest
from sc2.ids.unit_typeid import UnitTypeId as U

from bot import config
from bot.build_read import EnemySnapshot, Signal, flood_from_three, harmless_pool, read_build


def snap(**kw):
    base = dict(race="Terran", time=200.0, bases=2, seen_main=True)
    base.update(kw)
    return EnemySnapshot(**base)


def test_standard_game_reads_standard():
    s = snap(structures=Counter({U.COMMANDCENTER: 1, U.ORBITALCOMMAND: 1, U.BARRACKS: 1, U.FACTORY: 1}))
    r = read_build(s)
    assert r.summary() == "standard"
    assert not r.response.hold_expansion


def test_proxy_when_main_is_empty():
    s = snap(time=150, bases=1, structures=Counter({U.COMMANDCENTER: 1, U.SUPPLYDEPOT: 1}))
    r = read_build(s)
    assert r.has(Signal.PROXY)
    assert r.response.hold_expansion
    assert r.response.extra_batteries_natural >= 1


def test_a_second_base_explains_an_empty_main():
    kw = dict(time=110, structures=Counter({U.COMMANDCENTER: 2, U.SUPPLYDEPOT: 1}))
    assert not read_build(snap(bases=2, **kw)).has(Signal.PROXY)
    assert read_build(snap(bases=1, **kw)).has(Signal.PROXY)


def test_proxy_structure_near_us():
    s = snap(structures=Counter({U.BARRACKS: 2}), structures_near_us=Counter({U.BARRACKS: 2}))
    assert read_build(s).has(Signal.PROXY)


def test_early_pool_shifts_to_zealots():
    s = snap(race="Zerg", time=100, bases=1, started={U.SPAWNINGPOOL: 35},
             structures=Counter({U.HATCHERY: 1, U.SPAWNINGPOOL: 1}))
    r = read_build(s)
    assert r.has(Signal.EARLY_POOL)
    assert r.response.mix["zealot"] > r.response.mix["stalker"]


def test_cloak_needs_detection():
    s = snap(race="Protoss", structures=Counter({U.NEXUS: 2, U.DARKSHRINE: 1}))
    r = read_build(s)
    assert r.has(Signal.CLOAK)
    assert r.response.need_detection
    assert r.response.extra_cannons_per_base >= 1


def test_stalkers_are_the_core_and_early_pool_zealots_end():
    from bot import config

    assert config.DEFAULT_MIX["stalker"] >= 0.75
    early = snap(race="Zerg", time=170, bases=1, started={U.SPAWNINGPOOL: 35})
    late = snap(race="Zerg", time=400, bases=1, started={U.SPAWNINGPOOL: 35})
    assert read_build(early).response.mix["zealot"] > read_build(early).response.mix["stalker"]
    assert read_build(late).response.mix["stalker"] >= 0.75


def test_air_shifts_to_stalkers():
    s = snap(race="Protoss", structures=Counter({U.NEXUS: 2, U.STARGATE: 1}), units=Counter({U.ORACLE: 1}))
    r = read_build(s)
    assert r.has(Signal.AIR)
    assert r.response.mix["stalker"] >= 0.7


def test_greedy_lets_us_expand_earlier():
    s = snap(race="Zerg", time=200, bases=3, structures=Counter({U.HATCHERY: 3}))
    r = read_build(s)
    assert r.has(Signal.GREEDY)
    assert r.response.expand_earlier


def test_mix_always_sums_to_one():
    s = snap(race="Zerg", time=100, bases=1, started={U.SPAWNINGPOOL: 35},
             structures=Counter({U.BANELINGNEST: 1, U.SPIRE: 1}), units=Counter({U.ZERGLING: 10}))
    mix = read_build(s).response.mix
    assert abs(sum(mix.values()) - 1) < 1e-9


def test_worker_rush_pulls_workers():
    r = read_build(snap(time=60, workers_near_us=8))
    assert r.has(Signal.WORKER_RUSH)
    assert r.response.pull_workers


def test_one_base_needs_a_look_at_their_natural():
    s = snap(time=200, bases=1, structures=Counter({U.COMMANDCENTER: 1, U.BARRACKS: 1}))
    assert not read_build(s).has(Signal.ONE_BASE)
    s.natural_seen_at = 190
    assert read_build(s).has(Signal.ONE_BASE)


def test_far_structures_late_are_not_a_proxy():
    s = snap(time=600, structures=Counter({U.COMMANDCENTER: 3}), structures_near_us=Counter({U.COMMANDCENTER: 1, U.BARRACKS: 1}))
    assert not read_build(s).has(Signal.PROXY)


def test_remembered_signal_stays_on():
    from bot.build_read import EnemySnapshot, Signal, harmless_pool, read_build

    snap = EnemySnapshot(race="Protoss", time=200)
    assert not read_build(snap).has(Signal.TIMING_ATTACK)
    snap.remembered = {Signal.TIMING_ATTACK}
    read = read_build(snap)
    assert read.has(Signal.TIMING_ATTACK)
    assert read.response.extra_gateways >= 2


# --- reads from the new probe scout ----------------------------------------------------
def looked(share):
    return lambda since: share


def test_zergling_flood_is_its_own_signal():
    s = snap(race="Zerg", time=180, bases=2, units=Counter({U.ZERGLING: 9}), started={U.SPAWNINGPOOL: 65})
    r = read_build(s)
    assert r.has(Signal.LING_FLOOD)
    assert not r.has(Signal.EARLY_POOL)
    assert not r.response.rushed and not r.response.hold_expansion


def test_six_zerglings_at_three_minutes_are_normal():
    s = snap(race="Zerg", time=175, bases=2, units=Counter({U.ZERGLING: 6}), started={U.SPAWNINGPOOL: 65})
    assert read_build(s).summary() == "standard"


def test_the_scout_that_dies_counting_has_seen_enough():
    """It sees 7 or 8 of the 11 a flood has at 2:59. Ten seconds later 8 are still normal."""
    kw = dict(race="Zerg", bases=2, started={U.SPAWNINGPOOL: 65})
    assert read_build(snap(time=179, units=Counter({U.ZERGLING: 7}), **kw)).has(Signal.LING_FLOOD)
    assert not read_build(snap(time=189, units=Counter({U.ZERGLING: 8}), **kw)).has(Signal.LING_FLOOD)


def test_flood_is_remembered_until_they_take_a_third_base():
    kw = dict(race="Zerg", time=250, remembered={Signal.LING_FLOOD})
    assert read_build(snap(bases=2, **kw)).has(Signal.LING_FLOOD)
    assert not read_build(snap(bases=3, **kw)).has(Signal.LING_FLOOD)


def test_people_flood_from_three_bases():
    """24 zerglings at 4:00, seen by our phoenix, read as "greedy": a copy of a Masters game (research/human-zergs.md)."""
    def flood(time, lings, bases=3, **kw):
        return flood_from_three(snap(race="Zerg", time=time, bases=bases, units=Counter({U.ZERGLING: lings}), **kw))

    assert flood(240, 24) and flood(225, 14)
    assert not flood(225, 12) and not flood(240, 15)       # what a normal game has at most
    assert not flood(185, 14)                              # so early they are for our scout and our first units
    assert not flood(310, 40)                              # and this late their normal army
    assert not flood(240, 24, bases=2)                     # that one has its own rule
    assert flood(250, 0, lings_away=8) and not flood(250, 0, lings_away=6)
    assert not flood(250, 0, lings_away=10, structures=Counter({U.ROACHWARREN: 1}))


def test_a_flood_from_three_bases_ends_by_itself():
    kw = dict(race="Zerg", bases=3, flood_until=270)
    assert read_build(snap(time=265, **kw)).has(Signal.LING_FLOOD)
    assert not read_build(snap(time=271, remembered={Signal.LING_FLOOD}, **kw)).has(Signal.LING_FLOOD)


def one_base(**kw):
    base = dict(time=150, bases=1, natural_seen_at=125, main_share_since=looked(0.8),
                structures=Counter({U.COMMANDCENTER: 1, U.BARRACKS: 1, U.REFINERY: 1}))
    base.update(kw)
    return read_build(snap(**base))


def test_slow_expander_is_no_one_base_attack():
    assert not one_base().has(Signal.ONE_BASE)


def test_one_base_with_three_barracks_is():
    assert one_base(structures=Counter({U.COMMANDCENTER: 1, U.BARRACKS: 3, U.REFINERY: 1})).has(Signal.ONE_BASE)


def test_one_base_alarm_when_the_second_look_failed():
    assert one_base(time=170, main_share_since=lambda since: 0.9 if since == 0 else 0.1).has(Signal.ONE_BASE)


def test_walled_out_and_no_second_base_is_an_alarm():
    r = one_base(seen_main=False, main_share_since=looked(0.0), structures=Counter())
    assert r.has(Signal.ONE_BASE)


def test_empty_main_is_a_proxy_unless_the_search_found_nothing():
    kw = dict(time=100, natural_seen_at=98, main_share_since=looked(0.9), structures=Counter({U.COMMANDCENTER: 1, U.BARRACKS: 1}))
    assert one_base(**kw).has(Signal.PROXY)
    assert not one_base(searched_our_half=True, **kw).has(Signal.PROXY)


def test_two_early_barracks_are_a_timing_attack():
    early = [(U.BARRACKS, 45), (U.BARRACKS, 70)]
    late = [(U.BARRACKS, 45), (U.BARRACKS, 110)]
    assert read_build(snap(time=120, starts=early)).has(Signal.TIMING_ATTACK)
    assert not read_build(snap(time=120, starts=late)).has(Signal.TIMING_ATTACK)


def test_an_early_pool_with_a_second_base_and_no_zerglings_is_no_rush():
    def zerg(time, pool, bases, lings, looked):
        return snap(race="Zerg", time=time, bases=bases, started={U.SPAWNINGPOOL: pool}, natural_seen_at=looked, units=Counter({U.ZERGLING: lings}))
    assert harmless_pool(zerg(125, 19, 2, 2, 125))       # 6 zerglings that stayed home
    assert not harmless_pool(zerg(117, 17, 2, 4, 117))   # 10 zerglings, at our base at 2:16
    assert not harmless_pool(zerg(125, 19, 2, 0, 99))    # nobody has looked lately
    assert not harmless_pool(zerg(125, 19, 1, 0, 125))
    assert harmless_pool(zerg(98, 36, 2, 0, 98))
    excused = zerg(125, 19, 2, 2, 125)
    excused.pool_excused = True
    assert not read_build(excused).has(Signal.EARLY_POOL)
    excused.units[U.ZERGLING] = 6                         # they come after all
    assert read_build(excused).has(Signal.EARLY_POOL)


def test_eight_zerglings_crossing_the_map_are_an_attack():
    kw = dict(race="Zerg", time=225, bases=2, units=Counter({U.ZERGLING: 8}))
    assert read_build(snap(lings_away=8, **kw)).has(Signal.LING_FLOOD)
    assert not read_build(snap(lings_away=5, **kw)).has(Signal.LING_FLOOD)


def test_first_nexus_waits_while_their_main_looks_empty():
    empty = Counter({U.COMMANDCENTER: 1})
    normal = Counter({U.COMMANDCENTER: 1, U.BARRACKS: 1})
    assert read_build(snap(time=70, bases=1, seen_main=False, structures=empty)).response.hold_natural
    assert not read_build(snap(time=70, bases=1, structures=normal)).response.hold_natural
    assert not read_build(snap(time=90, bases=1, seen_main=False, structures=empty)).response.hold_natural
    assert not read_build(snap(race="Zerg", time=70, bases=1, structures=empty)).response.hold_natural


def test_a_fresh_natural_is_dropped_once_hidden_barracks_are_found():
    one_home, hidden = Counter({U.COMMANDCENTER: 1, U.BARRACKS: 2}), Counter({U.BARRACKS: 1})
    found = read_build(snap(time=93, bases=1, structures=one_home, structures_near_us=hidden)).response
    assert found.hold_natural and found.drop_natural
    assert not read_build(snap(time=93, bases=1, structures=one_home)).response.drop_natural
    assert not read_build(snap(time=150, bases=1, structures=one_home, structures_near_us=hidden)).response.drop_natural
    lone = Counter({U.COMMANDCENTER: 1, U.BARRACKS: 1})  # a single hidden barracks: a reaper, or a bunker
    assert not read_build(snap(time=93, bases=1, structures=lone, structures_near_us=hidden)).response.drop_natural


def test_a_fresh_natural_is_dropped_when_the_money_is_missing_at_their_home():
    one = Counter({U.COMMANDCENTER: 1, U.BARRACKS: 1})
    kw = dict(time=96, bases=1, natural_seen_at=92, main_share_since=lambda since: 0.7)
    assert read_build(snap(structures=one, **kw)).response.drop_natural
    assert not read_build(snap(structures=one + Counter({U.REFINERY: 1}), **kw)).response.drop_natural
    assert not read_build(snap(structures=one, searched_our_half=True, **kw)).response.drop_natural


def test_hidden_production_is_a_proxy_and_does_not_make_their_main_look_normal():
    s = snap(time=150, bases=1, structures=Counter({U.COMMANDCENTER: 1, U.BARRACKS: 2}), structures_near_us=Counter({U.BARRACKS: 2}))
    assert read_build(s).has(Signal.PROXY)


def bunker(near=(U.BUNKER,), home=(U.BARRACKS,), alive=True):
    """1:36 of the test match against BenBotBC: one barracks, no gas, no second base, and a Bunker beside our natural."""
    beside = Counter(near) if alive else Counter()
    return read_build(snap(time=96, bases=1, main_share_since=looked(0.9), natural_seen_at=90, first_seen={k: 82 for k in near},
                           structures=Counter({U.COMMANDCENTER: 1}) + Counter(home) + beside, structures_near_us=beside))


@pytest.mark.skipif(not (config.BUNKER_WATCH and config.HOLD_NATURAL), reason="switched off")
def test_a_lone_bunker_is_no_hidden_army():
    r = bunker()
    assert r.has(Signal.BUNKER) and not r.has(Signal.PROXY)
    assert not r.response.hold_natural and not r.response.drop_natural
    killed = bunker(alive=False)
    assert not killed.has(Signal.BUNKER) and not killed.has(Signal.PROXY)      # their main looks as empty as before, but we know why


@pytest.mark.skipif(not (config.BUNKER_WATCH and config.HOLD_NATURAL), reason="switched off")
def test_a_bunker_with_hidden_barracks_is_a_rush():
    for r in (bunker(home=()), bunker(near=(U.BUNKER, U.BARRACKS))):
        assert r.has(Signal.PROXY) and not r.has(Signal.BUNKER)
        assert r.response.drop_natural


def test_the_bunker_read_can_be_switched_off(monkeypatch):
    monkeypatch.setattr(config, "BUNKER_WATCH", False)
    r = bunker()
    assert r.has(Signal.PROXY) and not r.has(Signal.BUNKER)


def test_early_roaches_give_away_a_warren_we_never_saw():
    kw = dict(race="Zerg", bases=2)
    assert read_build(snap(time=205, first_seen={U.ROACH: 200}, **kw)).has(Signal.TIMING_ATTACK)
    assert not read_build(snap(time=270, first_seen={U.ROACH: 265}, **kw)).has(Signal.TIMING_ATTACK)
    # The warren was seen, finished, long after it was started.
    assert read_build(snap(time=205, first_seen={U.ROACH: 200}, started={U.ROACHWARREN: 160}, **kw)).has(Signal.TIMING_ATTACK)


def test_ten_zerglings_beside_a_roach_warren_are_not_a_flood():
    kw = dict(race="Zerg", time=183, bases=2)
    warren = Counter({U.HATCHERY: 2, U.ROACHWARREN: 1})
    assert read_build(snap(units=Counter({U.ZERGLING: 10}), **kw)).has(Signal.LING_FLOOD)
    assert not read_build(snap(units=Counter({U.ZERGLING: 10}), structures=warren, **kw)).has(Signal.LING_FLOOD)
    assert read_build(snap(units=Counter({U.ZERGLING: 16}), structures=warren, **kw)).has(Signal.LING_FLOOD)


@pytest.mark.skipif(not config.EARLY_DETECTION, reason="switched off")
def test_a_banshee_opening_is_read_from_its_starport():
    # yenniku's: starport 2:31, tech lab 3:09, cloaked banshee over our probes at 5:12.
    port = Counter({U.BARRACKS: 1, U.FACTORY: 1, U.STARPORT: 1})
    assert not read_build(snap(time=170, structures=port, started={U.STARPORT: 151})).response.need_detection  # time enough
    assert read_build(snap(time=207, structures=port, started={U.STARPORT: 151})).response.need_detection
    reactor = port + Counter({U.STARPORTREACTOR: 1})
    assert not read_build(snap(time=207, structures=reactor, started={U.STARPORT: 151})).response.need_detection
    later = dict(structures=port, started={U.STARPORT: 239})
    assert not read_build(snap(time=250, first_seen={U.STARPORT: 245}, **later)).response.need_detection
    assert read_build(snap(time=295, first_seen={U.STARPORT: 245}, **later)).response.need_detection
    # Already finished when we first saw it, so it may stand there since 2:31.
    assert read_build(snap(time=275, first_seen={U.STARPORT: 275}, **later)).response.need_detection
    # Our robotics facility is due at 5:30 anyway.
    assert not read_build(snap(time=335, structures=port, started={U.STARPORT: 275})).response.need_detection
    lab = snap(time=300, structures=Counter({U.BARRACKS: 1, U.STARPORT: 1, U.STARPORTTECHLAB: 1}), started={U.STARPORT: 239})
    assert read_build(lab).response.need_detection
