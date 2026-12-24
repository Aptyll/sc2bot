"""Lone units look for the last buildings only once hardly any enemy army is left."""

from types import SimpleNamespace as NS

import pytest
from sc2.ids.unit_typeid import UnitTypeId as U

from bot import config
from bot.army import Army


class _Units(list):
    def tags_not_in(self, tags):
        return _Units(u for u in self if u.tag not in tags)

    def of_type(self, types):
        types = types if isinstance(types, set) else {types}
        return _Units(u for u in self if u.type_id in types)

    def find_by_tag(self, tag):
        return next((u for u in self if u.tag == tag), None)

    def furthest_to(self, _):
        return self[0]

    def closer_than(self, *_):
        return self


def _hunt(their_army, structures=("a building",), hunting=()):
    army = Army.__new__(Army)
    units = _Units(NS(tag=i, type_id=U.STALKER, position=(0, 0), distance_to=lambda _: 50.0, attack=lambda _: None)
                   for i in range(10))
    army.detached = dict.fromkeys(hunting, "hunt")
    army._hunt_target = {}
    army.closing_out = lambda: True
    army.units = lambda: units
    army.bot = NS(start_location=(0, 0), is_visible=lambda _: False, enemy_structures=_Units(),
                  scouting=NS(structures=structures, army_book={i: NS(value=100.0) for i in range(int(their_army / 100))},
                              stalest_hunt_points=lambda *_: [(9, 9)]))
    army._hunters()
    return len(army.detached)


def test_nobody_walks_alone_into_an_army():
    assert _hunt(their_army=3000) == 0
    assert _hunt(their_army=3000, hunting=(1, 2)) == 0      # and those on their way come back to the group


@pytest.mark.parametrize("why", [{"their_army": 300}, {"their_army": 3000, "structures": ()}])
def test_hunts_when_their_army_or_every_known_building_is_gone(why):
    assert _hunt(**why) == config.HUNTERS


def test_switched_off_it_hunts_as_before(monkeypatch):
    monkeypatch.setattr(config, "HUNT_LAST", False)
    assert _hunt(their_army=3000) == config.HUNTERS
