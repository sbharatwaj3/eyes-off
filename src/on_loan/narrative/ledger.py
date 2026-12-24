from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path

from on_loan.contracts import (
    CHECKPOINT_VERSION,
    EndingId,
    EngineSnapshot,
    GameHostError,
    LedgerStats,
    RunSummary,
)

SCHEMA_VERSION = 1

_TABLES = {
    "on_loan_meta": "schema_version INTEGER NOT NULL",
    "on_loan_runs": (
        "run_id TEXT PRIMARY KEY, ending TEXT NOT NULL, elapsed_minutes INTEGER NOT NULL, "
        "finished_at TEXT NOT NULL, summary_json TEXT NOT NULL"
    ),
    "on_loan_checkpoint": (
        "slot INTEGER PRIMARY KEY CHECK (slot = 1), run_id TEXT NOT NULL, snapshot_json TEXT NOT NULL"
    ),
}


class RunLedger:
    """SQLite store for finished runs and one resumable checkpoint. All failures raise GameHostError."""

    def __init__(self, path: Path) -> None:
        self._path = path
        with self._transaction():
            pass

    @contextmanager
    def _transaction(self) -> Iterator[sqlite3.Connection]:
        """One checked, atomic, closed-afterwards use of the file."""
        try:
            self._path.parent.mkdir(parents=True, exist_ok=True)
            with closing(sqlite3.connect(self._path, autocommit=False)) as db, db:
                self._check_schema(db)
                yield db
        except (sqlite3.Error, OSError, ValueError) as error:  # ValueError: undecodable or nonsense values
            raise GameHostError(f"Cannot use the run ledger at {self._path}: {error}.") from error

    def _check_schema(self, db: sqlite3.Connection) -> None:
        """Create our tables in a store that has none; refuse any store we do not fully understand."""
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise GameHostError(f"The run ledger at {self._path} is damaged. It has been left as it is.")
        names = {name for (name,) in db.execute("SELECT name FROM sqlite_master WHERE type = 'table'")}
        if not any(name.startswith("on_loan_") for name in names):
            for name, columns in _TABLES.items():
                db.execute(f"CREATE TABLE {name} ({columns})")
            db.execute("INSERT INTO on_loan_meta VALUES (?)", (SCHEMA_VERSION,))
            return
        versions = (
            db.execute("SELECT schema_version FROM on_loan_meta").fetchall()
            if "on_loan_meta" in names
            else []
        )
        if versions != [(SCHEMA_VERSION,)] or not names.issuperset(_TABLES):
            raise GameHostError(
                f"The run ledger at {self._path} was written by a newer or unknown version of this game. "
                "It has been left as it is."
            )

    def stats(self) -> LedgerStats:
        with self._transaction() as db:
            rows = db.execute(
                "SELECT ending, COUNT(*), MIN(elapsed_minutes) FROM on_loan_runs GROUP BY ending"
            ).fetchall()
            best = {ending: minutes for ending, _, minutes in rows}
            return LedgerStats(
                total_runs=sum(count for _, count, _ in rows),
                discovered=tuple(ending for ending in EndingId if ending.value in best),
                best_ghost_minutes=best.get(EndingId.GHOST_COURIER.value),
            )

    def save_checkpoint(self, snapshot: EngineSnapshot) -> None:
        with self._transaction() as db:
            db.execute(
                "INSERT OR REPLACE INTO on_loan_checkpoint VALUES (1, ?, ?)",
                (snapshot.run_id, snapshot.model_dump_json()),
            )

    def has_checkpoint(self) -> bool:
        with self._transaction() as db:
            return db.execute("SELECT 1 FROM on_loan_checkpoint").fetchone() is not None

    def load_checkpoint(self, scenario_revision: str) -> EngineSnapshot:
        """Raises GameHostError when missing, corrupt, newer, or from another scenario revision."""
        with self._transaction() as db:
            row = db.execute("SELECT snapshot_json FROM on_loan_checkpoint").fetchone()
        if row is None:
            raise GameHostError("There is no saved run to continue.")
        try:
            # Read the version on its own first: a newer save may not fit today's model at all.
            if json.loads(row[0])["checkpoint_version"] != CHECKPOINT_VERSION:
                raise GameHostError("The saved run was made by a newer version of this game.")
            snapshot = EngineSnapshot.model_validate_json(row[0])
        except (ValueError, KeyError, TypeError) as error:
            raise GameHostError(
                f"The saved run in {self._path} is damaged and cannot be continued."
            ) from error
        if snapshot.scenario_revision != scenario_revision:
            raise GameHostError("The saved run belongs to a different version of Sector 9.")
        return snapshot

    def complete_run(self, summary: RunSummary) -> None:
        """Insert the run and clear its checkpoint in one transaction. Idempotent on run_id."""
        with self._transaction() as db:
            db.execute(
                "INSERT INTO on_loan_runs VALUES (?, ?, ?, ?, ?) ON CONFLICT (run_id) DO NOTHING",
                (
                    summary.run_id,
                    summary.ending.value,
                    summary.elapsed_minutes,
                    datetime.now(UTC).isoformat(timespec="seconds"),
                    summary.model_dump_json(),
                ),
            )
            db.execute("DELETE FROM on_loan_checkpoint WHERE run_id = ?", (summary.run_id,))

    def reset(self) -> None:
        """Empty this app's tables only, in one transaction."""
        with self._transaction() as db:
            db.execute("DELETE FROM on_loan_runs")
            db.execute("DELETE FROM on_loan_checkpoint")
