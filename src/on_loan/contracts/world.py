from __future__ import annotations

from enum import Enum

from pydantic import Field, model_validator

from .base import FrozenModel


class Direction(str, Enum):
    NORTH = "N"
    SOUTH = "S"
    EAST = "E"
    WEST = "W"
    UP = "UP"
    DOWN = "DOWN"

    @property
    def opposite(self) -> Direction:
        return _OPPOSITES[self]


_OPPOSITES = {
    Direction.NORTH: Direction.SOUTH,
    Direction.SOUTH: Direction.NORTH,
    Direction.EAST: Direction.WEST,
    Direction.WEST: Direction.EAST,
    Direction.UP: Direction.DOWN,
    Direction.DOWN: Direction.UP,
}


class RouteTag(str, Enum):
    SPINE = "spine"
    SKYBRIDGE = "skybridge"
    UNDERBELLY = "underbelly"
    ROOFTOP = "rooftop"


class HazardSpec(FrozenModel):
    """A cyclic hazard on an edge. A crossing is judged on the turn number *after* the move."""

    tag: str
    name: str
    period: int = Field(ge=2)
    live_phases: tuple[int, ...] = Field(min_length=1)
    audible: bool = False  # True: always heard from an adjacent node. False: needs Active Listen.
    rf_visible: bool = False
    cue_live: str  # shown/heard when the NEXT turn is live
    cue_clear: str  # shown/heard when the NEXT turn is clear

    @model_validator(mode="after")
    def _phases_leave_a_gap(self) -> HazardSpec:
        if any(not 0 <= p < self.period for p in self.live_phases):
            raise ValueError(f"hazard {self.tag}: live_phases must lie in 0..{self.period - 1}")
        if len(set(self.live_phases)) >= self.period:
            raise ValueError(f"hazard {self.tag}: never clears")
        return self

    def is_live(self, turn: int) -> bool:
        return turn % self.period in self.live_phases

    def turns_until_clear(self, turn: int) -> int:
        """0 if a timed action that lands on `turn` is safe, else how many more turns to wait."""
        return next(n for n in range(self.period) if not self.is_live(turn + n))


class Edge(FrozenModel):
    exit_id: str  # opaque and stable; must not contain the destination node id
    to_node: str
    direction: Direction
    travel_minutes: int = Field(ge=1)
    requires_flag: str | None = None  # "rooftop_hatch_code", "skybridge_override"
    bypass_mod: str | None = None  # equipped mod that opens the same gate, e.g. "RF_SNIFFER"
    locked_reason: str | None = None  # player-facing text for the gate
    hidden_unless_mod: str | None = None  # "THERMAL_STRIP" for the N07<->N12 vent
    hazard_tag: str | None = None
    acoustic_cue: str  # heard even at Tier 0


class Node(FrozenModel):
    id: str  # "N01".."N14"; internal, never shown to the player
    name: str
    map_label: str = Field(max_length=6)
    route: RouteTag
    grid_x: int = Field(ge=0, le=10)
    grid_y: int = Field(ge=0, le=6)
    elevation: int = Field(ge=-1, le=2)
    ambient_sound: str
    thermal_signature: str | None = None
    rf_signature: str | None = None
    contact_present: str | None = None
    pickup_mod: str | None = None
    edges: tuple[Edge, ...] = ()


class Patrol(FrozenModel):
    id: str
    name: str
    kind: str  # "guard", "drone", "repo"
    waypoints: tuple[str, ...] = Field(min_length=1)
    waypoint_index: int = 0
    thermal_warm: bool = True
    rf_emitting: bool = True
    acoustic_signature: str

    @property
    def current_node(self) -> str:
        return self.waypoints[self.waypoint_index % len(self.waypoints)]

    @property
    def next_node(self) -> str:
        return self.waypoints[(self.waypoint_index + 1) % len(self.waypoints)]


class ParcelState(FrozenModel):
    seal_intact: bool = True
    manifest_transmitted: bool = False
    extracted: bool = False  # corporate extraction at N05
    fenced: bool = False
    thermal_temp_c: float = 36.8


class PatrolSnapshot(FrozenModel):
    """Where every patrol stood once `turn` had been committed."""

    turn: int
    positions: tuple[tuple[str, str], ...]  # (patrol id, node id)


class WorldData(FrozenModel):
    """The authored scenario, loaded and validated from sector9.yaml."""

    revision: str
    start_node: str
    destination_node: str
    nodes: tuple[Node, ...]
    hazards: tuple[HazardSpec, ...]
    patrols: tuple[Patrol, ...]


class GroundTruthState(FrozenModel):
    seed: int = 0
    turn: int = 0
    elapsed_minutes: int = 0  # 0 = 02:30, 90 = 04:00 cutoff
    cutoff_minutes: int = 90
    start_node_id: str = "N01"
    destination_node_id: str = "N14"
    current_node_id: str = "N01"
    last_safe_node_id: str = "N01"  # where an intercept throws you back to
    route_history: tuple[str, ...] = ("N01",)  # start plus every successful move, in order
    credits: int = Field(default=110, ge=0)
    intercept_strikes: int = 0
    unlocked_flags: frozenset[str] = frozenset()
    owned_mods: tuple[str, ...] = ("NONE",)
    parcel: ParcelState = Field(default_factory=ParcelState)
    nodes: tuple[Node, ...]
    hazards: tuple[HazardSpec, ...] = ()
    patrols: tuple[Patrol, ...]
    patrol_history: tuple[PatrolSnapshot, ...] = ()  # rolling, last 5 turns, includes current
    last_active_listen_turn: int = -99

    def node(self, node_id: str) -> Node:
        return next(n for n in self.nodes if n.id == node_id)

    @property
    def current_node(self) -> Node:
        return self.node(self.current_node_id)

    def hazard(self, tag: str) -> HazardSpec:
        return next(h for h in self.hazards if h.tag == tag)

    @property
    def listening(self) -> bool:
        """Active Listen stays sharp until the next timed action advances the turn."""
        return self.last_active_listen_turn == self.turn
