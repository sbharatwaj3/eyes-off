import json
import sqlite3
from contextlib import closing

import pytest
from factories import make_snapshot

from on_loan.contracts import (
    ContactId,
    EndingId,
    FavorRecord,
    GameHostError,
    LeaseState,
    LedgerStats,
    ParcelState,
    RunSummary,
    StoryTrigger,
)
from on_loan.narrative import RunLedger, delivery_choices, evaluate_ending

SEALED = ParcelState()
CRACKED = ParcelState(seal_intact=False)
SENT = ParcelState(seal_intact=False, manifest_transmitted=True)
FENCED = ParcelState(seal_intact=False, fenced=True)
EXTRACTED = ParcelState(seal_intact=False, manifest_transmitted=True, extracted=True)
BOUNCED = LeaseState(bounce_minute=9)


def favors(count):
    return tuple(
        FavorRecord(contact=ContactId.MARROW, description="a favor", is_owed_favor=True) for _ in range(count)
    )


# --- endings ---------------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("world", "changes", "expected"),
    [
        ({}, {}, None),
        ({"current_node_id": "N14"}, {}, EndingId.GHOST_COURIER),
        ({"current_node_id": "N14"}, {"records": favors(1)}, EndingId.GHOST_COURIER),
        ({"current_node_id": "N14"}, {"records": favors(2)}, EndingId.INDENTURED_EYES),
        ({"current_node_id": "N14"}, {"lease": LeaseState(renewals_purchased=1)}, EndingId.INDENTURED_EYES),
        ({"current_node_id": "N14", "parcel": SENT}, {}, EndingId.COMPANY_ASSET),
        ({"current_node_id": "N14", "parcel": CRACKED}, {}, None),
        ({"current_node_id": "N05", "parcel": SENT}, {}, None),
        ({"current_node_id": "N05", "parcel": EXTRACTED}, {}, EndingId.COMPANY_ASSET),
        ({"current_node_id": "N11", "parcel": FENCED}, {}, EndingId.BLACK_MARKET_FENCE),
        ({"intercept_strikes": 1}, {}, None),
        ({"intercept_strikes": 2}, {}, EndingId.REPO_FLATLINED),
        ({"current_node_id": "N14", "elapsed_minutes": 89}, {}, EndingId.GHOST_COURIER),
        ({"current_node_id": "N14", "elapsed_minutes": 90}, {}, EndingId.DEAD_DROP_MISSED),
        ({"parcel": FENCED, "elapsed_minutes": 90}, {}, EndingId.DEAD_DROP_MISSED),
        ({"intercept_strikes": 2, "elapsed_minutes": 95}, {}, EndingId.REPO_FLATLINED),
        ({"intercept_strikes": 2, "parcel": FENCED}, {}, EndingId.REPO_FLATLINED),
    ],
)
def test_ending_rules_and_precedence(world, changes, expected):
    assert evaluate_ending(make_snapshot(world=world, **changes)) is expected


def test_paid_credits_are_not_favors():
    paid = tuple(FavorRecord(contact=ContactId.MARROW, description="paid", cost_credits=30) for _ in range(2))
    snapshot = make_snapshot(world={"current_node_id": "N14"}, records=paid)
    assert evaluate_ending(snapshot) is EndingId.GHOST_COURIER


@pytest.mark.parametrize(
    ("world", "lease", "mentions"),
    [
        ({}, BOUNCED, [["Pier 9", "sealed"]]),
        ({"parcel": CRACKED}, BOUNCED, [["VEX-09", "comm"], ["Tiko", "buyer"]]),
        ({"parcel": CRACKED}, LeaseState(), [["VEX-09", "once Dispatch calls"], ["Tiko", "buyer"]]),
        (
            {"parcel": CRACKED, "unlocked_flags": frozenset({"fence_offer"})},
            BOUNCED,
            [["VEX-09"], ["Tiko", "Relay Dish Array"]],
        ),
        ({"parcel": SENT}, BOUNCED, [["Corporate Checkpoint"], ["Pier 9"]]),
    ],
)
def test_delivery_choices_match_the_parcel(world, lease, mentions):
    choices = delivery_choices(make_snapshot(world=world, lease=lease))
    assert len(choices) == len(mentions)
    for choice, words in zip(choices, mentions, strict=True):
        assert all(word in choice for word in words), choice


# --- ledger ----------------------------------------------------------------------------------------


def make_summary(run_id="run-fixture", ending=EndingId.GHOST_COURIER, minutes=46):
    return RunSummary(
        run_id=run_id,
        ending=ending,
        ending_title="Title",
        epilogue="Epilogue.",
        outcome_line="Outcome.",
        reward_credits=600,
        final_clock="03:16",
        elapsed_minutes=minutes,
        credits_remaining=710,
        renewals_purchased=0,
        favors_owed=0,
        seal_intact=True,
        mods_used=(),
        route_nodes=("Entry Kiosk",),
    )


def execute(path, *statements):
    with closing(sqlite3.connect(path)) as db, db:
        return [db.execute(statement).fetchall() for statement in statements]


@pytest.fixture
def path(tmp_path):
    return tmp_path / "deep" / "er" / "ledger.db"


def test_missing_ledger_is_created_with_its_folders(path):
    ledger = RunLedger(path)
    assert path.exists()
    assert ledger.stats() == LedgerStats()
    assert not ledger.has_checkpoint()


def test_finished_runs_persist_across_openings(path):
    ledger = RunLedger(path)
    ledger.complete_run(make_summary("a", EndingId.DEAD_DROP_MISSED, 90))
    ledger.complete_run(make_summary("b", EndingId.GHOST_COURIER, 52))
    ledger.complete_run(make_summary("c", EndingId.GHOST_COURIER, 46))
    ledger.complete_run(make_summary("d", EndingId.COMPANY_ASSET, 20))
    assert RunLedger(path).stats() == LedgerStats(
        total_runs=4,
        discovered=(EndingId.GHOST_COURIER, EndingId.COMPANY_ASSET, EndingId.DEAD_DROP_MISSED),
        best_ghost_minutes=46,
    )
    ((stored,), *_), *_ = execute(path, "SELECT summary_json FROM on_loan_runs WHERE run_id = 'b'")
    assert RunSummary.model_validate_json(stored) == make_summary("b", EndingId.GHOST_COURIER, 52)


def test_completing_a_run_twice_records_it_once(path):
    ledger = RunLedger(path)
    ledger.complete_run(make_summary(minutes=46))
    ledger.complete_run(make_summary(minutes=30))
    assert ledger.stats().total_runs == 1
    assert ledger.stats().best_ghost_minutes == 46


def test_checkpoint_round_trips_exactly_and_keeps_only_the_latest(path):
    ledger = RunLedger(path)
    ledger.save_checkpoint(make_snapshot(run_id="old"))
    snapshot = make_snapshot(
        world={"parcel": CRACKED, "unlocked_flags": frozenset({"fence_offer"})},
        lease=BOUNCED,
        records=favors(1),
        clues=frozenset({"parcel_warm"}),
        fired=frozenset({StoryTrigger.BOUNCE}),
    )
    ledger.save_checkpoint(snapshot)
    assert RunLedger(path).has_checkpoint()
    assert RunLedger(path).load_checkpoint("fixture-1") == snapshot


def test_completion_clears_only_its_own_checkpoint(path):
    ledger = RunLedger(path)
    ledger.save_checkpoint(make_snapshot(run_id="mine"))
    ledger.complete_run(make_summary("other"))
    assert ledger.has_checkpoint()
    ledger.complete_run(make_summary("mine"))
    assert not ledger.has_checkpoint()


def test_completion_is_all_or_nothing(path):
    ledger = RunLedger(path)
    ledger.save_checkpoint(make_snapshot(run_id="mine"))
    execute(
        path,
        "CREATE TRIGGER jam BEFORE DELETE ON on_loan_checkpoint BEGIN SELECT RAISE(ABORT, 'jammed'); END",
    )
    with pytest.raises(GameHostError, match="jammed"):
        ledger.complete_run(make_summary("mine"))
    assert ledger.stats().total_runs == 0
    execute(path, "DROP TRIGGER jam")
    ledger.complete_run(make_summary("mine"))
    assert ledger.stats().total_runs == 1
    assert not ledger.has_checkpoint()


def test_loading_without_a_checkpoint_says_so(path):
    with pytest.raises(GameHostError, match="no saved run"):
        RunLedger(path).load_checkpoint("fixture-1")


def test_checkpoint_from_another_scenario_is_refused_and_kept(path):
    ledger = RunLedger(path)
    ledger.save_checkpoint(make_snapshot())
    with pytest.raises(GameHostError, match="different version of Sector 9"):
        ledger.load_checkpoint("fixture-2")
    assert ledger.has_checkpoint()


@pytest.mark.parametrize(
    ("damage", "message"),
    [
        (lambda text: text[:-20], "damaged"),
        (lambda text: "[]", "damaged"),
        (lambda text: "{}", "damaged"),
        (lambda text: json.dumps({**json.loads(text), "lease": 3}), "damaged"),
        (lambda text: json.dumps({**json.loads(text), "checkpoint_version": 2, "new": 1}), "newer"),
    ],
)
def test_unusable_checkpoint_is_refused_and_kept(path, damage, message):
    ledger = RunLedger(path)
    ledger.save_checkpoint(make_snapshot())
    with closing(sqlite3.connect(path)) as db, db:
        (text,) = db.execute("SELECT snapshot_json FROM on_loan_checkpoint").fetchone()
        db.execute("UPDATE on_loan_checkpoint SET snapshot_json = ?", (damage(text),))
    with pytest.raises(GameHostError, match=message):
        ledger.load_checkpoint("fixture-1")
    assert ledger.has_checkpoint()


def a_used_ledger(path):
    ledger = RunLedger(path)
    for i in range(40):
        ledger.complete_run(make_summary(f"run-{i}"))
    ledger.save_checkpoint(make_snapshot())


def text_file(path):
    path.write_bytes(b"Dear diary, this is not a database.\n" * 100)


def one_byte(path):
    path.write_bytes(b"x")


def truncated(path):
    a_used_ledger(path)
    path.write_bytes(path.read_bytes()[: path.stat().st_size // 2])


def scribbled(path):
    a_used_ledger(path)
    data = bytearray(path.read_bytes())
    data[4096 : len(data) - 4096] = b"\xaa" * (len(data) - 8192)
    path.write_bytes(data)


def newer_schema(path):
    RunLedger(path)
    execute(path, "UPDATE on_loan_meta SET schema_version = 2", "ALTER TABLE on_loan_runs ADD COLUMN extra")


def versionless(path):
    execute(path, "CREATE TABLE on_loan_runs (something_else)")


@pytest.mark.parametrize(
    "make_bad",
    [text_file, one_byte, truncated, scribbled, newer_schema, versionless],
    ids=lambda f: f.__name__,
)
def test_a_store_we_do_not_understand_is_left_untouched(tmp_path, make_bad):
    path = tmp_path / "ledger.db"
    make_bad(path)
    before = path.read_bytes()
    with pytest.raises(GameHostError) as error:
        RunLedger(path)
    assert str(path) in str(error.value)
    assert path.read_bytes() == before
    assert [p.name for p in tmp_path.iterdir()] == ["ledger.db"]
    path.unlink()  # Windows refuses this while a handle is open


def test_a_store_that_goes_bad_mid_session_is_left_untouched(path):
    ledger = RunLedger(path)
    text_file(path)
    before = path.read_bytes()
    with pytest.raises(GameHostError):
        ledger.save_checkpoint(make_snapshot())
    assert path.read_bytes() == before


def test_unusable_path_is_reported(tmp_path):
    with pytest.raises(GameHostError, match="ledger"):
        RunLedger(tmp_path)
    (tmp_path / "file").write_text("x")
    with pytest.raises(GameHostError, match="ledger"):
        RunLedger(tmp_path / "file" / "ledger.db")


def test_reset_empties_our_tables_and_no_others(path):
    path.parent.mkdir(parents=True)
    execute(path, "CREATE TABLE recipes (name)", "INSERT INTO recipes VALUES ('soup')")
    ledger = RunLedger(path)
    ledger.complete_run(make_summary("a"))
    ledger.save_checkpoint(make_snapshot())
    ledger.reset()
    assert ledger.stats() == LedgerStats()
    assert not ledger.has_checkpoint()
    assert execute(path, "SELECT name FROM recipes") == [[("soup",)]]
    ledger.complete_run(make_summary("a"))
    assert RunLedger(path).stats().total_runs == 1


def test_every_operation_releases_the_file(path):
    ledger = RunLedger(path)
    ledger.save_checkpoint(make_snapshot())
    ledger.has_checkpoint()
    ledger.load_checkpoint("fixture-1")
    ledger.complete_run(make_summary())
    ledger.stats()
    ledger.reset()
    path.unlink()  # Windows refuses this while a handle is open
