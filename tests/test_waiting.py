"""After 6:30 an army that is not worth walking out to is met at our place: who waits, for how long, and who stands still."""

from types import SimpleNamespace

import pytest
from sc2.ids.ability_id import AbilityId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import config
from bot.army import Army, Mode
from tests.test_pvt import Crowd, Soldier

PLACE = Point2((0, 0))
VALUE = 100.0


class Fighter(Soldier):
    health, shield, orders = 100.0, 50.0, ()

    def hold_position(self):
        self.order = "hold"
        self.orders = (SimpleNamespace(ability=SimpleNamespace(exact_id=AbilityId.HOLDPOSITION_HOLD)),)

    def move(self, target):
        self.order, self.orders = target, ()


def waiting(ours, theirs, *, time=520.0, guess=None, far_gun=None, answer=True):
    """Ours in rows around 0, theirs on the road to it. guess: what their army around here may be worth."""
    army = Army.__new__(Army)
    army.bot = SimpleNamespace(pvp=None, pvt=None, time=time, structures=Crowd([Soldier(U.NEXUS, -8)]), dodge=SimpleNamespace(),
                               macro=SimpleNamespace(two_gates=SimpleNamespace(above=False)))
    army.judge = SimpleNamespace(on=time >= config.JUDGE_FROM, may_be_here=lambda where: VALUE * len(theirs) if guess is None else guess)
    army.answer = SimpleNamespace(on=answer)
    army.value = lambda units: VALUE * len(units)
    army._seen = {} if far_gun is None else {1: (Soldier(far_gun, 12), time - 5)}
    army._upon_us_at, army._contact, army._loose, army._health, army._stood = -99.0, {}, {}, {}, (Point2((3, 0)), time - 4)
    army.rows = []
    army._formation = lambda units, where, group=-1: army.rows.append((where, group))
    army._each = lambda group, control, target: [control(u) for u in group]
    crowd = Crowd(ours)
    crowd.center = PLACE
    return army, crowd, Crowd(theirs)


def fighters(*places, kind=U.STALKER):
    return [Fighter(kind, x) for x in places]


@pytest.fixture(autouse=True)
def nobody_dodges(monkeypatch):
    monkeypatch.setattr("bot.army.walks_away", lambda *a: False)


@pytest.mark.parametrize("change, waits", [({}, True), ({"time": 300.0}, False), ({"far_gun": U.LIBERATORAG}, False), ({"far_gun": U.SIEGETANKSIEGED}, False),
                                           ({"far_gun": U.MARAUDER}, True)])
def test_after_six_thirty_everybody_is_met_at_our_place_unless_they_reach_further(change, waits, monkeypatch):
    army, _, _ = waiting([], [], **change)
    assert army._waits() is waits
    assert army.stands_fast() is waits                       # while squads deal with a raid
    assert army._place(Point2((30, 0))) == (Point2((3, 0)) if waits else Point2((30, 0)))
    monkeypatch.setattr(config, "WAIT_LATE", False)
    assert not army._waits()
    army.answer.on = False
    assert army.stands_fast()


@pytest.mark.parametrize("theirs, guess, out, upon_us", [
    ((8, 9), None, 9, True),                                 # all of them are here
    ((8, 9), 600.0, 9, False),                               # two of six: the others stand behind them in the dark
    ((8, 9, 30, 31, 32, 33), None, 9, False),                # the same when we see the others
    ((8, 9, 10, 30, 31, 32), None, 9, True),
    ((13, 14), None, 13, False),                             # still too far to step up to them
    ((8, 9), None, 17, False)])                              # they are at another place than ours
def test_we_step_up_to_them_when_a_good_part_of_their_army_is_near(theirs, guess, out, upon_us):
    army, ours, foes = waiting(fighters(-1, 0, 1), fighters(*theirs, kind=U.MARINE), guess=guess)
    assert army._upon_us(ours, foes, out) is upon_us


def test_before_six_thirty_the_first_two_are_enough():
    army, ours, foes = waiting(fighters(-1, 0, 1), fighters(8, 9, kind=U.MARINE), guess=2000.0, time=300.0)
    army.bot.pvp = object()
    assert army._upon_us(ours, foes, 9)


def test_the_first_few_of_them_are_shot_from_our_rows():
    army, ours, foes = waiting(fighters(-1, 0, 1), fighters(8, 20, 21, 22, 23, kind=U.MARINE))
    assert army._brace("army", ours, foes, PLACE, False)
    assert [u.order for u in ours] == ["hold"] * 3
    ours[0].order = None
    assert army._brace("army", ours, foes, PLACE, False)
    assert ours[0].order is None                             # stands still already: a new order would stop its shot


def test_once_many_are_near_everybody_fights_and_goes_back_to_the_rows_when_they_step_back():
    army, ours, foes = waiting(fighters(-1, 0, 1), fighters(8, 9, 20, 21, kind=U.MARINE))
    assert not army._brace("army", ours, foes, PLACE, False)
    foes[1].position = Point2((25, 0))
    army.bot.time += config.BRACE_LOOSE - 0.1
    assert not army._brace("army", ours, foes, PLACE, False)
    army.bot.time += 0.2
    assert army._brace("army", ours, foes, PLACE, False)


def test_nobody_stands_there_for_long_while_a_few_shoot():
    army, ours, foes = waiting(fighters(-1, 0, 1), fighters(8, 20, 21, 22, 23, kind=U.MARINE))
    start = army.bot.time
    while army._brace("army", ours, foes, PLACE, False):
        army.bot.time += 1.0
    assert config.BRACE_SECONDS < army.bot.time - start <= config.BRACE_SECONDS + 1
    army.bot.time += config.BRACE_LOOSE + 0.1
    assert not army._brace("army", ours, foes, PLACE, False)       # they are still there
    army.bot.time += config.BRACE_LOOSE + config.BRACE_FADE
    assert army._brace("army", ours, foes, PLACE, False)           # they had left, and these are new


def test_who_is_hit_from_far_away_does_not_stand_still():
    army, ours, foes = waiting(fighters(-1, 0, 1), fighters(11, 20, 21, kind=U.COLOSSUS))
    assert army._brace("half 2", ours, foes, PLACE, False)
    assert army.rows == [(PLACE, 1)]                         # nobody near yet: into the rows, those of this half
    ours[2].shield = 20.0
    assert not army._brace("half 2", ours, foes, PLACE, False)


def test_the_last_shot_of_somebody_who_steps_back_is_no_reason_to_run_after_him():
    army, ours, foes = waiting(fighters(-1, 0, 1), fighters(8, 20, 21, 22, 23, kind=U.MARAUDER))
    assert army._brace("army", ours, foes, PLACE, False)
    foes[0].position, ours[2].shield = Point2((12, 0)), 20.0
    army.bot.time += 0.5
    assert army._brace("army", ours, foes, PLACE, False)


def test_who_is_still_on_the_way_comes_first():
    army, ours, foes = waiting(fighters(-30, 0, 1), fighters(8, 20, 21, 22, 23, kind=U.MARINE))
    army._brace("army", ours, foes, PLACE, False)
    assert [u.order for u in ours] == [PLACE, "hold", "hold"]


def test_before_six_thirty_nobody_stands_still(monkeypatch):
    army, ours, foes = waiting(fighters(-1, 0, 1), fighters(8, 20, 21, 22, 23, kind=U.MARINE), time=300.0)
    assert not army._brace("army", ours, foes, PLACE, False)
    army.judge.on = True
    monkeypatch.setattr(config, "BRACE", False)
    assert not army._brace("army", ours, foes, PLACE, False)


def attacking(group, foes, *, mode=Mode.DEFEND, name="strike", wait=None):
    """An attack out on the map keeps its distance in a fight at 40, on its way to a base at 0. foes: what the judge says about the fight."""
    army, ours, theirs = waiting(group, fighters(40, 41, kind=U.MARINE))
    army.bot.already_pending_upgrade = lambda upgrade: 0
    army.judge = SimpleNamespace(on=True, engaged=lambda name: True, closing_in=lambda *a, **k: False, meeting_point=lambda *a: None,
                                 foes=lambda name, group, without=(): foes)
    army.march = SimpleNamespace(lures=lambda *a: {}, passes=lambda u, where: True, stand=lambda u: u.hold_position())
    army.engage = SimpleNamespace(plan=lambda *a: None, gather=None, slots={})
    army.mode, army.strongpoint, army.in_combat = mode, None, True
    army.enemy_fighters, army._without_onlookers = lambda: theirs, lambda enemies: enemies
    for e in theirs:
        e.can_be_attacked = True
    army._reach, army._storm, army._stand_and_shoot = lambda: 20.0, lambda *a, **k: False, lambda *a: False
    army._micro(ours, PLACE, Point2((-50, 0)), away=name == "strike", name=name, wait=wait)
    return [u.order for u in ours]


def test_in_a_fight_nobody_walks_on_to_the_base_behind_it():
    fight = [Point2((40, 0)), Point2((41, 0))]
    assert attacking(fighters(20, kind=U.IMMORTAL), fight) == [fight[0]]             # 20 away from it, and the base is on the other side
    assert attacking(fighters(20, kind=U.IMMORTAL), []) == [PLACE]                   # no fight that we have decided about
    army = dict(mode=Mode.ATTACK, name="army")
    assert attacking(fighters(20, 30, kind=U.IMMORTAL)[:1], fight, **army) == [fight[0]]
    first = fighters(20, kind=U.IMMORTAL)
    assert attacking(first, [], wait={first[0].tag}, **army) == ["hold"]             # waits for the others on the road...
    assert attacking(first, fight, wait={first[0].tag}, **army) == [fight[0]]        # ...but not while they fight
