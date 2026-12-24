from __future__ import annotations

from enum import Enum
from typing import Literal

from .base import FrozenModel


class OpticsTier(int, Enum):
    REPO_BLACKOUT = 0
    DELINQUENT = 1
    THROTTLED = 2
    FULL_LEASE = 3


class HardwareMod(str, Enum):
    NONE = "NONE"
    THERMAL_STRIP = "THERMAL_STRIP"
    RF_SNIFFER = "RF_SNIFFER"
    KID_DASHCAM = "KID_DASHCAM"


class ViewportMode(str, Enum):
    NORMAL = "normal"  # Tier 3
    MONOCHROME = "monochrome"  # Tier 2 and Tier 1 (Tier 1 adds occlusions)
    BLACKOUT = "blackout"  # Tier 0
    THERMAL = "thermal"
    RF = "rf"
    DASHCAM = "dashcam_lag"


REDACTED = "[UNLICENSED LAYER]"  # Tier 2 and Tier 1 signage
UNMAPPED = "[UNMAPPED]"  # Tier 0
NO_TEXT = "[NO TEXT]"  # Thermal and RF cannot read signs
FEED_DELAY = "[FEED DELAY: -2T]"
FEED_WARMUP = "[FEED WARMING UP]"
BILLING_BANNER = "OPTIC-LEASE DELINQUENT // [R] PAY 40₵ FOR 10 MIN"


class LeaseState(FrozenModel):
    tier: OpticsTier = OpticsTier.FULL_LEASE
    grace_moves_remaining: int = 2
    bounce_minute: int | None = None  # base decay always counts from here
    renewal_expires_at: int | None = None  # exclusive: the expiry minute itself is unlit
    renewals_purchased: int = 0
    vexcorp_unlocked: bool = False
    kestrel_bypass_expires_at: int | None = None  # exclusive
    kestrel_bypass_used: bool = False


class OcclusionRect(FrozenModel):
    x_pct: float  # 0.0..1.0 relative viewport placement; x_pct + w_pct <= 1
    y_pct: float
    w_pct: float
    h_pct: float
    banner_text: str


class PerceivedExit(FrozenModel):
    slot: int  # 1..6, sequential over listed exits only
    direction: str
    exit_id: str
    label: str
    travel_minutes_display: str  # "6m" or "??m"
    acoustic_cue: str  # never empty, at any tier
    locked_reason: str | None = None
    hazard_hint: str | None = None
    is_hidden_shortcut: bool = False


class PerceivedNode(FrozenModel):
    key: str  # opaque, derived from grid position ("c3r2"), never the node id
    grid_x: int
    grid_y: int
    display_label: str
    is_current: bool
    is_destination: bool
    visible_geometry: bool  # False: draw a sparse dotted outline, no label
    patrol_marker: str | None = None  # "GUARD", "DRONE", "REPO", "HEAT", "RF", "LAG:-2T"
    patrol_heading: str | None = None  # Direction value or "HOLD"; Tier 3 only
    special_tag: str | None = None


class PerceivedLink(FrozenModel):
    a_key: str
    b_key: str
    kind: Literal["open", "locked", "hazard", "vent"] = "open"


class AudioCue(FrozenModel):
    kind: Literal["exit", "patrol", "hazard", "contact", "parcel", "ambient"]
    direction: str  # Direction value or "HERE"
    distance_hops: int
    text: str
    urgent: bool = False


class PerceivedFrame(FrozenModel):
    clock_str: str  # "02:30".."04:00"
    minutes_remaining: int
    optics_tier: OpticsTier
    active_mod: HardwareMod
    viewport_mode: ViewportMode
    status_watermark: str | None = None
    current_room_title: str
    current_room_description: str
    nodes: tuple[PerceivedNode, ...]
    links: tuple[PerceivedLink, ...] = ()
    exits: tuple[PerceivedExit, ...]
    occlusions: tuple[OcclusionRect, ...] = ()
    audio_cues: tuple[AudioCue, ...] = ()
    listening: bool = False
    lease_warning: str | None = None
