"""Match tags on the ladder (bot/report.py): the names other tools read, and never more than AI Arena keeps."""

import re
from types import SimpleNamespace as NS

from bot.build_read import Signal
from bot.report import FOR_ERRORS, LONGEST, MOST, Report, build_commit, clock
from tests.stand_ins import NO_FOUR_GATE, NO_SHIPS, NO_TEMPESTS
from tools.ladder_status import our_tags


def fake_bot(**changes):
    stats = {"workers": 42, "army_supply": 28.0, "bases": 2, "killed": 512, "lost": 349}
    army = NS(regroup=NS(times=1), recall=NS(times=0), strike=NS(history=[1]), answer=NS(squads_sent=3),
              cliffs=NS(times=0), runby=NS(times=0), spies=NS(buildings=0),
              airwatch=NS(formed=0), shipwatch=NO_SHIPS, tempests=NO_TEMPESTS, drops=NS(count=0))
    bot = NS(time=0.0, errors={}, scouting=NS(read=NS(signals=set())), stats=lambda: stats, army=army,
             safety=NS(left=2), macro=NS(units_first_seconds=60.4, held_for=0.0), unblock=NS(times=0),
             prism=NS(front=NS(brought=0)), opponent_id=None, four_gate=NO_FOUR_GATE)
    bot.__dict__.update(changes)
    return bot


def test_version_first_and_only_once():
    r = Report(fake_bot(), "1762e9b")
    assert r.step() == ["v_1762e9b"]
    assert r.step() == []
    assert Report(fake_bot()).step() == []


def test_errors_and_reads_with_their_first_time():
    bot = fake_bot()
    r = Report(bot)
    bot.time, bot.scouting.read.signals = 57.4, {Signal.EARLY_POOL}
    assert r.step() == ["read_early_pool_0057"]
    bot.time, bot.scouting.read.signals = 80.0, set()
    assert r.step() == []
    bot.time, bot.scouting.read.signals, bot.errors = 209.0, {Signal.EARLY_POOL}, {"army": 1}
    assert r.step() == ["err_army_0329"]
    bot.errors["army"] = 5
    assert r.step() == []
    bot.time, bot.army.cliffs.times = 230.0, 1
    assert r.step() == ["cliff_0350"]
    bot.time, bot.army.cliffs.times = 235.0, 2
    assert r.step() == []
    bot.time, bot.macro.held_for = 300.0, 27.6
    assert "t04" in r.step()[0]                 # the alarm may come back
    bot.time, bot.macro.held_for = 405.5, 33.1
    assert "held-33s_0645" in r.step()
    bot.time, bot.army.runby.times = 663.0, 1
    assert "runby_1103" in r.step()
    bot.time, bot.army.spies.buildings = 665.0, 2
    assert "intruder_1105" in r.step()
    bot.time, bot.prism.front.brought = 667.0, 4
    assert not any(tag.startswith("prism") for tag in r.step())
    bot.time, bot.prism.front.brought = 669.0, 6
    assert "prism_1109" in r.step()


def test_how_we_stand_at_fixed_times():
    bot = fake_bot(time=239.9)
    r = Report(bot)
    assert r.step() == []
    bot.time = 240.1
    assert r.step() == ["t04_w42_a28_b2_k5_l3"]
    bot.time = 360.0
    assert r.step() == ["t06_w42_a28_b2_k5_l3"]
    bot.time = 480.0
    assert r.step() == ["t08_w42_a28_b2_k5_l3", "x08_rg1_rc0_st1_sq3_pf2_uf60"]
    assert r.step() == []


def test_the_ladder_keeps_every_tag():
    bot = fake_bot(time=3000.0)
    bot.stats = lambda: {"workers": 100, "army_supply": 140.0, "bases": 12, "killed": 123456, "lost": 98765}
    bot.army.regroup.times = bot.army.recall.times = bot.army.answer.squads_sent = bot.safety.left = 99
    r = Report(bot, "1762e9b")
    bot.errors = {f"Part {i} of the bot, with a long name": 1 for i in range(40)}
    bot.scouting.read.signals = set(Signal)
    for _ in range(20):
        r.step()
    assert len(r.tags) == MOST
    assert all(re.fullmatch(r"[a-z0-9_-]+", t) and len(t) <= LONGEST for t in r.tags)


def test_there_is_always_room_for_errors():
    bot = fake_bot(time=0.0)
    r = Report(bot, "x")
    for i in range(60):
        r._once(f"read_{i}")
    assert len(r.tags) == MOST - FOR_ERRORS
    bot.errors = {"army": 1}
    assert r.step()[-1] == "err_army_0000"


def test_clock():
    assert clock(57.9) == "0057" and clock(1201) == "2001"


def test_build_commit(tmp_path):
    assert build_commit(tmp_path) == ""
    (tmp_path / "BUILD.txt").write_text("commit 1762e9b\nburnysc2 7.3.0\npys2clientprotocol 5.0.14\n")
    assert build_commit(tmp_path) == "1762e9b"


def test_only_our_own_tags_in_order():
    def tag(number, text, user):
        return {"node": {"databaseId": number, "tag": text, "user": {"username": user}}}

    edges = [tag(12, "t04_w34", "Aptyll"), tag(10, "v_1762e9b", "Aptyll"), tag(11, "their_build", "Someone")]
    part = {"bot": {"user": {"username": "Aptyll"}}, "match": {"tags": {"edges": edges}}}
    assert our_tags(part) == ["v_1762e9b", "t04_w34"]
