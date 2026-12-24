from __future__ import annotations

import random

from on_loan.contracts import (
    RETREAT_MINUTES,
    Edge,
    FrozenModel,
    GameEvent,
    GroundTruthState,
    HardwareMod,
    PatrolSnapshot,
    WorldData,
    WorldStep,
)

_NO_EXIT = "There is no way out like that from here."


class MoveCheck(FrozenModel):
    edge: Edge | None = None
    error: str | None = None  # player-facing; set when the move is not allowed


class WorldSimulation:
    def __init__(self, data: WorldData) -> None:
        self.data = data

    def initial_state(self, seed: int) -> GroundTruthState:
        """Turn 0. The seed rotates patrol starting waypoints and hazard phases."""
        rng = random.Random(seed)
        patrols = tuple(
            p.model_copy(update={"waypoint_index": rng.randrange(len(p.waypoints))})
            for p in self.data.patrols
        )
        hazards = []
        for hazard in self.data.hazards:
            offset = rng.randrange(hazard.period)
            phases = tuple(sorted((p + offset) % hazard.period for p in hazard.live_phases))
            hazards.append(hazard.model_copy(update={"live_phases": phases}))
        start = self.data.start_node
        return GroundTruthState(
            seed=seed,
            start_node_id=start,
            destination_node_id=self.data.destination_node,
            current_node_id=start,
            last_safe_node_id=start,
            route_history=(start,),
            nodes=self.data.nodes,
            hazards=tuple(hazards),
            patrols=patrols,
            patrol_history=(_snapshot(0, patrols),),
        )

    def check_move(self, state: GroundTruthState, exit_id: str, active_mod: HardwareMod) -> MoveCheck:
        """Resolve an exit without side effects. Hidden or unknown exits share one generic error."""
        edge = next((e for e in state.current_node.edges if e.exit_id == exit_id), None)
        if edge is None or edge.hidden_unless_mod not in (None, active_mod.value):
            return MoveCheck(error=_NO_EXIT)
        if edge.requires_flag and edge.requires_flag not in state.unlocked_flags:
            if edge.bypass_mod != active_mod.value:
                return MoveCheck(error=edge.locked_reason or "That way is locked.")
        return MoveCheck(edge=edge)

    def advance(self, state: GroundTruthState, minutes: int, edge: Edge | None = None) -> WorldStep:
        """Commit one timed turn: clock, patrol step, then hazard and intercept checks."""
        turn = state.turn + 1
        patrols = tuple(
            p.model_copy(update={"waypoint_index": (p.waypoint_index + 1) % len(p.waypoints)})
            for p in state.patrols
        )
        departure = state.current_node_id
        target = edge.to_node if edge else departure
        caught = [p.name for p in patrols if p.current_node == target]
        if edge and edge.hazard_tag and state.hazard(edge.hazard_tag).is_live(turn):
            caught.append(state.hazard(edge.hazard_tag).name)

        update = {
            "turn": turn,
            "elapsed_minutes": state.elapsed_minutes + minutes,
            "patrols": patrols,
            "patrol_history": (*state.patrol_history, _snapshot(turn, patrols))[-5:],
            "current_node_id": target,
        }
        event = None
        if caught:
            strikes = state.intercept_strikes + 1
            update["intercept_strikes"] = strikes
            text = f"Intercept: {' and '.join(caught)}."
            if strikes == 1:
                retreat = departure if edge else state.last_safe_node_id
                update["current_node_id"] = retreat
                update["elapsed_minutes"] += RETREAT_MINUTES
                text += f" You fall back to {state.node(retreat).name} and lose {RETREAT_MINUTES} minutes."
            event = GameEvent(kind="intercept", turn=turn, text=text, urgent=True)
        elif edge:
            update["last_safe_node_id"] = departure
            update["route_history"] = (*state.route_history, target)
            event = GameEvent(kind="move", turn=turn, text=f"You reach {state.node(target).name}.")

        return WorldStep(
            state=state.model_copy(update=update),
            events=(event,) if event else (),
            moved=bool(edge) and not caught,
            intercepted=bool(caught),
        )


def _snapshot(turn, patrols) -> PatrolSnapshot:
    return PatrolSnapshot(turn=turn, positions=tuple((p.id, p.current_node) for p in patrols))
