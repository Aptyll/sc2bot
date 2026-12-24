"""What the scouting memory makes of things seen far from the enemy's bases."""
from collections import Counter
from types import SimpleNamespace

from sc2.data import Race
from sc2.ids.buff_id import BuffId
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot import config
from bot.build_read import Signal, production_at_home, read_build
from bot.scouting import PhoenixDoubts, Scouting, Sighting

OURS, OUR_NATURAL = Point2((20, 20)), Point2((30, 45))
THEIRS, THEIR_NATURAL = Point2((140, 140)), Point2((130, 115))


def scouting(time=150.0, race=Race.Terran, buildings=(), units=(), clearing=lambda where: False):
    bot = SimpleNamespace(time=time, enemy_race=race, start_location=OURS, enemy_start_locations=[THEIRS], natural=OUR_NATURAL,
                          expansion_locations_list=[OUR_NATURAL, THEIR_NATURAL], townhalls=[], unblock=SimpleNamespace(handles=clearing),
                          state=SimpleNamespace(game_loop=int(22.4 * time)), units=[])
    memory = Scouting(bot)
    memory.on_start()
    for i, (kind, at) in enumerate(buildings):
        memory.structures[i] = Sighting(kind, Point2(at), time, 100.0)
    for i, (kind, at) in enumerate(units):
        memory.units[100 + i] = Sighting(kind, Point2(at), time, 25.0)
    return memory


def test_barracks_away_from_their_bases_are_hidden_production():
    at_home = [(U.COMMANDCENTER, THEIRS), (U.BARRACKS, (132, 134)), (U.FACTORY, (126, 121))]
    assert not scouting(buildings=at_home).snapshot().structures_near_us
    hidden = scouting(buildings=[*at_home, (U.BARRACKS, (80, 80))]).snapshot()
    assert hidden.structures_near_us == Counter({U.BARRACKS: 1})
    assert production_at_home(hidden) == 2
    assert read_build(hidden).has(Signal.PROXY)


def test_a_pylon_that_our_probes_clear_away_is_no_proxy():
    """One pylon on the spot of our second nexus forbade that nexus until 3:41."""
    at = [(U.PYLON, OUR_NATURAL)]
    assert read_build(scouting(66.0, Race.Protoss, buildings=at).snapshot()).has(Signal.CANNONS)       # bot/cannon_watch.py
    cleared = read_build(scouting(66.0, Race.Protoss, buildings=at, clearing=lambda where: where == OUR_NATURAL).snapshot())
    assert not cleared.has(Signal.PROXY) and not cleared.has(Signal.CANNONS)
    more = [*at, (U.GATEWAY, (36, 50))]
    assert read_build(scouting(66.0, Race.Protoss, buildings=more, clearing=lambda where: where == OUR_NATURAL).snapshot()).has(Signal.PROXY)


def test_production_at_a_base_they_took_is_not_hidden():
    third = [(U.COMMANDCENTER, THEIRS), (U.COMMANDCENTER, (100, 140)), (U.BARRACKS, (94, 136))]
    assert not scouting(buildings=third).snapshot().structures_near_us


def test_a_supply_depot_on_the_map_is_not_production():
    assert not scouting(buildings=[(U.SUPPLYDEPOT, (80, 80))]).snapshot().structures_near_us


def test_zerglings_count_as_away_once_they_are_far_from_their_bases():
    at_home = [(U.ZERGLING, (128, 118))] * 5
    away = [(U.ZERGLING, (80 + i, 80)) for i in range(8)]
    memory = scouting(time=215.0, race=Race.Zerg, buildings=[(U.HATCHERY, THEIRS), (U.HATCHERY, THEIR_NATURAL)], units=at_home + away)
    assert memory.snapshot().lings_away == 8
    assert read_build(memory.snapshot()).has(Signal.LING_FLOOD)


def test_a_flood_from_three_bases_counts_for_a_while_after_we_saw_it():
    third = (60, 130)
    memory = scouting(time=240.0, race=Race.Zerg, buildings=[(U.HATCHERY, THEIRS), (U.HATCHERY, THEIR_NATURAL), (U.HATCHERY, third)],
                      units=[(U.ZERGLING, (62, 126))] * 18)

    def read(time):
        memory.bot.time, memory.bot.state.game_loop = time, int(22.4 * time)     # one snapshot per look
        now = memory.snapshot()
        memory._note_flood(now)
        return read_build(now).has(Signal.LING_FLOOD)

    assert read(240.0)
    memory.units.clear()                                   # they ran past our scout, or died in front of our natural
    assert read(240.0 + config.FLOOD_THIRD_SECONDS - 1)
    assert not read(240.0 + config.FLOOD_THIRD_SECONDS + 1)


def look(memory, time, *units):
    """What is in sight now: (tag, type) each."""
    memory.bot.time = time
    memory.bot.enemy_units = [SimpleNamespace(tag=tag, type_id=kind, position=OUR_NATURAL, is_hallucination=False, is_flying=True) for tag, kind in units]
    memory._value = lambda kind: 250.0
    memory._remember_units()


def flies(memory):
    """Do we read an air force, and is a Phoenix part of the army we know of?"""
    read = read_build(memory.snapshot()).has(Signal.AIR)
    assert read is (U.PHOENIX in memory.first_seen) is bool(memory.army_book)
    return read


def test_a_lone_phoenix_can_be_a_hallucination():
    memory = scouting(time=224.0, race=Race.Protoss)
    look(memory, 224.0, (1, U.PHOENIX))
    look(memory, 224.0 + config.HALLUCINATION_DURATION, (1, U.PHOENIX))
    assert not flies(memory)
    look(memory, 300.0, (2, U.PHOENIX), (3, U.PHOENIX))     # the next scouts, of two sentries
    assert not flies(memory)


def test_a_phoenix_is_real_when_it_lives_on_or_they_are_three_or_have_a_stargate():
    memory = scouting(time=224.0, race=Race.Protoss)
    look(memory, 224.0, (1, U.PHOENIX))
    look(memory, 224.0 + config.HALLUCINATION_DURATION + 2, (1, U.PHOENIX))
    assert flies(memory)
    memory = scouting(time=224.0, race=Race.Protoss)
    look(memory, 224.0, (1, U.PHOENIX), (2, U.PHOENIX), (3, U.PHOENIX))
    assert flies(memory)
    memory = scouting(time=224.0, race=Race.Protoss)
    memory.first_seen[U.STARGATE] = 200.0
    look(memory, 224.0, (1, U.PHOENIX))
    assert flies(memory)


def test_a_phoenix_that_lifts_one_of_ours_is_real():
    memory = scouting(time=224.0, race=Race.Protoss)
    memory.bot.units = [SimpleNamespace(has_buff=lambda buff: False), SimpleNamespace(has_buff=lambda buff: buff == BuffId.GRAVITONBEAM)]
    look(memory, 224.0, (1, U.PHOENIX))
    assert flies(memory)


def test_other_flyers_count_at_once():
    memory = scouting(time=224.0, race=Race.Protoss)
    look(memory, 224.0, (1, U.ORACLE))
    assert read_build(memory.snapshot()).has(Signal.AIR) and U.ORACLE in memory.first_seen


def test_scouts_that_have_run_out_leave_the_books():
    """Their Stargate stands, so Phoenixes count. The ones we saw for a few seconds only may have been hallucinations all the same."""
    doubts, gone = PhoenixDoubts(), config.HALLUCINATION_DURATION + 2
    doubts.look(500.0, {1, 2}, proof=True)
    doubts.look(520.0, {1}, proof=True)
    assert doubts.over and not doubts.ran_out(1, 520.0) and not doubts.ran_out(2, 520.0)
    doubts.look(500.0 + gone, {2}, proof=True)
    assert doubts.ran_out(1, 500.0 + gone) and not doubts.ran_out(2, 500.0 + gone)
    assert not doubts.ran_out(7, 900.0)                     # not a Phoenix
    doubts.look(600.0, {3, 4, 5}, proof=True)               # a real group, seen for a moment
    assert not doubts.ran_out(3, 900.0)


def test_the_first_few_in_front_of_our_base_are_no_look_at_their_army():
    memory = scouting(race=Race.Protoss)
    assert not memory.army_over_there()                     # nobody seen at all
    memory.army_book = {1: Sighting(U.STALKER, OUR_NATURAL, 150.0, 175.0)}
    assert not memory.army_over_there()
    memory.army_book[2] = Sighting(U.IMMORTAL, THEIR_NATURAL, 150.0, 375.0)
    assert memory.army_over_there()


def test_who_fights_at_another_base_is_not_on_the_way_here():
    memory = scouting(race=Race.Protoss)
    memory.pace = lambda type_id: 4.0
    now, here = memory.bot.time, OUR_NATURAL
    near, far = here.offset((30, 0)), here.offset((60, 0))
    memory.army_book = {1: Sighting(U.STALKER, near, now, 175.0), 2: Sighting(U.IMMORTAL, far, now - 5, 375.0),
                        3: Sighting(U.STALKER, near, now - 10, 175.0), 4: Sighting(U.STALKER, far, now - 50, 175.0)}
    assert memory.elsewhere(here, 30.0) == 550.0            # the third had the time to walk here, the fourth was seen too long ago
    assert memory.elsewhere(here, 30.0, soon=6.0) == 375.0          # the first one will be here by then
