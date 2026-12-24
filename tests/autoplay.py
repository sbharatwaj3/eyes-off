"""Test-only pathfinder: walks a route through a live engine without being caught."""

from collections import deque

from on_loan.contracts import CommActionCommand, ContactId, HardwareMod, MoveCommand, WaitCommand
from on_loan.engine import GameEngine


def plan(engine: GameEngine, route: list[str]) -> list[MoveCommand | WaitCommand]:
    """Shortest strike-free command list through `route`, by breadth-first search on the real rules."""
    start = engine.snapshot.world
    strikes = start.intercept_strikes
    queue = deque([(start, 0, ())])
    seen = set()
    while queue:
        world, done, commands = queue.popleft()
        if done == len(route):
            return list(commands)
        key = (done, world.turn % 12)
        if key in seen:
            continue
        seen.add(key)
        edge = next(e for e in world.current_node.edges if e.to_node == route[done])
        check = engine.sim.check_move(world, edge.exit_id, engine.snapshot.active_mod)
        assert check.edge, f"{world.current_node_id}->{route[done]}: {check.error}"
        moved = engine.sim.advance(world, edge.travel_minutes, edge).state
        if moved.intercept_strikes == strikes:
            queue.append((moved, done + 1, (*commands, MoveCommand(exit_id=edge.exit_id))))
        waited = engine.sim.advance(world, 2).state
        if waited.intercept_strikes == strikes:
            queue.append((waited, done, (*commands, WaitCommand())))
    raise AssertionError(f"no safe way through {route}")


def walk(engine: GameEngine, route: list[str]):
    outcome = None
    for command in plan(engine, route):
        outcome = engine.submit(command)
        assert outcome.ok, outcome.error
    return outcome


def comm(engine: GameEngine, contact: ContactId, option_id: str):
    return engine.submit(CommActionCommand(contact=contact, option_id=option_id))


def owned(engine: GameEngine) -> set[HardwareMod]:
    return {HardwareMod(m) for m in engine.snapshot.world.owned_mods}
