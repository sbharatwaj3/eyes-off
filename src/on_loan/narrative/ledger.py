from __future__ import annotations

import json
import sqlite3
from collections.abc import Iterator
from contextlib import closing, contextmanager
from datetime import UTC, datetime
from pathlib import Path
from typing import Any

from on_loan.contracts import HostError

SCHEMA_VERSION = 1
SAVE_VERSION = 2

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


class Ledger:
    """SQLite store for the endings you found and one saved game. All failures raise HostError."""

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
            raise HostError(f"Cannot use the save file at {self._path}: {error}.") from error

    def _check_schema(self, db: sqlite3.Connection) -> None:
        """Create our tables in a store that has none; refuse any store we do not fully understand."""
        if db.execute("PRAGMA integrity_check").fetchall() != [("ok",)]:
            raise HostError(f"The save file at {self._path} is damaged. It has been left as it is.")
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
            raise HostError(
                f"The save file at {self._path} was written by a newer or unknown version of this game. "
                "It has been left as it is."
            )

    def found(self) -> dict[str, int]:
        """Ending id -> how many times it was reached. Runs of older versions of the game are in here too."""
        with self._transaction() as db:
            return dict(db.execute("SELECT ending, COUNT(*) FROM on_loan_runs GROUP BY ending"))

    def save(self, run_id: str, game: dict[str, Any]) -> None:
        text = json.dumps({"checkpoint_version": SAVE_VERSION, **game})
        with self._transaction() as db:
            db.execute("INSERT OR REPLACE INTO on_loan_checkpoint VALUES (1, ?, ?)", (run_id, text))

    def load(self, revision: str) -> dict[str, Any] | None:
        """The saved game, or None. A save from before the story changed cannot be played, so it is None."""
        with self._transaction() as db:
            row = db.execute("SELECT snapshot_json FROM on_loan_checkpoint").fetchone()
        if row is None:
            return None
        try:
            game = json.loads(row[0])
            if game.pop("checkpoint_version") > SAVE_VERSION:
                raise HostError("The saved game was made by a newer version of this game.")
            if game.pop("revision", None) != revision:
                return None
            game["actions"] = tuple(game["actions"])
            return game
        except (ValueError, KeyError, TypeError, AttributeError) as error:
            raise HostError("The saved game is damaged and cannot be continued.") from error

    def finish(self, run_id: str, ending: str, minutes: int) -> bool:
        """Write the ending down once and drop its save. True if this ending is new."""
        now = datetime.now(UTC).isoformat(timespec="seconds")
        with self._transaction() as db:
            known = db.execute(
                "SELECT 1 FROM on_loan_runs WHERE ending = ? AND run_id != ?", (ending, run_id)
            ).fetchone()
            db.execute(
                "INSERT INTO on_loan_runs VALUES (?, ?, ?, ?, '{}') ON CONFLICT (run_id) DO NOTHING",
                (run_id, ending, minutes, now),
            )
            db.execute("DELETE FROM on_loan_checkpoint")
        return known is None

    def reset(self) -> None:
        """Empty this game's tables only."""
        with self._transaction() as db:
            db.execute("DELETE FROM on_loan_runs")
            db.execute("DELETE FROM on_loan_checkpoint")
