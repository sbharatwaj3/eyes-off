from __future__ import annotations

from on_loan.contracts import (
    CommEffect,
    CommMessage,
    CommRejection,
    ContactId,
    ContactView,
    EndingId,
    EngineSnapshot,
    ParcelReading,
    RunSummary,
    StoryTrigger,
    ViewportMode,
)


class NarrativeEngine:
    """Reads snapshots, returns text and explicit effects. Never mutates or stores run state."""

    def __init__(self) -> None:
        """Load and validate the packaged dialogues.yaml."""
        raise NotImplementedError

    def room_prose(self, node_id: str, mode: ViewportMode) -> str:
        raise NotImplementedError

    def inspect_parcel(self, snapshot: EngineSnapshot) -> ParcelReading:
        raise NotImplementedError

    def contacts(self, snapshot: EngineSnapshot) -> tuple[ContactView, ...]:
        raise NotImplementedError

    def resolve(
        self, snapshot: EngineSnapshot, contact: ContactId, option_id: str
    ) -> CommEffect | CommRejection:
        raise NotImplementedError

    def story(self, trigger: StoryTrigger, snapshot: EngineSnapshot) -> tuple[CommMessage, ...]:
        """Messages for one scripted beat, stamped with the snapshot's turn and clock."""
        raise NotImplementedError

    def summarize(self, snapshot: EngineSnapshot, ending: EndingId) -> RunSummary:
        raise NotImplementedError
