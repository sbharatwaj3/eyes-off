"""Truth in, eyesight out. Nothing reaches the screen without passing through here."""

from __future__ import annotations

import random

from on_loan.contracts import BLIND, BLURRY, CLEAR, Choice, Eyes, Map, State, Tag, World
from on_loan.world import danger, is_open, roads, standing

AD = " PAY YOUR RENT! "
ADS_AFTER = 12  # blurry minutes before the ads begin
BLURRY_MINUTES = 24


def eyes(state: State) -> Eyes:
    if state.practice:
        return BLIND if state.place == "corner" else CLEAR
    if "broadcast" in state.flags:
        return BLIND
    if "vex_deal" in state.flags or state.late_since is None or state.minutes < state.clear_until:
        return CLEAR
    return BLURRY if state.minutes - state.late_since < BLURRY_MINUTES else BLIND


def minutes_until_worse(state: State) -> int | None:
    sight = eyes(state)
    if state.practice or state.late_since is None or "vex_deal" in state.flags or sight == BLIND:
        return None
    dark = state.late_since + BLURRY_MINUTES
    return (state.clear_until if sight == CLEAR else dark) - state.minutes


def knows_danger(state: State) -> bool:
    return eyes(state) != BLIND or "heat" in state.flags or state.listened == state.turn


def knows_names(state: State) -> bool:
    return eyes(state) == CLEAR or "biscuit" in state.flags


def sees_ads(state: State) -> bool:
    return eyes(state) == BLURRY and state.minutes - state.late_since >= ADS_AFTER


def road_choices(world: World, state: State) -> list[Choice]:
    choices = []
    for road in roads(world, state):
        where = f" to {world.place(road.to).name}" if knows_names(state) else f". You hear {road.sound}"
        status, why = "?", "listen first"
        if not is_open(road, state.flags):
            status, why = "LOCKED", ""
        elif knows_danger(state):
            why = danger(world, state, road.to, road.hazard) or ""
            status = "DANGER" if why else "SAFE"
        cost = "" if state.practice else f"{road.minutes} min"
        choices.append(Choice(f"go:{road.to}", road.go + where, cost, status, why))
    if state.practice and state.place == world.start:
        return choices  # the very first list has one line in it
    # Even in the dark you hear someone who is coming straight at you.
    coming = danger(world, state, state.place) or ""
    if eyes(state) != BLIND or "heat" in state.flags:
        label = "Stay here and wait"
    else:
        label = "Listen again" if knows_danger(state) else "Stop and listen"
    cost = "" if state.practice else "1 min"
    return [*choices, Choice("stay", label, cost, "DANGER" if coming else "SAFE", coming)]


def look_at_map(world: World, state: State) -> Map | None:
    sight = eyes(state)
    if sight == BLIND and "biscuit" not in state.flags:
        return None
    rows = [*world.art.splitlines(), ""]
    spots = {}
    for place in world.places:
        y = next(i for i, row in enumerate(rows) if place.name in row)
        spots[place.id] = (rows[y].index(place.name), y)
    never_hidden = {
        state.place,
        world.goal,
        "dishes" if "opened" in state.flags else "",
    }  # the goal line says it
    for place in world.places:
        x, y = spots[place.id]
        if not knows_names(state) and place.id not in never_hidden:
            size = len(place.name)
            rows[y] = rows[y][:x] + "░" * size + rows[y][x + size :]

    here_x, here_y = spots[state.place]
    here = world.place(state.place).name
    tags = [Tag(here_x, here_y, here, "you"), Tag(here_x, here_y + 1, "YOU", "you")]
    if state.place != world.goal:
        tags.append(Tag(*spots[world.goal], world.place(world.goal).name, "goal"))
    for number, road in enumerate(roads(world, state), 1):
        x, y = spots[road.to]
        tags.append(Tag(x - 2, y, str(number), "number"))
    if sight != BLIND:
        crowd: dict[str, int] = {state.place: 4}
        for name, place, there, friendly in standing(world, state):
            x, y = spots[place]
            to_x, to_y = spots[there]
            arrow = "↑" if to_y < y else "↓" if to_y > y else "→" if to_x > x else "←" if to_x < x else ""
            text = name.upper() + arrow  # the arrow says where the next step goes
            x += crowd.get(place, 0)
            crowd[place] = crowd.get(place, 0) + len(text) + 1
            tags.append(Tag(x, y + 1, text, "friend" if friendly else "danger"))
    if sees_ads(state):
        tags += _ads(state, rows, tags)
    return Map(tuple(rows), tuple(tags))


def _ads(state: State, rows: list[str], taken: list[Tag]) -> list[Tag]:
    """Annoying, but never on top of anything you need."""
    rng = random.Random(state.turn)
    cells = {(tag.x + i, tag.y) for tag in taken for i in range(-1, len(tag.text) + 1)}
    cells |= {
        (x, y) for y, row in enumerate(rows) for x, char in enumerate(row) if char.isalnum() or char == "░"
    }
    ads = []
    for _ in range(40):
        x, y = rng.randrange(8, 58), rng.randrange(len(rows))
        area = {(x + i, y) for i in range(len(AD))}
        if len(ads) < 4 and not area & cells:
            cells |= {(cx, cy + dy) for cx, cy in area for dy in (-1, 0, 1)}
            ads.append(Tag(x, y, AD, "ad"))
    return ads
