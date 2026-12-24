import re
from itertools import combinations

import pytest
from factories import PATROLS, make_world

from on_loan.contracts import (
    BILLING_BANNER,
    FEED_DELAY,
    FEED_WARMUP,
    NO_TEXT,
    REDACTED,
    UNMAPPED,
    HardwareMod,
    LeaseState,
    OpticsTier,
    PatrolSnapshot,
    ViewportMode,
)
from on_loan.implants import LeaseManager, perceive, viewport_mode

NONE, THERMAL, RF, DASH = HardwareMod
T0, T1, T2, T3 = OpticsTier


def bounced(minute: int = 9) -> LeaseState:
    lease = LeaseManager.record_move(LeaseState(), 4)
    return LeaseManager.record_move(lease, minute)


# --- lease ---


def test_second_move_bounces_and_later_moves_change_nothing():
    first = LeaseManager.record_move(LeaseState(), 4)
    assert (first.grace_moves_remaining, first.bounce_minute, first.tier) == (1, None, T3)
    second = LeaseManager.record_move(first, 9)
    assert (second.grace_moves_remaining, second.bounce_minute, second.tier) == (0, 9, T2)
    assert LeaseManager.record_move(second, 15) == second


@pytest.mark.parametrize("minute,tier", [(8, T3), (9, T2), (20, T2), (21, T1), (32, T1), (33, T0)])
def test_base_decay(minute, tier):
    lease = LeaseState() if minute < 9 else bounced()
    assert LeaseManager.tier_at(lease, minute) == tier
    assert LeaseManager.refresh(lease, minute).tier == tier


def test_renewal_lights_ten_minutes_over_the_decay():
    lease = LeaseManager.renew(bounced(), 10)
    assert (lease.renewal_expires_at, lease.renewals_purchased, lease.tier) == (20, 1, T3)
    assert LeaseManager.tier_at(lease, 19) == T3
    assert LeaseManager.tier_at(lease, 20) == T2
    late = LeaseManager.renew(bounced(), 30)
    assert LeaseManager.tier_at(late, 39) == T3
    assert LeaseManager.tier_at(late, 40) == T0


def test_stacked_renewals_extend_from_existing_expiry():
    lease = LeaseManager.renew(LeaseManager.renew(bounced(), 10), 11)
    assert (lease.renewal_expires_at, lease.renewals_purchased) == (30, 2)


def test_bypass_is_fifteen_minutes_once():
    lease = LeaseManager.kestrel_bypass(bounced(), 40)
    assert (lease.kestrel_bypass_expires_at, lease.kestrel_bypass_used, lease.tier) == (55, True, T3)
    assert LeaseManager.tier_at(lease, 54) == T3
    assert LeaseManager.tier_at(lease, 55) == T0
    assert LeaseManager.kestrel_bypass(lease, 60) == lease


def test_vexcorp_never_decays():
    lease = LeaseManager.vexcorp_unlock(LeaseManager.refresh(bounced(), 40))
    assert lease.tier == T3
    assert LeaseManager.tier_at(lease, 9999) == T3


def test_renew_blocked_reasons():
    assert LeaseManager.renew_blocked_reason(LeaseState(), 110)
    assert LeaseManager.renew_blocked_reason(LeaseManager.vexcorp_unlock(bounced()), 110)
    assert LeaseManager.renew_blocked_reason(bounced(), 39)
    assert LeaseManager.renew_blocked_reason(bounced(), 40) is None


def test_blind_start():
    assert LeaseManager.initial() == LeaseState()
    lease = LeaseManager.initial(start_blind=True)
    assert (lease.grace_moves_remaining, lease.bounce_minute, lease.tier) == (0, -24, T0)
    assert LeaseManager.tier_at(lease, 0) == T0
    assert LeaseManager.renew_blocked_reason(lease, 110) is None


def test_view_status_and_countdown():
    def view(lease, minute, credits=110):
        v = LeaseManager.view(lease, minute, credits)
        return v.status, v.minutes_to_change

    assert view(LeaseState(), 0) == ("FULL LEASE", None)
    assert view(bounced(), 10) == ("THROTTLED", 11)
    assert view(bounced(), 22) == ("DELINQUENT", 11)
    assert view(bounced(), 33) == ("REPO BLACKOUT", None)
    assert view(LeaseManager.renew(bounced(), 10), 12) == ("FULL LEASE (TOP-UP)", 8)
    assert view(LeaseManager.kestrel_bypass(bounced(), 40), 41) == ("FULL LEASE (BYPASS)", 14)
    assert view(LeaseManager.vexcorp_unlock(bounced()), 40) == ("FULL LEASE (VEXCORP)", None)
    # A top-up that lapses underneath a longer bypass changes nothing.
    both = LeaseManager.kestrel_bypass(LeaseManager.renew(bounced(), 40), 40)
    assert view(both, 41) == ("FULL LEASE (BYPASS)", 14)
    v = LeaseManager.view(LeaseManager.renew(bounced(), 10), 12, 10)
    assert (v.can_renew, v.renewals_purchased) == (False, 1)
    assert v.renew_blocked_reason


# --- perception ---


def see(tier=T3, mod=NONE, prose="Room.", **changes):
    return perceive(make_world(**changes), LeaseState(tier=tier), mod, prose)


def by_label(frame):
    """Nodes by map label, looked up through grid position so redacted frames still resolve."""
    keys = {f"c{n.grid_x}r{n.grid_y}": n.map_label for n in make_world().nodes}
    return {keys[n.key]: n for n in frame.nodes}


def linked(frame):
    keys = {f"c{n.grid_x}r{n.grid_y}": n.map_label for n in make_world().nodes}
    return {frozenset((keys[x.a_key], keys[x.b_key])): x.kind for x in frame.links}


def history(*turns):
    """turns: (turn, guard, drone, repo)."""
    return tuple(
        PatrolSnapshot(turn=t, positions=(("guard", g), ("drone", d), ("repo", r))) for t, g, d, r in turns
    )


def atrium(tier, mod, **changes):
    """Standing at N04: guard 1 hop west, repo 2 hops east, drone 3 hops away."""
    past = history((0, "N04", "N11", "N02"), (1, "N04", "N13", "N02"), (2, "N03", "N10", "N13"))
    return see(tier, mod, current_node_id="N04", turn=2, patrol_history=past, **changes)


ALL = {
    "KIOSK", "CONCRS", "GATE", "ATRIUM", "CHKPT", "CLINIC", "CULVRT",
    "STEAM", "COOP", "SCAFF", "RELAY", "OUTFAL", "OVRPAS", "PIER 9",
}  # fmt: skip
NEAR = {"GATE", "ATRIUM", "CHKPT"}
TWO = NEAR | {"CONCRS", "COOP", "OVRPAS"}
EVERY_LINK = 18  # 19 authored minus the hidden vent


@pytest.mark.parametrize("mod", list(HardwareMod))
@pytest.mark.parametrize("tier", list(OpticsTier))
def test_matrix(tier, mod):
    # one live phase, landing on the next turn
    live = tuple(
        h.model_copy(update={"live_phases": (0,)}) if h.tag == "trip_laser" else h
        for h in make_world().hazards
    )
    frame = atrium(tier, mod, hazards=live)
    row = mod if mod != NONE else tier
    table = {
        # mode, label, visible, links, exit label, minutes, {node: marker}, hint, title
        T3: ("normal", None, ALL, EVERY_LINK, "Place CHKPT", "5m",
             {"GATE": "GUARD", "SCAFF": "DRONE", "OVRPAS": "REPO"}, "laser live", "Place ATRIUM"),
        T2: ("monochrome", REDACTED, ALL, EVERY_LINK, REDACTED, "5m",
             {"GATE": "GUARD"}, REDACTED, REDACTED),
        T1: ("monochrome", REDACTED, NEAR, 2, REDACTED, "??m", {"GATE": "GUARD"}, REDACTED, REDACTED),
        T0: ("blackout", None, set(), 0, UNMAPPED, "??m", {}, None, "NO SIGNAL"),
        THERMAL: ("thermal", NO_TEXT, TWO, 7, NO_TEXT, "??m",
                  {"GATE": "HEAT", "OVRPAS": "HEAT"}, None, NO_TEXT),
        RF: ("rf", NO_TEXT, {"ATRIUM"}, 0, NO_TEXT, "??m",
             {"SCAFF": "RF", "OVRPAS": "RF"}, "laser live // 1 turn to clear", NO_TEXT),
        DASH: ("dashcam_lag", None, ALL, EVERY_LINK, "Place CHKPT", "5m",
               {"ATRIUM": "LAG:-2T", "RELAY": "LAG:-2T", "CONCRS": "LAG:-2T"},
               "Trip laser (timing stale)", "Place ATRIUM"),
    }  # fmt: skip
    mode, label, visible, links, exit_label, minutes, markers, hint, title = table[row]
    assert frame.viewport_mode == viewport_mode(tier, mod) == ViewportMode(mode)
    assert (frame.optics_tier, frame.active_mod) == (tier, mod)
    nodes = by_label(frame)
    assert set(nodes) == (set() if row == T0 else ALL)
    assert {k for k, n in nodes.items() if n.visible_geometry} == visible
    for name, node in nodes.items():
        assert node.display_label == ((label or name) if name in visible else "")
        assert node.is_current == (name == "ATRIUM")
        assert node.is_destination == (name == "PIER 9")
    assert {k: n.patrol_marker for k, n in nodes.items() if n.patrol_marker} == markers
    headings = {k: n.patrol_heading for k, n in nodes.items() if n.patrol_heading}
    assert headings == ({"GATE": "E", "SCAFF": "HOLD", "OVRPAS": "HOLD"} if row == T3 else {})
    assert len(frame.links) == links
    east, west = frame.exits
    assert (east.slot, east.direction, west.slot, west.direction) == (1, "E", 2, "W")
    assert east.label == exit_label
    assert east.travel_minutes_display == minutes
    assert east.hazard_hint == hint
    assert west.hazard_hint is None
    assert (east.locked_reason, west.locked_reason) == (None, "SEALED")
    assert east.acoustic_cue and west.acoustic_cue
    assert frame.current_room_title == title
    assert frame.current_room_description == "Room."
    assert bool(frame.occlusions) == (row == T1)
    assert (frame.lease_warning is None) == (tier == T3 or mod != NONE)  # it describes your own eyes
    assert frame.status_watermark == {DASH: FEED_DELAY, T1: None}.get(row)
    assert frame.audio_cues == atrium(T3, NONE).audio_cues


def test_link_kinds():
    full = linked(see(T3, current_node_id="N04"))
    assert full[frozenset(("GATE", "ATRIUM"))] == "locked"
    assert full[frozenset(("ATRIUM", "CHKPT"))] == "hazard"
    assert full[frozenset(("RELAY", "SCAFF"))] == "locked"  # a shut gate outranks its hazard
    assert full[frozenset(("KIOSK", "CONCRS"))] == "open"
    opened = linked(see(T3, unlocked_flags=frozenset({"skybridge_override"})))
    assert opened[frozenset(("GATE", "ATRIUM"))] == "open"
    for tier in (T2, T1):
        assert set(linked(see(tier, current_node_id="N04")).values()) == {"open"}
    thermal = linked(see(T0, THERMAL))  # at the kiosk the vent is far away but still drawn
    assert thermal[frozenset(("CULVRT", "OUTFAL"))] == "vent"
    assert frozenset(("RELAY", "SCAFF")) not in thermal


def test_gate_opens_with_flag_or_bypass_mod():
    for mod, flags, reason in [
        (NONE, (), "SEALED"),
        (RF, (), None),
        (NONE, ("rooftop_hatch_code",), None),
    ]:
        frame = see(T0, mod, current_node_id="N10", unlocked_flags=frozenset(flags))
        assert next(e for e in frame.exits if e.direction == "E").locked_reason == reason


def test_dashcam_lags_exactly_two_turns_and_warms_up():
    route = ("N03", "N04", "N05", "N13", "N14", "N12")
    past = history(*((t, node, "N10", "N10") for t, node in enumerate(route)))
    keys = {n.id: f"c{n.grid_x}r{n.grid_y}" for n in make_world().nodes}
    for turn in range(len(route)):
        frame = see(T0, DASH, turn=turn, patrol_history=past[: turn + 1])
        marked = {n.key: n.patrol_marker for n in frame.nodes if n.patrol_marker}
        assert all(n.patrol_heading is None for n in frame.nodes)
        if turn < 2:
            assert (frame.status_watermark, marked) == (FEED_WARMUP, {})
        else:
            assert frame.status_watermark == FEED_DELAY
            assert marked == {keys[route[turn - 2]]: "LAG:-2T", keys["N10"]: "LAG:-2T"}


def test_shared_node_joins_markers_with_first_heading():
    patrols = tuple(p.model_copy(update={"waypoints": (w, n)}) for p, w, n in zip(
        PATROLS, ("N02", "N02", "N13"), ("N09", "N01", "N13"), strict=True))  # fmt: skip
    node = by_label(see(patrols=patrols))["CONCRS"]
    assert (node.patrol_marker, node.patrol_heading) == ("GUARD+DRONE", "N")


@pytest.mark.parametrize("tier", list(OpticsTier))
@pytest.mark.parametrize("mod", [NONE, RF, DASH])
def test_vent_hidden_without_thermal(tier, mod):
    for here in ("N07", "N12"):
        frame = see(tier, mod, current_node_id=here)
        assert not any(e.is_hidden_shortcut for e in frame.exits)
        assert "vent" not in {x.kind for x in frame.links}
        assert frozenset(("CULVRT", "OUTFAL")) not in linked(frame)


@pytest.mark.parametrize("tier", list(OpticsTier))
def test_vent_shown_with_thermal(tier):
    for here, direction in (("N07", "S"), ("N12", "N")):
        frame = see(tier, THERMAL, current_node_id=here)
        (vent,) = [e for e in frame.exits if e.is_hidden_shortcut]
        assert vent.direction == direction
        assert linked(frame)[frozenset(("CULVRT", "OUTFAL"))] == "vent"


@pytest.mark.parametrize("here,suffix", [("N07", "11a"), ("N12", "11b")])
@pytest.mark.parametrize("mod", [NONE, RF, DASH])
@pytest.mark.parametrize("tier", list(OpticsTier))
def test_hidden_exit_leaves_no_trace(tier, mod, here, suffix):
    frame = see(tier, mod, current_node_id=here, last_active_listen_turn=0)
    blob = frame.model_dump_json()
    assert f"x{suffix}" not in blob
    assert f"cue for exit {suffix}" not in blob
    assert [e.slot for e in frame.exits] == list(range(1, len(frame.exits) + 1))
    assert len(frame.exits) == 2


def test_hidden_vent_does_not_shorten_hops():
    lurker = (PATROLS[0].model_copy(update={"waypoints": ("N12",)}),)
    for tier in OpticsTier:
        quiet = see(tier, current_node_id="N07", patrols=lurker)
        assert not [c for c in quiet.audio_cues if c.kind == "patrol"]
        (cue,) = [
            c
            for c in see(tier, current_node_id="N07", patrols=lurker, last_active_listen_turn=0).audio_cues
            if c.kind == "patrol"
        ]
        assert (cue.direction, cue.distance_hops) == ("E", 2)  # via the steam manifold
    (cue,) = [
        c for c in see(T3, THERMAL, current_node_id="N07", patrols=lurker).audio_cues if c.kind == "patrol"
    ]
    assert (cue.direction, cue.distance_hops) == ("S", 1)
    # N12 is 1 hop through the vent but 2 without it, so tier 2 sight must not reach it.
    assert by_label(see(T2, current_node_id="N07", patrols=lurker))["OUTFAL"].patrol_marker is None


@pytest.mark.parametrize("mod", list(HardwareMod))
@pytest.mark.parametrize("tier", list(OpticsTier))
def test_no_node_ids_in_frame(tier, mod):
    for node in make_world().nodes:
        frame = see(tier, mod, current_node_id=node.id, last_active_listen_turn=0)
        assert not re.search(r"N(0[1-9]|1[0-4])", frame.model_dump_json())


def test_blackout_exits_stay_usable():
    frame = see(T0, current_node_id="N02")
    assert [(e.slot, e.direction) for e in frame.exits] == [(1, "N"), (2, "S"), (3, "W"), (4, "UP")]
    assert all(e.acoustic_cue and e.exit_id and e.label == UNMAPPED for e in frame.exits)
    cues = [c for c in frame.audio_cues if c.kind == "exit"]
    assert [(c.direction, c.text) for c in cues] == [(e.direction, e.acoustic_cue) for e in frame.exits]


def cues(frame, kind):
    return [(c.direction, c.distance_hops, c.text, c.urgent) for c in frame.audio_cues if c.kind == kind]


def test_ambient_and_contact_cues():
    frame = see(T0, current_node_id="N06")
    assert cues(frame, "ambient") == [("HERE", 0, "ambient CLINIC", False)]
    assert len(cues(frame, "contact")) == 1
    assert cues(see(current_node_id="N02"), "contact") == []
    assert cues(frame, "parcel") == []


def test_listen_reveals_two_hops_heading_and_parcel_until_the_turn_advances():
    quiet = atrium(T0, NONE)
    boots, keys = PATROLS[0].acoustic_signature, PATROLS[2].acoustic_signature
    assert cues(quiet, "patrol") == [("W", 1, boots, True)]
    heard = atrium(T0, NONE, last_active_listen_turn=2)
    assert heard.listening
    assert cues(heard, "patrol") == [
        ("W", 1, f"{boots}, coming to you", True),
        ("E", 2, f"{keys}, holding", False),
    ]
    ((direction, hops, text, _),) = cues(heard, "parcel")
    assert (direction, hops) == ("HERE", 0)
    assert "1.1 Hz" in text
    stale = atrium(T0, NONE, last_active_listen_turn=1)
    assert not stale.listening
    assert stale.audio_cues == quiet.audio_cues


def test_listen_heading_in_words_and_patrol_here():
    walker = (PATROLS[0].model_copy(update={"waypoints": ("N02", "N09")}),)
    ((direction, hops, text, urgent),) = cues(
        see(current_node_id="N02", patrols=walker, last_active_listen_turn=0), "patrol"
    )
    assert (direction, hops, urgent) == ("HERE", 0, True)
    assert text.endswith(", moving N")


def test_hazard_cues_audible_always_others_only_listening():
    assert cues(see(current_node_id="N08"), "hazard") == [("E", 1, "valves ticking, venting done", False)]
    assert cues(see(current_node_id="N08", turn=2), "hazard") == [("E", 1, "valves screaming", False)]
    assert cues(see(current_node_id="N04"), "hazard") == []
    assert cues(see(current_node_id="N04", last_active_listen_turn=0), "hazard") == [
        ("E", 1, "laser live", False)
    ]


def test_rf_hint_clear_now_and_ignores_non_rf_hazards():
    assert see(mod=RF, current_node_id="N04", turn=1).exits[0].hazard_hint == "laser clear // clear now"
    assert see(mod=RF, current_node_id="N08").exits[0].hazard_hint is None


def test_special_tag_only_for_current_node_under_matching_mod():
    nodes = tuple(
        n.model_copy(
            update={"thermal_signature": f"warm {n.map_label}", "rf_signature": f"ping {n.map_label}"}
        )
        for n in make_world().nodes
    )
    for mod, tag in [(THERMAL, "warm KIOSK"), (RF, "ping KIOSK"), (NONE, None), (DASH, None)]:
        frame = see(mod=mod, nodes=nodes)
        assert [n.special_tag for n in frame.nodes if n.special_tag] == ([tag] if tag else [])


def test_clock_and_minutes_never_negative():
    assert (see().clock_str, see().minutes_remaining) == ("02:30", 90)
    over = see(elapsed_minutes=97)
    assert (over.clock_str, over.minutes_remaining) == ("04:00", 0)


def test_occlusions_are_deterministic_disjoint_and_spare_the_player():
    nodes = make_world().nodes
    counts = set()
    for seed in range(200):
        node = nodes[seed % len(nodes)]
        args = {"seed": seed, "turn": seed % 7, "current_node_id": node.id}
        rects = see(T1, **args).occlusions
        assert rects == see(T1, **args).occlusions
        counts.add(len(rects))
        # the node's whole cell, which contains both x/10 and (x+.5)/11 style placements
        cell = (node.grid_x / 11, node.grid_y / 7, (node.grid_x + 1) / 11, (node.grid_y + 1) / 7)
        boxes = [(r.x_pct, r.y_pct, r.x_pct + r.w_pct, r.y_pct + r.h_pct) for r in rects]
        for r, box in zip(rects, boxes, strict=True):
            assert r.banner_text == BILLING_BANNER
            assert r.w_pct > 0 and r.h_pct > 0
            assert 0 <= box[0] < box[2] <= 1 and 0 <= box[1] < box[3] <= 1
            assert not _overlap(box, cell)
        assert not any(_overlap(a, b) for a, b in combinations(boxes, 2))
    assert counts == {2, 3}
    assert see(T1, seed=1).occlusions != see(T1, seed=2).occlusions
    assert see(T1, turn=1).occlusions != see(T1, turn=2).occlusions


def _overlap(a, b):
    return a[0] < b[2] and b[0] < a[2] and a[1] < b[3] and b[1] < a[3]


def test_two_identical_blips_on_one_node_read_as_one():
    waypoints = {"waypoints": ("N03",)}
    patrols = tuple(p.model_copy(update=waypoints) for p in make_world().patrols if p.thermal_warm)
    frame = perceive(
        make_world(current_node_id="N02", patrols=patrols), LeaseState(), HardwareMod.THERMAL_STRIP, "x"
    )
    assert [n.patrol_marker for n in frame.nodes if n.patrol_marker] == ["HEAT"]


def test_thermal_map_does_not_show_locks_or_hazards():
    for here in ("N03", "N08"):
        frame = perceive(make_world(current_node_id=here), LeaseState(), HardwareMod.THERMAL_STRIP, "x")
        assert {link.kind for link in frame.links} <= {"open", "vent"}
