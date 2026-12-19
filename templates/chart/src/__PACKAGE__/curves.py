"""The curves that the chart draws, as plain Python functions."""

import math
from collections.abc import Callable, Iterator

from com.github.mikephil.charting.data import Entry


def wave(x: float) -> float:
    return float(math.sin(x))


def fading_wave(x: float) -> float:
    return wave(x) * float(math.exp(0 - x / 4))


def points(curve: Callable[[float], float], count: int = 120) -> Iterator[Entry]:
    """Yield ``count`` points of ``curve``, ten for each unit of x."""
    for step in range(count):
        x = step / 10
        yield Entry(x, curve(x))
