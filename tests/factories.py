"""Shared synthetic fixture: the real Sector 9 topology with placeholder prose.

Wave 0 owns this file. The tables below are the authoritative map, timings, gates, hazards and
patrol loops; `sector9.yaml` must match them (tests/test_world.py checks that).
"""

from on_loan.contracts import (
    Direction,
    Edge,
    EngineSnapshot,
    GroundTruthState,
    HazardSpec,
    LeaseState,
    Node,
    Patrol,
    PatrolSnapshot,
    RouteTag,
    WorldData,
)

# id: (map_label, route, grid_x, grid_y, elevation, contact_present, pickup_mod)
NODES = {
    "N01": ("KIOSK", "spine", 0, 3, 0, None, None),
    "N02": ("CONCRS", "spine", 2, 3, 0, None, None),
    "N03": ("GATE", "skybridge", 3, 2, 1, "marrow", "RF_SNIFFER"),
    "N04": ("ATRIUM", "skybridge", 5, 2, 1, None, None),
    "N05": ("CHKPT", "skybridge", 7, 2, 1, "vexcorp", None),
    "N06": ("CLINIC", "underbelly", 1, 5, -1, "kestrel", "THERMAL_STRIP"),
    "N07": ("CULVRT", "underbelly", 3, 6, -1, None, None),
    "N08": ("STEAM", "underbelly", 6, 5, -1, None, None),
    "N09": ("COOP", "rooftop", 1, 1, 2, "tiko", "KID_DASHCAM"),
    "N10": ("SCAFF", "rooftop", 3, 0, 2, None, "RF_SNIFFER"),
    "N11": ("RELAY", "rooftop", 6, 0, 2, None, None),
    "N12": ("OUTFAL", "underbelly", 8, 6, -1, None, None),
    "N13": ("OVRPAS", "spine", 9, 2, 1, None, None),
    "N14": ("PIER 9", "spine", 10, 4, 0, "sable", None),
}

# (a, b, direction a->b, minutes, extras). Every edge is two-way; b->a uses the opposite direction.
LINKS = [
    ("N01", "N02", "E", 4, {}),
    ("N02", "N03", "UP", 5, {}),
    ("N03", "N04", "E", 5, {"requires_flag": "skybridge_override"}),
    ("N04", "N05", "E", 5, {"hazard_tag": "trip_laser"}),
    ("N05", "N13", "E", 4, {}),
    ("N13", "N14", "E", 3, {}),
    ("N02", "N06", "S", 6, {}),
    ("N06", "N07", "E", 8, {}),
    ("N07", "N08", "E", 10, {}),
    ("N08", "N12", "E", 10, {"hazard_tag": "steam_purge"}),
    ("N12", "N14", "UP", 8, {}),
    ("N07", "N12", "S", 6, {"hidden_unless_mod": "THERMAL_STRIP"}),
    ("N02", "N09", "N", 6, {}),
    ("N09", "N10", "UP", 7, {}),
    (
        "N10",
        "N11",
        "E",
        7,
        {"requires_flag": "rooftop_hatch_code", "bypass_mod": "RF_SNIFFER", "hazard_tag": "drone_sweep"},
    ),
    ("N11", "N13", "S", 7, {}),
    ("N03", "N09", "W", 4, {}),
    ("N06", "N09", "UP", 5, {}),
    ("N08", "N11", "UP", 6, {}),
]

HAZARDS = (
    HazardSpec(
        tag="trip_laser",
        name="Trip laser",
        period=3,
        live_phases=(1,),
        rf_visible=True,
        cue_live="laser live",
        cue_clear="laser clear",
    ),
    HazardSpec(
        tag="drone_sweep",
        name="Drone sweep",
        period=4,
        live_phases=(0, 1),
        rf_visible=True,
        cue_live="sweep live",
        cue_clear="sweep clear",
    ),
    HazardSpec(
        tag="steam_purge",
        name="Steam purge",
        period=3,
        live_phases=(0,),
        audible=True,
        cue_live="valves screaming",
        cue_clear="valves ticking, venting done",
    ),
)

PATROLS = (
    Patrol(
        id="guard",
        name="Skybridge Guard",
        kind="guard",
        waypoints=("N03", "N04", "N04", "N05", "N05", "N04"),
        rf_emitting=False,
        acoustic_signature="heavy cyber-boot cadence",
    ),
    Patrol(
        id="drone",
        name="Sweep Drone",
        kind="drone",
        waypoints=("N10", "N10", "N11", "N11", "N13", "N11"),
        thermal_warm=False,
        acoustic_signature="rotor whine",
    ),
    Patrol(
        id="repo",
        name="Repo Enforcer",
        kind="repo",
        waypoints=("N13", "N13", "N11", "N10", "N09", "N02", "N02", "N06", "N02", "N09", "N10", "N11"),
        acoustic_signature="servo limp, keys on a ring",
    ),
)


def make_nodes() -> tuple[Node, ...]:
    edges: dict[str, list[Edge]] = {node_id: [] for node_id in NODES}
    for i, (a, b, direction, minutes, extras) in enumerate(LINKS):
        way = Direction(direction)
        locked = "SEALED" if "requires_flag" in extras else None
        for side, src, dst, d in (("a", a, b, way), ("b", b, a, way.opposite)):
            edges[src].append(
                Edge(
                    exit_id=f"x{i:02d}{side}",
                    to_node=dst,
                    direction=d,
                    travel_minutes=minutes,
                    locked_reason=locked,
                    acoustic_cue=f"cue for exit {i:02d}{side}",
                    **extras,
                )
            )
    return tuple(
        Node(
            id=node_id,
            name=f"Place {label}",
            map_label=label,
            route=RouteTag(route),
            grid_x=x,
            grid_y=y,
            elevation=elevation,
            ambient_sound=f"ambient {label}",
            contact_present=contact,
            pickup_mod=mod,
            edges=tuple(edges[node_id]),
        )
        for node_id, (label, route, x, y, elevation, contact, mod) in NODES.items()
    )


def make_world_data() -> WorldData:
    return WorldData(
        revision="fixture-1",
        start_node="N01",
        destination_node="N14",
        nodes=make_nodes(),
        hazards=HAZARDS,
        patrols=PATROLS,
    )


def make_world(**changes) -> GroundTruthState:
    """Turn-0 ground truth; pass any GroundTruthState field to override it."""
    fields = {
        "nodes": make_nodes(),
        "hazards": HAZARDS,
        "patrols": PATROLS,
        "patrol_history": (PatrolSnapshot(turn=0, positions=tuple((p.id, p.current_node) for p in PATROLS)),),
        **changes,
    }
    return GroundTruthState(**fields)


def make_snapshot(*, world: dict | None = None, **changes) -> EngineSnapshot:
    fields = {
        "scenario_revision": "fixture-1",
        "run_id": "run-fixture",
        "world": make_world(**(world or {})),
        "lease": LeaseState(),
        **changes,
    }
    return EngineSnapshot(**fields)
