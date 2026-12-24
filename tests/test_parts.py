"""An error in one part of a step must not take the others with it (no game needed)."""

import asyncio
import inspect
import re
from pathlib import Path
from types import SimpleNamespace as NS

import pytest
from sc2.position import Point2

import bot as package
from bot import config
from bot.army import ROLES_OF, Army
from bot.macro import Macro
from bot.parts import asking, part
from tests.stand_ins import NO_FOUR_GATE

HERE, THERE = Point2((10, 10)), Point2((90, 90))


class Errors(dict):
    """The one thing a bot needs for this."""
    time = 100.0

    def failed(self, name):
        self[name] = self.get(name, 0) + 1
        return self[name]


def broken(*args):
    raise ValueError


def test_a_part_that_fails_gives_the_other_answer():
    bot = Errors()
    assert part(bot, "sum", sum, [1, 2]) == 3 and not bot
    assert part(bot, "sum", broken, 1, otherwise=7) == 7 and bot == {"sum": 1}

    async def three():
        return 3

    async def bad():
        raise ValueError

    assert asyncio.run(asking(bot, "ask", three)) == 3 and asyncio.run(asking(bot, "ask", lambda: 4)) == 4
    assert asyncio.run(asking(bot, "ask", bad, otherwise=(None, False))) == (None, False) and bot["ask"] == 1


def an_army(**more):
    army = Army.__new__(Army)
    army.bot, army._rests, army.detached = Errors(), {}, {1: "strike", 2: "picket"}
    army.__dict__.update(more)
    return army


def test_the_units_of_a_part_that_keeps_failing_join_the_army_again():
    army = an_army()
    for _ in range(config.ARMY_ERRORS - 1):
        army._part("strike", broken)
    assert army.detached == {1: "strike", 2: "picket"}      # one error costs one look
    army._part("strike", broken)
    assert army.detached == {2: "picket"} and army.bot == {"army_strike": config.ARMY_ERRORS}
    assert army._part("strike", lambda: "back") is None     # it rests...
    army.bot.time += config.PART_REST
    assert army._part("strike", lambda: "back") == "back"   # ...and gets another chance


def test_parts_without_units_are_tried_at_every_step():
    army = an_army()
    for _ in range(9):
        assert army._part("rush", broken, otherwise=5) == 5
    assert army._part("rush", lambda: 6) == 6


def test_every_role_goes_back_to_the_army_with_its_part():
    step = inspect.getsource(Army.step)
    for name in ROLES_OF:
        assert f'run("{name}"' in step
    given = set()
    for file in Path(package.__file__).parent.glob("*.py"):
        given |= set(re.findall(r'detached\[[^\]]+\] = "(\w+)"|^ROLE = "(\w+)"', file.read_text(encoding="utf-8"), re.M))
    given = {a or b for a, b in given}
    assert given == set().union(*ROLES_OF.values())


def test_an_error_over_one_unit_leaves_the_others_their_orders():
    class Man:
        def attack(self, target):
            self.order = target

    army, men = an_army(), [Man(), Man(), Man()]

    def control(man):
        if man is men[1]:
            raise ValueError
        man.order = HERE

    army._each(men, control, THERE)
    assert [m.order for m in men] == [HERE, THERE, HERE] and army.bot == {"army_unit": 1}


class Crowd(list):
    center = HERE

    def closest_to(self, p):
        return min(self, key=lambda u: u.position.distance_to(p))


@pytest.mark.parametrize("threats, supply, goal", [
    (Crowd([NS(position=Point2((30, 30))), NS(position=Point2((14, 14)))]), 60, Point2((14, 14))),    # the closest enemy at home
    (Crowd(), 60, HERE.towards(THERE, 6)),                                                            # in front of our base
    (Crowd(), config.PLAIN_ATTACK_SUPPLY, Point2((80, 80))),                                          # their closest building
])
def test_plain_orders_when_nothing_else_works(threats, supply, goal):
    orders = []
    army = an_army(threats=lambda: threats, units=lambda: [NS(attack=orders.append)], army_supply=lambda: supply)
    army.bot.townhalls = Crowd([NS(position=HERE)])
    army.bot.scouting = NS(enemy_main_guess=THERE)
    army.bot.enemy_structures = Crowd([NS(position=THERE), NS(position=Point2((80, 80)))])
    army.plain_orders()
    assert orders == [goal]


@pytest.mark.parametrize("bad", ["balance_gas", "train_probes", "chrono", "upgrades", "morph_warpgates", "research_warpgate", "train_robo",
                                 "train_stargate", "cancel_dying", "call_off", "call_off_walker", "units_first"])
def test_an_error_in_one_part_of_the_economy_does_not_stop_the_others(bad):
    macro, done = Macro.__new__(Macro), []
    macro.bot = Errors()
    macro.bot.townhalls, macro.bot.actions, macro.bot.four_gate = NS(ready=NS(amount=2)), [], NO_FOUR_GATE
    macro.most_bases, macro._last_structure_order = 1, 0.0
    macro.saving_for, macro._saved_for, macro.gas_for_blink = None, None, False
    for name in re.findall(r'", self\.(\w+)\)', inspect.getsource(Macro.step)):
        setattr(macro, name, broken if name == bad else lambda name=name: done.append(name))
    macro.two_gates = NS(call_off=broken if bad == "call_off" else lambda: done.append("call_off"))

    async def build():
        done.append("build_structures")
        return True

    macro.build_structures = build
    asyncio.run(macro.step())
    assert bad not in done and {"note_upgrades", "robo_research", "build_structures"} < set(done) and len(done) >= 13
    assert len(macro.bot) == 1 and macro._last_structure_order == macro.bot.time
