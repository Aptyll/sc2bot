"""The practice opponents of tools/rush_lab.py: which of their buildings go up near our natural."""

import importlib.util
import sys
from pathlib import Path

import pytest


@pytest.fixture(scope="module")
def lab():
    path = Path(__file__).resolve().parent.parent / "tools" / "rush_lab.py"
    spec = importlib.util.spec_from_file_location("rush_lab", path)
    module = importlib.util.module_from_spec(spec)
    sys.modules["rush_lab"] = module            # dataclasses look their module up here
    spec.loader.exec_module(module)
    yield module
    del sys.modules["rush_lab"]


def test_hidden_gateways_have_their_pylon_with_them(lab):
    """With the pylon at home no gateway was ever placed, and the rush counted as held six times."""
    for name in ("proxygate", "proxygate4"):
        rush = lab.RUSHES[name]
        assert all(rush.away(i) for i in range(len(rush.build))), name


def test_scvrax_builds_its_first_barracks_at_home(lab):
    rush = lab.RUSHES["scvrax"]
    assert [name for i, (_, name) in enumerate(rush.build) if rush.away(i)] == ["BARRACKS"] * 3
    assert not rush.away(1)


def test_rushes_at_home_build_nothing_near_us(lab):
    for name in ("marines", "fourgate", "flood"):
        rush = lab.RUSHES[name]
        assert not any(rush.away(i) for i in range(len(rush.build))), name


def test_only_normal_openings_may_stay_at_home(lab):
    peaceful = {name for name, rush in lab.RUSHES.items() if not rush.attacks}
    assert peaceful == {"zerg_third", "zerg_twobase", "terran_expand", "terran_slow", "protoss_expand", "pylon_block"}


def test_hidden_stargates_and_robotics_go_up_near_us_with_their_pylon(lab):
    for name, maker in (("voidrays", "STARGATE"), ("oracles", "STARGATE"), ("immortals", "ROBOTICSFACILITY")):
        rush = lab.RUSHES[name]
        away = [building for i, (_, building) in enumerate(rush.build) if rush.away(i)]
        assert away[:2] == ["PYLON", maker], name
        assert not rush.away(0) and not rush.away(1), name       # the first pylon and gateway stay at home
