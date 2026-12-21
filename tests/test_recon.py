from sc2.position import Point2

from bot.army import formation_slots
from bot.recon import Recon, _segment_distance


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
