import pytest
from autoplay import comm, owned, walk

from on_loan.app import LocalHost
from on_loan.contracts import (
    ActiveListenCommand,
    CommActionCommand,
    ContactId,
    CrackSealCommand,
    EndingId,
    GameHostError,
    HardwareMod,
    InspectParcelCommand,
    MoveCommand,
    OpticsTier,
    RenewOpticsCommand,
    StoryTrigger,
    SwapHardwareCommand,
    WaitCommand,
)

UNDERBELLY = ["N02", "N06", "N07", "N08", "N12", "N14"]
MARROW, KESTREL, TIKO, VEX = ContactId.MARROW, ContactId.KESTREL, ContactId.TIKO, ContactId.VEXCORP


@pytest.fixture
def host(tmp_path):
    return LocalHost(tmp_path / "ledger.db", seed=1)


@pytest.fixture
def engine(host):
    return host.new_session()


def tweak(engine, world=None, **changes):
    """Put a live engine into a specific state."""
    s = engine.snapshot
    engine.snapshot = s.model_copy(update={"world": s.world.model_copy(update=world or {}), **changes})


def quiet(engine):
    """Park every patrol far from the action so a test can isolate one rule."""
    parked = tuple(p.model_copy(update={"waypoints": ("N13",)}) for p in engine.snapshot.world.patrols)
    tweak(engine, {"patrols": parked})


def test_opening_state(engine):
    view = engine.view()
    assert (view.credits, view.strikes, view.seal_intact, view.turn) == (110, 0, True, 0)
    assert view.frame.clock_str == "02:30"
    assert view.frame.optics_tier is OpticsTier.FULL_LEASE
    assert view.messages and view.summary is None
    assert [h.mod for h in view.hardware] == [HardwareMod.NONE]


@pytest.mark.parametrize(
    ("command", "minutes"),
    [(WaitCommand(), 2), (ActiveListenCommand(), 1), (CrackSealCommand(), 1), (InspectParcelCommand(), 0)],
)
def test_action_costs(engine, command, minutes):
    before = engine.snapshot.world
    assert engine.submit(command).ok
    after = engine.snapshot.world
    assert after.elapsed_minutes - before.elapsed_minutes == minutes
    assert after.turn - before.turn == (1 if minutes else 0)


def test_paid_actions_cost_credits_and_time(engine):
    quiet(engine)
    walk(engine, ["N02"])
    start = engine.snapshot.world
    assert comm(engine, MARROW, "marrow_override_pay").ok
    world = engine.snapshot.world
    assert (start.credits - world.credits, world.elapsed_minutes - start.elapsed_minutes) == (30, 2)
    assert "skybridge_override" in world.unlocked_flags


@pytest.mark.parametrize(
    "command",
    [
        MoveCommand(exit_id="nope"),
        RenewOpticsCommand(),
        SwapHardwareCommand(mod=HardwareMod.THERMAL_STRIP),
        SwapHardwareCommand(mod=HardwareMod.NONE),
        CommActionCommand(contact=KESTREL, option_id="kestrel_thermal_favor"),
        CommActionCommand(contact=VEX, option_id="vex_transmit"),
        CommActionCommand(contact=VEX, option_id="gibberish"),
    ],
)
def test_rejected_commands_change_nothing(engine, command):
    before = engine.snapshot
    outcome = engine.submit(command)
    assert not outcome.ok and outcome.error
    assert engine.snapshot == before


def test_second_successful_move_bounces_the_lease_even_when_backtracking(engine):
    quiet(engine)
    walk(engine, ["N02"])
    assert engine.view().frame.optics_tier is OpticsTier.FULL_LEASE
    walk(engine, ["N01"])
    assert engine.view().frame.optics_tier is OpticsTier.THROTTLED
    assert engine.snapshot.lease.bounce_minute == 8
    assert StoryTrigger.BOUNCE in engine.snapshot.fired


def test_an_intercepted_move_does_not_count_toward_the_bounce(engine):
    quiet(engine)
    walk(engine, ["N02"])
    trap = tuple(p.model_copy(update={"waypoints": ("N06",)}) for p in engine.snapshot.world.patrols)
    tweak(engine, {"patrols": trap})
    edge = next(e for e in engine.snapshot.world.current_node.edges if e.to_node == "N06")
    outcome = engine.submit(MoveCommand(exit_id=edge.exit_id))
    world = engine.snapshot.world
    assert outcome.ok and world.intercept_strikes == 1 and world.current_node_id == "N02"
    assert world.elapsed_minutes == 4 + 6 + 5
    assert engine.snapshot.lease.bounce_minute is None
    assert engine.snapshot.lease.grace_moves_remaining == 1


def test_story_beats_fire_once(engine):
    quiet(engine)
    walk(engine, ["N02", "N01"])
    count = len(engine.snapshot.messages)
    engine.submit(WaitCommand())
    assert len(engine.snapshot.messages) == count


def test_renewal_charges_and_lights_exactly_ten_minutes(engine):
    quiet(engine)
    walk(engine, ["N02", "N06"])
    assert engine.submit(RenewOpticsCommand()).ok
    s = engine.snapshot
    assert (s.world.credits, s.lease.renewals_purchased, s.world.elapsed_minutes) == (70, 1, 11)
    assert s.lease.renewal_expires_at == 21
    for _ in range(4):
        engine.submit(WaitCommand())
    assert engine.view().frame.optics_tier is OpticsTier.FULL_LEASE  # minute 19
    engine.submit(WaitCommand())
    assert engine.view().frame.optics_tier is OpticsTier.THROTTLED  # minute 21


def test_listening_lasts_until_the_next_timed_action(engine):
    engine.submit(ActiveListenCommand())
    engine.submit(InspectParcelCommand())
    assert engine.view().frame.listening
    engine.submit(WaitCommand())
    assert not engine.view().frame.listening


def test_listening_to_the_parcel_buys_the_strip_without_a_favor(engine):
    quiet(engine)
    walk(engine, ["N02", "N06"])
    engine.submit(ActiveListenCommand())
    engine.submit(InspectParcelCommand())
    assert comm(engine, KESTREL, "kestrel_thermal_clue").ok
    assert HardwareMod.THERMAL_STRIP in owned(engine)
    assert engine.snapshot.favors_owed == 0


def test_blind_start_has_no_grace_and_no_second_bounce(tmp_path):
    engine = LocalHost(tmp_path / "l.db", seed=1, start_blind=True).new_session()
    quiet(engine)
    assert engine.view().frame.optics_tier is OpticsTier.REPO_BLACKOUT
    count = len(engine.snapshot.messages)
    walk(engine, ["N02", "N06"])
    assert len(engine.snapshot.messages) == count


# --- endings, all through accepted commands on the authored scenario ---


def test_ghost_courier(engine):
    outcome = walk(engine, UNDERBELLY)
    assert outcome.ending is EndingId.GHOST_COURIER
    summary = outcome.view.summary
    assert summary.credits_remaining == 110 + summary.reward_credits
    assert summary.seal_intact and summary.renewals_purchased == 0


def test_one_favor_is_still_a_ghost_and_two_are_not(tmp_path):
    endings = []
    for options in (["kestrel_thermal_favor"], ["kestrel_thermal_favor", "kestrel_bypass_favor"]):
        engine = LocalHost(tmp_path / f"{len(options)}.db", seed=1).new_session()
        quiet(engine)
        walk(engine, ["N02", "N06"])
        for option in options:
            assert comm(engine, KESTREL, option).ok
        endings.append(walk(engine, UNDERBELLY[2:]).ending)
    assert endings == [EndingId.GHOST_COURIER, EndingId.INDENTURED_EYES]


def test_one_renewal_indentures_you(engine):
    quiet(engine)
    walk(engine, ["N02", "N06"])
    assert engine.submit(RenewOpticsCommand()).ok
    assert walk(engine, UNDERBELLY[2:]).ending is EndingId.INDENTURED_EYES


def test_company_asset_at_the_pier_and_by_extraction(tmp_path):
    engine = LocalHost(tmp_path / "a.db", seed=1).new_session()
    quiet(engine)
    walk(engine, ["N02", "N06"])
    engine.submit(CrackSealCommand())
    assert comm(engine, VEX, "vex_transmit").ok
    assert engine.view().frame.optics_tier is OpticsTier.FULL_LEASE
    assert walk(engine, UNDERBELLY[2:]).ending is EndingId.COMPANY_ASSET

    engine = LocalHost(tmp_path / "b.db", seed=1).new_session()
    quiet(engine)
    assert comm(engine, MARROW, "marrow_override_pay").ok
    walk(engine, ["N02", "N03"])
    engine.submit(CrackSealCommand())
    assert comm(engine, VEX, "vex_transmit").ok
    outcome = walk(engine, ["N04", "N05"])
    assert outcome.ending is None
    assert comm(engine, VEX, "vex_extract").ending is EndingId.COMPANY_ASSET


def test_black_market_fence(engine):
    quiet(engine)
    walk(engine, ["N02", "N09"])
    assert comm(engine, TIKO, "tiko_hatch").ok
    engine.submit(CrackSealCommand())
    assert not comm(engine, TIKO, "tiko_fence").ok
    assert comm(engine, TIKO, "tiko_offer").ok
    walk(engine, ["N10", "N11"])
    assert comm(engine, TIKO, "tiko_fence").ending is EndingId.BLACK_MARKET_FENCE


def test_second_intercept_flatlines(engine):
    walk(engine, ["N02"])
    trap = tuple(p.model_copy(update={"waypoints": ("N02", "N01")}) for p in engine.snapshot.world.patrols)
    tweak(engine, {"patrols": trap})
    outcome = None
    for _ in range(4):
        outcome = engine.submit(WaitCommand())
        if outcome.ending:
            break
    assert outcome.ending is EndingId.REPO_FLATLINED


def test_arrival_at_exactly_0400_is_missed_and_a_minute_earlier_is_not(tmp_path):
    results = []
    for arrive_at in (90, 89):
        engine = LocalHost(tmp_path / f"{arrive_at}.db", seed=1).new_session()
        quiet(engine)
        tweak(
            engine, {"current_node_id": "N12", "last_safe_node_id": "N08", "elapsed_minutes": arrive_at - 8}
        )
        results.append(walk(engine, ["N14"]).ending)
    assert results == [EndingId.DEAD_DROP_MISSED, EndingId.GHOST_COURIER]


def test_cracked_parcel_is_refused_at_the_pier_but_the_run_goes_on(engine):
    quiet(engine)
    walk(engine, ["N02", "N06"])
    engine.submit(CrackSealCommand())
    outcome = walk(engine, UNDERBELLY[2:])
    assert outcome.ending is None
    assert any(e.urgent for e in outcome.events)
    assert outcome.view.delivery_choices
    assert comm(engine, VEX, "vex_transmit").ending is EndingId.COMPANY_ASSET


def test_run_is_frozen_after_its_ending(engine, host):
    walk(engine, UNDERBELLY)
    before = engine.snapshot
    outcome = engine.submit(WaitCommand())
    assert not outcome.ok and outcome.ending is EndingId.GHOST_COURIER
    assert engine.snapshot == before
    assert host.title().stats.total_runs == 1


# --- persistence ---


def test_save_after_the_lease_drops_resumes_the_same_decision(engine, host):
    walk(engine, ["N02", "N06"])
    engine.submit(ActiveListenCommand())
    engine.save()
    resumed = host.resume_session()
    assert resumed.snapshot == engine.snapshot
    assert resumed.view() == engine.view()
    assert walk(resumed, ["N07"]).view == walk(engine, ["N07"]).view


def test_replaying_a_finished_checkpoint_never_records_twice(engine, host):
    walk(engine, UNDERBELLY[:-1])
    engine.save()
    twin = host.resume_session()
    walk(engine, ["N14"])
    assert not host.title().has_checkpoint
    walk(twin, ["N14"])
    assert host.title().stats.total_runs == 1


def test_failed_recording_raises_then_retries(engine, host, monkeypatch):
    walk(engine, UNDERBELLY[:-1])
    real = host.ledger.complete_run

    def broken(summary):
        raise GameHostError("disk full")

    monkeypatch.setattr(host.ledger, "complete_run", broken)
    with pytest.raises(GameHostError, match="disk full"):
        walk(engine, ["N14"])
    monkeypatch.setattr(host.ledger, "complete_run", real)
    assert engine.submit(WaitCommand()).ending is EndingId.GHOST_COURIER
    assert host.title().stats.total_runs == 1


def test_title_explains_a_save_from_another_scenario(engine, host):
    engine.snapshot = engine.snapshot.model_copy(update={"scenario_revision": "older"})
    engine.save()
    title = host.title()
    assert not title.has_checkpoint and title.checkpoint_note


def test_view_never_leaks_node_ids(engine):
    import re

    walk(engine, UNDERBELLY)
    assert not re.search(r"\bN(0\d|1[0-4])\b", engine.view().model_dump_json())


def test_quitting_after_a_failed_recording_still_records_the_run(engine, host, monkeypatch):
    walk(engine, UNDERBELLY[:-1])
    real = host.ledger.complete_run
    monkeypatch.setattr(host.ledger, "complete_run", lambda summary: _fail())
    with pytest.raises(GameHostError):
        walk(engine, ["N14"])
    monkeypatch.setattr(host.ledger, "complete_run", real)
    engine.save()
    title = host.title()
    assert title.stats.total_runs == 1 and not title.has_checkpoint


def _fail():
    raise GameHostError("locked")
