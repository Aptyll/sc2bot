from types import SimpleNamespace as NS

from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import config
from bot.army import Army
from bot.judge import Way
from bot.strike import Base, Strike, bad_trade, group_size, is_greedy, pack_size, pick_base, too_far_ahead


def base(main=0.0, army=30.0, us=50.0, static=0):
    return Base(Point2((main, us)), main, army, us, static)


def test_hits_the_outer_base_not_the_main():
    outer = base(main=70, army=40, us=50)
    assert pick_base([base(main=0, army=20, us=110), base(main=30, army=15, us=80), outer]) is outer


def test_avoids_their_army_and_static_defence():
    empty, guarded = base(main=60, army=50), base(main=60, army=5)
    assert pick_base([guarded, empty]) is empty
    cannons = base(main=60, army=50, static=4)
    assert pick_base([cannons, empty]) is empty


def test_no_known_base():
    assert pick_base([]) is None


def test_greedy():
    assert is_greedy(their_bases=6, our_bases=5, their_army=5000, our_army=5000)
    assert is_greedy(their_bases=4, our_bases=4, their_army=2000, our_army=5000)
    assert not is_greedy(their_bases=4, our_bases=4, their_army=5000, our_army=5000)
    assert not is_greedy(their_bases=2, our_bases=2, their_army=0, our_army=2000)  # just a normal opening


def test_home_keeps_enough():
    assert group_size(available=20, at_home=20) == 20 - max(config.STRIKE_HOME_MIN, round(config.STRIKE_HOME_SHARE * 20))
    assert group_size(available=5, at_home=5) == 0
    assert group_size(available=8, at_home=40) == 8


def test_bad_trade_needs_real_losses():
    assert not bad_trade(lost=200, killed=0, start_value=4000)
    assert bad_trade(lost=1600, killed=500, start_value=4000)
    assert not bad_trade(lost=1600, killed=3000, start_value=4000)
    assert bad_trade(lost=1600, killed=1000, start_value=4000)
    assert not bad_trade(lost=1600, killed=1000, start_value=4000, pays=1.0)    # our bank replaces it, theirs can't
    assert bad_trade(lost=1600, killed=700, start_value=4000, pays=1.0)


def test_an_attack_that_is_winning_stays_whatever_it_has_lost_so_far():
    strike = Strike(NS(bot=NS(scouting=NS(army_estimate=lambda: 3000.0), pvp=None), judge=NS(on=True), value=lambda group: 175.0 * len(group)))
    said = lambda way: NS(way=way)
    assert strike._winning_now(range(20), said(Way.CLOSE_IN))
    assert not strike._winning_now(range(20), said(Way.FIGHT))
    assert not strike._winning_now(range(20), None)      # nobody here: 3,500 is not enough for the 3,000 they have left
    assert strike._winning_now(range(24), None)
    strike.army.judge.on = False
    assert not strike._winning_now(range(24), None)


def test_leaders_wait_for_the_slow_ones():
    assert too_far_ahead({1: 20.0, 2: 40.0, 3: 42.0, 4: 43.0}, spread=9) == {1}
    assert too_far_ahead({1: 40.0, 2: 41.0, 3: 45.0}, spread=9) == set()
    assert too_far_ahead({}, spread=9) == set()


def test_reinforcement_packs_leave_the_home_share_of_the_whole_army():
    # 46 out and 15 at home: a quarter of all 61 is 15, so nobody follows. Counted from the 15 alone, 9 would.
    assert pack_size(available=9, fighters_home=15, fighters_out=46) == 0
    assert pack_size(available=20, fighters_home=25, fighters_out=30) == 11
    assert pack_size(available=5, fighters_home=8, fighters_out=4) == 2


def test_who_is_together():
    # From the first unit, at the edge, 6 of 10 are within 12. They all stand together all the same.
    row = [NS(position_tuple=(x, 0.0)) for x in (0, 4, 6, 8, 10, 11, 14, 16, 18, 20)]
    assert Army._body(None, row) == row
    late = [NS(position_tuple=(60.0 + x, 0.0)) for x in range(4)]
    assert Army._body(None, late + row) == row
    assert Army._body(None, []) == []


def test_known_lurkers_no_attack_without_an_observer():
    def waits(time, seen=(), observers=0):
        s.bot.time, s.bot.scouting.first_seen, eyes[:] = time, dict.fromkeys(seen, 0.0), [None] * observers
        return Strike._wait_for_eyes(s)

    eyes = []
    s = NS(bot=NS(time=0.0, scouting=NS(first_seen={}), units=lambda kinds: eyes), needs_eyes=False, _eyes_until=-99.0, _blind_since=0.0)
    s._lurkers = lambda: Strike._lurkers(s)
    assert not waits(420, seen=[U.HYDRALISKDEN]) and not s.needs_eyes      # a den alone makes no lurkers
    assert waits(430, seen=[U.LURKERDENMP]) and s.needs_eyes               # it goes along from now on
    assert waits(419 + config.STRIKE_EYES_SECONDS, seen=[U.LURKERDENMP])
    assert not waits(421 + config.STRIKE_EYES_SECONDS, seen=[U.LURKERDENMP])   # not for ever
    assert not waits(560, seen=[U.LURKERDENMP], observers=1)
    assert waits(570, seen=[U.LURKERDENMP])                                # it died: the next one is a minute away
    s._eyes_until, s.needs_eyes = 700.0, True                              # beaten by something else nobody saw
    assert waits(690) and not waits(701)


def test_who_gets_the_only_observer():
    s = NS(needs_eyes=False, _lurkers=lambda: False, units=lambda: NS(amount=30), army=NS(units=lambda: NS(amount=40)),
           bot=NS(scouting=NS(first_seen={})))
    assert Strike.eyes_first(s)                       # 30 of 40 are out there
    s.bot.scouting.first_seen = {U.DARKSHRINE: 300.0}
    assert not Strike.eyes_first(s)                   # home needs it
    s.bot.scouting.first_seen = {}
    s.units = lambda: NS(amount=12)
    assert not Strike.eyes_first(s)
    s._lurkers = lambda: True
    assert Strike.eyes_first(s)
