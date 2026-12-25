"""The truth about a run. The screen never gets this, only a View."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Literal

CLEAR, BLURRY, BLIND = "clear", "blurry", "blind"
Eyes = Literal["clear", "blurry", "blind"]


@dataclass(frozen=True)
class State:
    practice: bool
    place: str
    flags: frozenset[str] = frozenset()
    offsets: tuple[tuple[str, int], ...] = ()  # where tonight's walkers and hazards start their rounds
    turn: int = 0  # one per walk or wait
    minutes: int = 0
    listened: int = -1  # the turn whose listening still counts
    moves: int = 0
    money: int = 110
    promises: int = 0
    caught: int = 0
    late_since: int | None = None  # the minute VEX noticed the rent
    clear_until: int = 0  # sight that was paid for, or lent by Dr. Kestrel
    scenes: tuple[str, ...] = ()  # the open conversation first, then the ones waiting
    seen: frozenset[str] = frozenset()
    news: str = ""
    ending: str | None = None

    def offset(self, key: str) -> int:
        return dict(self.offsets).get(key, 0)
