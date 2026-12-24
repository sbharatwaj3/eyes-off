import re
from importlib import resources

import pytest
import yaml
from factories import make_world_data

from on_loan.world import WorldLoadError, load_world, parse_world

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
        fields = node.model_dump(exclude={"name", "ambient_sound", "thermal_signature", "rf_signature", "edges"})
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
    [("- just\n- a list", "mapping"), ("revision: !!python/object:os.system {}", "python/object"), ("a: [", "YAML")],
)
def test_unsafe_or_shapeless_yaml_is_refused(text, name):
    with pytest.raises(WorldLoadError, match=name):
        parse_world(text)
