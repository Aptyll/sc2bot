"""Spotting an early rush, and when probes help against it."""

from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import config
from bot.build_read import EnemySnapshot, Signal, read_build
from bot.combat import Side, probes_needed
from bot.scouting import mirrored_base

PROBE = Side(4.7, 40)
ZEALOT = Side(18.6, 150)


def lings(n):
    return Side(10.0 * n, 35 * n)


def zerg(**kw):
    return EnemySnapshot(**{"race": "Zerg", "time": 90.0, "bases": 1, "seen_main": True, **kw})


def test_a_finished_pool_is_dated_by_its_start_not_by_when_we_saw_it():
    s = zerg(first_seen={U.SPAWNINGPOOL: 85}, started={U.SPAWNINGPOOL: 39})
    assert read_build(s).has(Signal.EARLY_POOL)
    assert read_build(s).response.rushed and read_build(s).response.hold_expansion


def test_a_normal_pool_is_not_a_rush():
    s = zerg(time=100, bases=2, first_seen={U.SPAWNINGPOOL: 85}, started={U.SPAWNINGPOOL: 50})
    assert not read_build(s).has(Signal.EARLY_POOL)


def test_a_second_hatchery_does_not_hide_a_very_early_pool():
    assert read_build(zerg(bases=2, started={U.SPAWNINGPOOL: 20})).has(Signal.EARLY_POOL)


def test_the_early_pool_read_ends():
    s = zerg(time=config.EARLY_POOL_UNTIL + 1, bases=2, started={U.SPAWNINGPOOL: 20}, remembered={Signal.EARLY_POOL})
    assert not read_build(s).response.rushed


def test_the_early_pool_read_ends_when_its_zerglings_are_beaten():
    then = dict(time=170, bases=2, started={U.SPAWNINGPOOL: 20}, remembered={Signal.EARLY_POOL})
    assert read_build(zerg(**then)).response.hold_natural
    after = read_build(zerg(**then, pool_over=True))
    assert not after.response.rushed and not after.response.hold_natural
    beaten = zerg(time=185, bases=1, started={U.SPAWNINGPOOL: 20}, units={U.ZERGLING: 9}, pool_over=True)
    assert not read_build(beaten).has(Signal.LING_FLOOD)      # the opening's own zerglings, still alive


def test_no_second_base_is_read_at_two_minutes_ten():
    late = EnemySnapshot(race="Protoss", time=131, bases=1, seen_main=True, natural_seen_at=128)
    assert read_build(late).has(Signal.ONE_BASE)
    # We last looked before a normal second base would be there.
    assert not read_build(EnemySnapshot(race="Protoss", time=131, bases=1, seen_main=True, natural_seen_at=60)).has(Signal.ONE_BASE)


def test_twelve_zerglings_bring_out_the_probes():
    """The ladder loss: 12 zerglings, one zealot, 22 probes."""
    n = probes_needed(ZEALOT, PROBE, lings(12), available=22, fighting=False)
    assert 10 <= n <= 22


def test_probes_keep_mining_when_the_army_wins_alone():
    army = Side(5 * ZEALOT.dps, 5 * ZEALOT.hp)
    assert probes_needed(army, PROBE, lings(6), available=22, fighting=False) == 0


def test_probes_stay_out_of_a_hopeless_fight_but_finish_one_they_are_in():
    assert probes_needed(Side(), PROBE, lings(24), available=20, fighting=False) == 0
    assert probes_needed(Side(), PROBE, lings(24), available=20, fighting=True) == 20


def test_enemy_natural_is_the_mirror_of_ours():
    # Torches: flipped top to bottom; the closest base in a straight line (124.5, 76.5) is behind a cliff.
    bases = [Point2((124.5, 76.5)), Point2((95.5, 50.5)), Point2((40, 40))]
    assert mirrored_base(Point2((124.5, 159.5)), Point2((95.5, 157.5)), Point2((124.5, 48.5)), bases) == bases[1]
    # Ley Lines: turned by 180 degrees.
    turned = [Point2((157.5, 104.5)), Point2((130, 130))]
    assert mirrored_base(Point2((42.5, 40.5)), Point2((40.5, 69.5)), Point2((155.5, 133.5)), turned) == turned[0]
    assert mirrored_base(Point2((42.5, 40.5)), Point2((40.5, 69.5)), Point2((155.5, 133.5)), [Point2((90, 90))]) is None
