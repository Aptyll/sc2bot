"""What the scouting memory makes of things seen far from the enemy's bases."""
from collections import Counter
from types import SimpleNamespace

from sc2.data import Race
from sc2.ids.unit_typeid import UnitTypeId as U
from sc2.position import Point2

from bot.build_read import Signal, production_at_home, read_build
from bot.scouting import Scouting, Sighting

OURS, OUR_NATURAL = Point2((20, 20)), Point2((30, 45))
THEIRS, THEIR_NATURAL = Point2((140, 140)), Point2((130, 115))


def scouting(time=150.0, race=Race.Terran, buildings=(), units=()):
    bot = SimpleNamespace(time=time, enemy_race=race, start_location=OURS, enemy_start_locations=[THEIRS], natural=OUR_NATURAL,
                          expansion_locations_list=[OUR_NATURAL, THEIR_NATURAL], townhalls=[],
                          state=SimpleNamespace(game_loop=int(22.4 * time)))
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
