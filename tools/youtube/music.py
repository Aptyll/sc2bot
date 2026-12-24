"""Quiet background music for a match, made from nothing but maths, so nobody else holds rights to it.

A slow pad and a plucked line run all match; drums and bass come in when there is fighting. The replay holds no
game sound, so without this the video would be silent.
"""

from __future__ import annotations

import wave
from pathlib import Path

import numpy as np

RATE = 44100
BEAT = 60 / 100  # seconds
CHORDS = [(41, (53, 56, 60)), (37, (49, 53, 56)), (44, (51, 56, 60)), (39, (51, 55, 58))]  # F minor, 8 beats each


def _hz(note: float) -> float:
    return 440 * 2 ** ((note - 69) / 12)


def _loop(seed: int = 5) -> tuple[np.ndarray, np.ndarray]:
    """(calm, drums): 32 beats each, stereo, made so that the end runs into the beginning."""
    n = int(32 * BEAT * RATE)
    calm, drums = np.zeros((n, 2)), np.zeros((n, 2))
    rng = np.random.default_rng(seed)

    def add(track: np.ndarray, beat: float, sound: np.ndarray, pan: float = 0.0) -> None:
        at = (int(beat * BEAT * RATE) + np.arange(len(sound))) % n
        np.add.at(track, (at, 0), sound * (1 - max(0, pan)))
        np.add.at(track, (at, 1), sound * (1 + min(0, pan)))

    def tone(note: float, seconds: float, attack: float, fade: float, partials: tuple[float, ...]) -> np.ndarray:
        t = np.arange(int(seconds * RATE)) / RATE
        wave_ = sum(a * np.sin(2 * np.pi * _hz(note) * (i + 1) * t) for i, a in enumerate(partials))
        return wave_ * np.minimum(1, t / attack) * np.minimum(1, (seconds - t) / fade)

    for c, (root, notes) in enumerate(CHORDS):
        for note in notes:
            for drift in (-0.06, 0.05):
                add(calm, 8 * c, tone(note + drift, 8 * BEAT + 1.5, 1.5, 1.5, (1, .35, .12)) * .055, drift * 8)
        add(calm, 8 * c, tone(root - 12, 8 * BEAT, .08, .6, (1, .5, .2)) * .16)
        for i in range(16):
            t = np.arange(int(.6 * RATE)) / RATE
            note = notes[(0, 1, 2, 1)[i % 4]] + (12 if i % 8 > 3 else 0)
            pluck = sum(np.sin(2 * np.pi * _hz(note) * k * t) * np.exp(-t * (6 + 5 * k)) / k for k in (1, 2, 3))
            add(calm, 8 * c + i / 2, pluck * .07, .5 * (-1) ** i)
        for i in range(8):
            t = np.arange(int(.4 * RATE)) / RATE
            fall = 46 + 120 * np.exp(-t / .03)
            add(drums, 8 * c + i, np.tanh(2 * np.sin(2 * np.pi * np.cumsum(fall) / RATE) * np.exp(-t / .13)) * .38)
            t = np.arange(int(.15 * RATE)) / RATE
            noise = np.diff(rng.normal(0, 1, len(t) + 1))
            add(drums, 8 * c + i + .5, noise * np.exp(-t / .025) * .05, .3)
            if i % 2:
                add(drums, 8 * c + i, noise * np.exp(-t / .06) * .13)
            for half in (0, .5):
                add(drums, 8 * c + i + half, tone(root, BEAT / 2, .005, .05, (1, .6, .4, .25)) * .12)
    return calm, drums


def write(path: Path, seconds: float, fight: np.ndarray) -> None:
    """fight: how hot the match is, one number from 0 to 1 per second."""
    calm, drums = _loop()
    n = int(seconds * RATE)
    with wave.open(str(path), "wb") as out:
        out.setnchannels(2)
        out.setsampwidth(2)
        out.setframerate(RATE)
        for start in range(0, n, RATE * 20):
            at = np.arange(start, min(n, start + RATE * 20))
            heat = np.interp(at / RATE, np.arange(len(fight)), fight)[:, None]
            edges = np.minimum(1, np.minimum(at / RATE / 1.5, (n - at) / RATE / 3))[:, None]
            mix = (calm[at % len(calm)] + drums[at % len(drums)] * heat) * edges
            out.writeframes((np.tanh(mix) * 26000).astype("<i2").tobytes())
