import math
import random
from types import SimpleNamespace

import pytest
from sc2.position import Point2

from bot import config
from bot.army import closest_places, formation_slots
from bot.recon import Recon, _segment_distance, spread, worst_place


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
