"""Engine-side snapshot and the sanitized view the TUI is allowed to see."""

from __future__ import annotations

from typing import Literal, Protocol

from .base import FrozenModel
from .commands import PlayerCommand
from .narrative import (
    CommMessage,
    ContactView,
    EndingId,
    FavorRecord,
    LedgerStats,
    RunSummary,
    StoryTrigger,
)
from .sensory import HardwareMod, LeaseState, PerceivedFrame
from .world import GroundTruthState

CHECKPOINT_VERSION = 1

# Minutes charged per timed action. Moves cost their edge's travel_minutes.
WAIT_MINUTES = 2
LISTEN_MINUTES = 1
COMM_MINUTES = 2
SWAP_MINUTES = 1
RENEW_MINUTES = 1
CRACK_MINUTES = 1
RETREAT_MINUTES = 5
RENEWAL_COST = 40


class GameEvent(FrozenModel):
    kind: Literal["move", "patrol", "intercept", "lease", "comm", "parcel", "hardware", "system"]
    turn: int
    text: str
    urgent: bool = False


class WorldStep(FrozenModel):
    """Result of advancing the world by one timed turn."""

    state: GroundTruthState
    events: tuple[GameEvent, ...] = ()
    moved: bool = False  # True only for a move that was neither blocked nor intercepted
    intercepted: bool = False


class EngineSnapshot(FrozenModel):
    """Complete, serializable run state. `model_dump_json` of this is the checkpoint."""

    checkpoint_version: int = CHECKPOINT_VERSION
    scenario_revision: str
    run_id: str
    start_blind: bool = False
    world: GroundTruthState
    lease: LeaseState = LeaseState()
    active_mod: HardwareMod = HardwareMod.NONE
    mods_used: tuple[str, ...] = ()
    records: tuple[FavorRecord, ...] = ()
    messages: tuple[CommMessage, ...] = ()
    events: tuple[GameEvent, ...] = ()
    clues: frozenset[str] = frozenset()
    fired: frozenset[StoryTrigger] = frozenset()
    ending: EndingId | None = None

    @property
    def favors_owed(self) -> int:
        return sum(r.is_owed_favor for r in self.records)


class HardwareView(FrozenModel):
    mod: HardwareMod
    name: str
    description: str
    active: bool


class LeaseView(FrozenModel):
    status: str  # "FULL LEASE", "THROTTLED", ...
    minutes_to_change: int | None  # None when sight will not change with time
    can_renew: bool
    renew_blocked_reason: str | None = None
    renewals_purchased: int = 0


class PlayerView(FrozenModel):
    """Everything the TUI may render. Holds no node ids and no hidden exits."""

    frame: PerceivedFrame
    turn: int
    credits: int
    strikes: int
    favors_owed: int
    seal_intact: bool
    manifest_transmitted: bool
    lease: LeaseView
    hardware: tuple[HardwareView, ...]  # owned mods only, NONE first
    contacts: tuple[ContactView, ...]
    messages: tuple[CommMessage, ...]
    events: tuple[GameEvent, ...]
    delivery_choices: tuple[str, ...]  # what can still end this run, in plain words
    summary: RunSummary | None = None  # set once the run has ended


class TurnOutcome(FrozenModel):
    ok: bool
    events: tuple[GameEvent, ...] = ()
    error: str | None = None  # set when ok is False: zero cost, nothing changed
    ending: EndingId | None = None
    view: PlayerView


class TitleInfo(FrozenModel):
    stats: LedgerStats
    has_checkpoint: bool
    checkpoint_note: str | None = None  # e.g. why an old save cannot be resumed


class GameHostError(Exception):
    """Save, load or ledger trouble, with a message fit to show the player."""


class GameSession(Protocol):
    """One run, as the TUI sees it."""

    def view(self) -> PlayerView: ...

    def submit(self, command: PlayerCommand) -> TurnOutcome:
        """May raise GameHostError if a finished run could not be recorded; calling again retries."""
        ...

    def save(self) -> None:
        """Write the checkpoint. Raises GameHostError and leaves the run playable on failure."""
        ...


class GameHost(Protocol):
    """What the title screen needs."""

    def title(self) -> TitleInfo: ...

    def new_session(self) -> GameSession: ...

    def resume_session(self) -> GameSession:
        """Raises GameHostError if there is no usable checkpoint."""
        ...
