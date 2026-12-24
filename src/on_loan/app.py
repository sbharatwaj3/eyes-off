"""Command line entry point and the local GameHost."""

from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path

from on_loan.contracts import GameHostError, TitleInfo
from on_loan.engine import GameEngine
from on_loan.narrative import NarrativeEngine, RunLedger
from on_loan.tui import OnLoanApp
from on_loan.world import load_world

DEFAULT_LEDGER = Path.home() / ".on_loan" / "ledger.db"


class LocalHost:
    """GameHost backed by the packaged scenario and a SQLite ledger."""

    def __init__(self, ledger_path: Path, *, seed: int | None = None, start_blind: bool = False) -> None:
        self.data = load_world()
        self.narrative = NarrativeEngine()
        self.ledger = RunLedger(ledger_path)
        self.seed = seed
        self.start_blind = start_blind

    def title(self) -> TitleInfo:
        stats = self.ledger.stats()
        if not self.ledger.has_checkpoint():
            return TitleInfo(stats=stats, has_checkpoint=False)
        try:
            self.ledger.load_checkpoint(self.data.revision)
        except GameHostError as problem:
            return TitleInfo(stats=stats, has_checkpoint=False, checkpoint_note=str(problem))
        return TitleInfo(stats=stats, has_checkpoint=True)

    def new_session(self) -> GameEngine:
        seed = random.randrange(2**31) if self.seed is None else self.seed
        return GameEngine.new_run(
            self.data, self.narrative, self.ledger, seed=seed, start_blind=self.start_blind
        )

    def resume_session(self) -> GameEngine:
        snapshot = self.ledger.load_checkpoint(self.data.revision)
        return GameEngine(self.data, self.narrative, self.ledger, snapshot)


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="on-loan", description="A courier run through Sector 9, seen through eyes you do not own."
    )
    parser.add_argument("--seed", type=int, help="replay a specific night (default: random)")
    parser.add_argument("--start-blind", action="store_true", help="begin with your optics repossessed")
    parser.add_argument("--reduced-motion", action="store_true", help="no animated static")
    parser.add_argument("--ledger-path", type=Path, default=DEFAULT_LEDGER, help="save file location")
    parser.add_argument("--reset-ledger", action="store_true", help="erase run history and the saved run")
    return parser


def _reset(path: Path) -> int:
    if not path.exists():
        print(f"Nothing to reset: {path} does not exist.")
        return 0
    print(f"This erases all run history and the saved run in:\n  {path}")
    try:
        answer = input("Type yes to continue: ")
    except (EOFError, KeyboardInterrupt):
        answer = ""
    if answer.strip().lower() != "yes":
        print("Nothing was changed.")
        return 1
    RunLedger(path).reset()
    print("Ledger reset.")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    path = args.ledger_path.expanduser().resolve()
    try:
        if args.reset_ledger:
            return _reset(path)
        host = LocalHost(path, seed=args.seed, start_blind=args.start_blind)
    except GameHostError as problem:
        print(f"on-loan: {problem}", file=sys.stderr)
        print("Move that file away, or choose another with --ledger-path.", file=sys.stderr)
        return 1
    app = OnLoanApp(host, reduced_motion=args.reduced_motion)
    app.run()
    return app.return_code or 0
