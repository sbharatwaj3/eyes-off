"""The truth: where everybody is, and where they step next."""

from __future__ import annotations

from dataclasses import replace
from heapq import heappop, heappush

from on_loan.contracts import City, Road, State, World
from on_loan.data import load

CAUGHT_MINUTES = 5


def load_city() -> City:
    return City.model_validate(load("city.yaml"))


def roads(world: World, state: State) -> list[Road]:
    if state.practice:
        return list(world.place(state.place).roads[:1])  # only onward: one idea at a time
    return [r for r in world.place(state.place).roads if r.secret is None or r.secret in state.flags]


def is_open(road: Road, flags: frozenset[str]) -> bool:
    return not road.locked_until or bool(flags & set(road.locked_until))


def standing(world: World, state: State) -> list[tuple[str, str, str, bool]]:
    """(name, place, next place, friendly) for everyone out there right now."""
    found = []
    for w in world.walkers:
        step = state.offset(w.id) + state.turn
        here, there = w.path[step % len(w.path)], w.path[(step + 1) % len(w.path)]
        found.append((w.name, here, there, w.friend in state.flags))
    return found


def danger(world: World, state: State, target: str, hazard: str | None = None) -> str | None:
    """What catches you if your next step ends at `target`. The label and the rule are this one function."""
    turn = state.turn + 1
    for w in world.walkers:
        if w.friend not in state.flags and w.path[(state.offset(w.id) + turn) % len(w.path)] == target:
            return w.name
    for h in world.hazards:
        if h.id == hazard and (state.offset(h.id) + turn) % h.period in h.live:
            return h.name
    return None


def best_step(world: World, state: State) -> str | None:
    """The first step of the quickest way to the goal on which nothing catches you: a place, or "stay".

    Looks ahead in time as well as in space. Only stepping aside can lead in circles for ever.
    """
    left: list[tuple[int, int, str, str | None]] = [(0, state.turn, state.place, None)]
    done = set()
    while left:
        minutes, turn, place, step = heappop(left)
        if place == world.goal:
            return step
        if (turn, place) in done or minutes > 120:
            continue
        done.add((turn, place))
        now = replace(state, turn=turn, place=place)
        if not danger(world, now, place):
            heappush(left, (minutes + 1, turn + 1, place, step or "stay"))
        for road in roads(world, now):
            if is_open(road, state.flags) and not danger(world, now, road.to, road.hazard):
                heappush(left, (minutes + road.minutes, turn + 1, road.to, step or road.to))
    return None
