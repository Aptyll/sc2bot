"""The launcher of Bulwark.exe finds the game on a PC where python-sc2 doesn't."""

import logging
import sys
from contextlib import nullcontext
from types import SimpleNamespace

import pytest
from sc2 import paths

import play
import window_layout

KEPT = ("BASE", "EXECUTABLE", "CWD", "REPLAYS", "MAPS")     # what python-sc2 remembers of the installed game


@pytest.fixture
def pc(monkeypatch, tmp_path):
    """A Windows PC with the game on another disk. Registry entries are added by the test."""
    before = {name: vars(paths.Paths)[name] for name in KEPT if name in vars(paths.Paths)}
    for name in before:
        delattr(paths.Paths, name)
    monkeypatch.setenv("SC2PATH", str(tmp_path / "nowhere"))
    monkeypatch.delenv("SC2PATH")
    monkeypatch.setitem(paths.BASEDIR, paths.PF, str(tmp_path / "nowhere"))
    monkeypatch.setitem(paths.USERPATH, paths.PF, None)
    game = tmp_path / "disk" / "Spiele" / "StarCraft II"
    program = game / "Versions" / "Base98310" / paths.BINPATH[paths.PF]
    program.parent.mkdir(parents=True)
    program.touch()
    (tmp_path / "OneDrive" / "Documents" / "StarCraft II").mkdir(parents=True)
    registry = {}

    def value(key, name):
        if (key.key, name) not in registry:
            raise FileNotFoundError(name)
        return registry[key.key, name], 1

    monkeypatch.setitem(sys.modules, "winreg", SimpleNamespace(
        HKEY_LOCAL_MACHINE=1, HKEY_CURRENT_USER=2, KEY_READ=1, KEY_WOW64_32KEY=512, KEY_WOW64_64KEY=256,
        OpenKey=lambda root, key, reserved, access: nullcontext(SimpleNamespace(key=key)), QueryValueEx=value))
    monkeypatch.setattr(sys, "platform", "win32")
    monkeypatch.setattr(play, "fixed_drives", lambda: [])
    yield SimpleNamespace(game=game, program=program, registry=registry, documents=tmp_path / "OneDrive" / "Documents")
    for name in KEPT:
        if name in vars(paths.Paths):
            delattr(paths.Paths, name)
    for name, kept in before.items():
        setattr(paths.Paths, name, kept)


def typed(monkeypatch, *lines):
    answers = list(lines)
    monkeypatch.setattr("builtins.input", lambda prompt: answers.pop(0))
    return answers


def test_the_list_of_installed_programs_names_the_folder(pc):
    pc.registry[play.INSTALLED_GAME, "InstallLocation"] = str(pc.game)
    assert play.find_sc2().EXECUTABLE == pc.program


def test_the_last_start_is_written_in_documents_that_onedrive_moved(pc):
    pc.registry[play.USER_FOLDERS, "Personal"] = str(pc.documents)
    (pc.documents / "StarCraft II" / "ExecuteInfo.txt").write_text(f"executable = {pc.program}\n")
    assert play.find_sc2().EXECUTABLE == pc.program
    assert play.replay_folder() == pc.documents / "Bulwark replays"


def test_a_usual_folder_on_another_disk(pc, monkeypatch):
    monkeypatch.setattr(play, "fixed_drives", lambda: [str(pc.game.parents[1])])
    monkeypatch.setattr(play, "USUAL_FOLDERS", ["Games/StarCraft II", "Spiele/StarCraft II"])
    assert play.find_sc2().EXECUTABLE == pc.program


def test_the_player_is_asked_until_the_folder_is_right(pc, monkeypatch):
    left = typed(monkeypatch, str(pc.documents), f'"{pc.game.parent}"', "never asked for")
    assert play.find_sc2().EXECUTABLE == pc.program
    assert left == ["never asked for"]


def test_just_enter_gives_up(pc, monkeypatch):
    typed(monkeypatch, "")
    assert play.find_sc2() is None


def test_replays_go_elsewhere_when_documents_are_protected(pc, monkeypatch, tmp_path):
    protected = tmp_path / "file, not a folder"
    protected.touch()
    pc.registry[play.USER_FOLDERS, "Personal"] = str(protected)
    monkeypatch.setattr(play.Path, "home", lambda: tmp_path)
    assert play.replay_folder() == tmp_path / "Bulwark replays"


def test_windows_counts_from_1601():
    assert window_layout.filetime(0) == 116_444_736_000_000_000


@pytest.fixture
def loggers():
    """The log settings of this program, put back after the test."""
    root = logging.getLogger()
    handlers, level = root.handlers[:], root.level
    yield
    for handler in set(root.handlers) - set(handlers):
        handler.close()
    root.handlers[:], root.level = handlers, level


def test_the_log_file_has_everything_and_the_console_only_what_went_wrong(loggers, tmp_path, capsys):
    from loguru import logger

    play.keep_log(tmp_path / "game.log")
    logging.getLogger("bot.army").info("strike #1: 12 units")
    logger.info("status in_game")
    try:
        raise KeyError(4115)
    except KeyError:
        logger.exception("AI step threw an error")
    kept, console = (tmp_path / "game.log").read_text("utf-8"), capsys.readouterr().err
    assert "strike #1" in kept and "status in_game" in kept and "KeyError: 4115" in kept
    assert "strike #1" not in console and "status in_game" not in console and "KeyError: 4115" in console


def test_the_exe_knows_which_version_it_is(monkeypatch, tmp_path):
    assert play.version() == ""
    (tmp_path / "BUILD.txt").write_text("commit 69435db0123456789\n")
    monkeypatch.setattr(sys, "_MEIPASS", str(tmp_path), raising=False)
    assert play.version() == "69435db"


@pytest.mark.parametrize("answer, full_screen", [("", False), ("1", False), ("2", True)])
def test_the_human_chooses_between_half_a_screen_and_all_of_it(answer, full_screen, loggers, monkeypatch, tmp_path):
    seen, answers = {}, iter(["1", "1", "3", answer])       # play, the first map, the third race, how to see it
    monkeypatch.setattr("builtins.input", lambda *a: next(answers, ""))
    monkeypatch.setattr(sys, "argv", ["play.py"])
    monkeypatch.setattr(play, "find_sc2", lambda: SimpleNamespace(BASE=tmp_path, MAPS=tmp_path, EXECUTABLE="SC2"))
    monkeypatch.setattr(play, "find_maps", lambda folder: [tmp_path / "AcropolisLE.SC2Map"])
    monkeypatch.setattr(play, "fix_windows_dll_search", lambda base: None)
    monkeypatch.setattr(play, "replay_folder", lambda: tmp_path)
    monkeypatch.setattr("sc2.maps.Map", lambda path: path)       # looks for an installed game
    monkeypatch.setattr(window_layout, "start", lambda **how: seen.update(how))
    monkeypatch.setattr("bot.human_game.play", lambda game_map, human, bot, replay: seen.update(human=human))
    assert play.main() == 0
    assert seen["full_screen"] is full_screen and seen["human"].fullscreen is full_screen
    assert seen["human"].race.name.lower() == play.RACE_CHOICES[2][1]
