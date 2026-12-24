from __future__ import annotations

from on_loan.contracts import (
    GroundTruthState,
    HardwareMod,
    LeaseState,
    OpticsTier,
    PerceivedFrame,
    ViewportMode,
)


def viewport_mode(tier: OpticsTier, active_mod: HardwareMod) -> ViewportMode:
    raise NotImplementedError


def perceive(
    world: GroundTruthState,
    lease: LeaseState,
    active_mod: HardwareMod,
    room_prose: str,
) -> PerceivedFrame:
    """Pure and deterministic: the only path from ground truth to anything the player sees."""
    raise NotImplementedError
