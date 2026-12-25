"""The part of ``functools`` that a class decorator needs."""

from __future__ import annotations


def total_ordering(cls: object) -> object:
    """Return ``cls``. The compiler adds the order methods to the class."""
    return cls
