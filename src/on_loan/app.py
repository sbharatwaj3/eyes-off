"""Command line entry point and the local Host."""

from __future__ import annotations

import argparse
import random
import sys
from pathlib import Path

from on_loan.contracts import Card, HostError, Title
from on_loan.engine import Game
from on_loan.narrative import Ledger, load_story
from on_loan.tui import OnLoanApp
from on_loan.world import load_city

DEFAULT_LEDGER = Path.home() / ".on_loan" / "ledger.db"


class LocalHost:
    """The packaged story and one save file."""

    def __init__(self, path: Path, *, seed: int | None = None) -> None:
        self.story, self.city = load_story(), load_city()
        self.ledger = Ledger(path)
        self.seed = seed

    def title(self) -> Title:
        found, note, saved = self.ledger.found(), "", None
        try:
            saved = self.ledger.load(self.story.revision)
        except HostError as error:
            note = str(error)
        return Title(
            can_continue=saved is not None,
            played=any(e.id in found for e in self.story.endings)
            or bool(saved and "pick:yes" in saved["actions"]),
            endings=tuple((e.title, e.hint, e.id in found) for e in self.story.endings),
            note=note,
        )

    def intro(self) -> tuple[Card, ...]:
        return tuple(Card(page.title, page.text) for page in self.story.intro)

    def new(self, *, practice: bool, blind: bool) -> Game:
        seed = random.randrange(2**31) if self.seed is None else self.seed
        return Game(self.story, self.city, self.ledger, seed=seed, practice=practice, blind=blind)

    def resume(self) -> Game:
        saved = self.ledger.load(self.story.revision)
        if saved is None:
            raise HostError("There is no saved game to continue.")
        try:
            return Game(self.story, self.city, self.ledger, **saved)
        except TypeError as error:
            raise HostError("The saved game is damaged and cannot be continued.") from error


def _parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="on-loan", description="Your eyes are rented, the rent is late, and you have a box to deliver."
    )
    parser.add_argument("--seed", type=int, help="play a certain night again (default: random)")
    parser.add_argument("--start-blind", action="store_true", help="hard mode: start with your eyes off")
    parser.add_argument("--ledger-path", type=Path, default=DEFAULT_LEDGER, help="where the save file is")
    parser.add_argument("--reset-ledger", action="store_true", help="erase your endings and the saved game")
    return parser


def _reset(path: Path) -> int:
    if not path.exists():
        print(f"Nothing to reset: {path} does not exist.")
        return 0
    print(f"This erases every ending you found and the saved game in:\n  {path}")
    try:
        answer = input("Type yes to continue: ")
    except (EOFError, KeyboardInterrupt):
        answer = ""
    if answer.strip().lower() != "yes":
        print("Nothing was changed.")
        return 1
    Ledger(path).reset()
    print("Done.")
    return 0


def main(argv: list[str] | None = None) -> int:
    args = _parser().parse_args(argv)
    path = args.ledger_path.expanduser().resolve()
    try:
        if args.reset_ledger:
            return _reset(path)
        host = LocalHost(path, seed=args.seed)
    except HostError as problem:
        print(f"on-loan: {problem}", file=sys.stderr)
        print("Move that file away, or choose another with --ledger-path.", file=sys.stderr)
        return 1
    app = OnLoanApp(host, start_blind=args.start_blind)
    app.run()
    return app.return_code or 0
