"""The fight simulation (bot/fight_sim.py) and the choice it feeds (bot/judge.py)."""

import asyncio
from types import SimpleNamespace

import numpy as np
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.units import Units

from bot import config
from bot.army import Army
from bot.fight_sim import Fighter, Forecast, simulate
from bot.judge import Judge, Way, _Group, fighter
from bot.main import BulwarkBot


def squad(n, x, kind="stalker", y=20.0, **kw):
    d = dict(hp=160.0, value=175.0, speed=4.1, range_ground=6.0, range_air=6.0, cooldown=1.34)
    d.update(kw)
    return [Fighter(kind=kind, x=x + (i // 8) * 1.3, y=y + (i % 8) * 1.3, **d) for i in range(n)]


def damage(a, b):
    return {"stalker": 13.0, "tank": 70.0, "ling": 5.0}[a.kind]


def test_even_fight_is_even():
    f = simulate(squad(12, 10), squad(12, 22), damage)
    assert abs(f.score - 0.3) < 0.5


def test_twice_the_army_wins_cheaply():
    f = simulate(squad(24, 10), squad(12, 24), damage)
    assert f.score > 1
    assert f.killed > 0.9 * f.theirs
    assert f.lost < 0.5 * f.ours


def test_a_ramp_costs_the_side_that_has_to_walk_through_it():
    grid = np.ones((60, 60), bool)
    grid[:, 24:26] = False
    grid[24:26, 24:26] = True      # two cells wide
    tanks = dict(kind="tank", speed=0.0, range_ground=13.0, range_air=-1.0, cooldown=2.14, min_range=2.0, splash=1.0,
                 splash_share=0.5, hp=175.0, value=275.0)
    ours = squad(20, 8)
    open_field = simulate(ours, squad(4, 34, y=22, **tanks), damage)
    ramp = simulate(ours, squad(4, 34, y=22, **tanks), damage, grid)
    assert ramp.lost > open_field.lost
    assert ramp.score < open_field.score


def test_flyers_nobody_can_shoot_are_not_a_fight_we_win():
    ground_only = squad(10, 10, kind="ling", range_ground=0.1, range_air=-1.0, cooldown=0.5)
    flyers = squad(4, 14, flying=True)
    f = simulate(ground_only, flyers, damage)
    assert f.killed == 0
    assert f.score < 0


def test_who_cannot_be_shot_does_damage_until_the_others_are_dead():
    ours, theirs = squad(14, 10), squad(8, 20)
    ghosts = squad(3, 20, y=24, hidden=True, value=0.0)
    seen, more = simulate(ours, theirs, damage), simulate(ours, theirs + ghosts, damage)
    assert more.lost > seen.lost and more.score < seen.score
    assert more.killed == more.theirs == seen.killed      # all that can be shot are dead, and that is the end of it
    assert more.seconds < 25
    assert simulate(ours, ghosts, damage).lost == 0       # nobody to shoot at: no fight


def test_no_enemy_costs_nothing():
    f = simulate(squad(5, 10), [], damage)
    assert (f.lost, f.killed) == (0.0, 0.0)


def test_score_grows_with_a_better_trade():
    bad, good = Forecast(1000, 200, 2000, 2000, 10, 0.7), Forecast(200, 1000, 2000, 2000, 10, 1.4)
    assert bad.score < 0 < good.score


# ---------------------------------------------------------------- the choice, with made-up units --
class FakeUnit:
    is_mine = False
    is_structure = is_flying = is_armored = False
    is_ready = can_attack_ground = can_attack_air = can_be_attacked = True
    ground_range = air_range = 6.0
    movement_speed, radius, armor, shield, shield_percentage = 2.95, 0.6, 1, 80, 0.9

    def __init__(self, tag, x, y, mine, hp=160):
        self.tag, self.position, self.is_mine, self.is_enemy, self.health = tag, Point2((x, y)), mine, not mine, hp - 80
        self.position_tuple = (x, y)
        self.type_id = U.STALKER

    def distance_to(self, p):
        return self.position.distance_to(getattr(p, "position", p))

    def calculate_damage_vs_target(self, other):
        return 13.0, 1.87, 6.0


class Halls:
    """Our bases. home: how far every fight is from the closest one."""
    def __init__(self, home=0.0):
        self.home = home

    def closest_distance_to(self, _):
        return self.home


class FakeBot:
    townhalls = Halls()
    pvp = None              # not a Protoss

    def __init__(self):
        self.time, self.time_formatted, self.supply_used, self.minerals = 600.0, "10:00", 150, 0
        self.enemy_structures = []
        self.state = SimpleNamespace(upgrades=set(), score=SimpleNamespace(killed_value_units=0, killed_value_structures=0))
        self.game_info = SimpleNamespace(pathing_grid=SimpleNamespace(data_numpy=np.ones((150, 150))))
        self.units = SimpleNamespace(tags=set())
        self.scouting = SimpleNamespace(army_estimate=lambda: 0.0, elsewhere=lambda *when: 0.0)

    def calculate_unit_value(self, _):
        return SimpleNamespace(minerals=125, vespene=50)


def judge_with(ours, theirs):
    bot = FakeBot()
    bot.units.tags = {u.tag for u in ours}
    bot.units.of_type = lambda kinds: []                                  # no observer
    bot.buried = SimpleNamespace(spots={}, hidden=lambda: [])
    army = SimpleNamespace(bot=bot, mode=SimpleNamespace(value="attack"), _seen={u.tag: (u, bot.time) for u in theirs},
                           hidden_enemies=lambda: [u for u in theirs if not u.can_be_attacked])
    return Judge(army), bot


def crowd(n, x, y, mine, first=0):
    return [FakeUnit(first + i, x + (i // 6) * 1.3, y + (i % 6) * 1.3, mine) for i in range(n)]


def test_goes_in_when_it_wins_and_leaves_when_it_loses():
    many, few = crowd(24, 40, 40, True), crowd(10, 56, 40, False, 100)
    judge, _ = judge_with(many, few)
    assert judge.look("army", many).way is Way.CLOSE_IN
    assert judge.groups["army"].where        # usable in an `if`
    few, many = crowd(8, 40, 40, True), crowd(24, 52, 40, False, 100)
    judge, bot = judge_with(few, many)
    assert judge.look("army", few).way is Way.LEAVE
    assert judge.avoid(Point2((46, 40)))        # and does not come back here right away
    bot.time += 200
    assert not judge.avoid(Point2((46, 40)))


def test_an_even_fight_is_fought_at_a_distance():
    ours = crowd(13, 40, 40, True)
    judge, _ = judge_with(ours, crowd(15, 54, 40, False, 100))
    assert judge.look("army", ours).way is Way.FIGHT
    assert not judge.closing_in("army", ours)
    assert judge.staying("army", ours)


class Group(list):
    """As much of a python-sc2 Units as bot/judge.py asks for."""
    def filter(self, keep):
        return Group(u for u in self if keep(u))

    def closer_than(self, radius, where):
        return self.filter(lambda u: u.distance_to(where) < radius)


def test_everyone_takes_part_in_a_fight_that_we_stay_in(monkeypatch):
    """Whoever had nobody near walked on to their base: six Colossi passed by a fight of 31 against 59."""
    ours, theirs = Group(crowd(13, 40, 40, True) + crowd(2, 24, 40, True, 50)), crowd(17, 54, 40, False, 100)
    judge, bot = judge_with(ours, theirs)
    assert not judge.in_the_fight("strike", ours)               # nobody has looked yet
    assert judge.look("strike", ours).way is Way.FIGHT
    assert judge.in_the_fight("strike", ours) == ours           # those 23 away from it as well, the forecast counts them
    straggler = crowd(1, 2, 40, True, 60)[0]
    assert straggler not in judge.in_the_fight("strike", Group(ours + [straggler]))
    assert judge.foes("strike", ours) == [e.position for e in theirs]
    assert judge.foes("strike", ours, without={e.tag for e in theirs[1:]}) == [theirs[0].position]      # a few of ours go for those
    monkeypatch.setattr(config, "TO_THE_FIGHT", False)
    assert not judge.in_the_fight("strike", ours) and not judge.foes("strike", ours)
    monkeypatch.setattr(config, "TO_THE_FIGHT", True)
    judge, bot = judge_with(ours, crowd(40, 54, 40, False, 100))
    assert judge.look("strike", ours).way is Way.LEAVE
    assert not judge.foes("strike", ours)                       # no fight for us


def test_short_ranged_enemies_are_fought_at_a_distance_when_others_make_us_leave():
    ours = crowd(12, 40, 40, True)
    same = crowd(15, 54, 40, False, 100)
    judge, _ = judge_with(ours, same)
    assert judge.look("army", ours).way is Way.LEAVE
    for u in same:
        u.ground_range = 4.0
    judge, _ = judge_with(ours, same)
    assert judge.look("army", ours).way is not Way.LEAVE


def test_nobody_runs_into_marines_that_walk_backwards_unless_far_ahead():
    ours, theirs = crowd(16, 40, 40, True), crowd(12, 53, 40, False, 100)
    judge, _ = judge_with(ours, theirs)
    assert judge.look("army", ours).way is Way.CLOSE_IN
    for u in theirs:
        u.type_id = U.MARINE
    judge, _ = judge_with(ours, theirs)
    assert judge.look("army", ours).way is Way.FIGHT
    for u in theirs[:8]:
        u.type_id = U.SIEGETANK      # mostly tanks: those are the ones to run over
    judge, _ = judge_with(ours, theirs)
    assert judge._bio(theirs) == 0.0
    for u in theirs:
        u.type_id = U.MARINE
    many = crowd(30, 40, 40, True)
    judge, bot = judge_with(many, theirs)
    assert judge.look("army", many).way is Way.FIGHT        # the first few of a push? More may be right behind them
    bot.time += config.JUDGE_FIRST_LOOK + 0.1
    assert judge.look("army", many).way is Way.CLOSE_IN
    judge, bot = judge_with(many, theirs)
    bot.townhalls = Halls(60)
    assert judge.look("army", many).way is Way.CLOSE_IN     # far from home there is no push to wait for


def test_against_carriers_everyone_goes_in_or_leaves():
    """Stepping back between two shots gets nobody away from their Interceptors."""
    ours = crowd(13, 40, 40, True)
    theirs = crowd(15, 54, 40, False, 100)

    def judge_and_way(carriers, home=0.0):
        for i, u in enumerate(theirs):
            u.type_id, u.is_flying = (U.CARRIER, True) if i < carriers else (U.STALKER, False)
        judge, bot = judge_with(ours, theirs)
        bot.townhalls = Halls(home)
        judge.forecast = lambda *a, **k: Forecast(1000, 1000, 2000, 2000, 25, 0.9)      # an even fight
        return judge, judge.look("army", ours).way

    assert judge_and_way(0)[1] is Way.FIGHT
    assert judge_and_way(4)[1] is Way.CLOSE_IN
    assert judge_and_way(0, home=60)[1] is Way.LEAVE           # an even fight far from home
    assert judge_and_way(7, home=60)[1] is Way.CLOSE_IN
    for carriers in (0, 7):
        judge, _ = judge_and_way(carriers)
        judge.forecast = lambda *a, **k: Forecast(2000, 100, 2000, 9000, 25, 0.3)       # a lost one
        judge.bot.time += 5
        assert judge.look("army", ours).way is Way.LEAVE
        assert not judge.closing_in("army", ours)
        assert judge.closing_in("army", ours, near_home=True) is (carriers == 7)        # nobody leaves our own bases


def test_interceptors_are_no_enemies_of_their_own():
    from bot.army import Army

    army = SimpleNamespace(bot=SimpleNamespace(time=600.0, buried=SimpleNamespace(spots={})), _seen={})
    swarm = [SimpleNamespace(tag=i, type_id=U.INTERCEPTOR) for i in range(8)]
    Army._remember_enemies(army, [SimpleNamespace(tag=100, type_id=U.CARRIER), SimpleNamespace(tag=101, type_id=U.PROBE), *swarm])
    assert set(army._seen) == {100}


def test_a_fresh_immortal_takes_a_hundred_more():
    fresh, hurt = crowd(2, 54, 40, False)
    for u in (fresh, hurt):
        u.type_id, u.shield_percentage = U.IMMORTAL, 1.0
    hurt.shield, hurt.shield_percentage = 60, 0.6
    assert fighter(fresh, [], 375.0)[0].hp == 80 + 80 + 100       # the barrier comes up at the first hit
    assert fighter(hurt, [], 375.0)[0].hp == 80 + 60              # and has already been used


def cloaked(tag, x, y=40):
    u = FakeUnit(tag, x, y, False)
    u.can_be_attacked, u.health, u.shield, u.ground_dps, u.air_dps = False, 0, 0, 27.0, 0.0
    u.type_id, u.can_attack_air = U.BANSHEE, False
    u.calculate_damage_vs_target = lambda other: (0, 0, 0)      # like in the game
    return u


def test_hidden_enemies_count_in_a_fight_but_not_as_something_to_kill():
    def verdict(theirs):
        ours = crowd(14, 40, 40, True)
        judge, _ = judge_with(ours, theirs)
        assert judge.look("strike", ours) and judge.decides("strike")
        return judge.look("strike", ours).forecast

    stalkers = crowd(10, 54, 40, False, 100)
    plain, one, five = (verdict(stalkers + [cloaked(200 + i, 52, 38 + i) for i in range(n)]) for n in (0, 1, 5))
    assert plain.lost < one.lost < five.lost
    assert plain.score > one.score > five.score
    assert plain.theirs == one.theirs == five.theirs


def test_hidden_enemies_alone_are_no_fight_and_an_observer_shows_them():
    ours, banshee = crowd(14, 40, 40, True), cloaked(200, 46)
    judge, bot = judge_with(ours, [banshee])
    assert judge.look("strike", ours) is None and not judge.decides("strike")
    assert len(judge.hidden(Point2((42, 40)))) == 1
    assert not judge.hidden(Point2((90, 40)))
    bot.units.of_type = lambda kinds: [FakeUnit(300, 44, 40, True)]
    assert not judge.hidden(Point2((42, 40)))


def test_a_lurker_that_has_dug_in_is_not_one_we_can_shoot():
    ours, theirs = crowd(14, 40, 40, True), crowd(10, 54, 40, False, 100)
    theirs[0].type_id = U.LURKERMPBURROWED
    judge, bot = judge_with(ours, theirs)
    assert len(judge.enemies(Point2((50, 40)))) == 10
    spot = SimpleNamespace(position=theirs[0].position, reach=9.0, listed=False)
    bot.buried = SimpleNamespace(spots={theirs[0].tag: spot}, hidden=lambda: [spot])
    assert len(judge.enemies(Point2((50, 40)))) == 9 and len(judge.hidden(Point2((50, 40)))) == 1
    assert judge.look("strike", ours).forecast.lost > 0


def test_the_head_of_a_long_column_waits_for_the_rest():
    head, tail = crowd(9, 60, 40, True), crowd(14, 14, 40, True, 50)
    judge, bot = judge_with(head + tail, crowd(14, 72, 40, False, 100))
    assert judge.look("army", head + tail).way is Way.JOIN
    assert not judge.leaving("army", head + tail)
    meet = judge.meeting_point("army", Units(head + tail, None))
    assert 40 < meet.x < 58     # back towards the rest, not all the way
    bot.time += 9               # but not forever
    judge.army._seen = {tag: (u, bot.time) for tag, (u, _) in judge.army._seen.items()}
    assert judge.look("army", head + tail).way is Way.LEAVE
    assert judge.meeting_point("army", Units(head + tail, None)) is None
    judge, _ = judge_with(head, crowd(14, 72, 40, False, 100))
    assert judge.look("army", head).way is Way.LEAVE        # nobody to wait for


def test_their_units_out_of_sight_count_if_they_could_be_here():
    ours, head, rest = crowd(16, 40, 40, True), crowd(5, 54, 40, False, 100), crowd(20, 110, 40, False, 200)
    judge, bot = judge_with(ours, head)
    assert judge.look("army", ours).way is Way.CLOSE_IN
    # Twenty more were 60 away 20 seconds ago: they had the time to come.
    judge, bot = judge_with(ours, head)
    judge.army._seen |= {u.tag: (u, bot.time - 20) for u in rest}
    assert judge.look("army", ours).way is Way.LEAVE
    assert not judge.worth("army", ours, Point2((54, 40)))
    # We look at them right now, still 60 away: not in this fight. Or it was too long ago.
    for age in (0, 130):
        judge, bot = judge_with(ours, head)
        judge.army._seen |= {u.tag: (u, bot.time - age) for u in rest}
        assert judge.look("army", ours).way is Way.CLOSE_IN


def test_an_army_seen_far_away_stayed_there():
    ours, head, rest = crowd(16, 40, 40, True), crowd(5, 54, 40, False, 100), crowd(20, 120, 40, False, 200)
    judge, bot = judge_with(ours, head)
    judge.army._seen |= {u.tag: (u, bot.time - 60) for u in rest}
    assert judge.look("army", ours).way is Way.CLOSE_IN


def test_far_from_home_it_takes_better_odds():
    """On the ladder these went worse than the simulation says, and worse still against Immortals and tanks."""
    ours, theirs = crowd(15, 40, 40, True), crowd(16, 54, 40, False, 100)

    def way(home, theirs=theirs):
        judge, bot = judge_with(ours, theirs)
        bot.townhalls = Halls(home)
        return judge.look("strike", ours).way

    assert way(10) is Way.FIGHT
    assert way(60) is Way.LEAVE
    few = theirs[:13]
    assert way(60, few) is Way.CLOSE_IN
    for u in few[:4]:
        u.type_id = U.IMMORTAL
    assert way(60, few) is Way.LEAVE
    assert way(10, few) is Way.CLOSE_IN


def test_against_protoss_hardly_better_odds_are_enough(monkeypatch):
    """Attacks since PR 177 did as well out there as their score said, also against Immortals."""
    ours, theirs = crowd(15, 40, 40, True), crowd(14, 54, 40, False, 100)
    for u in theirs[:4]:
        u.type_id = U.IMMORTAL

    def look(protoss):
        judge, bot = judge_with(ours, theirs)
        bot.townhalls, bot.pvp = Halls(60), object() if protoss else None
        return judge.look("strike", ours).way

    assert look(False) is Way.LEAVE
    assert look(True) is not Way.LEAVE
    monkeypatch.setattr(config, "PVP_JUDGE_AWAY", config.JUDGE_AWAY)
    monkeypatch.setattr(config, "PVP_JUDGE_HARD", config.JUDGE_HARD)
    assert look(True) is Way.LEAVE


class Rich:
    """Full supply and money in the bank, against an army of 8,000 in resources."""

    def __init__(self, minerals=8000, bases=5, their_bases=2, gateways=20, supply=198, army=8000, their_army=8000):
        self.ours = crowd(15, 40, 40, True)
        self.judge, self.bot = judge_with(self.ours, crowd(16, 54, 40, False, 100))
        self.bot.supply_used, self.bot.minerals, self.bot.vespene = supply, minerals, minerals
        self.bot.townhalls = Halls(60)
        self.bot.townhalls.ready = SimpleNamespace(amount=bases)
        self.bot.structures = lambda _: SimpleNamespace(ready=SimpleNamespace(amount=gateways))
        self.bot.scouting = SimpleNamespace(base_count=lambda: their_bases, army_estimate=lambda: their_army)
        self.judge.army.units, self.judge.army.value = (lambda: self.ours), (lambda units: army)

    def way(self, lost=6000, killed=3000, strength=0.9):
        self.judge.forecast = lambda *a, **k: Forecast(lost, killed, 8000, 8000, 25, strength)
        return self.judge.look("strike", self.ours).way


def test_a_full_bank_pays_for_a_worse_trade_when_they_have_fewer_bases():
    assert Rich().way() is Way.FIGHT
    assert Rich(their_bases=5).way() is Way.LEAVE           # they replace it too
    assert Rich(their_bases=9).way() is Way.LEAVE
    assert Rich(supply=150).way() is Way.LEAVE              # the money buys more army without a fight
    assert Rich(minerals=1500).way() is Way.LEAVE           # it pays for a third of the losses
    assert Rich().way(6000, 300, 0.4) is Way.LEAVE          # a massacre


def test_no_trade_after_which_they_could_finish_us():
    """Blinkstep, ladder, 13:40: 10,000 minerals, 12 gateways, two equal armies. We lost ours, and then every new unit."""
    assert Rich(gateways=4).way() is Way.LEAVE
    assert Rich(their_army=14000).way() is Way.LEAVE
    r = Rich(gateways=12)
    even = Forecast(7900, 3150, 8000, 8000, 25, 0.9)
    assert r.judge.bank_pays(7900) > 0
    assert r.judge.bank_pays(7900, even) > 0
    assert r.judge.bank_pays(7900, even, handicap=1.0) == 0


def test_a_fight_the_bank_pays_for_is_not_called_off_halfway():
    r = Rich()
    g, f = _Group(lost=2500.0, trail=[(0.0, 0.0, 0.0), (12.0, 2500.0, 1000.0)]), Forecast(0, 0, 6000, 6000, 25, 1.0)
    assert not r.judge._going_wrong(g, f)
    r.bot.supply_used, r.bot.time = 150, r.bot.time + 10
    assert not r.judge._going_wrong(g, f)                   # the fight itself takes us below full
    r.bot.time += config.BANK_PAYS_SECONDS
    assert r.judge._going_wrong(g, f)
    r = Rich(minerals=100)
    assert r.judge._going_wrong(g, f)
    g.trail[-1] = (12.0, 2500.0, 200.0)
    assert Rich().judge._going_wrong(g, f)


def test_one_bad_look_does_not_turn_a_charge_round():
    ours, theirs = crowd(24, 40, 40, True), crowd(16, 54, 40, False, 100)
    judge, bot = judge_with(ours, theirs[:12])
    assert judge.look("army", ours).way is Way.CLOSE_IN
    before = judge.groups["army"].score
    bot.time += 1.1
    judge.army._seen = {u.tag: (u, bot.time) for u in theirs}       # four more came into sight
    verdict = judge.look("army", ours)
    assert verdict.forecast.score < judge.groups["army"].score < before     # half of the last look stays in
    judge.groups["army"].score = 0.2
    judge.forecast = lambda *a, **k: Forecast(1000, 900, 4000, 3000, 25, 0.8)
    assert judge.forecast().score < 0.4
    bot.time += 1.1
    judge.army._seen = {u.tag: (u, bot.time) for u in theirs}
    assert judge.look("army", ours).way is Way.CLOSE_IN     # not good enough to go in, good enough to stay in


def test_an_even_fight_is_not_worth_leaving_our_bases_for():
    where = Point2((54, 40))
    judge, _ = judge_with(crowd(12, 30, 40, True), crowd(12, 52, 40, False, 100))
    assert not judge.worth("army", crowd(12, 30, 40, True), where)          # they come to us
    judge, _ = judge_with(crowd(12, 30, 40, True), crowd(12, 52, 40, False, 100))
    assert judge.worth("army", crowd(12, 30, 40, True), where, at_home=True)     # they are at one of our bases
    judge, _ = judge_with(crowd(24, 30, 40, True), crowd(12, 52, 40, False, 100))
    assert judge.worth("army", crowd(24, 30, 40, True), where)
    tanks = crowd(12, 52, 40, False, 100)
    for t in tanks:
        t.type_id = U.LURKERMPBURROWED         # these don't come, they shoot at us from where they are
    judge, _ = judge_with(crowd(12, 30, 40, True), tanks)
    even = judge.forecast(crowd(12, 30, 40, True), tanks, 35).score
    assert judge.worth("army", crowd(12, 30, 40, True), where) == (even >= config.JUDGE_GO)


def test_nobody_walks_out_to_the_first_few_of_a_push():
    """Five are in sight, and as far as we know they have twenty. We used to leave our base for the five."""
    where, whole = Point2((54, 40)), 20 * 175 / config.JUDGE_GUESS

    def goes(at_home=False, supply=150, **scouting):
        ours, head = crowd(16, 40, 40, True), crowd(5, 54, 40, False, 100)
        judge, bot = judge_with(ours, head)
        bot.supply_used = supply
        vars(bot.scouting).update({"army_estimate": lambda: whole, **scouting})
        return judge.worth("army", ours, where, at_home=at_home)

    assert not goes()
    assert goes(army_estimate=lambda: 0.0)
    assert goes(elsewhere=lambda *when: 14 * 175)                                       # the others are at another base
    assert goes(at_home=True)                                                           # nothing to wait for
    assert goes(supply=190)


def test_at_home_nobody_runs_at_the_first_few_of_a_push():
    def way(mode, estimate=0.0):
        ours, head = crowd(20, 40, 40, True), crowd(6, 54, 40, False, 100)
        judge, bot = judge_with(ours, head)
        judge.army.mode, bot.scouting.army_estimate = SimpleNamespace(value=mode), lambda: estimate
        return judge.look("army", ours).way

    assert way("defend") is Way.CLOSE_IN
    assert way("defend", 25 * 175) is Way.FIGHT
    assert way("attack", 25 * 175) is Way.CLOSE_IN          # out there it is their base that the others would have to come to


def test_units_in_the_dark_count_with_the_health_we_know():
    ours, theirs = crowd(16, 40, 40, True), crowd(12, 54, 40, False, 100)
    known = judge_with(ours, theirs)[0].look("army", ours).forecast
    for u in theirs[2:]:
        u.health = u.shield = 0
    dark = judge_with(ours, theirs)[0].look("army", ours).forecast
    assert abs(dark.score - known.score) < 0.1


def test_invisible_units_are_not_a_fight():
    ours, theirs = crowd(12, 40, 40, True), crowd(3, 48, 40, False, 100)
    for u in theirs:
        u.can_be_attacked = False
    judge, _ = judge_with(ours, theirs)
    assert judge.look("army", ours) is None


def test_a_zergling_or_two_are_not_worth_a_decision():
    ours, one = crowd(20, 40, 40, True), crowd(1, 52, 40, False, 100)
    judge, _ = judge_with(ours, one)
    assert judge.look("army", ours) is None


def test_errors_in_the_army_switch_the_new_parts_off():
    class Failing(BulwarkBot):
        time_formatted = "10:00"

        def __init__(self):
            self.errors, self.army = {}, Army.__new__(Army)
            self.army.bot, self.army.judge, self.army.answer = self, SimpleNamespace(enabled=True), SimpleNamespace(enabled=True)
            for part in ("regroup", "recall", "cliffs", "worms", "spies"):
                setattr(self.army, part, SimpleNamespace(on=True))

    def broken():
        raise ValueError

    bot = Failing()
    for part in ["economy"] * config.ARMY_ERRORS + ["army"] * (config.ARMY_ERRORS - 1):
        asyncio.run(bot._run(part, broken))
    assert bot.army.judge.enabled       # one error costs one look, not the fight choices for the rest of the game
    asyncio.run(bot._run("army", broken))
    assert not bot.army.judge.enabled and not bot.army.answer.enabled
    assert not bot.army.regroup.on and not bot.army.recall.on and not bot.army.cliffs.on
    assert not bot.army.worms.on and not bot.army.spies.on


def test_nothing_to_decide_without_an_enemy_near():
    ours = crowd(20, 40, 40, True)
    judge, _ = judge_with(ours, crowd(10, 90, 40, False, 100))
    assert judge.look("army", ours) is None
    assert not judge.leaving("army", ours)


def test_a_straggler_that_meets_them_alone_does_not_decide_for_everyone():
    ours = crowd(20, 20, 20, True) + [FakeUnit(50, 100, 100, True)]
    judge, _ = judge_with(ours, crowd(12, 106, 100, False, 100))
    assert judge.look("strike", ours) is None
    # The same enemies in front of the group itself: that is a decision.
    judge, _ = judge_with(ours, crowd(12, 34, 20, False, 100))
    assert judge.look("strike", ours) is not None


def test_a_few_units_do_not_answer_for_the_whole_strike():
    strike, late = crowd(20, 20, 20, True), [FakeUnit(50, 100, 100, True)]
    judge, bot = judge_with(strike + late, crowd(12, 106, 100, False, 100))
    for _ in range(3):
        assert judge.look("strike", strike + late) is None
        assert not judge.closing_in("strike", Units(late, None))      # the same step, only those with an enemy near
        assert not judge.leaving("strike", Units(strike + late, None))
        bot.time += 0.1


def test_losing_units_to_something_it_cannot_see_it_leaves():
    ours = crowd(12, 40, 40, True)
    judge, bot = judge_with(ours, [])
    judge.look("strike", ours)
    bot.time += 3
    bot.units.tags = {u.tag for u in ours[4:]}
    assert judge.leaving("strike", ours[4:])


class Fort(FakeUnit):
    """A Planetary Fortress."""
    is_structure, movement_speed, radius, shield = True, 0.0, 2.75, 0
    health_max, shield_max = 1500, 0

    def __init__(self, tag, x, y, health=1500):
        super().__init__(tag, x, y, False)
        self.type_id, self.health = U.PLANETARYFORTRESS, health


def test_a_fortress_alone_is_an_enemy_we_can_see():
    # Ephemeron, 14:02 and 14:27: 35 units turned around in front of one that had 238 of its 1,500 health left.
    ours = crowd(20, 40, 40, True)
    judge, bot = judge_with(ours, [])
    fort = Fort(100, 54, 42)
    bot.enemy_structures = [fort]
    assert judge.look("strike", ours).way is Way.CLOSE_IN
    bot.time += 6
    bot.units.tags, fort.health = {u.tag for u in ours[4:]}, 500        # four fell
    assert judge.look("strike", ours[4:]).way is Way.CLOSE_IN
    few = crowd(3, 44, 40, True)
    judge, bot = judge_with(few, [])
    bot.enemy_structures = [fort]
    fort.health = 1500
    assert judge.look("strike", few).way is Way.LEAVE
    far = crowd(20, 20, 40, True)
    judge, bot = judge_with(far, [])
    bot.enemy_structures = [fort]
    assert judge.look("strike", far) is None        # it doesn't reach us there


def test_the_part_of_a_fortress_we_shot_away_counts():
    judge, bot = judge_with([], [])
    fort = Fort(100, 54, 42, health=600)
    bot.enemy_structures = [fort]
    assert abs(judge.damage_done() - 0.6 * 175) < 1
    fort.health = 0         # out of sight
    assert abs(judge.damage_done() - 0.6 * 175) < 1
    bot.enemy_structures = []       # gone: from here on it is in the score of the game
    assert judge.damage_done() == 0


def test_nobody_left_in_the_fight_is_no_error():
    """The last one that fought died, everyone else was on the way to the meeting point: that was an average of no
    positions, and the army played on without the judge, regrouping and recalls."""
    ours = crowd(12, 40, 40, True)
    judge, bot = judge_with(ours, [])
    judge.look("army", ours)
    bot.time += 3
    bot.units.tags = {u.tag for u in ours[4:]}
    assert judge.look("army", []) is None
    assert not judge.closing_in("army", Units([], None)) and not judge.leaving("army", Units([], None))
    bot.time += 0.1
    assert judge.leaving("army", ours[4:])      # back together: the four are not forgotten


def test_one_simulated_fight_per_step():
    """At normal speed the game doesn't wait: five of them in one step took more than the time between two looks."""
    army, strike = crowd(24, 40, 40, True), crowd(20, 40, 90, True, 50)
    foes = crowd(10, 56, 40, False, 100) + crowd(10, 56, 90, False, 150)
    judge, bot = judge_with(army + strike, foes)
    asked = []
    forecast = judge.forecast
    judge.forecast = lambda *a, **k: (asked.append(bot.time), forecast(*a, **k))[1]
    for _ in range(40):     # 3.6 seconds
        judge.army._seen = {tag: (u, bot.time) for tag, (u, _) in judge.army._seen.items()}
        assert judge.look("army", army).way is judge.look("strike", strike).way is Way.CLOSE_IN
        bot.time += 0.09
    assert max(asked.count(t) for t in asked[2:]) == 1      # both needed their first answer at once
    assert 7 <= len(asked) <= 8     # and both still get a new one every second


def test_colossi_that_shoot_at_our_buildings_are_at_our_base():
    class Buildings:
        def closest_distance_to(self, p):
            return p.distance_to(Point2((0, 0)))

    army = Army.__new__(Army)
    army.bot = SimpleNamespace(structures=Buildings())
    colossus, stalker = FakeUnit(1, 11, 0, False), FakeUnit(2, 11, 0, False)
    colossus.type_id = U.COLOSSUS
    assert army._shelled([stalker, colossus])
    assert not army._shelled([stalker])             # comes closer before it can shoot
    colossus.position = Point2((15, 0))
    assert not army._shelled([colossus])


def test_far_ahead_an_even_fight_is_good_enough(monkeypatch):
    # Terran copy, 7:40: 4,450 against 2,325 went home without a shot, because a fight there would cost both about the same.
    ours, theirs = crowd(24, 40, 40, True), crowd(13, 54, 40, False, 100)
    for u in theirs:
        u.type_id, u.health, u.health_max = U.IMMORTAL, 200, 200
    for lead in (False, True):
        monkeypatch.setattr(config, "JUDGE_LEAD", lead)
        judge, bot = judge_with(ours, theirs)
        bot.townhalls = Halls(60)
        assert (judge.look("strike", ours).way is Way.LEAVE) == (not lead)
    # Only as long as we are that far ahead.
    few = ours[:14]
    judge, bot = judge_with(few, theirs)
    bot.townhalls = Halls(60)
    assert judge.look("strike", few).way is Way.LEAVE


def test_far_ahead_nobody_turns_round_half_way_up_the_ramp(monkeypatch):
    # Practice Protoss, 7:23: 5,225 against 3,800, and on the ramp the forecast went from good to bad.
    ours, theirs = crowd(30, 40, 40, True), crowd(12, 54, 40, False, 100)
    for going_on in (0.0, 0.5):
        monkeypatch.setattr(config, "JUDGE_LEAD_IN", going_on)
        judge, bot = judge_with(ours, theirs)
        bot.townhalls = Halls(60)
        assert judge.look("strike", ours).way is Way.CLOSE_IN
        judge.forecast = lambda *a, **kw: Forecast(4700, 1700, 5225, 3800, 20, 1.2)
        for _ in range(8):          # the score follows slowly
            bot.time += 3.1
            judge.army._seen = {u.tag: (u, bot.time) for u in theirs}
            last = judge.look("strike", ours).way
        assert (last is Way.LEAVE) == (not going_on)
    # Not when they have as much as we do.
    judge.forecast = lambda *a, **kw: Forecast(3800, 1700, 3800, 3800, 20, 0.8)
    for _ in range(8):
        bot.time += 3.1
        judge.army._seen = {u.tag: (u, bot.time) for u in theirs}
        last = judge.look("strike", ours).way
    assert last is Way.LEAVE


def test_the_next_pack_is_worth_waiting_for():
    head, pack = crowd(9, 60, 40, True), crowd(10, 20, 40, True, 50)
    theirs = crowd(14, 72, 40, False, 100)
    judge, bot = judge_with(head + pack, theirs)
    assert judge.look("strike", head).way is Way.LEAVE
    judge, bot = judge_with(head + pack, theirs)
    assert judge.look("strike", head, pack).way is Way.JOIN
    bot.time += 9               # but not forever
    judge.army._seen = {tag: (u, bot.time) for tag, (u, _) in judge.army._seen.items()}
    assert judge.look("strike", head, pack).way is Way.LEAVE


def test_losses_of_the_small_group_are_forgotten_once_the_pack_is_here():
    # Protoss copy, 6:41: 9 units lost 350 for 100 and went home, with six more ten seconds away.
    head, pack = crowd(9, 40, 40, True), crowd(8, 30, 40, True, 50)
    theirs = crowd(6, 54, 40, False, 100)
    judge, bot = judge_with(head + pack, theirs)
    assert judge.look("strike", head, pack).way is Way.CLOSE_IN
    bot.time += 3.1
    bot.units.tags -= {u.tag for u in head[:3]}      # a third of the group in three seconds, for nothing
    judge.army._seen = {u.tag: (u, bot.time) for u in theirs}
    assert judge.look("strike", head[3:], pack).way is Way.JOIN
    bot.time += 3.1
    judge.army._seen = {u.tag: (u, bot.time) for u in theirs}
    assert judge.look("strike", head[3:] + pack).way is Way.CLOSE_IN


def test_the_fight_starts_anew_when_the_rest_of_a_long_column_has_arrived(monkeypatch):
    # Practice Protoss, 6:36: 11 of ours met 12 far in front of the others and lost 1,050 for 350 while they waited. Then all
    # were there, 4,000 against 2,575, and went home because of what those 11 had lost.
    theirs = crowd(13, 54, 40, False, 100)
    monkeypatch.setattr(config, "JUDGE_WRONG_ASKS", False)      # the forecast was good enough all the time
    for joined in (False, True):
        monkeypatch.setattr(config, "JUDGE_JOINED", joined)
        head, tail = crowd(9, 40, 40, True), crowd(14, 0, 40, True, 50)
        judge, bot = judge_with(head + tail, theirs)
        assert judge.look("strike", head + tail).way is Way.JOIN
        bot.time += 3.1
        alive = head[5:] + tail
        bot.units.tags -= {u.tag for u in head[:5]}      # five of them die on the spot
        for u in tail:
            u.position = Point2((u.position.x + 38, u.position.y))      # and the rest is here
            u.position_tuple = tuple(u.position)
        judge.army._seen = {u.tag: (u, bot.time) for u in theirs}
        assert (judge.look("strike", alive).way is Way.LEAVE) == (not joined)
    # A bad start of all of them together still ends it, also when the forecast has a say in it.
    monkeypatch.setattr(config, "JUDGE_WRONG_ASKS", True)
    bot.time += 3.1
    for u in alive[-6:]:
        judge.on_unit_destroyed(u.tag)
    bot.units.tags -= {u.tag for u in alive[-6:]}
    judge.army._seen = {u.tag: (u, bot.time) for u in theirs}
    assert judge.look("strike", alive[:-6]).way is Way.LEAVE and judge.groups["strike"].wrong_at == bot.time


def test_a_bad_start_ends_a_fight_only_if_the_forecast_was_not_much_better(monkeypatch):
    # Practice Protoss on World of Sleepers, 6:59: 36 of ours against two thirds as many. The first ten came through a narrow way,
    # lost 1,575 for 525, and all of them went home.
    def after_a_bad_start(theirs_there, asks=True, dead=6):
        monkeypatch.setattr(config, "JUDGE_WRONG_ASKS", asks)
        ours, theirs = crowd(28, 40, 40, True), crowd(theirs_there, 54, 40, False, 100)
        judge, bot = judge_with(ours, theirs)
        assert judge.look("strike", ours).way is not Way.LEAVE
        bot.time += 3.1
        for u in ours[:dead]:
            judge.on_unit_destroyed(u.tag)
        bot.units.tags -= {u.tag for u in ours[:dead]}
        judge.army._seen = {u.tag: (u, bot.time) for u in theirs}
        way = judge.look("strike", ours[dead:]).way
        assert judge._going_wrong(judge.groups["strike"], judge.groups["strike"].verdict.forecast)
        return way

    assert after_a_bad_start(12, asks=False) is Way.LEAVE
    assert after_a_bad_start(12) is not Way.LEAVE       # 22 of ours against 12 of theirs
    assert after_a_bad_start(22) is Way.LEAVE           # 22 against 22, and it goes badly
    assert after_a_bad_start(12, dead=14) is Way.LEAVE  # half of us dead for nothing: the forecast was wrong


# ------------------------------------------------------------------ two groups in one fight, and how it goes so far --
class Mine(list):
    """bot.units, as far as the judge needs it."""
    @property
    def tags(self):
        return {u.tag for u in self}

    def of_type(self, kinds):
        return []


def two_groups(gap=0.0):
    """A strike and the main army, each too weak alone for the fight that both are in."""
    army, strike = crowd(9, 40, 40, True), crowd(9, 40, 48 + gap, True, 50)
    judge, bot = judge_with(army + strike, crowd(13, 54, 44, False, 100))
    bot.units = Mine(army + strike)
    return judge, bot, army, strike


def looks(judge, bot, army, strike):
    for _ in range(12):
        said = judge.look("army", army), judge.look("strike", strike)
        bot.time += 0.5
    return [v.way for v in said]


def test_two_groups_in_the_same_fight_are_judged_together(monkeypatch):
    monkeypatch.setattr(config, "JUDGE_TOGETHER", False)
    assert looks(*two_groups()) == [Way.LEAVE, Way.LEAVE]
    monkeypatch.setattr(config, "JUDGE_TOGETHER", True)
    assert Way.LEAVE not in looks(*two_groups())


def test_who_is_beside_us():
    judge, bot, army, strike = two_groups()
    here = Point2((47, 44))
    judge.look("strike", strike)
    assert {u.tag for u in judge.beside("army", army, here)} == {u.tag for u in strike}
    assert judge.beside("army", army + strike, here) == []           # nobody counts twice
    assert judge.beside("army", army, Point2((47, 44 + config.JUDGE_BESIDE + 5))) == []      # that is another fight
    judge.groups["strike"].wrong_at = bot.time - 1
    assert judge.beside("army", army, here) == []                    # they are leaving
    judge.groups["strike"].wrong_at = -99.0
    bot.time += 2
    assert judge.beside("army", army, here) == []                    # nobody asked for them lately: that strike is over


def test_what_both_groups_lost_says_whether_a_fight_goes_wrong():
    judge, bot, army, strike = two_groups()
    f = Forecast(1000, 1000, 3000, 2000, 25, 2.0)
    for name, group in (("army", army), ("strike", strike)):
        judge.look(name, group)
    a, b = judge.groups["army"], judge.groups["strike"]
    a.lost, b.lost = a.lost + 300, b.lost + 600
    assert not judge._going_wrong(a, f)                 # 300 of 3,000 is not much
    assert judge._going_wrong(a, f, [b])                # 900 of them is, and we killed nothing
    a.trail.append((bot.time, a.lost, a.trail[-1][2] + 2000))
    assert not judge._going_wrong(a, f, [b])


def test_a_dead_unit_counts_where_its_group_is_now():
    judge, bot, army, strike = two_groups()
    judge.look("strike", army)
    old = judge.groups["strike"]
    old.where, old.asked = Point2((150, 150)), bot.time - 200       # over since minutes, and nobody cleared the list
    judge.look("army", army)
    judge.on_unit_destroyed(army[0].tag)
    assert [d.place for d in judge.deaths] == [judge.groups["army"].where] and judge.deaths[0].mine


def test_the_army_at_home_counts_the_strike_that_fights_out_there():
    judge, bot, army, strike = two_groups()
    there = Point2((54, 44))
    assert not judge.worth("army", army, there)
    judge.look("strike", strike)
    bot.time += 2
    judge.look("strike", strike)
    assert judge.worth("army", army, there)


def fight_so_far(ours_dead, theirs_dead, away=0.0, forecast=0.0):
    """A fight that is a little too bad to stay in, after five seconds in which these died."""
    ours, theirs = crowd(12, 40, 40, True), crowd(14, 54, 40, False, 100)
    judge, bot = judge_with(ours, theirs)
    judge.forecast = lambda *a, **k: Forecast(1000, 1000, 2000, 2000, 25, 2 ** (forecast / 0.9))
    judge.look("army", ours)
    judge.forecast = lambda *a, **k: Forecast(2000, 500, 2000, 2000, 25, 0.6)
    bot.time += 5
    for i in range(theirs_dead):
        judge.army._seen[200 + i] = (FakeUnit(200 + i, 50 + away, 40, False), bot.time)
        judge.on_unit_destroyed(200 + i)
    for u in crowd(ours_dead, 40, 40, True, 300):
        judge.groups["army"].values[u.tag] = 175.0
        judge.on_unit_destroyed(u.tag)
    judge.groups["army"].score = None
    return judge.look("army", ours).way


def test_a_fight_that_goes_better_than_forecast_is_not_called_off():
    assert fight_so_far(0, 0) is Way.LEAVE
    assert fight_so_far(1, 12) is not Way.LEAVE
    assert fight_so_far(12, 12) is Way.LEAVE                      # as bad as we said
    assert fight_so_far(1, 1) is Way.LEAVE                        # says little
    assert fight_so_far(1, 12, away=60) is Way.LEAVE              # they died in another place
    assert fight_so_far(3, 8, forecast=3.0) is Way.LEAVE          # we expected more of it


def test_old_deaths_are_forgotten():
    judge, bot = judge_with([], [])
    for i in range(3):
        judge.army._seen[i] = (FakeUnit(i, 50, 40, False), bot.time)
        judge.on_unit_destroyed(i)
        bot.time += config.JUDGE_CHECK_SECONDS / 2 + 1
    assert len(judge.deaths) == 2
    judge.on_unit_destroyed(12345)      # a probe, a building: not one to count
    assert len(judge.deaths) == 1
