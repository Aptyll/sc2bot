import math
import random
from types import SimpleNamespace

import pytest
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import config
from bot.army import closest_places, formation_slots
from bot.recon import Recon, ScoutJob, _segment_distance, spread, worst_place


def test_scout_flies_straight_when_healthy():
    pos, target = Point2((0, 0)), Point2((30, 0))
    threats = [(Point2((15, 0)), 6.0)]
    assert Recon.scout_step(pos, target, threats, 0.75, retreating=False, careful=False) == target


def test_scout_backs_out_of_range_after_taking_fire():
    pos = Point2((10, 0))
    threat = Point2((15, 0))
    step = Recon.scout_step(pos, Point2((30, 0)), [(threat, 6.0)], 0.75, retreating=True, careful=False)
    assert step.x < pos.x  # away from the threat
    assert step.distance_to(threat) > 6.0 + 0.75


def test_scout_hovers_at_edge_when_retreat_done_reaching():
    pos = Point2((0, 0))
    assert Recon.scout_step(pos, Point2((30, 0)), [(Point2((15, 0)), 6.0)], 0.75, True, False) == pos


def test_careful_scout_goes_around_threat():
    pos, target = Point2((0, 0)), Point2((30, 0))
    threat = Point2((15, 0))
    step = Recon.scout_step(pos, target, [(threat, 6.0)], 0.75, retreating=False, careful=True)
    assert step != target
    assert step.distance_to(threat) >= 6.0 + 0.75 + 1.5  # never enters the reach


def test_careful_scout_steps_out_when_inside():
    pos, threat = Point2((13, 0)), Point2((15, 0))
    step = Recon.scout_step(pos, Point2((30, 0)), [(threat, 6.0)], 0.75, retreating=False, careful=True)
    assert step.distance_to(threat) > pos.distance_to(threat)


def test_segment_distance():
    assert _segment_distance(Point2((0, 0)), Point2((10, 0)), Point2((5, 3))) == 3
    assert _segment_distance(Point2((0, 0)), Point2((10, 0)), Point2((13, 4))) == 5


def test_units_keep_their_place_in_the_formation():
    """Two rows behind each other: an inch of movement must not make front and back row change places."""
    places = formation_slots(Point2((50, 50)), Point2((90, 50)), [16], spacing=1.7)[0]
    rng = random.Random(1)
    standing = [Point2((p.x + rng.uniform(-0.6, 0.6), p.y + rng.uniform(-0.6, 0.6))) for p in places]
    assert closest_places(standing, places) == places
    # Coming from the left, nobody ends up with a much longer way than in the best order.
    coming = [Point2((10, 40 + i)) for i in range(16)]
    given = closest_places(coming, places)
    assert sorted(given) == sorted(places)
    assert max(u.distance_to(p) for u, p in zip(coming, given)) < 48


def test_formation_spreads_and_orders_rows():
    center, enemy = Point2((50, 50)), Point2((100, 50))
    slots = formation_slots(center, enemy, [3, 10], spacing=1.7)
    assert [len(g) for g in slots] == [3, 10]
    front_x = max(p.x for p in slots[0])
    assert all(p.x < front_x for p in slots[1])  # stalkers behind zealots
    every = slots[0] + slots[1]
    for i, a in enumerate(every):
        for b in every[i + 1:]:
            assert a.distance_to(b) >= 1.7 - 1e-6


def test_spread_shows_a_whole_main_from_a_few_places():
    cells = [(x, y) for x in range(100, 132) for y in range(100, 128)]
    looks = spread(cells, 4, 9.0)
    seen = sum(any(math.dist((x + 0.5, y + 0.5), p) <= 9.0 for p in looks) for x, y in cells)
    assert len(looks) == 4
    assert seen >= 0.85 * len(cells)
    assert spread([], 4, 9.0) == []
    assert len(spread([(50, 50), (51, 50)], 4, 9.0)) == 1  # one place shows it all


@pytest.mark.parametrize("sentries, second", [(3, "recon"), (config.WATCH_FROM_SENTRIES, "watch")])
def test_a_second_scout_watches_our_side_only_with_a_sentry_to_spare(sentries, second):
    class Group(list):
        amount = property(len)
        tags = property(lambda self: {u.tag for u in self})

    recon = Recon(SimpleNamespace(time=400.0, time_formatted="06:40", units=lambda kind: Group([None] * sentries)))
    scouts = Group([SimpleNamespace(tag=1), SimpleNamespace(tag=2)])
    recon.hallucinations = lambda: scouts
    recon._give_roles(scouts)
    assert recon.role == {1: "recon", 2: second}


def test_the_army_is_called_to_one_place_the_base_with_most_enemies():
    main, natural = Point2((20, 20)), Point2((60, 20))
    mutalisks = [(Point2((58 + i, 24)), 200.0) for i in range(3)]
    zerglings = [(Point2((22, 26 + 0.1 * i)), 25.0) for i in range(20)]       # 500 against 600
    assert worst_place(mutalisks + zerglings, [main, natural]).distance_to(natural) < 5
    # About even: it stays where it called a moment ago, whoever moves a little.
    assert worst_place(mutalisks + zerglings, [main, natural], before=Point2((22, 26))) == Point2((22, 26))
    assert worst_place(mutalisks + zerglings[:8], [main, natural], before=Point2((22, 26))).distance_to(natural) < 5


def _over_there(known=(), last=None, now=330.0, bases=(), worth=500.0, holding=False, pvp=None, pushed=False):
    """A Recon with their main at (150, 50), their natural at (130, 50) and ours at (30, 50).
    known: (value, seconds since seen) of each of their units. last: the middle of the group seen last. bases: their others."""
    from bot.scouting import Scouting

    main, natural, home = Point2((150, 50)), Point2((130, 50)), Point2((10, 50))
    sc = SimpleNamespace(
        army_book={i: SimpleNamespace(value=v, last_seen=now - ago) for i, (v, ago) in enumerate(known)},
        enemy_army_cluster=lambda max_age: None if last is None else (last, worth, now - 40),
        enemy_natural=lambda: natural, enemy_main_guess=main, location_seen={},
        structures={i: SimpleNamespace(type_id=U.HATCHERY, position=p) for i, p in enumerate((main, natural, *bases))})
    sc.army_located = lambda seconds: Scouting.army_located(sc, seconds)
    bot = SimpleNamespace(time=now, time_formatted="05:30", scouting=sc, start_location=home, is_visible=lambda p: True, pvp=pvp,
                          army=SimpleNamespace(rally_point=lambda: Point2((40, 50))), macro=SimpleNamespace(holding=lambda: holding, push_expected=lambda: pushed),
                          expansion_locations_list=[home, Point2((30, 50)), Point2((90, 20)), Point2((120, 20)), Point2((130, 80)), natural, main])
    sc.bot = bot
    recon = Recon(bot)
    recon.points_of_interest = lambda: [(Point2((100, 90)), "base", 1.2)]
    return recon


def test_a_scout_looks_at_their_army_before_the_tour_of_bases():
    recon = _over_there(known=[(500, 70)])
    scout = SimpleNamespace(tag=1, distance_to=lambda p: p.distance_to(Point2((40, 50))))
    job = recon._pick_target(scout)
    assert job.kind == "find" and job.target == Point2((118, 50))       # in front of their natural
    assert not recon._done(scout, job)                                  # in sight is not close enough to count them
    recon._looked(job)
    job = recon._pick_target(scout)
    assert job.target == Point2((130, 50))                              # nobody there: the natural itself
    recon._looked(job)
    assert recon._pick_target(scout).kind == "base"                     # nor there: on with the tour
    recon.bot.time += config.SCOUT_ARMY_EVERY + 1
    assert recon._pick_target(scout).target == Point2((118, 50))        # half a minute later: once more


def test_a_scout_goes_where_their_army_was_last_seen():
    assert _over_there(known=[(500, 40)], last=Point2((110, 80))).army_looks()[0] == Point2((110, 80))
    on_our_side = _over_there(known=[(500, 40)], last=Point2((45, 60)))
    assert on_our_side.army_looks()[0] == Point2((118, 50))             # our half is watched by our own units


def test_a_scout_does_not_follow_one_zergling():
    lone = _over_there(known=[(500, 40)], last=Point2((110, 80)), worth=50.0)
    assert lone.army_looks()[0] == Point2((118, 50))                    # 50 of the 500 we know of: not their army
    recon = _over_there(known=[(500, 40)], last=Point2((110, 80)))
    recon._looked(ScoutJob(Point2((107, 78)), "find", recon.bot.time))
    recon.bot.scouting.enemy_army_cluster = lambda max_age: (Point2((90, 95)), 500.0, recon.bot.time)
    assert recon.army_looks()[0] == Point2((118, 50))                   # looked at a moment ago, has walked on since


@pytest.mark.parametrize("known, looks", [([(500, 5)], 0), ([(500, 5), (900, 60)], 2), ([], 2)])
def test_no_look_at_an_army_we_have_just_seen(known, looks):
    assert len(_over_there(known=known).army_looks()) == looks


def test_their_other_bases_come_last_the_closest_to_us_first():
    third, fourth = Point2((130, 80)), Point2((100, 80))
    assert _over_there(bases=(third, fourth)).army_looks()[1:] == [Point2((130, 50)), fourth, third]


def test_a_third_base_of_theirs_would_end_the_alarm_so_scouts_look_there_first():
    recon = _over_there(known=[(500, 70)], holding=True)
    scout = SimpleNamespace(tag=1, distance_to=lambda p: p.distance_to(Point2((40, 50))))
    assert recon.third_looks() == [Point2((130, 80)), Point2((120, 20))]
    recon.bot.scouting.location_seen[Point2((130, 80))] = recon.bot.time - 60
    assert recon.third_looks() == [Point2((120, 20)), Point2((130, 80))]           # the one we know least about first
    job = recon._pick_target(scout)
    assert (job.kind, job.target) == ("third", Point2((120, 20)))
    recon._looked(job)
    recon.bot.scouting.location_seen[Point2((130, 80))] = recon.bot.time - 5
    assert recon._pick_target(scout).kind == "find"                     # both seen: on with their army
    recon.bot.time += config.PVP_HOLD_THIRD_AGAIN
    assert recon.third_looks() == [Point2((130, 80))]
    assert not _over_there(known=[(500, 70)]).third_looks()


@pytest.mark.parametrize("now, pvp, looks", [
    (config.PVP_HOLD_THIRD_FROM - 1, True, 0), (config.PVP_HOLD_THIRD_FROM, True, 2), (config.PVP_HOLD_THIRD_FROM, None, 0),
    (config.PVP_HOLD_COUNT_FROM, True, 0)])
def test_the_first_scout_looks_for_it_just_before_the_alarm_can_start(now, pvp, looks):
    assert len(_over_there(now=now, pvp=pvp).third_looks()) == looks


@pytest.mark.parametrize("now, pushed, looks", [(config.PVT_THIRD_LOOKS_FROM - 1, True, 0), (config.PVT_THIRD_LOOKS_FROM, True, 2), (300.0, False, 0)])
def test_scouts_look_for_the_third_base_of_a_terran_whose_push_we_wait_for(now, pushed, looks):
    assert len(_over_there(now=now, pushed=pushed).third_looks()) == looks


@pytest.mark.parametrize("kind, goes_on", [("third", True), ("base", False)])
def test_a_scout_that_looks_for_their_third_base_flies_through_fire(kind, goes_on):
    recon, moves = _over_there(holding=True), []
    recon.bot.is_visible = lambda p: False
    third = Point2((130, 80))
    recon.air_threats = lambda: [(Point2((122, 68)), 6.0)]
    scout = SimpleNamespace(tag=1, position=Point2((118, 64)), radius=0.75, health=80, shield=0, health_max=120, shield_max=60, move=moves.append,
                            distance_to=lambda p: p.distance_to(Point2((118, 64))))
    recon.jobs[1], recon.last_hp[1] = ScoutJob(third, kind, recon.bot.time - 20), 106
    recon._scout(scout)
    assert (moves == [third]) is goes_on


def test_the_first_scout_still_goes_for_their_main():
    assert _over_there(now=config.SCOUT_ARMY_FROM - 40).army_looks() == []
