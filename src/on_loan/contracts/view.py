"""Everything the screen may show, and the two things it may talk to."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Protocol

from .state import Eyes


@dataclass(frozen=True)
class Tag:
    """A piece of text at a fixed spot on the map."""

    x: int
    y: int
    text: str
    kind: str  # "you", "goal", "danger", "friend", "number", "name", "ad"


@dataclass(frozen=True)
class Map:
    rows: tuple[str, ...]
    tags: tuple[Tag, ...]


@dataclass(frozen=True)
class Choice:
    action: str
    label: str
    cost: str = ""  # "5 min", "$30"
    status: str = ""  # "SAFE", "DANGER", "?", "LOCKED"
    why: str = ""  # "guard"
    enabled: bool = True


@dataclass(frozen=True)
class Card:
    """Something to read before going on."""

    title: str
    text: str
    now: str = ""


@dataclass(frozen=True)
class EndingView:
    title: str
    text: str
    money: int
    echoes: tuple[str, ...]
    new: bool = True


@dataclass(frozen=True)
class View:
    practice: bool
    eyes: Eyes
    eyes_minutes: int | None  # until they get worse; None when they will not
    minutes_left: int
    money: int
    lives: int
    promises: int
    goal: str
    title: str
    text: str
    news: str
    map: Map | None  # None: too dark to see
    choices: tuple[Choice, ...]
    things: tuple[str, ...]
    scene: Card | None  # the open conversation; `choices` then belong to it
    ending: EndingView | None = None
    save_problem: str = ""


@dataclass(frozen=True)
class Outcome:
    view: View
    cards: tuple[Card, ...] = ()


@dataclass(frozen=True)
class Title:
    can_continue: bool
    played: bool  # knows the practice already
    endings: tuple[tuple[str, str, bool], ...]  # title, hint, found
    note: str = ""  # why a save that is there cannot be opened


class HostError(Exception):
    """Trouble with the save file, in words fit to show the player."""


class Session(Protocol):
    def view(self) -> View: ...
    def act(self, action: str) -> Outcome: ...
    def hint(self) -> str: ...
    def turning_points(self) -> tuple[tuple[int, str], ...]: ...
    def back_to(self, point: int) -> Session: ...
    def how_to_play(self) -> str: ...


class Host(Protocol):
    def title(self) -> Title: ...
    def intro(self) -> tuple[Card, ...]: ...
    def new(self, *, practice: bool, blind: bool) -> Session: ...
    def resume(self) -> Session: ...
