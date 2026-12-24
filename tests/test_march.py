"""An attack on its way walks past buildings, doesn't stop on a ramp and arrives together (no game needed)."""

from types import SimpleNamespace as NS

import numpy as np
import pytest
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import config
from bot.march import March, head_of_column, hunters, minds
from bot.split import WalkMap

TARGET = Point2((50, 50))


def march(*structures):
    grid = NS(data_numpy=np.ones((100, 100), dtype=np.uint8))
    ramp = NS(points=frozenset(Point2((x, y)) for x in range(20, 24) for y in range(30, 34)))
    return March(NS(state=NS(game_loop=1), game_info=NS(pathing_grid=grid, map_ramps=[ramp]), pvp=None,
                    scouting=NS(structures={i: NS(type_id=t, position=Point2(p)) for i, (t, p) in enumerate(structures)})))


def unit(x, y):
    p = Point2((x, y))
    return NS(position=p, distance_to=lambda other: p.distance_to(getattr(other, "position", other)))


def test_walks_past_a_gateway_but_not_past_a_cannon():
    far = unit(50, 20)
    assert march((U.GATEWAY, (52, 20))).passes(far, TARGET)
    assert not march((U.PHOTONCANNON, (52, 20))).passes(far, TARGET)
    assert march((U.PHOTONCANNON, (80, 20))).passes(far, TARGET)


def test_attacks_once_it_is_there():
    assert not march().passes(unit(50, 50 - config.EARLY_WALK_PAST + 1), TARGET)


def test_knows_the_ramps():
    m = march()
    assert m.near_ramp(Point2((21.5, 31.5)))
    assert m.near_ramp(Point2((23.5 + config.RAMP_CLEAR, 31.5)))
    assert not m.near_ramp(Point2((24.5 + config.RAMP_CLEAR, 31.5)))


def test_stalkers_wait_for_three_colossi():
    # Voltron, 7:44: three of 24 units, but a third of what the attack was worth.
    stalkers = [(i, 30.0 + i % 6, 175.0) for i in range(13)]
    colossi = [(100 + i, 52.0 + i, 500.0) for i in range(3)]
    assert head_of_column(stalkers + colossi) == {i for i, _, _ in stalkers}
    assert head_of_column(stalkers + [(tag, at - 18, worth) for tag, at, worth in colossi]) == set()


def test_lookouts_in_front_wait_for_the_army():
    # BigCheese, 7:02: four Stalkers 11 cells ahead of 27 others died first.
    army = [(i, 74.0 + i % 13, 175.0) for i in range(27)]
    lookouts = [(100 + i, 59.0 + i, 175.0) for i in range(4)]
    assert head_of_column(army + lookouts) == {100, 101, 102, 103}


def test_nobody_waits_for_one_straggler_or_for_the_next_pack():
    army = [(i, 40.0 + i % 10, 175.0) for i in range(20)]
    assert head_of_column(army + [(100, 70.0, 100.0)]) == set()
    assert head_of_column(army + [(100 + i, 95.0, 175.0) for i in range(8)]) == set()
    assert head_of_column([]) == set()
    assert head_of_column([(1, float("inf"), 175.0)]) == set()


def column(*places, health=160.0):
    """Stalkers at these x on the way to GOAL."""
    out = []
    for i, x in enumerate(places):
        p = Point2((x, 50.5))
        out.append(NS(tag=i, position=p, health=health, shield=0.0, is_flying=False, type_id=U.STALKER,
                      distance_to=lambda other, p=p: p.distance_to(getattr(other, "position", other))))
    return out


@pytest.fixture
def on_the_way():
    m = march()
    m.bot.time, m.bot.time_formatted = 400.0, "06:40"
    ground = NS(map=WalkMap(np.ones((100, 100), dtype=bool)))
    m.bot.army = NS(value=lambda units: 175.0 * len(units), posts=NS(ground=ground), _seen={},
                    _part=lambda name, fn, *args, otherwise=None: fn(*args))
    return m


GOAL = Point2((90, 50))
LONG = (45, 44, 43, 20, 19, 18)       # three in front, three 25 behind


def test_the_front_stands_still_until_the_others_are_there(on_the_way, caplog):
    m = on_the_way
    with caplog.at_level("INFO"):
        for _ in range(3):
            assert m.waiting("strike", column(*LONG), GOAL) == {0, 1, 2}
            m.bot.time += 0.5
            assert m.waiting("strike", column(45, 44, 43, 41, 40, 39), GOAL) == set()
            m.bot.time += 0.5
    assert len(caplog.records) == 1      # one line, not one for every step


def test_not_for_ever(on_the_way):
    m = on_the_way
    waited = 0
    for _ in range(40):
        waited += bool(m.waiting("strike", column(*LONG), GOAL))
        m.bot.time += 0.5
    assert waited == pytest.approx(config.COLUMN_WAIT / 0.5, abs=2)


def test_nobody_waits_in_a_fight_or_under_fire(on_the_way):
    m = on_the_way
    foe = NS(position=Point2((54, 50)), type_id=U.MARINE)
    m.bot.army._seen = {1: (foe, m.bot.time)}
    assert m.waiting("strike", column(*LONG), GOAL) == set()
    m.bot.army._seen = {}
    assert m.waiting("strike", column(*LONG), GOAL) == {0, 1, 2}
    m.bot.time += 0.5
    assert m.waiting("strike", column(*LONG, health=130.0), GOAL) == set()      # a tank we don't see
    m.bot.time += 0.5
    assert m.waiting("strike", column(*LONG, health=130.0), GOAL) == set()


def test_nobody_waits_in_front_of_a_bunker_or_at_the_target(on_the_way):
    m = on_the_way
    m.bot.scouting.structures = {1: NS(type_id=U.BUNKER, position=Point2((54, 50)))}
    m._ramps = None
    assert m.waiting("strike", column(*LONG), GOAL) == set()
    m.bot.scouting.structures = {}
    m.bot.state.game_loop += 1
    assert m.waiting("strike", column(80, 79, 78, 50, 49, 48), GOAL) == set()


# ------------------------------------------------------------------ against Protoss: the front row first, and lookouts are no fight --
@pytest.fixture
def against_protoss(on_the_way):
    m = on_the_way
    m.bot.pvp = object()
    m.bot.army.value = lambda units: sum(WORTH[u.type_id] for u in units)
    m.bot.scouting.army_seen = lambda: 3500.0
    return m


def seen(m, *foes, ago=1.0):
    m.bot.army._seen = {e.tag: (e, m.bot.time - ago) for e in foes}


def test_the_front_row_walks_ahead_of_the_shooters(against_protoss, monkeypatch):
    # GOAL is at x = 90. Four Immortals and 12 Stalkers, 7 cells are allowed (3 and the root of 16), the Stalkers wait 4 cells earlier.
    m = against_protoss
    level = [soldier(i, 40 - i % 4, 45 + i) for i in range(12)] + [soldier(100 + i, 36, 48 + i, U.IMMORTAL, speed=3.15) for i in range(4)]
    waiting = m.waiting("strike", level, GOAL)
    assert waiting and waiting <= set(range(12))                       # beside each other: the Stalkers in front let the Immortals pass
    m.bot.time += 0.5
    behind = [soldier(i, 40 - i % 3, 45 + i) for i in range(12)] + [soldier(100 + i, 43, 48 + i, U.IMMORTAL, speed=3.15) for i in range(4)]
    assert m.waiting("strike", behind, GOAL) == set()                  # as it should be
    m.bot.time += 0.5
    ahead = [soldier(i, 40 - i % 3, 45 + i) for i in range(12)] + [soldier(100 + i, 50, 48 + i, U.IMMORTAL, speed=3.15) for i in range(4)]
    assert m.waiting("strike", ahead, GOAL) == {100, 101, 102, 103}    # too far: they wait as well
    m.bot.time += 0.5
    monkeypatch.setattr(config, "FRONT_ROW", False)
    assert m.waiting("strike", level, GOAL) == set()
    m.bot.time += 0.5
    monkeypatch.setattr(config, "FRONT_ROW", True)
    m.bot.pvp = None
    assert m.waiting("strike", level, GOAL) == set()


def test_they_wait_as_long_as_the_slow_ones_come_closer(against_protoss):
    # Ephemeron, 6:10: after 10 seconds nobody waited any more, for 20 seconds, and the Immortals were 14 cells behind when it began.
    m, waited = against_protoss, []
    for step in range(60):          # 30 s
        ours = [soldier(i, 45 + step / 4, 45 + i) for i in range(12)] + [soldier(100 + i, 32 + step / 4, 48 + i, U.IMMORTAL) for i in range(4)]
        waited.append(bool(m.waiting("strike", ours, GOAL)))
        m.bot.time += 0.5
    assert all(waited) and m.stuck("strike") < 2
    for step in range(40):          # now they are stuck
        waited.append(bool(m.waiting("strike", ours, GOAL)))
        m.bot.time += 0.5
    assert sum(waited[60:]) == pytest.approx(config.COLUMN_WAIT / 0.5, abs=3) and not waited[-1]


def test_nobody_is_put_on_hold_in_front_of_the_front_row(against_protoss):
    m, said = against_protoss, []
    idle, walks = (NS(is_idle=i, stop=lambda i=i: said.append(("stop", i)), hold_position=lambda i=i: said.append(("hold", i))) for i in (True, False))
    m.stand(idle)
    m.stand(walks)
    assert said == [("stop", False)]
    m.bot.pvp = None
    m.stand(idle)
    assert said[1:] == [("hold", True)]


def test_a_few_lookouts_are_not_their_army(against_protoss, monkeypatch):
    # World of Sleepers, 7:12: at the first Stalkers everybody ran in at his own speed, 40 cells from the base.
    m = against_protoss
    ours = [soldier(i, 40, 30 + i) for i in range(30)]                  # 5,250
    lookouts = [soldier(900 + i, 50, 40 + 3 * i) for i in range(3)]
    seen(m, *lookouts)
    assert not m.army_near(ours)
    body = [soldier(910 + i, 52 + i % 3, 40 + i) for i in range(8)]
    seen(m, *lookouts, *body)
    assert m.army_near(ours)
    seen(m, *body, ago=6.0)
    assert not m.army_near(ours)                                       # who knows where they are now
    seen(m, *[soldier(910 + i, 62 + i % 3, 40 + i) for i in range(8)])
    assert not m.army_near(ours)                                       # still 22 cells away
    m.bot.scouting.structures = {1: NS(type_id=U.PHOTONCANNON, position=Point2((48, 40)))}
    m.bot.state.game_loop += 1
    assert m.army_near(ours)


def test_a_third_of_a_big_army_is_an_army(against_protoss):
    m = against_protoss
    m.bot.scouting.army_seen = lambda: 9000.0
    ours = [soldier(i, 40, 30 + i) for i in range(50)]                  # 8,750
    seen(m, *[soldier(910 + i, 52 + i % 3, 40 + i) for i in range(12)])         # 2,100 of 9,000
    assert m.army_near(ours)


def test_carriers_are_an_army_and_phoenixes_are_not(against_protoss):
    m = against_protoss
    ours = [soldier(i, 40, 30 + i) for i in range(30)]
    seen(m, *[soldier(900 + i, 50, 40 + i, U.PHOENIX, flying=True) for i in range(6)])
    assert not m.army_near(ours)
    seen(m, *[soldier(900 + i, 50, 40 + i, U.CARRIER, flying=True) for i in range(4)])
    assert m.army_near(ours)


def test_the_march_goes_on_past_lookouts(against_protoss, monkeypatch):
    m = against_protoss
    ours = [soldier(i, x, 50, U.ZEALOT) for i, x in enumerate(LONG)]
    seen(m, soldier(900, 54, 50, U.ZEALOT))
    m.bot.army.value = lambda units: sum(WORTH[u.type_id] for u in units) * (1 if units and units[0].tag == 900 else 2)     # less than a tenth
    assert m.waiting("strike", ours, GOAL) == {0, 1, 2}
    m.bot.time += 0.5
    seen(m, *[soldier(900 + i, 54, 49 + i, U.ZEALOT) for i in range(4)])
    m.bot.army.value = lambda units: sum(WORTH[u.type_id] for u in units)
    m.bot.scouting.army_seen = lambda: 400.0
    assert m.waiting("strike", ours, GOAL) == set()


# ------------------------------------------------------------------ a single enemy beside the way --
def soldier(tag, x, y, kind=U.STALKER, flying=False, speed=4.13):
    p = Point2((x, y))
    gap = lambda other: p.distance_to(getattr(other, "position", other))
    return NS(tag=tag, position=p, type_id=kind, is_flying=flying, movement_speed=speed, can_attack_ground=True, health=100.0, shield=0.0,
              can_attack_air=kind is not U.IMMORTAL, distance_to=gap, target_in_range=lambda e: gap(e) < 7)


WORTH = {U.STALKER: 175.0, U.IMMORTAL: 375.0, U.ZEALOT: 100.0, U.PHOENIX: 250.0, U.CARRIER: 600.0}


def go_for(ours, foes, known=None):
    return hunters(ours, foes, known or foes, lambda u: WORTH[u.type_id])


def test_one_zealot_beside_the_way_gets_two_stalkers_not_half_the_army():
    # Practice Protoss, 6:55: 13 of 37 units, four Immortals among them, went after it. The others met the whole army alone.
    ours = [soldier(i, 40, 20 + i) for i in range(20)] + [soldier(100 + i, 42, 24 + 2 * i, U.IMMORTAL, speed=3.15) for i in range(5)]
    zealot = soldier(900, 51, 28, U.ZEALOT, speed=3.15)
    lures = go_for(ours, [zealot])
    assert lures == {900: {8, 7}} or lures == {900: {8, 9}}      # the closest who are faster than it
    assert [minds(u, zealot, lures) for u in ours if u.tag in (0, 8, 100)] == [False, True, False]
    # Who has it in range shoots, whoever that is.
    close = soldier(101, 46, 28, U.IMMORTAL)
    assert minds(close, zealot, lures)


def test_the_first_of_an_army_are_no_lure():
    ours = [soldier(i, 40, 20 + i) for i in range(20)]
    army = [soldier(900 + i, 52, 20 + i) for i in range(8)]
    assert go_for(ours, army) == {}
    # Two in sight, six more beside them a moment ago.
    assert go_for(ours, army[:2], army) == {}
    assert set(go_for(ours, army[:2], army[:2])) == {900, 901}
    # Against a small group nobody is worth next to nothing.
    assert go_for(ours[:5], army[:1]) == {}


def test_only_who_can_hit_it_goes_for_it():
    ours = [soldier(i, 40, 20 + i, U.IMMORTAL, speed=3.15) for i in range(10)] + [soldier(100 + i, 34, 20 + i) for i in range(10)]
    assert go_for(ours, [soldier(900, 50, 25, U.PHOENIX, flying=True, speed=5.95)])[900] == {104, 105, 106}


def test_one_answer_per_step(on_the_way, monkeypatch):
    m = on_the_way
    m.bot.army.value = lambda units: sum(WORTH[u.type_id] for u in units)
    ours, zealot = [soldier(i, 40, 20 + i) for i in range(20)], soldier(900, 51, 28, U.ZEALOT)
    m.bot.army._seen = {900: (zealot, m.bot.time)}
    first = m.lures("strike", ours, [zealot])
    assert len(first[900]) == 2
    assert m.lures("strike", ours[:3], [zealot]) is first       # the ones that fight are asked for again
    m.bot.time += 0.2
    monkeypatch.setattr(config, "LURES", False)
    assert m.lures("strike", ours, [zealot]) == {}


# ------------------------------------------------------------------ their base before their army up the ramp --
def test_nobody_follows_up_a_ramp_while_the_base_below_still_stands(on_the_way, monkeypatch):
    # Practice Protoss, 6:48: 27 of ours followed 3,000 to the main above and lost 1,900 for 500. The Nexus was never hit.
    m = on_the_way
    m.bot.get_terrain_z_height = lambda p: 10.0 if getattr(p, "position", p).x < 40 else 8.0
    hall = soldier(1, 60, 50, U.NEXUS)
    above, beside, flyer, far = soldier(2, 38, 50), soldier(3, 52, 50), soldier(4, 38, 52, U.PHOENIX, flying=True), soldier(5, 20, 50)
    m.bot.army._seen = {e.tag: (e, m.bot.time - 2) for e in (above, beside, flyer, far)}
    assert m.up_a_ramp(hall) == {2}
    assert m.up_a_ramp(None) == set()
    ours = [soldier(100 + i, 56, 40 + i) for i in range(20)] + [soldier(200, 44, 50)]
    m.bot.army.value = lambda units: 5 * sum(WORTH[u.type_id] for u in units)      # nobody here is a lure
    monkeypatch.setattr(config, "LURE_MOST", 0.0)
    lures = m.lures("strike", ours, [above, beside], hall)
    assert [minds(u, above, lures) for u in ours[-2:]] == [False, True]             # whoever has it in range shoots
    assert minds(ours[0], beside, lures)
    m.bot.time += 10            # out of sight for long: no reason to hold back
    assert m.up_a_ramp(hall) == set()
    m.bot.army._seen = {2: (above, m.bot.time)}
    monkeypatch.setattr(config, "HALL_FIRST", False)
    assert m.up_a_ramp(hall) == set()
