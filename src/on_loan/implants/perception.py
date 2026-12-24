from __future__ import annotations

import random

from on_loan.contracts import (
    BILLING_BANNER,
    FEED_DELAY,
    FEED_WARMUP,
    NO_TEXT,
    REDACTED,
    UNMAPPED,
    AudioCue,
    Direction,
    Edge,
    GroundTruthState,
    HardwareMod,
    LeaseState,
    Node,
    OcclusionRect,
    OpticsTier,
    PerceivedExit,
    PerceivedFrame,
    PerceivedLink,
    PerceivedNode,
    ViewportMode,
    clock_str,
)

_SLOT_ORDER = tuple(Direction(d) for d in ("N", "E", "S", "W", "UP", "DOWN"))

_MOD_MODES = {
    HardwareMod.THERMAL_STRIP: ViewportMode.THERMAL,
    HardwareMod.RF_SNIFFER: ViewportMode.RF,
    HardwareMod.KID_DASHCAM: ViewportMode.DASHCAM,
}

_WARNINGS = {
    OpticsTier.THROTTLED: "Lease throttled: signage is locked.",
    OpticsTier.DELINQUENT: "Lease delinquent: sight is closing in.",
    OpticsTier.REPO_BLACKOUT: "Repo blackout: navigate by ear.",
}


def viewport_mode(tier: OpticsTier, active_mod: HardwareMod) -> ViewportMode:
    if active_mod in _MOD_MODES:
        return _MOD_MODES[active_mod]
    if tier == OpticsTier.FULL_LEASE:
        return ViewportMode.NORMAL
    if tier == OpticsTier.REPO_BLACKOUT:
        return ViewportMode.BLACKOUT
    return ViewportMode.MONOCHROME


def _key(node: Node) -> str:
    return f"c{node.grid_x}r{node.grid_y}"


def _edges(world: GroundTruthState, node_id: str, mod: HardwareMod) -> list[Edge]:
    """The only way perception reads the graph, so hidden paths cannot leak into anything."""
    shown = (e for e in world.node(node_id).edges if e.hidden_unless_mod in (None, mod.value))
    return sorted(shown, key=lambda e: _SLOT_ORDER.index(e.direction))


def _reach(world: GroundTruthState, mod: HardwareMod) -> dict[str, tuple[int, str]]:
    """node id -> (hops from the player, direction of the first step there)."""
    reach = {world.current_node_id: (0, "HERE")}
    queue = [world.current_node_id]
    for here in queue:
        hops, first = reach[here]
        for edge in _edges(world, here, mod):
            if edge.to_node not in reach:
                reach[edge.to_node] = (hops + 1, first if hops else edge.direction.value)
                queue.append(edge.to_node)
    return reach


def _heading(world: GroundTruthState, here: str, there: str, mod: HardwareMod) -> str | None:
    if here == there:
        return "HOLD"
    return next((e.direction.value for e in _edges(world, here, mod) if e.to_node == there), None)


def _gate_open(world: GroundTruthState, edge: Edge, mod: HardwareMod) -> bool:
    return (
        edge.requires_flag is None
        or edge.requires_flag in world.unlocked_flags
        or edge.bypass_mod == mod.value
    )


def _next_cue(world: GroundTruthState, tag: str) -> str:
    hazard = world.hazard(tag)
    return hazard.cue_live if hazard.is_live(world.turn + 1) else hazard.cue_clear


def _patrol_markers(
    world: GroundTruthState,
    tier: OpticsTier,
    mod: HardwareMod,
    reach: dict[str, tuple[int, str]],
) -> dict[str, tuple[str, str | None]]:
    """node id -> (marker, heading)."""
    found: list[tuple[str, str, str | None]] = []
    if mod == HardwareMod.KID_DASHCAM:
        for snapshot in world.patrol_history:
            if snapshot.turn == world.turn - 2:
                found = [(node_id, "LAG:-2T", None) for _, node_id in snapshot.positions]
    else:
        for patrol in world.patrols:
            here = patrol.current_node
            hops = reach[here][0]
            heading = None
            if mod == HardwareMod.THERMAL_STRIP:
                marker, seen = "HEAT", patrol.thermal_warm and hops <= 2
            elif mod == HardwareMod.RF_SNIFFER:
                marker, seen = "RF", patrol.rf_emitting
            elif tier == OpticsTier.FULL_LEASE:
                marker, seen = patrol.kind.upper(), True
                heading = _heading(world, here, patrol.next_node, mod)
            else:
                marker, seen = patrol.kind.upper(), tier != OpticsTier.REPO_BLACKOUT and hops <= 1
            if seen:
                found.append((here, marker, heading))

    markers: dict[str, tuple[str, str | None]] = {}
    for node_id, marker, heading in found:
        if node_id in markers:
            first, heading = markers[node_id]
            marker = first if marker in first.split("+") else f"{first}+{marker}"
        markers[node_id] = (marker, heading)
    return markers


def _audio(world: GroundTruthState, mod: HardwareMod, reach: dict[str, tuple[int, str]]) -> list[AudioCue]:
    """Takes no tier: the earware is not leased."""
    node = world.current_node
    listening = world.listening
    edges = _edges(world, node.id, mod)
    cues = [
        AudioCue(kind="exit", direction=e.direction.value, distance_hops=1, text=e.acoustic_cue)
        for e in edges
    ]
    if node.contact_present:
        cues.append(
            AudioCue(kind="contact", direction="HERE", distance_hops=0, text="someone breathing close by")
        )
    cues.append(AudioCue(kind="ambient", direction="HERE", distance_hops=0, text=node.ambient_sound))
    for patrol in world.patrols:
        hops, direction = reach[patrol.current_node]
        if hops > (2 if listening else 1):
            continue
        coming = patrol.next_node == node.id
        text = patrol.acoustic_signature
        if listening:
            heading = _heading(world, patrol.current_node, patrol.next_node, mod)
            if coming:
                text += ", coming to you"
            elif heading == "HOLD":
                text += ", holding"
            elif heading:
                text += f", moving {heading}"
        cues.append(
            AudioCue(
                kind="patrol",
                direction=direction,
                distance_hops=hops,
                text=text,
                urgent=coming or hops <= 1,
            )
        )
    for edge in edges:
        if edge.hazard_tag and (listening or world.hazard(edge.hazard_tag).audible):
            cues.append(
                AudioCue(
                    kind="hazard",
                    direction=edge.direction.value,
                    distance_hops=1,
                    text=_next_cue(world, edge.hazard_tag),
                )
            )
    if listening:
        cues.append(
            AudioCue(kind="parcel", direction="HERE", distance_hops=0, text="1.1 Hz pump inside the parcel")
        )
    return cues


def _occlusions(world: GroundTruthState) -> tuple[OcclusionRect, ...]:
    """2-3 billing popups, one per map column so they cannot overlap. Units are whole percent."""
    rng = random.Random(f"{world.seed}:{world.turn}")
    node = world.current_node
    # The player's whole cell on the 11 x 7 grid stays clear.
    left, right = node.grid_x * 100 / 11, (node.grid_x + 1) * 100 / 11
    top, bottom = node.grid_y * 100 / 7, (node.grid_y + 1) * 100 / 7
    rects = []
    for column in rng.sample(range(3), rng.randint(2, 3)):
        while True:
            w, h = rng.randint(22, 32), rng.randint(16, 28)
            x, y = column * 33 + rng.randint(0, 33 - w), rng.randint(0, 99 - h)
            if not (x < right and left < x + w and y < bottom and top < y + h):
                break
        rects.append(
            OcclusionRect(
                x_pct=x / 100, y_pct=y / 100, w_pct=w / 100, h_pct=h / 100, banner_text=BILLING_BANNER
            )
        )
    return tuple(rects)


def perceive(
    world: GroundTruthState,
    lease: LeaseState,
    active_mod: HardwareMod,
    room_prose: str,
) -> PerceivedFrame:
    """Pure and deterministic: the only path from ground truth to anything the player sees."""
    tier, mod = lease.tier, active_mod
    mode = viewport_mode(tier, mod)
    here = world.current_node
    reach = _reach(world, mod)
    full = mode in (ViewportMode.NORMAL, ViewportMode.DASHCAM)
    throttled = mode == ViewportMode.MONOCHROME
    machine = mode in (ViewportMode.THERMAL, ViewportMode.RF)
    blackout = mode == ViewportMode.BLACKOUT

    # How far geometry resolves, in hops; None means the whole map.
    sight = {ViewportMode.THERMAL: 2, ViewportMode.RF: 0}.get(mode)
    if throttled and tier == OpticsTier.DELINQUENT:
        sight = 1
    visible = {n.id for n in world.nodes if sight is None or reach[n.id][0] <= sight}

    markers = {} if blackout else _patrol_markers(world, tier, mod, reach)
    signature = {
        ViewportMode.THERMAL: here.thermal_signature,
        ViewportMode.RF: here.rf_signature,
    }.get(mode)
    nodes = []
    for node in () if blackout else world.nodes:
        shown = node.id in visible
        # RF strips walls but still picks up emitters anywhere.
        marker, heading = (
            markers.get(node.id, (None, None)) if shown or mode == ViewportMode.RF else (None, None)
        )
        label = REDACTED if throttled else NO_TEXT if machine else node.map_label
        nodes.append(
            PerceivedNode(
                key=_key(node),
                grid_x=node.grid_x,
                grid_y=node.grid_y,
                display_label=label if shown else "",
                is_current=node.id == here.id,
                is_destination=node.id == world.destination_node_id,
                visible_geometry=shown,
                patrol_marker=marker,
                patrol_heading=heading,
                special_tag=signature if node.id == here.id else None,
            )
        )

    links = []
    drawn: set[frozenset[str]] = set()
    for node in () if blackout or mode == ViewportMode.RF else world.nodes:
        for edge in _edges(world, node.id, mod):
            pair = frozenset((node.id, edge.to_node))
            vent = edge.hidden_unless_mod is not None
            # Tier 1 and thermal draw only between resolved nodes; the warm vent always shows.
            if pair in drawn or not (vent or pair <= visible):
                continue
            drawn.add(pair)
            if vent:
                kind = "vent"
            elif throttled or machine:
                kind = "open"
            elif not _gate_open(world, edge, mod):
                kind = "locked"
            else:
                kind = "hazard" if edge.hazard_tag else "open"
            links.append(PerceivedLink(a_key=_key(node), b_key=_key(world.node(edge.to_node)), kind=kind))

    exits = []
    for slot, edge in enumerate(_edges(world, here.id, mod), 1):
        hint = None
        if edge.hazard_tag:
            hazard = world.hazard(edge.hazard_tag)
            if mode == ViewportMode.NORMAL:
                hint = _next_cue(world, hazard.tag)
            elif mode == ViewportMode.DASHCAM:
                hint = f"{hazard.name} (timing stale)"
            elif throttled:
                hint = REDACTED
            elif mode == ViewportMode.RF and hazard.rf_visible:
                wait = hazard.turns_until_clear(world.turn + 1)
                timing = f"{wait} turn{'s' * (wait > 1)} to clear" if wait else "clear now"
                hint = f"{_next_cue(world, hazard.tag)} // {timing}"
        if full:
            label = world.node(edge.to_node).name
        else:
            label = REDACTED if throttled else UNMAPPED if blackout else NO_TEXT
        timed = full or (throttled and tier == OpticsTier.THROTTLED)
        exits.append(
            PerceivedExit(
                slot=slot,
                direction=edge.direction.value,
                exit_id=edge.exit_id,
                label=label,
                travel_minutes_display=f"{edge.travel_minutes}m" if timed else "??m",
                acoustic_cue=edge.acoustic_cue,
                locked_reason=None if _gate_open(world, edge, mod) else edge.locked_reason,
                hazard_hint=hint,
                is_hidden_shortcut=edge.hidden_unless_mod is not None,
            )
        )

    watermark = None
    if mode == ViewportMode.DASHCAM:
        warm = any(s.turn == world.turn - 2 for s in world.patrol_history)
        watermark = FEED_DELAY if warm else FEED_WARMUP

    if full:
        title = here.name
    else:
        title = REDACTED if throttled else "NO SIGNAL" if blackout else NO_TEXT

    return PerceivedFrame(
        clock_str=clock_str(min(world.elapsed_minutes, world.cutoff_minutes)),
        minutes_remaining=max(0, world.cutoff_minutes - world.elapsed_minutes),
        optics_tier=tier,
        active_mod=mod,
        viewport_mode=mode,
        status_watermark=watermark,
        current_room_title=title,
        current_room_description=room_prose,
        nodes=tuple(nodes),
        links=tuple(links),
        exits=tuple(exits),
        occlusions=_occlusions(world) if throttled and tier == OpticsTier.DELINQUENT else (),
        audio_cues=tuple(_audio(world, mod, reach)),
        listening=world.listening,
        lease_warning=_WARNINGS.get(tier) if mod == HardwareMod.NONE else None,
    )
