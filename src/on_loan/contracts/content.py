"""The authored files, checked when they are loaded: a typo stops the game at once, not halfway through."""

from __future__ import annotations

from typing import Annotated

from pydantic import BaseModel, ConfigDict, Field, StringConstraints, model_validator

Text = Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]
Flags = tuple[str, ...]


class _Authored(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")


class Road(_Authored):
    to: str
    go: Text  # "Climb the ladder"
    minutes: int = Field(ge=1)
    sound: Text  # "birds cooing"
    locked_until: Flags = ()  # any one of these flags opens it
    locked: Text | None = None
    secret: str | None = None  # not shown at all without this flag
    hazard: str | None = None


class Place(_Authored):
    id: str
    name: Text
    look: Text
    dark: Text
    roads: tuple[Road, ...]


class Walker(_Authored):
    """Takes one step along `path` every time the player walks or waits."""

    id: str
    name: Text
    path: tuple[str, ...] = Field(min_length=1)
    friend: str | None = None  # with this flag set, never catches you


class Hazard(_Authored):
    id: str
    name: Text
    period: int = Field(ge=2)
    live: tuple[int, ...]


class World(_Authored):
    start: str
    goal: str
    art: str
    places: tuple[Place, ...]
    walkers: tuple[Walker, ...] = ()
    hazards: tuple[Hazard, ...] = ()

    @model_validator(mode="after")
    def _is_whole(self) -> World:
        ids = {p.id: p for p in self.places}
        hazards = {h.id for h in self.hazards}
        for place in self.places:
            if self.art.count(place.name) != 1:
                raise ValueError(f"{place.name} must be in the art exactly once")
            for road in place.roads:
                if road.to not in ids or not any(back.to == place.id for back in ids[road.to].roads):
                    raise ValueError(f"{place.id} -> {road.to}: no such place, or no way back")
                if road.hazard and road.hazard not in hazards:
                    raise ValueError(f"{place.id} -> {road.to}: unknown hazard")
                if bool(road.locked_until) != bool(road.locked):
                    raise ValueError(
                        f"{place.id} -> {road.to}: a lock needs its text, and the other way round"
                    )
        for walker in self.walkers:
            for here, there in zip(walker.path, walker.path[1:] + walker.path[:1], strict=True):
                if here not in ids or (here != there and all(r.to != there for r in ids[here].roads)):
                    raise ValueError(f"{walker.id}: cannot step from {here} to {there}")
        if not {self.start, self.goal} <= set(ids):
            raise ValueError("start or goal is not a place")
        return self

    def place(self, place_id: str) -> Place:
        return next(p for p in self.places if p.id == place_id)


class City(_Authored):
    practice: World
    night: World


class Line(_Authored):
    """A text that is used when its flags fit."""

    when: Flags = ()
    text: Text


class Tip(Line):
    at: str


class Option(_Authored):
    id: str
    say: Text
    needs: Flags = ()
    gives: Flags = ()
    minutes: int = 0
    money: int = 0
    promise: bool = False
    again: bool = False  # the conversation goes on
    repeat: bool = False  # may be picked again although it has nothing new to give
    goto: str | None = None
    reply: Text | None = None
    now: Text | None = None  # what it changes, in plain words

    @property
    def matters(self) -> bool:
        return bool(self.gives or self.goto)


class Scene(_Authored):
    who: Text
    text: Text
    texts: tuple[Line, ...] = ()  # used instead of `text`, first fit wins
    at: str | None = None  # opens by itself the first time you get here
    anywhere: bool = False  # always in the list, wherever you are
    talk: Text | None = None  # its line in the list; without one the scene happens once
    when: Flags = ()
    options: tuple[Option, ...] = Field(min_length=1)


class Ending(_Authored):
    id: str
    when: Flags
    title: Text
    hint: Text
    text: Text
    money: int = 0


class Card(_Authored):
    title: Text
    text: Text


class Thing(_Authored):
    name: Text
    power: Text


class Story(_Authored):
    revision: str
    intro: tuple[Card, ...]
    lessons: dict[str, Text]
    how_to_play: Text
    goals: tuple[Line, ...]
    things: dict[str, Thing]
    eyes: dict[str, Text]
    tips: tuple[Tip, ...]
    scenes: dict[str, Scene]
    endings: tuple[Ending, ...]
    echoes: tuple[Line, ...]

    @model_validator(mode="after")
    def _is_whole(self) -> Story:
        given = {f for s in self.scenes.values() for o in s.options for f in o.gives}
        known = given | {
            "practice",
            "rent_late",
            "eyes_off",
            "everyone_free",
            "eyes_clear",
            "many_promises",
            "caught",
            "late",
            "blind_start",
        }
        lines = [*self.goals, *self.tips, *self.endings, *self.echoes, *self.scenes.values()]
        lines += [t for s in self.scenes.values() for t in s.texts]
        used = {f for line in lines for f in line.when}
        used |= {f for s in self.scenes.values() for o in s.options for f in o.needs}
        if wrong := {f.removeprefix("!") for f in used} - known:
            raise ValueError(f"flags that no choice gives: {sorted(wrong)}")
        if wrong := {o.goto for s in self.scenes.values() for o in s.options if o.goto} - set(self.scenes):
            raise ValueError(f"goto leads nowhere: {sorted(wrong)}")
        return self
