"""Build the AI Arena upload zip: dist/Bulwark.zip.

    pip install -r requirements.txt
    python ladder/make_zip.py

Layout (files at the zip root, as AI Arena requires):
    run.py                 <- ladder/run.py
    bot/                   <- the bot
    sc2/                   <- burnysc2, vendored from the installed package (version pinned in requirements.txt)
    s2clientprotocol/      <- pys2clientprotocol, vendored the same way (burnysc2 7.3 needs this build)
    BUILD.txt              <- commit and versions, for checking which build is on the ladder

The ladder image already has aiohttp, loguru, numpy, scipy, portpicker, mpyq and protobuf.
"""

from __future__ import annotations

import argparse
import importlib.metadata as md
import subprocess
import sys
import zipfile
from pathlib import Path

ROOT = Path(__file__).resolve().parent.parent
MAX_BYTES = 50 * 1024 * 1024  # AI Arena's zip limit
SKIP_DIRS = {"__pycache__"}
SKIP_SUFFIXES = {".pyc", ".pyo", ".pyi"}


def package_dir(module: str) -> Path:
    mod = __import__(module)
    return Path(mod.__file__).resolve().parent


def add_tree(zf: zipfile.ZipFile, src: Path, arc_root: str) -> int:
    n = 0
    for path in sorted(src.rglob("*")):
        if path.is_dir() or SKIP_DIRS.intersection(path.parts) or path.suffix in SKIP_SUFFIXES:
            continue
        zf.write(path, f"{arc_root}/{path.relative_to(src).as_posix()}")
        n += 1
    return n


def git_rev() -> str:
    try:
        return subprocess.check_output(["git", "rev-parse", "--short", "HEAD"], cwd=ROOT, text=True).strip()
    except Exception:
        return "unknown"


def build(out: Path) -> Path:
    want = next(line.split("==")[1].strip() for line in (ROOT / "requirements.txt").read_text().splitlines()
                if line.startswith("burnysc2=="))
    have = md.version("burnysc2")
    if have != want:
        sys.exit(f"burnysc2 {have} is installed but requirements.txt pins {want}: pip install -r requirements.txt")

    out.parent.mkdir(parents=True, exist_ok=True)
    out.unlink(missing_ok=True)
    with zipfile.ZipFile(out, "w", zipfile.ZIP_DEFLATED) as zf:
        zf.write(ROOT / "ladder" / "run.py", "run.py")
        add_tree(zf, ROOT / "bot", "bot")
        add_tree(zf, package_dir("sc2"), "sc2")
        add_tree(zf, package_dir("s2clientprotocol"), "s2clientprotocol")
        zf.writestr("BUILD.txt", f"commit {git_rev()}\nburnysc2 {have}\n"
                                 f"pys2clientprotocol {md.version('pys2clientprotocol')}\n")
    size = out.stat().st_size
    if size > MAX_BYTES:
        sys.exit(f"{out} is {size / 1e6:.1f} MB, over AI Arena's 50 MB limit")
    print(f"Wrote {out} ({size / 1e6:.2f} MB)")
    return out


if __name__ == "__main__":
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--out", type=Path, default=ROOT / "dist" / "Bulwark.zip")
    build(ap.parse_args().out)
