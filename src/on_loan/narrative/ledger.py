from __future__ import annotations

from pathlib import Path

from on_loan.contracts import EngineSnapshot, LedgerStats, RunSummary


class RunLedger:
    """SQLite store for finished runs and one resumable checkpoint. All failures raise GameHostError."""

    def __init__(self, path: Path) -> None:
        raise NotImplementedError

    def stats(self) -> LedgerStats:
        raise NotImplementedError

    def save_checkpoint(self, snapshot: EngineSnapshot) -> None:
        raise NotImplementedError

    def has_checkpoint(self) -> bool:
        raise NotImplementedError

    def load_checkpoint(self, scenario_revision: str) -> EngineSnapshot:
        """Raises GameHostError when missing, corrupt, newer, or from another scenario revision."""
        raise NotImplementedError

    def complete_run(self, summary: RunSummary) -> None:
        """Insert the run and clear its checkpoint in one transaction. Idempotent on run_id."""
        raise NotImplementedError

    def reset(self) -> None:
        """Empty this app's tables only, in one transaction."""
        raise NotImplementedError
