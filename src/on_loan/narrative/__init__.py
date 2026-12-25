"""The story: who says what, what can be answered, how it ends, and the save file."""

from __future__ import annotations

from collections.abc import Iterable
from functools import cache

from on_loan.contracts import BLIND, CLEAR, Line, Option, Scene, State, Story, World
from on_loan.data import load
from on_loan.implants import eyes, knows_danger, knows_names
from on_loan.world import danger, ways_to_goal

from .ledger import Ledger

NIGHT_MINUTES = 75  # 2:45 to 4:00
OSLO_MINUTES = 10


@cache
def load_story() -> Story:
    return Story.model_validate(load("story.yaml"))


def facts(state: State) -> frozenset[str]:
    """Every flag, and the ones that follow from numbers."""
    derived = {
        "practice": state.practice,
        "rent_late": state.late_since is not None,
        "eyes_clear": eyes(state) == CLEAR,
        "eyes_off": eyes(state) == BLIND,
        "everyone_free": {"broadcast", "delivered"} <= state.flags,
        "many_promises": state.promises >= 2,
        "caught": state.caught >= 2,
        "late": minutes_left(state) <= 0,
    }
    return state.flags | {name for name, true in derived.items() if true}


def minutes_left(state: State) -> int:
    return NIGHT_MINUTES + OSLO_MINUTES * ("helped_oslo" in state.flags) - state.minutes


def fits(when: Iterable[str], known: frozenset[str]) -> bool:
    return all((flag.removeprefix("!") in known) != flag.startswith("!") for flag in when)


def first(lines: Iterable[Line], known: frozenset[str]) -> str:
    return next((line.text for line in lines if fits(line.when, known)), "")


def options(scene: Scene, state: State) -> list[Option]:
    """What can be said now. Something with nothing new to give is left out."""
    known = facts(state)
    return [
        o
        for o in scene.options
        if fits(o.needs, known) and (o.repeat or not o.gives or not set(o.gives) <= state.flags)
    ]


def can_talk(scene: Scene, state: State) -> bool:
    return bool(
        scene.talk
        and (scene.anywhere or scene.at == state.place)
        and fits(scene.when, facts(state))
        and any(o.matters for o in options(scene, state))
    )


def lesson(story: Story, world: World, state: State) -> str:
    coming = danger(world, state, state.place)
    key = state.place
    if key == "street" and not danger(world, state, "corner"):
        key = "street_clear"
    elif key == "corner" and coming:
        key = "corner_run"
    elif key == "corner" and knows_danger(state):
        key = "corner_wait" if danger(world, state, "shop") else "corner_clear"
    return story.lessons[key]


def hint(story: Story, world: World, state: State) -> str:
    """What Tiko says when you ask. Always one thing to do, and never a secret you could not know."""
    if state.practice:
        return lesson(story, world, state)
    tip = next((t.text for t in story.tips if t.at == state.place and fits(t.when, facts(state))), "")
    ways = ways_to_goal(world, state)
    if state.place not in ways:
        return "You're there! Talk to Sable."
    road = ways[state.place][1]
    if knows_names(state):
        way = f'Pick "{road.go} to {world.place(road.to).name}". That is a good way to PIER 9.'
    else:
        way = f'Pick "{road.go}", where you hear {road.sound}. That is a good way to PIER 9.'
    here = danger(world, state, state.place)
    if not knows_danger(state):
        if here:
            say = "Someone is coming right at you! Go somewhere else, quick!"
        else:
            say = f"You can't see danger, so stop and listen first. {way}"
    elif not danger(world, state, road.to, road.hazard):
        say = way
    elif here:
        say = f"It's not safe to stay here. Pick any road that says SAFE. Later: {way}"
    else:
        say = f"Wait here a minute until it says SAFE. {way}"
    return f"{say}\n\n{tip}" if tip else say


__all__ = [
    "Ledger",
    "can_talk",
    "facts",
    "first",
    "fits",
    "hint",
    "lesson",
    "load_story",
    "minutes_left",
    "options",
]
