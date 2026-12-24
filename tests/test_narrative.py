import json
import re
import sqlite3
from contextlib import closing
from importlib.resources import files

import pytest
import yaml
from factories import LINKS, NODES, make_snapshot

from on_loan.contracts import (
    CommEffect,
    CommRejection,
    ContactId,
    Direction,
    EndingId,
    FavorRecord,
    GameHostError,
    HardwareMod,
    LeaseState,
    LedgerStats,
    OpticsTier,
    ParcelState,
    RunSummary,
    StoryTrigger,
    ViewportMode,
)
from on_loan.narrative import NarrativeEngine, RunLedger, delivery_choices, evaluate_ending
from on_loan.narrative.comms import parse_dialogues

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


def undecodable(path):
    a_used_ledger(path)
    path.write_bytes(path.read_bytes().replace(b"tableon_loan_runs", b"tableon_loan\xa9runs"))


def newer_schema(path):
    RunLedger(path)
    execute(path, "UPDATE on_loan_meta SET schema_version = 2", "ALTER TABLE on_loan_runs ADD COLUMN extra")


def versionless(path):
    execute(path, "CREATE TABLE on_loan_runs (something_else)")


@pytest.mark.parametrize(
    "make_bad",
    [text_file, one_byte, truncated, scribbled, undecodable, newer_schema, versionless],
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


def test_nonsense_in_a_readable_ledger_is_reported(path):
    RunLedger(path).complete_run(make_summary())
    execute(path, "UPDATE on_loan_runs SET elapsed_minutes = 'soon'")
    with pytest.raises(GameHostError):
        RunLedger(path).stats()


def test_every_operation_releases_the_file(path):
    ledger = RunLedger(path)
    ledger.save_checkpoint(make_snapshot())
    ledger.has_checkpoint()
    ledger.load_checkpoint("fixture-1")
    ledger.complete_run(make_summary())
    ledger.stats()
    ledger.reset()
    path.unlink()  # Windows refuses this while a handle is open


# --- comms -----------------------------------------------------------------------------------------

NARRATIVE_YAML = files("on_loan.data").joinpath("dialogues.yaml").read_text(encoding="utf-8")
CLUE = frozenset({"parcel_warm"})
TRADED = frozenset({"clue_traded"})
OFFER = frozenset({"fence_offer"})
OPEN = {"parcel": CRACKED}
PAID, FAVOR, FREE = "30₵", "1 Owed Favor", "FREE"


@pytest.fixture(scope="module")
def engine():
    return NarrativeEngine()


def at(node, **world):
    return {"world": {"current_node_id": node, **world}}


def find(engine, snapshot, option_id):
    """(contact, option) as listed, or None when the option is hidden."""
    listed = [(v.contact, o) for v in engine.contacts(snapshot) for o in v.options if o.id == option_id]
    assert len(listed) <= 1
    return listed[0] if listed else None


KESTREL_CLUE = {**at("N06"), "clues": CLUE}

# id: (contact, cost, snapshot that satisfies every need, the CommEffect fields it sets)
OPTIONS = {
    "vex_transmit": ("vexcorp", FREE, {**at("N02", **OPEN), "lease": BOUNCED}, {"transmit_manifest": True}),
    "vex_extract": ("vexcorp", FREE, at("N05", parcel=SENT), {"extract": True}),
    "marrow_override_pay": ("marrow", PAID, {}, {"grant_flags": {"skybridge_override"}}),
    "marrow_override_favor": ("marrow", FAVOR, {}, {"grant_flags": {"skybridge_override"}}),
    "marrow_sniffer_pay": ("marrow", PAID, at("N03"), {"grant_mod": HardwareMod.RF_SNIFFER}),
    "marrow_sniffer_favor": ("marrow", FAVOR, at("N10"), {"grant_mod": HardwareMod.RF_SNIFFER}),
    "kestrel_thermal_favor": ("kestrel", FAVOR, at("N06"), {"grant_mod": HardwareMod.THERMAL_STRIP}),
    "kestrel_thermal_clue": (
        "kestrel",
        FREE,
        KESTREL_CLUE,
        {"grant_mod": HardwareMod.THERMAL_STRIP, "grant_flags": TRADED},
    ),
    "kestrel_bypass_favor": ("kestrel", FAVOR, {**at("N06"), "lease": BOUNCED}, {"kestrel_bypass": True}),
    "kestrel_bypass_clue": (
        "kestrel",
        FREE,
        {**KESTREL_CLUE, "lease": BOUNCED},
        {"kestrel_bypass": True, "grant_flags": TRADED},
    ),
    "tiko_hatch": ("tiko", FREE, at("N09"), {"grant_flags": {"rooftop_hatch_code"}}),
    "tiko_dashcam": ("tiko", FAVOR, at("N09"), {"grant_mod": HardwareMod.KID_DASHCAM}),
    "tiko_offer": ("tiko", FREE, at("N02", **OPEN), {"grant_flags": OFFER}),
    "tiko_fence": ("tiko", FREE, at("N11", unlocked_flags=OFFER, **OPEN), {"fence": True}),
    "marrow_directions": ("marrow", FREE, at("N04"), {}),
    "kestrel_directions": ("kestrel", FREE, at("N08"), {}),
    "tiko_directions": ("tiko", FREE, at("N10"), {}),
    "sable_terms": ("sable", FREE, {}, {}),
}


@pytest.mark.parametrize("option_id", OPTIONS)
def test_option_is_offered_and_has_exactly_its_effect(engine, option_id):
    contact, cost, changes, effect = OPTIONS[option_id]
    snapshot = make_snapshot(**changes)
    snapshot = snapshot.model_copy(
        update={"world": snapshot.world.model_copy(update={"turn": 7, "elapsed_minutes": 45})}
    )
    listed_under, option = find(engine, snapshot, option_id)
    assert listed_under == contact
    assert (option.available, option.unavailable_reason, option.cost_summary) == (True, None, cost)

    result = engine.resolve(snapshot, ContactId(contact), option_id)
    assert isinstance(result, CommEffect)
    assert result.replies
    assert all((m.turn, m.clock_str) == (7, "03:15") and m.text for m in result.replies)
    if cost == FREE:
        assert result.record is None
    else:
        assert result.record.contact == contact
        assert result.record.description
        assert result.record.cost_credits == (30 if cost == PAID else 0)
        assert result.record.is_owed_favor is (cost == FAVOR)
    expected = CommEffect(
        replies=result.replies,
        record=result.record,
        credits_spent=30 if cost == PAID else 0,
        **{key: frozenset(value) if key == "grant_flags" else value for key, value in effect.items()},
    )
    assert result == expected


def test_every_option_in_the_brief_and_no_other_exists():
    assert set(yaml.safe_load(NARRATIVE_YAML)["options"]) == set(OPTIONS)


BROKE = {"credits": 29}
GATE_OPEN = {"unlocked_flags": frozenset({"skybridge_override"})}
UNLOCKED = LeaseState(bounce_minute=9, vexcorp_unlocked=True)
BYPASSED = LeaseState(bounce_minute=9, kestrel_bypass_used=True)


def owning(mod):
    return {"owned_mods": ("NONE", mod)}


@pytest.mark.parametrize(
    ("option_id", "changes", "reason"),
    [
        ("vex_transmit", {"lease": BOUNCED}, "seal"),
        ("vex_transmit", {"lease": BOUNCED, "world": {"parcel": SENT}}, "already"),
        ("vex_transmit", {"lease": BOUNCED, "world": {"parcel": FENCED}}, "sold"),
        ("vex_extract", at("N05", parcel=CRACKED), "[Tt]ransmit"),
        ("vex_extract", at("N04", parcel=SENT), "Corporate Checkpoint"),
        ("marrow_override_pay", {"world": GATE_OPEN}, "already"),
        ("marrow_override_favor", {"world": GATE_OPEN}, "already"),
        ("marrow_override_pay", {"world": BROKE}, "29₵"),
        ("marrow_sniffer_pay", at("N03", **BROKE), "29₵"),
        ("marrow_sniffer_pay", at("N02"), "Skybridge Gate"),
        ("marrow_sniffer_favor", at("N09"), "Neon Scaffolding"),
        ("marrow_sniffer_pay", at("N03", **owning("RF_SNIFFER")), "already"),
        ("marrow_sniffer_favor", at("N10", **owning("RF_SNIFFER")), "already"),
        ("kestrel_thermal_favor", at("N02"), "clinic"),
        ("kestrel_thermal_favor", at("N06", **owning("THERMAL_STRIP")), "already"),
        ("kestrel_thermal_clue", {**at("N02"), "clues": CLUE}, "clinic"),
        ("kestrel_thermal_clue", {**at("N06", unlocked_flags=TRADED), "clues": CLUE}, "already"),
        ("kestrel_thermal_clue", {**at("N06", **owning("THERMAL_STRIP")), "clues": CLUE}, "already"),
        ("kestrel_bypass_favor", {**at("N02"), "lease": BOUNCED}, "clinic"),
        ("kestrel_bypass_favor", at("N06"), "lease"),
        ("kestrel_bypass_favor", {**at("N06"), "lease": BYPASSED}, "once"),
        ("kestrel_bypass_favor", {**at("N06"), "lease": UNLOCKED}, "VexCorp"),
        ("kestrel_bypass_clue", KESTREL_CLUE, "lease"),
        ("kestrel_bypass_clue", {**KESTREL_CLUE, "lease": BYPASSED}, "once"),
        ("kestrel_bypass_clue", {**KESTREL_CLUE, "lease": UNLOCKED}, "VexCorp"),
        (
            "kestrel_bypass_clue",
            {**at("N06", unlocked_flags=TRADED), "clues": CLUE, "lease": BOUNCED},
            "already",
        ),
        ("tiko_hatch", at("N02"), "coop"),
        ("tiko_hatch", at("N09", unlocked_flags=frozenset({"rooftop_hatch_code"})), "already"),
        ("tiko_dashcam", at("N02"), "coop"),
        ("tiko_dashcam", at("N09", **owning("KID_DASHCAM")), "already"),
        ("tiko_offer", {"world": {"parcel": SENT}}, "VexCorp"),
        ("tiko_offer", at("N02", unlocked_flags=OFFER, **OPEN), "already"),
        ("tiko_fence", at("N11", **OPEN), "Ask Tiko"),
        ("tiko_fence", at("N11", unlocked_flags=OFFER, parcel=SENT), "VexCorp"),
        ("tiko_fence", at("N10", unlocked_flags=OFFER, **OPEN), "Relay Dish Array"),
        ("marrow_directions", at("N09"), "patch"),
        ("kestrel_directions", at("N10"), "patch"),
        ("tiko_directions", at("N07"), "patch"),
        ("sable_terms", {"world": {"parcel": CRACKED}}, "seal"),
    ],
)
def test_unmet_need_is_listed_with_a_reason_and_refused(engine, option_id, changes, reason):
    snapshot = make_snapshot(**changes)
    contact, option = find(engine, snapshot, option_id)
    assert not option.available
    assert re.search(reason, option.unavailable_reason), option.unavailable_reason
    assert engine.resolve(snapshot, contact, option_id) == CommRejection(reason=option.unavailable_reason)


@pytest.mark.parametrize(
    ("option_id", "changes"),
    [
        ("vex_transmit", {}),
        ("vex_transmit", {"world": OPEN}),
        ("vex_extract", at("N05")),
        ("tiko_offer", {}),
        ("tiko_fence", at("N11")),
        ("kestrel_thermal_clue", at("N06")),
        ("kestrel_bypass_clue", {**at("N06"), "lease": BOUNCED}),
    ],
)
def test_spoiling_option_is_hidden_and_refused_without_naming_it(engine, option_id, changes):
    snapshot = make_snapshot(**changes)
    assert find(engine, snapshot, option_id) is None
    contact = ContactId(OPTIONS[option_id][0])
    assert engine.resolve(snapshot, contact, option_id) == engine.resolve(snapshot, contact, "no_such_option")


def test_blind_start_can_transmit_before_any_move(engine):
    blind = LeaseState(tier=OpticsTier.REPO_BLACKOUT, grace_moves_remaining=0, bounce_minute=-24)
    snapshot = make_snapshot(start_blind=True, lease=blind, world=OPEN)
    assert isinstance(engine.resolve(snapshot, ContactId.VEXCORP, "vex_transmit"), CommEffect)


def test_option_must_be_asked_of_its_own_contact(engine):
    result = engine.resolve(make_snapshot(), ContactId.SABLE, "marrow_override_pay")
    assert isinstance(result, CommRejection)
    assert isinstance(engine.resolve(make_snapshot(), ContactId.MARROW, "nonsense"), CommRejection)


def test_exactly_thirty_credits_is_enough(engine):
    snapshot = make_snapshot(world={"credits": 30})
    assert isinstance(engine.resolve(snapshot, ContactId.MARROW, "marrow_override_pay"), CommEffect)


@pytest.mark.parametrize(("node", "contact"), [(n, row[5]) for n, row in NODES.items() if row[5]])
def test_contact_reads_differently_in_person(engine, node, contact):
    def subtitles(node_id):
        return {v.contact: v.subtitle for v in engine.contacts(make_snapshot(**at(node_id)))}

    here, away = subtitles(node), subtitles("N01")
    assert list(here) == list(ContactId)
    assert {c for c in ContactId if here[c] != away[c]} == {contact}


# --- directions ------------------------------------------------------------------------------------

ROUTES = {
    "marrow": ["N01", "N02", "N03", "N04", "N05", "N13", "N14"],
    "kestrel": ["N01", "N02", "N06", "N07", "N08", "N12", "N14"],
    "tiko": ["N01", "N02", "N09", "N10", "N11", "N13", "N14"],
}
WORDS = {"N": "north", "S": "south", "E": "east", "W": "west", "UP": "up", "DOWN": "down"}
HAZARD_WORDS = {"trip_laser": "laser", "drone_sweep": "sweep", "steam_purge": "purge"}
GATE_WORDS = {"skybridge_override": "override", "rooftop_hatch_code": "code"}


def leg(src, dst):
    for a, b, direction, minutes, extras in LINKS:
        if "hidden_unless_mod" in extras:
            continue
        if (a, b) == (src, dst):
            return WORDS[direction], minutes, extras
        if (b, a) == (src, dst):
            return WORDS[Direction(direction).opposite.value], minutes, extras
    raise AssertionError(f"no open edge {src} -> {dst}")


LEGS = [(c, a, *leg(a, b)) for c, r in ROUTES.items() for a, b in zip(r, r[1:], strict=False)]


@pytest.mark.parametrize(("contact", "node", "direction", "minutes", "extras"), LEGS)
def test_directions_name_the_one_right_way_and_what_is_on_it(
    engine, contact, node, direction, minutes, extras
):
    effect = engine.resolve(make_snapshot(**at(node)), ContactId(contact), f"{contact}_directions")
    text = " ".join(m.text for m in effect.replies).lower()
    assert set(re.findall(r"\b(north|south|east|west|up|down)\b", text)) == {direction}
    numbers = {3: "three", 4: "four", 5: "five", 6: "six", 7: "seven", 8: "eight", 10: "ten"}
    assert f"{numbers[minutes]} minutes" in text
    assert re.search(r"\b(hear|listen|follow|buzzes)\b", text), "says what it sounds like"
    if "hazard_tag" in extras:
        assert HAZARD_WORDS[extras["hazard_tag"]] in text
    if "requires_flag" in extras:
        assert GATE_WORDS[extras["requires_flag"]] in text


@pytest.mark.parametrize("contact", ROUTES)
def test_directions_cover_the_patch_and_nothing_else(engine, contact):
    for node in NODES:
        _, option = find(engine, make_snapshot(**at(node)), f"{contact}_directions")
        assert option.available is (node in ROUTES[contact][:-1]), node


# --- prose and parcel ------------------------------------------------------------------------------


def sentences(text):
    return len(re.findall(r"[.!?](?=\s|$)", text))


VARIANTS = (ViewportMode.NORMAL, ViewportMode.BLACKOUT, ViewportMode.THERMAL, ViewportMode.RF)


@pytest.mark.parametrize("node", NODES)
def test_every_room_has_four_variants_that_never_name_the_place(engine, node):
    texts = [engine.room_prose(node, mode) for mode in VARIANTS]
    assert len(set(texts)) == 4
    for text in texts:
        assert 2 <= sentences(text) <= 4, text
        assert not re.search(
            r"kiosk|concourse|skybridge|atrium|catwalk|checkpoint|clinic|culvert|manifold|coop|scaffold"
            r"|relay|\bdish|outfall|overpass|pier\b|locker|kestrel|tiko|marrow|sable",
            text.lower(),
        ), text
    for mode in (ViewportMode.MONOCHROME, ViewportMode.DASHCAM):
        assert engine.room_prose(node, mode) == engine.room_prose(node, ViewportMode.NORMAL)


BLIND = LeaseState(tier=OpticsTier.REPO_BLACKOUT, bounce_minute=9)
LISTENING = {"turn": 3, "last_active_listen_turn": 3}


@pytest.mark.parametrize("parcel", [SEALED, CRACKED])
def test_parcel_readings_and_their_priority(engine, parcel):
    def read(mod=HardwareMod.NONE, lease=BOUNCED, **world):
        snapshot = make_snapshot(world={"parcel": parcel, **world}, lease=lease, active_mod=mod)
        return engine.inspect_parcel(snapshot)

    warm = read(HardwareMod.THERMAL_STRIP, BLIND, **LISTENING)
    beacon = read(HardwareMod.RF_SNIFFER, BLIND, **LISTENING)
    pulse = read(lease=BLIND, **LISTENING)
    sighted, blind = read(), read(lease=BLIND)
    assert [r.clue for r in (warm, beacon, pulse, sighted, blind)] == [
        "parcel_warm",
        "parcel_beacon",
        "parcel_pulse",
        None,
        None,
    ]
    assert "36.8" in warm.text and "1.1" in pulse.text and "VexCorp" in beacon.text
    assert len({r.text for r in (warm, beacon, pulse, sighted, blind)}) == 5
    assert read(HardwareMod.KID_DASHCAM, BLIND) == sighted
    assert read(HardwareMod.KID_DASHCAM, **LISTENING) == pulse


def test_only_opening_the_parcel_states_what_is_inside(engine):
    for name, reading in engine.dialogues.parcel.items():
        assert not re.search(r"cortex|ocular|\beyes?\b", reading.sealed.lower()), name
        assert "ocular cortex" in reading.opened.lower(), name
        assert "Rademaker" in reading.opened, name
    everything_else = strings(engine.dialogues.model_copy(update={"parcel": {}}).model_dump())
    assert not [text for text in everything_else if re.search(r"cortex|rademaker", text.lower())]


# --- story and summary -----------------------------------------------------------------------------


@pytest.mark.parametrize("trigger", StoryTrigger)
@pytest.mark.parametrize("parcel", [SEALED, CRACKED, SENT])
def test_every_beat_speaks_with_the_current_clock(engine, trigger, parcel):
    snapshot = make_snapshot(world={"turn": 4, "elapsed_minutes": 15, "parcel": parcel})
    messages = engine.story(trigger, snapshot)
    assert messages
    assert all((m.turn, m.clock_str) == (4, "02:45") and m.sender and m.text for m in messages)


def test_scripted_beats_carry_what_the_player_needs(engine):
    def beat(trigger, parcel=SEALED):
        return engine.story(trigger, make_snapshot(world={"parcel": parcel}))

    assert 1 <= len(beat(StoryTrigger.OPENING)) <= 2
    for trigger in (StoryTrigger.BOUNCE, StoryTrigger.BLIND_START):
        payment, sable, vex = beat(trigger)
        assert (payment.sender, sable.sender, vex.sender) == ("VEYLAN OPTICS", "Sable", "VEX-09")
        assert "40₵" in payment.text and "Press R" in payment.text
        assert "seal" in sable.text
        assert "Shift+P" in vex.text and "transmit" in vex.text and "comm" in vex.text
        assert "72 hours" in vex.text
    # Nobody asks for an intact seal, or offers to have it cracked, once it is already broken.
    for message in beat(StoryTrigger.BOUNCE, CRACKED):
        assert "Shift+P" not in message.text and "Keep the seal" not in message.text
    after = " ".join(m.text for m in beat(StoryTrigger.SEAL_CRACKED, CRACKED))
    assert all(word in after for word in ("Pier 9", "VEX-09", "Tiko", "manifest"))
    assert "Corporate Checkpoint" in " ".join(m.text for m in beat(StoryTrigger.TRANSMITTED, SENT))


@pytest.mark.parametrize(
    ("ending", "reward"),
    [
        (EndingId.GHOST_COURIER, 600),
        (EndingId.INDENTURED_EYES, 350),
        (EndingId.COMPANY_ASSET, 0),
        (EndingId.BLACK_MARKET_FENCE, 900),
        (EndingId.REPO_FLATLINED, 0),
        (EndingId.DEAD_DROP_MISSED, 0),
    ],
)
def test_summary_reports_the_run_in_plain_words(engine, ending, reward):
    snapshot = make_snapshot(
        world={
            "credits": 40,
            "elapsed_minutes": 52,
            "route_history": ("N01", "N02", "N01"),
            "parcel": CRACKED,
        },
        lease=LeaseState(renewals_purchased=2),
        records=favors(1),
        mods_used=("RF_SNIFFER",),
    )
    summary = engine.summarize(snapshot, ending)
    assert (summary.run_id, summary.ending) == ("run-fixture", ending)
    assert (summary.reward_credits, summary.credits_remaining) == (reward, 40 + reward)
    assert f"{reward}₵" in summary.outcome_line
    assert 3 <= sentences(summary.epilogue) <= 6
    assert (summary.elapsed_minutes, summary.final_clock) == (52, "03:22")
    assert (summary.renewals_purchased, summary.favors_owed, summary.seal_intact) == (2, 1, False)
    assert summary.mods_used == ("RF_SNIFFER",)
    assert summary.route_nodes == ("Place KIOSK", "Place CONCRS", "Place KIOSK")


# --- authored file ---------------------------------------------------------------------------------


def strings(value):
    """Every authored string, without mapping keys (those are ids, never shown)."""
    if isinstance(value, dict):
        return [text for item in value.values() for text in strings(item)]
    if isinstance(value, list | tuple):
        return [text for item in value for text in strings(item)]
    return [value] if isinstance(value, str) else []


def test_no_authored_text_leaks_a_node_id_or_the_hidden_path():
    data = yaml.safe_load(NARRATIVE_YAML)
    assert not [text for text in strings(data) if re.search(r"\bN(0\d|1[0-4])\b", text)]
    assert "vent" in data["rooms"]["N07"]["thermal"] and "vent" in data["rooms"]["N12"]["thermal"]
    for room in data["rooms"].values():
        del room["thermal"]
    assert not [text for text in strings(data) if re.search(r"\bvent|shortcut|crawl", text.lower())]


def test_reasons_leak_neither_node_ids_nor_the_hidden_path(engine):
    for node in NODES:
        for parcel in (SEALED, CRACKED, SENT):
            snapshot = make_snapshot(world={"current_node_id": node, "parcel": parcel}, clues=CLUE)
            for view in engine.contacts(snapshot):
                for option in view.options:
                    shown = f"{option.label} {option.unavailable_reason}"
                    assert not re.search(r"\bN\d\d\b|\bvent", shown), shown


def drop(*path):
    def edit(data):
        *parents, last = path
        for key in parents:
            data = data[key]
        del data[last]

    return edit


def put(value, *path):
    def edit(data):
        *parents, last = path
        for key in parents:
            data = data[key]
        data[last] = value

    return edit


@pytest.mark.parametrize(
    ("edit", "names"),
    [
        (drop("story"), "story"),
        (drop("rooms", "N08"), "N08"),
        (drop("rooms", "N08", "rf"), "N08.rf"),
        (put("text", "rooms", "N08", "smell"), "N08.smell"),
        (put(" ", "rooms", "N08", "rf"), "N08.rf"),
        (put({}, "rooms", "N99"), "N99"),
        (drop("contacts", "sable"), "sable"),
        (drop("options", "tiko_fence"), "tiko_fence"),
        (put({"label": "x", "reply": "x"}, "options", "bribe"), "bribe"),
        (drop("options", "marrow_directions", "reply", "N04"), "marrow_directions"),
        (put("same everywhere", "options", "marrow_directions", "reply"), "marrow_directions"),
        (drop("options", "tiko_dashcam", "record"), "tiko_dashcam"),
        (put([], "story", "late"), "late"),
        (drop("story", "tier_0"), "tier_0"),
        (drop("parcel", "pulse"), "pulse"),
        (put("lots", "endings", "GHOST_COURIER", "reward"), "GHOST_COURIER.reward"),
        (drop("endings", "REPO_FLATLINED"), "REPO_FLATLINED"),
    ],
)
def test_malformed_content_names_the_key(edit, names):
    data = yaml.safe_load(NARRATIVE_YAML)
    edit(data)
    with pytest.raises(ValueError, match=re.escape(names)):
        parse_dialogues(yaml.safe_dump(data, allow_unicode=True))


@pytest.mark.parametrize("text", ["", "[1, 2]", "rooms: [", "rooms: !!python/object:os.system {}"])
def test_text_that_is_not_a_dialogue_file_raises_value_error(text):
    with pytest.raises(ValueError):
        parse_dialogues(text)


def test_loads_from_any_working_directory(tmp_path, monkeypatch):
    monkeypatch.chdir(tmp_path)
    assert NarrativeEngine().contacts(make_snapshot())
