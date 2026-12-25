import pytest

from on_loan.engine import Game
from on_loan.narrative import Ledger, load_story
from on_loan.tui import app as tui
from on_loan.world import danger, load_city, roads


class Player:
    """Plays a real game. `to` waits for every road to be safe, as a careful person would."""

    def __init__(self, path, seed=1, **setup):
        self.game = Game(load_story(), load_city(), Ledger(path), seed=seed, **{"practice": False, **setup})
        self.cards = []

    @property
    def state(self):
        return self.game.state

    def do(self, *actions):
        for action in actions:
            listed = [c.action for c in self.game.view().choices if c.enabled]
            assert action in listed, (action, listed, self.state)
            self.cards += self.game.act(action).cards
        return self

    def say(self, *options):
        return self.do(*(f"pick:{o}" for o in options))

    def meet(self, who):
        """Get to one conversation, whatever else came up on the way."""
        self.shrug(until=who)
        return self if self.state.scenes else self.do(f"talk:{who}")

    def shrug(self, until=None):
        """Leave every open conversation without promising anything."""
        while self.state.scenes and self.state.scenes[0] != until:
            listed = [c.action for c in self.game.view().choices]
            quiet = ("pick:no", "pick:leave", "pick:silent", "pick:later")
            self.do(next(a for a in quiet if a in listed))
        return self

    def to(self, *places):
        for place in places:
            self.shrug()
            for _ in range(40):
                world, state = self.game.world, self.state
                road = next(r for r in roads(world, state) if r.to == place)
                if not danger(world, state, place, road.hazard):
                    break
                if not danger(world, state, state.place):
                    self.do("stay")
                    continue
                away = [r for r in roads(world, state) if not danger(world, state, r.to, r.hazard)]
                back = state.place
                self.do(f"go:{away[0].to}").shrug().to(back).shrug()
            self.do(f"go:{place}")
            assert self.state.place == place
        return self


@pytest.fixture
def player(tmp_path):
    return lambda **setup: Player(tmp_path / "ledger.db", **setup)


@pytest.fixture(autouse=True)
def quick_hands(monkeypatch):
    """Tests press Enter faster than anyone reads. The guard against that has its own test."""
    monkeypatch.setattr(tui, "READING_SECONDS", 0)
