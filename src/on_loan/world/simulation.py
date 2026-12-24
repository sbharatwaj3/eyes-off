from __future__ import annotations

from on_loan.contracts import Edge, FrozenModel, GroundTruthState, HardwareMod, WorldData, WorldStep


class MoveCheck(FrozenModel):
    edge: Edge | None = None
    error: str | None = None  # player-facing; set when the move is not allowed


class WorldSimulation:
    def __init__(self, data: WorldData) -> None:
        self.data = data

    def initial_state(self, seed: int) -> GroundTruthState:
        """Turn 0. The seed rotates patrol starting waypoints and hazard phases."""
        raise NotImplementedError

    def check_move(self, state: GroundTruthState, exit_id: str, active_mod: HardwareMod) -> MoveCheck:
        """Resolve an exit without side effects. Hidden or unknown exits share one generic error."""
        raise NotImplementedError

    def advance(self, state: GroundTruthState, minutes: int, edge: Edge | None = None) -> WorldStep:
        """Commit one timed turn: clock, patrol step, then hazard and intercept checks."""
        raise NotImplementedError
