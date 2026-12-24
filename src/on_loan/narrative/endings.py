from __future__ import annotations

from on_loan.contracts import EndingId, EngineSnapshot


def evaluate_ending(snapshot: EngineSnapshot) -> EndingId | None:
    """Second strike, then cutoff, then a valid handoff."""
    raise NotImplementedError


def delivery_choices(snapshot: EngineSnapshot) -> tuple[str, ...]:
    """Plain-language ways this run can still end well, given the seal and the manifest."""
    raise NotImplementedError
