"""Pressing a lead: when to attack with everyone, and how many stay home."""

from types import SimpleNamespace as NS

from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2
from sc2.units import Units

from bot import config
from bot.army import Army, guard_need
from bot.scouting import Sighting, estimate_army
from bot.strike import Base, Strike, group_size, lead_needed, should_press

FULL = config.PRESS_SUPPLY


def test_goes_when_full_and_ahead():
    # Blinkstep, 2026-12-23, at 9:10: 9,000 against 5,975, of which we knew 5,250. The bot stayed home.
    assert should_press(ours=9000, theirs=estimate_army([(5250, 10)]), supply=189, minerals=95)


def test_waits_while_still_growing():
    assert not should_press(ours=9000, theirs=2000, supply=FULL - 10, minerals=0)


def test_waits_without_a_clear_lead():
    # On the ladder, attacks with 1.0 to 1.5 times their army killed 36,675 for 38,875 lost.
    assert not should_press(ours=9000, theirs=9000, supply=200, minerals=500)
    assert not should_press(ours=9000, theirs=7500, supply=200, minerals=500)


def test_a_bank_lowers_the_bar():
    assert should_press(ours=9000, theirs=7500, supply=200, minerals=config.PRESS_BANK)
    assert not should_press(ours=9000, theirs=9000, supply=200, minerals=config.PRESS_BANK)
    # Copy of the Voltron game, 13:00 on: 8,900 against 10,675 (really 9,250) with 10,000 to 22,000 banked: we stood still.
    assert should_press(ours=8900, theirs=10675, supply=199, minerals=10500)
    assert not should_press(ours=9000, theirs=13000, supply=200, minerals=20000)
    needed = [lead_needed(m) for m in (0, 2999, 3000, 6000, 10000, 30000)]
    assert needed == sorted(needed, reverse=True)


def test_against_protoss_everyone_goes_sooner(monkeypatch):
    # Practice Protoss on Disco Bloodbath at 9:58: 9,424 against 8,759 as we thought (really 7,950).
    about = {"ours": 9424, "theirs": 8759, "supply": 199, "minerals": 1415}
    assert should_press(**about, protoss=True)
    assert not should_press(**about)
    assert not should_press(ours=8500, theirs=8759, supply=199, minerals=1415, protoss=True)       # even: the bank decides
    assert should_press(ours=8500, theirs=8759, supply=199, minerals=6000, protoss=True)
    assert not should_press(ours=9424, theirs=8759, supply=FULL - 10, minerals=1415, protoss=True)      # we still grow
    needed = [lead_needed(m, protoss=True) for m in (0, 2999, 3000, 6000, 10000, 30000)]
    assert needed == sorted(needed, reverse=True) and needed[-1] == lead_needed(30000)
    monkeypatch.setattr(config, "PVP_EVERYONE", False)
    assert not should_press(**about, protoss=True)


def test_a_fleet_is_attacked_before_it_grows():
    # Practice against 5 to 14 Carriers behind cannons, 11:00 to 15:00: 10,426 against about 13,000 (really 10,782), 3,580 banked.
    assert should_press(ours=10426, theirs=13000, supply=196, minerals=3580, fleet=True)
    assert not should_press(ours=10426, theirs=13000, supply=196, minerals=3580)
    assert not should_press(ours=9000, theirs=13000, supply=196, minerals=3580, fleet=True)         # too big already
    assert not should_press(ours=10426, theirs=13000, supply=196, minerals=500, fleet=True)         # nothing to rebuild ours with
    assert not should_press(ours=10426, theirs=11000, supply=150, minerals=3580, fleet=True)        # we still grow


def test_estimate_follows_deaths():
    before, after = estimate_army([(175, 0)] * 40), estimate_army([(175, 0)] * 10)
    assert after < before / 2
    assert estimate_army([]) == config.ARMY_UNSEEN      # we never assume they have nothing


def test_pressing_leaves_only_a_few_home():
    assert group_size(available=50, at_home=55, press=True) == 50
    assert group_size(available=55, at_home=55, press=True) == 55 - max(config.PRESS_HOME_MIN, 3)
    assert group_size(available=55, at_home=55) < 45


def test_packs_do_not_empty_home():
    # 40 out, 12 at home: a quarter of all 52 stays, so nobody follows. A quarter of the 12 would leave only 6.
    assert group_size(available=12, at_home=12, away=40) == 0
    assert group_size(available=12, at_home=12) == 6
    assert group_size(available=24, at_home=24, away=40) == 8


def test_an_old_look_counts_for_less():
    # PaperCuts copy at 8:12: we knew of 3,200 but had seen only 775 of it in the last minute. 5,500 were on their way.
    assert estimate_army([(3200, 120)]) > estimate_army([(3200, 5)]) + 1500


def test_a_raid_gets_a_guard_and_a_real_attack_everyone():
    assert guard_need(raid=200, there=0, army=9000) == 0
    assert guard_need(raid=1500, there=0, army=9000) == 1500 * config.GUARD_RATIO
    assert guard_need(raid=1500, there=3000, army=9000) < 0
    assert guard_need(raid=4000, there=0, army=9000) is None


def test_the_guard_goes_home_before_it_fights():
    """12 units called back from the enemy's base against 40 zerglings stood there for 75 more seconds, in every fight around them."""
    class Group(list):
        tags = property(lambda self: {u.tag for u in self})

        def closer_than(self, d, p):
            return Group(u for u in self if u.position.distance_to(p) < d)

        def tags_not_in(self, tags):
            return Group(u for u in self if u.tag not in tags)

    raid, asked, walking = Point2((10, 10)), [], []
    here, far = [Group(NS(tag=i, position=Point2((x + i, 10))) for i in tags) for x, tags in ((20, (1, 2)), (120, (3, 4, 5)))]
    halls = NS(closest_to=lambda p: NS(position=Point2((8, 8))))
    army = NS(
        bot=NS(townhalls=halls, already_pending_upgrade=lambda up: 1), units=lambda: Group([*here, *far]),
        enemy_fighters=lambda: [], _pull_back=lambda units, enemies, spot, blink: walking.append((units.tags, spot)),
        recall=NS(bring=lambda name, group, base, *a, **k: asked.append(group.tags) or {3}))
    assert Army._send_home(army, Group([*here, *far]), raid, True, 500.0).tags == {1, 2}       # they are there, and fight
    assert asked == [{3, 4, 5}]
    assert walking == [({4, 5}, raid)]      # the nexus takes care of 3


class _Field:
    """Just enough of a game for Strike's choice of target."""

    def __init__(self, structures):
        self.scouting = NS(structures=dict(enumerate(structures)))
        self.army = NS(bot=self, judge=NS(on=False), rally_point=lambda: Point2((0, 0)), second_front=False)

    def in_pathing_grid(self, _):
        return True


def test_strikes_any_building_when_no_base_is_left():
    # PaperCuts, 2026-12-23: 19 known buildings, no townhall, and nobody went for 24 minutes.
    near, far = Point2((30, 0)), Point2((60, 0))
    field = _Field([Sighting(U.REFINERY, far, 0.0, 75), Sighting(U.STARPORT, near, 0.0, 250),
                    Sighting(U.BARRACKSFLYING, Point2((10, 0)), 0.0, 150)])
    strike = Strike(field.army)
    strike.target = strike._next_target([]).position
    assert strike.target == near and strike._target_stands()
    del field.scouting.structures[1]
    assert not strike._target_stands()


class _Unit:
    def __init__(self, tag, type_id):
        self.tag, self.type_id, self.shield, self.shield_max = tag, type_id, 80, 80

    def distance_to(self, _):
        return float(self.tag)


def _army(out: int, stalkers: int, sentries: int):
    """A strike with `out` stalkers on the map, and an army at home that may send more."""
    everyone = [_Unit(i, U.STALKER) for i in range(out + stalkers)]
    everyone += [_Unit(100 + i, U.SENTRY) for i in range(sentries)]
    bot = NS(state=NS(upgrades=set()), pvp=None, templar=NS(busy=lambda u: False))
    army = NS(bot=bot, detached={i: "strike" for i in range(out)}, posts=NS(active=False),
              units=lambda: Units(everyone, bot), rally_point=lambda: Point2((0, 0)), flak=NS(keep=lambda home, most: set()))
    return Strike(army)


def test_spare_counts_only_real_guards():
    # 20 stalkers and 5 sentries at home, nobody out: 14 may go, 6 stalkers stay and the sentries are not counted.
    sent = _army(out=0, stalkers=20, sentries=5)._spare(6)
    assert len(sent) == 14 and all(u.type_id is U.STALKER for u in sent)
    # 40 out already: a quarter of 52 stays, so the 12 at home stay.
    assert _army(out=40, stalkers=12, sentries=5)._spare(6) == []


def test_spare_sends_nearly_everyone_when_pressing():
    strike = _army(out=0, stalkers=40, sentries=5)
    strike.pressing = True
    sent = strike._spare(6)
    assert len([u for u in sent if u.type_id is U.STALKER]) == 40 - config.PRESS_HOME_MIN
    assert len([u for u in sent if u.type_id is U.SENTRY]) == 5


def _bases_at(*places):
    return [Base(Point2(p), Point2(p).distance_to(Point2((150, 150))), None, 0.0, 0) for p in places]


def _winning(won: bool) -> Strike:
    strike = Strike.__new__(Strike)
    strike.pressing = strike.early = False
    ground = NS(walks=lambda start, ends: [Point2(start).distance_to(Point2(e)) for e in ends])
    strike.army = NS(judge=NS(on=False), posts=NS(ground=ground), closing_out=lambda: won, second_front=False)
    return strike


def test_a_group_that_finishes_the_game_takes_the_closest_base_next():
    # Torches, 12:58: from (112, 42) it went to (124, 76), (90, 76), (124, 48), (132, 80) and (128, 54).
    middle, bases = Point2((112, 42)), _bases_at((124, 76), (90, 76), (124, 48))
    assert _winning(True)._next_target(bases, middle).position == Point2((124, 48))
    # Before the game is won, how exposed a base is still counts, with the way there from where the group is.
    assert _winning(False)._next_target(_bases_at((149, 149), (60, 60)), Point2((100, 100))).position == Point2((60, 60))


def _finisher(home_value: float, theirs: float, fresh: bool = True):
    army = Army.__new__(Army)
    army.bot = NS(scouting=NS(army_info_fresh=lambda: fresh, army_seen=lambda: theirs))
    army.value = lambda units: home_value
    return army._strong_alone([1])


def test_those_at_home_take_another_base_when_they_are_strong_enough_alone():
    assert _finisher(3450, 2200)
    assert not _finisher(2250, 3200)
    assert not _finisher(3450, 2200, fresh=False)


def test_the_second_group_does_not_go_where_the_strike_is():
    army = Army.__new__(Army)
    near, far = NS(position=Point2((60, 60)), type_id=U.HATCHERY), NS(position=Point2((90, 90)), type_id=U.LAIR)
    army.bot = NS(scouting=NS(structures={1: near, 2: far}), start_location=Point2((20, 20)), in_pathing_grid=lambda p: True)
    army.detached, army.second_front, army.judge = {}, True, NS(on=False)
    army.units = lambda: Units([], army.bot)
    army.closing_out = lambda: True
    army.strike = NS(attacking=True, target=Point2((61, 61)))
    assert army._attack_target() == far.position
    army.strike = NS(attacking=False, target=None)
    assert army._attack_target() == near.position


def test_and_the_strike_does_not_go_where_the_second_group_is():
    middle, bases = Point2((112, 42)), _bases_at((124, 76), (90, 76), (124, 48))
    strike = _winning(True)
    strike.army.second_front, strike.army.attacking, strike.army.attack_spot = True, lambda: True, Point2((125, 50))
    assert strike._next_target(bases, middle).position == Point2((124, 76))
    # Their last base is taken by the others: what else is there?
    tower, barracks = Sighting(U.REFINERY, Point2((126, 52)), 0.0, 75), Sighting(U.BARRACKS, Point2((20, 20)), 0.0, 150)
    strike.bot = NS(scouting=NS(structures={1: tower, 2: barracks}), in_pathing_grid=lambda p: True)
    assert strike._next_target(bases[2:], middle).position == Point2((20, 20))
    del strike.bot.scouting.structures[2]
    assert strike._next_target(bases[2:], middle) is None
    strike.army.attacking = lambda: False       # the others have gone home
    assert strike._next_target(bases[2:], middle).position == Point2((124, 48))
