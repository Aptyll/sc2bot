"""Answers that are worked out once per step (bot/per_step.py)."""

from types import SimpleNamespace as NS

from bot.per_step import per_step


class Counter:
    def __init__(self, bot):
        self.bot, self.asked = bot, 0

    @per_step
    def answer(self):
        self.asked += 1
        return self.asked


def at(loop):
    return NS(state=NS(game_loop=loop))


def test_once_per_step():
    bot = at(1)
    a, b = Counter(bot), Counter(bot)
    assert [a.answer(), a.answer(), b.answer()] == [1, 1, 1]
    bot.state = NS(game_loop=2)     # what python-sc2 does before a unit's death is reported and before on_step()
    assert [a.answer(), a.answer()] == [2, 2]
    assert b.asked == 1


def test_an_answer_of_none_is_kept_too():
    class Nothing(Counter):
        @per_step
        def answer(self):
            self.asked += 1

    n = Nothing(at(1))
    assert n.answer() is None and n.answer() is None
    assert n.asked == 1


def test_the_guess_of_their_army_is_worked_out_once():
    """It is asked for many times per step. A method put in above it once took its @per_step away."""
    from bot.scouting import Scouting

    assert hasattr(Scouting.army_estimate, "__wrapped__")
    assert hasattr(Scouting.base_count, "__wrapped__")
