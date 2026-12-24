from __future__ import annotations

from enum import Enum

from .base import FrozenModel
from .sensory import HardwareMod


class ContactId(str, Enum):
    VEXCORP = "vexcorp"
    MARROW = "marrow"
    KESTREL = "kestrel"
    TIKO = "tiko"
    SABLE = "sable"


class EndingId(str, Enum):
    GHOST_COURIER = "GHOST_COURIER"
    INDENTURED_EYES = "INDENTURED_EYES"
    COMPANY_ASSET = "COMPANY_ASSET"
    BLACK_MARKET_FENCE = "BLACK_MARKET_FENCE"
    REPO_FLATLINED = "REPO_FLATLINED"
    DEAD_DROP_MISSED = "DEAD_DROP_MISSED"


class StoryTrigger(str, Enum):
    """Scripted beats. The engine fires each at most once per run."""

    OPENING = "opening"  # turn 0
    BOUNCE = "bounce"  # lease payment fails: missed payment, Sable's demand, VEX-09's offer
    TIER_1 = "tier_1"
    TIER_0 = "tier_0"
    FIRST_STRIKE = "first_strike"
    SEAL_CRACKED = "seal_cracked"
    TRANSMITTED = "transmitted"
    LATE = "late"  # 15 minutes or less to cutoff
    BLIND_START = "blind_start"  # replaces OPENING and BOUNCE under --start-blind


class FavorRecord(FrozenModel):
    contact: ContactId
    description: str
    cost_credits: int = 0
    is_owed_favor: bool = False


class CommMessage(FrozenModel):
    turn: int
    clock_str: str
    sender: str
    text: str
    urgent: bool = False


class DialogueOption(FrozenModel):
    id: str
    label: str
    cost_summary: str  # "30₵", "1 Owed Favor", "FREE"
    available: bool = True
    unavailable_reason: str | None = None


class ContactView(FrozenModel):
    contact: ContactId
    name: str
    subtitle: str
    options: tuple[DialogueOption, ...]


class ParcelReading(FrozenModel):
    """What inspecting the parcel tells the player through their current senses."""

    text: str
    clue: str | None = None  # "parcel_warm", "parcel_beacon", "parcel_pulse"


class CommEffect(FrozenModel):
    """Everything a successful comm option changes. The engine applies it once, as one transaction."""

    replies: tuple[CommMessage, ...]
    credits_spent: int = 0
    record: FavorRecord | None = None
    grant_flags: frozenset[str] = frozenset()
    grant_mod: HardwareMod | None = None
    kestrel_bypass: bool = False
    transmit_manifest: bool = False  # also unlocks permanent Tier 3
    extract: bool = False
    fence: bool = False


class CommRejection(FrozenModel):
    reason: str


class RunSummary(FrozenModel):
    run_id: str  # stable: the same run can never be recorded twice
    ending: EndingId
    ending_title: str
    epilogue: str
    outcome_line: str  # what you gained or lost, e.g. "+600₵ from Sable. Your eyes stay yours."
    reward_credits: int
    final_clock: str
    elapsed_minutes: int
    credits_remaining: int  # includes reward_credits
    renewals_purchased: int
    favors_owed: int
    seal_intact: bool
    mods_used: tuple[str, ...]
    route_nodes: tuple[str, ...]  # human-readable place names, in order


class LedgerStats(FrozenModel):
    total_runs: int = 0
    discovered: tuple[EndingId, ...] = ()
    best_ghost_minutes: int | None = None

    @property
    def endings_line(self) -> str:
        return f"{len(self.discovered)}/{len(EndingId)} Endings Discovered"
