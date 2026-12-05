"""Unit parsing helpers."""

from __future__ import annotations

_FACTORS = {"": 1, "b": 1, "k": 1024, "kb": 1024, "m": 1024**2, "mb": 1024**2}


def parse_size(value: str) -> int:
    """Parse a size such as ``"10"``, ``"4k"`` or ``"2MB"`` into a number of bytes."""
    text = value.strip().lower()
    digits = text.rstrip("abcdefghijklmnopqrstuvwxyz")
    unit = text[len(digits) :]
    if not digits.isdigit():
        raise ValueError(f"invalid size: {value!r}")
    if unit not in _FACTORS:
        raise ValueError(f"unknown unit: {unit!r}")
    return int(digits) * _FACTORS[unit]
