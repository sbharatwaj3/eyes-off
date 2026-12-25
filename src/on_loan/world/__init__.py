"""The truth: where everybody is, and where they step next."""

from __future__ import annotations

from on_loan.contracts import City, Road, State, World
from on_loan.data import load

CAUGHT_MINUTES = 5


def load_city() -> City:
    return City.model_validate(load("city.yaml"))


def roads(world: World, state: State) -> list[Road]:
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


def ways_to_goal(world: World, state: State) -> dict[str, tuple[int, Road]]:
    """place -> (minutes to the goal, the road to take), over roads that are open now."""
    best: dict[str, tuple[int, Road]] = {}
    left = {world.goal: 0}
    while left:
        here = min(left, key=left.get)
        minutes = left.pop(here)
        for place in world.places:
            for road in place.roads:
                usable = is_open(road, state.flags) and (road.secret is None or road.secret in state.flags)
                total = minutes + road.minutes
                if road.to == here and usable and place.id != world.goal:
                    if total < best.get(place.id, (10**6,))[0]:
                        best[place.id] = (total, road)
                        left[place.id] = total
    return best
