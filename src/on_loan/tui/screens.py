from __future__ import annotations

from textual.app import App

from on_loan.contracts import GameHost


class OnLoanApp(App[None]):
    """Title -> HUD -> debrief -> title, driven entirely through a GameHost."""

    CSS_PATH = "on_loan.tcss"

    def __init__(self, host: GameHost, *, reduced_motion: bool = False) -> None:
        super().__init__()
        self.host = host
        self.reduced_motion = reduced_motion
