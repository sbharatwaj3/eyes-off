import importlib

import pytest
from factories import LINKS, NODES, make_snapshot, make_world
from pydantic import ValidationError

from on_loan.contracts import (
    COMMAND_ADAPTER,
    Direction,
    EndingId,
    EngineSnapshot,
    HazardSpec,
    LedgerStats,
    MoveCommand,
    clock_str,
)


def test_clock_runs_from_0230_to_0400():
    assert [clock_str(m) for m in (0, 45, 90)] == ["02:30", "03:15", "04:00"]


def test_commands_round_trip_through_the_discriminated_union():
    command = COMMAND_ADAPTER.validate_python({"kind": "move", "exit_id": "x01a"})
    assert command == MoveCommand(exit_id="x01a")
    assert COMMAND_ADAPTER.validate_json(COMMAND_ADAPTER.dump_json(command)) == command


@pytest.mark.parametrize("raw", [{"kind": "teleport"}, {"kind": "move"}, {"kind": "wait", "minutes": 0}])
def test_malformed_commands_are_rejected(raw):
    with pytest.raises(ValidationError):
        COMMAND_ADAPTER.validate_python(raw)


def test_snapshot_survives_json_exactly():
    snapshot = make_snapshot(clues=frozenset({"parcel_warm"}))
    assert EngineSnapshot.model_validate_json(snapshot.model_dump_json()) == snapshot


def test_state_is_deeply_immutable():
    snapshot = make_snapshot()
    with pytest.raises(ValidationError):
        snapshot.world.credits = 5
    hash(snapshot)  # raises if any nested value is a list or dict


def test_hazard_timing():
    hazard = HazardSpec(tag="t", name="t", period=4, live_phases=(0, 1), cue_live="l", cue_clear="c")
    assert [hazard.is_live(t) for t in range(5)] == [True, True, False, False, True]
    assert [hazard.turns_until_clear(t) for t in range(4)] == [2, 1, 0, 0]


@pytest.mark.parametrize("phases", [(0, 1, 2), (3,)])
def test_hazard_must_clear_and_fit_its_period(phases):
    with pytest.raises(ValidationError):
        HazardSpec(tag="t", name="t", period=3, live_phases=phases, cue_live="l", cue_clear="c")


def test_fixture_topology_is_sound():
    world = make_world()
    assert len(world.nodes) == 14 == len({(n.grid_x, n.grid_y) for n in world.nodes})
    for node in world.nodes:
        directions = [e.direction for e in node.edges]
        assert len(directions) == len(set(directions)), f"{node.id} reuses a direction"
        for edge in node.edges:
            back = next(e for e in world.node(edge.to_node).edges if e.to_node == node.id)
            assert back.direction is edge.direction.opposite
            assert edge.to_node not in edge.exit_id
    assert len(LINKS) == 19 and len(NODES) == 14
    assert Direction.UP.opposite is Direction.DOWN


def test_endings_line_counts_all_six():
    assert LedgerStats(discovered=(EndingId.GHOST_COURIER,)).endings_line == "1/6 Endings Discovered"


@pytest.mark.parametrize("name", ["world", "implants", "narrative", "tui", "app"])
def test_module_shells_import(name):
    importlib.import_module(f"on_loan.{name}")
