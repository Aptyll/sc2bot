"""The settings themselves (no game needed)."""

import ast
from collections import Counter
from pathlib import Path

from bot import config


def test_every_setting_is_defined_once():
    """Two parts of the bot used the same name, ROAD_MEMORY: the later 90 seconds replaced the 15 that fleeing probes rely on."""
    names = Counter()
    for line in ast.parse(Path(config.__file__).read_text(encoding="utf-8")).body:
        targets = line.targets if isinstance(line, ast.Assign) else [line.target] if isinstance(line, ast.AnnAssign) else []
        names.update(n.id for t in targets for n in ast.walk(t) if isinstance(n, ast.Name))
    assert len(names) > 500
    assert not [name for name, times in names.items() if times > 1]
