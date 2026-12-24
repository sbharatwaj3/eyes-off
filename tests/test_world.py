import random
import re
from importlib import resources

import pytest
import yaml
from factories import HAZARDS, make_world_data

from on_loan.contracts import HardwareMod, PatrolSnapshot
from on_loan.world import WorldLoadError, WorldSimulation, load_world, parse_world

PACKAGED = resources.files("on_loan.data").joinpath("sector9.yaml")


def player_text(data):
    for node in data.nodes:
        yield from (node.name, node.map_label, node.ambient_sound, node.thermal_signature, node.rf_signature)
        for edge in node.edges:
            yield from (edge.acoustic_cue, edge.locked_reason)
    for hazard in data.hazards:
        yield from (hazard.name, hazard.cue_live, hazard.cue_clear)
    for patrol in data.patrols:
        yield from (patrol.name, patrol.acoustic_signature)


def topology(data):
    nodes = {}
    for node in data.nodes:
        fields = node.model_dump(
            exclude={"name", "ambient_sound", "thermal_signature", "rf_signature", "edges"}
        )
        fields["edges"] = {
            e.direction: {
                **e.model_dump(exclude={"exit_id", "acoustic_cue", "locked_reason", "direction"}),
                "gated": e.locked_reason is not None,
            }
            for e in node.edges
        }
        nodes[node.id] = fields
    hazards = [h.model_dump(exclude={"cue_live", "cue_clear"}) for h in data.hazards]
    return data.start_node, data.destination_node, nodes, hazards, data.patrols


def test_packaged_world_matches_the_frozen_topology():
    data = load_world()
    assert data.revision == "sector9-1"
    assert topology(data) == topology(make_world_data())
    for node in data.nodes:
        assert node.thermal_signature and node.rf_signature
        assert not any(n in e.exit_id.upper() for e in node.edges for n in (node.id, e.to_node))


def test_loads_from_any_working_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert len(load_world().nodes) == 14


def test_acoustic_cues_are_distinct():
    cues = [e.acoustic_cue for n in load_world().nodes for e in n.edges]
    assert len(cues) == len(set(cues)) == 38
    assert all(0 < len(c) < 60 for c in cues)
    assert not [c for c in cues if re.search(r"\b(north|south|east|west)", c, re.I)]


def test_no_player_facing_text_contains_a_node_id():
    assert not [t for t in player_text(load_world()) if t and re.search(r"\bN\d\d\b", t)]


def node_of(raw, node_id):
    return next(n for n in raw["nodes"] if n["id"] == node_id)


def edge_of(raw, node_id, to_node):
    return next(e for e in node_of(raw, node_id)["edges"] if e["to_node"] == to_node)


def island(raw):
    for a, b in (("N13", "N14"), ("N12", "N14")):
        for src, dst in ((a, b), (b, a)):
            node_of(raw, src)["edges"].remove(edge_of(raw, src, dst))


BAD = {
    "unknown field": (lambda r: node_of(r, "N01").update(smell="ozone"), "smell"),
    "empty waypoints": (lambda r: r["patrols"][0].update(waypoints=[]), "waypoints"),
    "route tag": (lambda r: node_of(r, "N01").update(route="sewer"), "sewer"),
    "missing node": (lambda r: edge_of(r, "N01", "N02").update(to_node="N99"), "N99"),
    "no return edge": (lambda r: node_of(r, "N02")["edges"].remove(edge_of(r, "N02", "N01")), "N01"),
    "return direction": (lambda r: edge_of(r, "N02", "N01").update(direction="DOWN"), "opposite"),
    "grid clash": (lambda r: node_of(r, "N02").update(grid_x=0), "N02"),
    "direction clash": (lambda r: edge_of(r, "N02", "N06").update(direction="N"), "N02"),
    "exit id clash": (
        lambda r: edge_of(r, "N02", "N06").update(exit_id=edge_of(r, "N01", "N02")["exit_id"]),
        "duplicate exit id",
    ),
    "patrol jump": (lambda r: r["patrols"][0].update(waypoints=["N03", "N05"]), "guard"),
    "patrol off map": (lambda r: r["patrols"][0].update(waypoints=["N42"]), "N42"),
    "hazard tag": (lambda r: edge_of(r, "N01", "N02").update(hazard_tag="acid_rain"), "acid_rain"),
    "unreachable": (island, "N14"),
    "duplicate node": (lambda r: r["nodes"].append(node_of(r, "N01")), "N01"),
    "bad start": (lambda r: r.update(start_node="N77"), "N77"),
}


@pytest.mark.parametrize("mutate, name", BAD.values(), ids=BAD)
def test_bad_scenarios_name_the_problem(mutate, name):
    raw = yaml.safe_load(PACKAGED.read_text(encoding="utf-8"))
    mutate(raw)
    with pytest.raises(WorldLoadError, match=name):
        parse_world(yaml.safe_dump(raw))


@pytest.mark.parametrize(
    "text, name",
    [
        ("- just\n- a list", "mapping"),
        ("revision: !!python/object:os.system {}", "python/object"),
        ("a: [", "YAML"),
    ],
)
def test_unsafe_or_shapeless_yaml_is_refused(text, name):
    with pytest.raises(WorldLoadError, match=name):
        parse_world(text)


# --- simulation -------------------------------------------------------------

SIM = WorldSimulation(load_world())


def real_edge(node_id, to_node):
    return next(e for n in SIM.data.nodes if n.id == node_id for e in n.edges if e.to_node == to_node)


def state_at(node_id, patrols=(), **changes):
    """Real map, only the patrols under test (each a list of waypoints)."""
    guard = SIM.data.patrols[0]
    return SIM.initial_state(0).model_copy(
        update={
            "current_node_id": node_id,
            "patrols": tuple(
                guard.model_copy(update={"id": f"p{i}", "waypoints": tuple(w), "waypoint_index": 0})
                for i, w in enumerate(patrols)
            ),
            "hazards": HAZARDS,
            **changes,
        }
    )


def test_initial_state_is_seeded():
    assert SIM.initial_state(7) == SIM.initial_state(7)
    states = [SIM.initial_state(s) for s in range(20)]
    assert len({tuple(p.waypoint_index for p in s.patrols) for s in states}) > 1
    assert len({tuple(h.live_phases for h in s.hazards) for s in states}) > 1
    for s in states:
        assert s.turn == 0 and s.current_node_id == "N01" and s.route_history == ("N01",)
        assert all(p.current_node != s.start_node_id for p in s.patrols)
        assert s.patrol_history == (
            PatrolSnapshot(turn=0, positions=tuple((p.id, p.current_node) for p in s.patrols)),
        )
        assert all(h.live_phases == tuple(sorted(h.live_phases)) for h in s.hazards)


def test_seed_draws_patrols_then_hazards_in_authored_order():
    rng = random.Random(3)
    offsets = [rng.randrange(len(p.waypoints)) for p in SIM.data.patrols]
    phases = [
        tuple(sorted((x + o) % h.period for x in h.live_phases))
        for h in SIM.data.hazards
        for o in [rng.randrange(h.period)]
    ]
    state = SIM.initial_state(3)
    assert [p.waypoint_index for p in state.patrols] == offsets
    assert [h.live_phases for h in state.hazards] == phases


def test_locked_gate_opens_with_the_flag():
    gate = real_edge("N03", "N04")
    refused = SIM.check_move(state_at("N03"), gate.exit_id, HardwareMod.NONE)
    assert refused.edge is None and refused.error == gate.locked_reason
    flagged = state_at("N03", unlocked_flags=frozenset({"skybridge_override"}))
    assert SIM.check_move(flagged, gate.exit_id, HardwareMod.NONE).edge == gate


def test_rf_sniffer_opens_the_hatch():
    hatch = real_edge("N10", "N11")
    assert SIM.check_move(state_at("N10"), hatch.exit_id, HardwareMod.NONE).error == hatch.locked_reason
    assert SIM.check_move(state_at("N10"), hatch.exit_id, HardwareMod.RF_SNIFFER).edge == hatch


def test_hidden_exit_is_indistinguishable_from_nonsense():
    vent = real_edge("N07", "N12")
    state = state_at("N07")
    hidden = SIM.check_move(state, vent.exit_id, HardwareMod.NONE)
    assert hidden.edge is None and hidden.error
    assert hidden == SIM.check_move(state, "zzzz", HardwareMod.NONE)
    # an exit that belongs to some other room is just as unknown
    assert hidden == SIM.check_move(state, real_edge("N01", "N02").exit_id, HardwareMod.NONE)
    assert SIM.check_move(state, vent.exit_id, HardwareMod.THERMAL_STRIP).edge == vent


def test_advance_moves_the_player_and_the_world():
    state = state_at("N01", patrols=[("N09", "N10")])
    step = SIM.advance(state, 4, real_edge("N01", "N02"))
    s = step.state
    assert step.moved and not step.intercepted
    assert (s.current_node_id, s.last_safe_node_id, s.route_history) == ("N02", "N01", ("N01", "N02"))
    assert (s.elapsed_minutes, s.turn, s.patrols[0].current_node) == (4, 1, "N10")
    assert [(e.kind, e.turn) for e in step.events] == [("move", 1)]


def test_a_successful_wait_is_silent():
    step = SIM.advance(state_at("N02"), 2)
    assert not step.moved and not step.intercepted and not step.events
    assert (step.state.current_node_id, step.state.elapsed_minutes, step.state.turn) == ("N02", 2, 1)
    assert step.state.route_history == ("N01",)


@pytest.mark.parametrize(
    "setup, culprit",
    [({"patrols": [("N09", "N03")]}, "Skybridge Guard"), ({"hazard": "trip_laser"}, "Trip laser")],
    ids=["patrol", "hazard"],
)
def test_first_intercept_throws_you_back(setup, culprit):
    if "hazard" in setup:
        # turn 0 -> 1, and the laser is live on phase 1
        state, crossing = state_at("N04"), real_edge("N04", "N05")
    else:
        state, crossing = state_at("N02", patrols=setup["patrols"]), real_edge("N02", "N03")
    step = SIM.advance(state, crossing.travel_minutes, crossing)
    s = step.state
    assert step.intercepted and not step.moved
    assert (s.intercept_strikes, s.current_node_id, s.turn) == (1, state.current_node_id, 1)
    assert s.elapsed_minutes == crossing.travel_minutes + 5
    assert s.route_history == state.route_history and s.last_safe_node_id == state.last_safe_node_id
    assert [p.waypoint_index for p in s.patrols] == [1] * len(s.patrols)
    assert [e.kind for e in step.events] == ["intercept"] and culprit in step.events[0].text


def test_stationary_intercept_retreats_to_the_last_safe_node():
    state = state_at("N03", patrols=[("N04", "N03")], last_safe_node_id="N02")
    step = SIM.advance(state, 2)
    assert step.intercepted
    assert (step.state.current_node_id, step.state.elapsed_minutes) == ("N02", 7)


def test_second_strike_ends_where_you_stand():
    state = state_at("N02", patrols=[("N09", "N03")], intercept_strikes=1)
    step = SIM.advance(state, 5, real_edge("N02", "N03"))
    assert step.intercepted and not step.moved
    assert (step.state.intercept_strikes, step.state.current_node_id) == (2, "N03")
    assert step.state.elapsed_minutes == 5


def test_only_the_post_step_position_catches_you():
    leaving = state_at("N02", patrols=[("N03", "N04")])
    assert SIM.advance(leaving, 5, real_edge("N02", "N03")).moved
    arriving = state_at("N02", patrols=[("N04", "N03")])
    assert SIM.advance(arriving, 5, real_edge("N02", "N03")).intercepted


def test_patrol_history_keeps_the_last_five_turns():
    state = SIM.initial_state(1).model_copy(
        update={"patrols": state_at("N01", patrols=[("N09", "N10")]).patrols}
    )
    for _ in range(7):
        state = SIM.advance(state, 2).state
    assert [h.turn for h in state.patrol_history] == [3, 4, 5, 6, 7]
    assert state.patrol_history[-1].positions == (("p0", "N10"),)
