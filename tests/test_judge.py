"""The fight simulation (bot/fight_sim.py) and the choice it feeds (bot/judge.py)."""

import numpy as np

from bot.fight_sim import Fighter, Forecast, simulate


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


def test_no_enemy_costs_nothing():
    f = simulate(squad(5, 10), [], damage)
    assert (f.lost, f.killed) == (0.0, 0.0)


def test_score_grows_with_a_better_trade():
    bad, good = Forecast(1000, 200, 2000, 2000, 10, 0.7), Forecast(200, 1000, 2000, 2000, 10, 1.4)
    assert bad.score < 0 < good.score
