"""The front end, driven by keyboard against hand-built PlayerViews."""

from contextlib import asynccontextmanager

import pytest
from factories import LINKS, NODES
from textual.content import Content

from on_loan.contracts import (
    BILLING_BANNER,
    FEED_DELAY,
    NO_TEXT,
    REDACTED,
    UNMAPPED,
    ActiveListenCommand,
    AudioCue,
    CommActionCommand,
    CommMessage,
    ContactId,
    ContactView,
    CrackSealCommand,
    DialogueOption,
    EndingId,
    GameEvent,
    GameHostError,
    HardwareMod,
    HardwareView,
    InspectParcelCommand,
    LeaseView,
    LedgerStats,
    MoveCommand,
    OcclusionRect,
    OpticsTier,
    PerceivedExit,
    PerceivedFrame,
    PerceivedLink,
    PerceivedNode,
    PlayerView,
    RenewOpticsCommand,
    RunSummary,
    SwapHardwareCommand,
    TitleInfo,
    TurnOutcome,
    ViewportMode,
    WaitCommand,
)
from on_loan.tui import OnLoanApp, modals
from on_loan.tui.modals import (
    CommModal,
    CrackSealModal,
    HardwareModal,
    HelpModal,
    ParcelModal,
    RenewModal,
)
from on_loan.tui.screens import EndingScreen, HudScreen, ResizeScreen, TitleScreen
from on_loan.tui.viewport import Canvas, OcularViewport

SMALL, LARGE = (80, 24), (140, 40)
SIZES = pytest.mark.parametrize("size", [SMALL, LARGE], ids=["80x24", "140x40"])

CUES = {
    "N": "Pigeons shuffling on tin, a long way up, and somebody whistling two notes to them.",
    "E": "Turnstiles clacking over an empty hall; a cleaning drone bumps the same pillar.",
    "S": "Water falling a long way in the dark, then a generator that misses every fourth beat.",
    "W": "Rain on the kiosk awning and a payphone nobody picks up.",
    "UP": "Glass panels humming under wind load and boot heels crossing them.",
    "DOWN": "Pipes knocking; warm air pushing a loose grate up and down.",
}
NAMES = {
    "N": "Tiko's Pigeon Coop",
    "E": "Corporate Checkpoint",
    "S": "Kestrel's Basement Clinic",
    "W": "Entry Kiosk",
    "UP": "Skybridge Gate",
    "DOWN": "Drainage Outfall",
}
# name: (tier, mod, viewport mode, theme class)
MODES = {
    "normal": (3, "NONE", ViewportMode.NORMAL, "mode-normal"),
    "throttled": (2, "NONE", ViewportMode.MONOCHROME, "mode-monochrome"),
    "delinquent": (1, "NONE", ViewportMode.MONOCHROME, "mode-monochrome"),
    "blackout": (0, "NONE", ViewportMode.BLACKOUT, "mode-blackout"),
    "thermal": (0, "THERMAL_STRIP", ViewportMode.THERMAL, "mode-thermal"),
    "rf": (1, "RF_SNIFFER", ViewportMode.RF, "mode-rf"),
    "dashcam": (0, "KID_DASHCAM", ViewportMode.DASHCAM, "mode-dashcam"),
}


def key_of(node_id):
    _, _, x, y, *_ = NODES[node_id]
    return f"c{x}r{y}"


def make_exits(mode="normal", directions=tuple(CUES)):
    label = {"normal": None, "dashcam": None, "blackout": UNMAPPED, "thermal": NO_TEXT, "rf": NO_TEXT}
    exits = []
    for slot, d in enumerate(directions, 1):
        shown = label.get(mode, REDACTED) or NAMES[d]
        exits.append(
            PerceivedExit(
                slot=slot,
                direction=d,
                exit_id=f"x-{d}",
                label=shown,
                travel_minutes_display="6m" if mode in ("normal", "dashcam", "throttled") else "??m",
                acoustic_cue=CUES[d],
                locked_reason="Badge gate. Transit staff only." if d == "UP" else None,
                hazard_hint="Trip laser: live next turn" if d == "E" and mode == "normal" else None,
                is_hidden_shortcut=d == "DOWN" and mode == "thermal",
            )
        )
    return tuple(exits)


def make_frame(mode="normal", here="N02", **changes):
    tier, mod, viewport_mode, _ = MODES[mode]
    near = {here} | {b if a == here else a for a, b, *_ in LINKS if here in (a, b)}
    solid = set(NODES) if mode in ("normal", "throttled", "dashcam") else near
    solid = {here} if mode == "rf" else solid
    markers = {
        "normal": {"N04": ("GUARD", "E"), "N11": ("DRONE", "HOLD"), "N13": ("GUARD+REPO", "UP")},
        "throttled": {"N03": ("GUARD", None)},
        "delinquent": {"N06": ("REPO", None)},
        "thermal": {"N03": ("HEAT", None), "N08": ("HEAT", None)},
        "rf": {"N10": ("RF", None), "N13": ("RF", None)},
        "dashcam": {"N11": ("LAG:-2T", None), "N04": ("LAG:-2T", None)},
        "blackout": {},
    }[mode]
    nodes = tuple(
        PerceivedNode(
            key=key_of(n),
            grid_x=x,
            grid_y=y,
            display_label=(
                label if mode in ("normal", "dashcam") else NO_TEXT if mode in ("thermal", "rf") else REDACTED
            ),
            is_current=n == here,
            is_destination=n == "N14",
            visible_geometry=n in solid,
            patrol_marker=markers.get(n, (None, None))[0],
            patrol_heading=markers.get(n, (None, None))[1],
            special_tag="Warm air column under the grate" if n == here and mode == "thermal" else None,
        )
        for n, (label, _, x, y, *_) in NODES.items()
    )
    links = tuple(
        PerceivedLink(
            a_key=key_of(a),
            b_key=key_of(b),
            kind="vent"
            if "hidden_unless_mod" in extras
            else "locked"
            if "requires_flag" in extras
            else "hazard"
            if "hazard_tag" in extras
            else "open",
        )
        for a, b, _, _, extras in LINKS
        if a in solid and b in solid and ("hidden_unless_mod" not in extras or mode == "thermal")
    )
    title = {"normal": "Transit Concourse", "dashcam": "Transit Concourse", "blackout": "NO SIGNAL"}
    fields = {
        "clock_str": "02:41",
        "minutes_remaining": 79,
        "optics_tier": OpticsTier(tier),
        "active_mod": HardwareMod(mod),
        "viewport_mode": viewport_mode,
        "status_watermark": FEED_DELAY if mode == "dashcam" else None,
        "current_room_title": title.get(mode, NO_TEXT if mode in ("thermal", "rf") else REDACTED),
        "current_room_description": "Six platforms, one bench. The departures board still lists trains "
        "that were scrapped in spring. Someone has mopped around a sleeping man.",
        "nodes": () if mode == "blackout" else nodes,
        "links": () if mode in ("blackout", "rf") else links,
        "exits": make_exits(mode),
        "occlusions": (
            OcclusionRect(x_pct=0.38, y_pct=0.02, w_pct=0.28, h_pct=0.26, banner_text=BILLING_BANNER),
            OcclusionRect(x_pct=0.67, y_pct=0.55, w_pct=0.24, h_pct=0.24, banner_text=BILLING_BANNER),
        )
        if mode == "delinquent"
        else (),
        "audio_cues": (
            AudioCue(kind="ambient", direction="HERE", distance_hops=0, text="60 Hz hum, wet shoes"),
            *(AudioCue(kind="exit", direction=d, distance_hops=1, text=c) for d, c in CUES.items()),
            AudioCue(
                kind="patrol", direction="UP", distance_hops=1, text="heavy cyber-boot cadence", urgent=True
            ),
        ),
        "lease_warning": None if tier == 3 else "Lease lapsed. Sight falls again soon.",
        **changes,
    }
    return PerceivedFrame(**fields)


CONTACTS = (
    ContactView(
        contact=ContactId.VEXCORP,
        name="VEX-09",
        subtitle="VexCorp Dispatch",
        options=(
            DialogueOption(
                id="transmit",
                label="Transmit the manifest",
                cost_summary="FREE",
                available=False,
                unavailable_reason="The seal is still intact.",
            ),
        ),
    ),
    ContactView(
        contact=ContactId.MARROW,
        name="Marrow",
        subtitle="Night-shift transit control",
        options=(
            DialogueOption(id="badge", label="Buy a skybridge override [one use]", cost_summary="30₵"),
            DialogueOption(id="badge_favor", label="Owe Marrow for it", cost_summary="1 Owed Favor"),
        ),
    ),
)


def make_view(mode="normal", *, frame=None, **changes):
    frame = frame or make_frame(mode)
    fields = {
        "frame": frame,
        "turn": 3,
        "credits": 110,
        "strikes": 0,
        "favors_owed": 1,
        "seal_intact": True,
        "manifest_transmitted": False,
        "lease": LeaseView(
            status=("REPO BLACKOUT", "DELINQUENT", "THROTTLED", "FULL LEASE (BYPASS)")[frame.optics_tier],
            minutes_to_change=(None, 7, 12, 15)[frame.optics_tier],
            can_renew=True,
        ),
        "hardware": tuple(
            HardwareView(
                mod=mod,
                name=mod.value.replace("_", " ").title(),
                description="What it shows and what it hides.",
                active=mod is frame.active_mod,
            )
            for mod in HardwareMod
        ),
        "contacts": CONTACTS,
        "messages": (
            CommMessage(turn=0, clock_str="02:30", sender="Sable", text="Pier 9. Four o'clock. Sealed."),
            CommMessage(
                turn=2,
                clock_str="02:39",
                sender="VEX-09",
                text="Payment declined [code 51]. Crack the seal and we restore your sight.",
                urgent=True,
            ),
        ),
        "events": (),
        "delivery_choices": ("Hand the sealed parcel over at Pier 9.",),
        **changes,
    }
    return PlayerView(**fields)


SUMMARY = RunSummary(
    run_id="r1",
    ending=EndingId.GHOST_COURIER,
    ending_title="GHOST COURIER",
    epilogue="Sable counts the credits twice. [Nobody] saw you, which is the whole trade.",
    outcome_line="+600₵ from Sable. Your eyes stay yours.",
    reward_credits=600,
    final_clock="03:31",
    elapsed_minutes=61,
    credits_remaining=680,
    renewals_purchased=0,
    favors_owed=1,
    seal_intact=True,
    mods_used=("THERMAL_STRIP",),
    route_nodes=("Entry Kiosk", "Transit Concourse", "Kestrel's Basement Clinic", "Pier 9 Drop Locker"),
)


class FakeSession:
    def __init__(self, *views, outcomes=()):
        self.current = views[0]
        self.views = list(views[1:])
        self.outcomes = list(outcomes)  # TurnOutcome, or an exception to raise
        self.commands = []
        self.saves = 0
        self.save_error = None

    def view(self):
        return self.current

    def submit(self, command):
        self.commands.append(command)
        if self.outcomes:
            outcome = self.outcomes.pop(0)
            if isinstance(outcome, Exception):
                raise outcome
        else:
            view = self.views.pop(0) if self.views else self.current
            outcome = TurnOutcome(ok=True, view=view)
        self.current = outcome.view
        return outcome

    def save(self):
        self.saves += 1
        if self.save_error:
            raise GameHostError(self.save_error)


class FakeHost:
    def __init__(self, session=None, *, checkpoint=False, note=None, error=None):
        self.session = session or FakeSession(make_view())
        self.info = TitleInfo(
            stats=LedgerStats(total_runs=2, discovered=(EndingId.GHOST_COURIER, EndingId.COMPANY_ASSET)),
            has_checkpoint=checkpoint,
            checkpoint_note=note,
        )
        self.error = error
        self.calls = []

    def title(self):
        return self.info

    def _open(self, name):
        self.calls.append(name)
        if self.error:
            raise GameHostError(self.error)
        return self.session

    def new_session(self):
        return self._open("new")

    def resume_session(self):
        return self._open("resume")


def rows(app, selector=None):
    """What the terminal shows, optionally cropped to one widget."""
    lines = [strip.text for strip in app.screen._compositor.render_strips()]
    if selector is None:
        return lines
    r = app.screen.query_one(selector).region
    return [line[r.x : r.right] for line in lines[r.y : r.bottom]]


def text(app, selector=None):
    return "\n".join(rows(app, selector))


def flat(app, selector=None):
    """Rewrapped to one line, so assertions do not depend on where text broke."""
    return " ".join(text(app, selector).replace("┃", " ").split())


class Table:
    """The running app, the pilot and the fake session."""

    def __init__(self, app, pilot):
        self.app, self.pilot, self.host = app, pilot, app.host
        self.session = app.host.session

    async def press(self, *keys):
        await self.pilot.press(*keys)
        await self.pilot.pause()


@asynccontextmanager
async def play(session=None, size=SMALL, host=None, **app_args):
    """Starts on the HUD, or on the title when given a host."""
    app = OnLoanApp(host or FakeHost(session), **app_args)
    async with app.run_test(size=size) as pilot:
        table = Table(app, pilot)
        await pilot.pause()
        if host is None:
            await table.press("enter")
            assert isinstance(app.screen, HudScreen)
        yield table


# --- HUD: themes, map, layout ---------------------------------------------------------------------


@SIZES
@pytest.mark.parametrize("mode", MODES)
async def test_theme_classes_follow_the_frame(mode, size):
    async with play(FakeSession(make_view("normal"), make_view(mode)), size) as p:
        await p.press("full_stop")
        classes = p.app.screen.classes
        assert [c for c in classes if c.startswith("mode-")] == [MODES[mode][3]]
        assert [c for c in classes if c.startswith("tier-")] == [f"tier-{MODES[mode][0]}"]


@SIZES
@pytest.mark.parametrize("mode", MODES)
async def test_every_control_is_on_screen(mode, size):
    async with play(FakeSession(make_view(mode)), size) as p:
        screen = p.app.screen
        for selector in ("#status", "#viewport", "#radar", "#room", "#comms", "#exits", "#notice", "#keys"):
            widget = screen.query_one(selector)
            assert widget.region.area > 0 and widget.region in screen.region, selector
        exits = rows(p.app, "#exits")
        for exit in make_exits(mode):
            line = next(r for r in exits if f" {exit.slot} " in r[:5])
            assert exit.direction in line and exit.label in line and exit.travel_minutes_display in line
        assert "LOCKED Badge gate" in text(p.app, "#exits")
        for word in ("MOVE", "LISTEN", "WAIT", "QUIT", "HELP"):
            assert word in text(p.app, "#keys")
        status = text(p.app, "#status")
        for label in ("VEYLAN OPTICS OS v4.2", "DROP CUTOFF: 04:00", "02:41", "110₵", "[SEALED]"):
            assert label in status
        assert "EARWARE SONAR" in text(p.app, "#radar")


@SIZES
async def test_map_draws_every_place_and_patrol_without_overlap(size):
    async with play(FakeSession(make_view()), size) as p:
        shown = text(p.app, "#viewport")
        for label, *_ in NODES.values():
            assert label in shown
        assert shown.count("@") == 1 and "╬PIER" not in shown and "╬" in shown
        for marker in ("GUARD>", "DRONE="):
            assert marker in shown
        assert "GUARD+REPO/" in shown if size == LARGE else "G+R/" in shown


@SIZES
async def test_links_differ_by_shape(size):
    async with play(FakeSession(make_view("normal")), size) as p:
        shown = text(p.app, "#viewport")
        assert "X" in shown and "═" in shown  # locked
        assert "!" in shown and "┄" in shown  # hazard
        assert "─" in shown and "│" in shown


@SIZES
async def test_redacted_and_unreadable_signs_become_bars(size):
    thermal = make_view(frame=make_frame("thermal", here="N07"))
    async with play(FakeSession(make_view("throttled"), thermal), size) as p:
        assert "▓▓▓▓" in text(p.app, "#viewport") and "UNLICENSED" not in text(p.app, "#viewport")
        await p.press("full_stop")
        assert "▒▒▒▒" in text(p.app, "#viewport") and "HEAT" in text(p.app, "#viewport")
        assert "~" in text(p.app, "#viewport")  # the vent
        assert "┆" in text(p.app, "#viewport")  # places out of range are outlines


@SIZES
async def test_rf_and_dashcam_stamps(size):
    async with play(FakeSession(make_view("rf"), make_view("dashcam")), size) as p:
        assert text(p.app, "#viewport").count("(RF)") == 2
        await p.press("full_stop")
        assert rows(p.app, "#viewport")[0].rstrip().endswith(FEED_DELAY)
        assert text(p.app, "#viewport").count("LAG") == 2


@SIZES
async def test_billing_boxes_cover_the_map_only_and_never_the_player(size):
    everywhere = OcclusionRect(x_pct=0, y_pct=0, w_pct=1, h_pct=1, banner_text=BILLING_BANNER)
    covered = make_view(frame=make_frame("delinquent", occlusions=(everywhere,)))
    async with play(FakeSession(make_view("delinquent"), covered), size) as p:
        shown = text(p.app, "#viewport")
        assert "OPTIC-LEASE" in shown and "┃" in shown and "@" in shown
        before = {s: text(p.app, s) for s in ("#exits", "#radar", "#keys")}
        assert not any("OPTIC-LEASE" in t for t in before.values())
        await p.press("full_stop")
        assert text(p.app, "#viewport").count("@") == 1
        assert "[R] PAY 40₵ FOR 10 MIN" in flat(p.app, "#viewport")
        assert {s: text(p.app, s) for s in before} == before


async def test_marks_on_a_colored_ground_stay_legible():
    async with play(FakeSession(make_view("delinquent"))) as p:
        strips = p.app.screen._compositor.render_strips()
        grounds = {}
        for strip in strips:
            for segment in strip:
                for mark in ("@", "REPO", "OPTIC-LEASE", " LISTEN "):
                    if mark in segment.text:
                        grounds[mark] = segment.style
        page = grounds[" LISTEN "].bgcolor
        for mark in ("@", "REPO", "OPTIC-LEASE"):
            assert grounds[mark].bgcolor != page, mark
        key = next(seg for seg in strips[-1] if seg.text.strip() == "SPC")
        assert key.style.reverse or key.style.bgcolor != page


@SIZES
async def test_blackout_leaves_ears_and_exits(size):
    async with play(FakeSession(make_view("normal"), make_view("blackout")), size) as p:
        sighted = p.app.screen.query_one("#radar").region.area
        await p.press("full_stop")
        shown = text(p.app, "#viewport")
        assert "░" in shown and "▒" in shown and "@" not in shown and "NO SIGNAL" in shown
        assert p.app.screen.query_one("#radar").region.area > sighted
        assert not set("░▒▓") & set(text(p.app, "#exits") + text(p.app, "#radar"))
        for exit in make_exits("blackout"):
            assert exit.acoustic_cue[:10] in flat(p.app, "#exits")
        assert "heavy cyber-boot cadence" in flat(p.app, "#radar")


async def test_blind_player_reads_whole_cues_without_scrolling():
    exits = make_exits("blackout", ("N", "E", "W", "UP"))
    async with play(FakeSession(make_view(frame=make_frame("blackout", exits=exits)))) as p:
        shown = text(p.app, "#exits")
        for cue in (
            "a cleaning drone bumps",
            "nobody picks up.",
            "crossing them.",
            "Badge gate. Transit staff only.",
        ):
            assert cue in shown
        assert p.app.screen.query_one("#exits").region.bottom <= p.app.screen.query_one("#keys").region.y


async def test_hidden_exit_appears_only_with_its_slot():
    five = make_view(frame=make_frame(exits=make_exits(directions=("N", "E", "S", "W", "UP"))))
    async with play(FakeSession(five, make_view("thermal"))) as p:
        assert "DOWN" not in text(p.app, "#exits") and "VENT" not in text(p.app, "#exits")
        await p.press("6")
        assert p.session.commands == []
        await p.press("full_stop")
        assert "VENT" in text(p.app, "#exits")
        await p.press("6")
        assert p.session.commands[-1] == MoveCommand(exit_id="x-DOWN")


async def test_static_moves_only_in_blackout_and_with_motion_allowed():
    views = [make_view("blackout"), make_view("normal"), make_view("blackout")]
    async with play(FakeSession(*views)) as p:
        viewport = p.app.screen.query_one("#viewport")

        async def moves():
            tick = viewport.tick
            await p.pilot.pause(0.6)
            return viewport.tick != tick

        assert await moves()
        await p.press("m")
        assert "Motion: reduced." in text(p.app, "#notice")
        assert not await moves()
        assert "NO SIGNAL" in text(p.app, "#viewport")
        await p.press("m")
        assert await moves()
        await p.press("full_stop")
        assert not await moves()


async def test_reduced_motion_from_the_start():
    async with play(FakeSession(make_view("blackout")), reduced_motion=True) as p:
        first = text(p.app, "#viewport")
        await p.pilot.pause(0.6)
        assert text(p.app, "#viewport") == first


async def test_status_words_for_every_state():
    broken = make_view("dashcam", seal_intact=False, strikes=1, credits=7)
    async with play(FakeSession(broken)) as p:
        status = text(p.app, "#status")
        for part in ("[COMPROMISED]", "HITS 1/2", "7₵", "REPO BLACKOUT", "KID DASHCAM", "FAVORS 1"):
            assert part in status
        # With the seal gone the player must see what still ends the run.
        await p.press("p")
        assert "Hand the sealed parcel over" in flat(p.app)


async def test_bracketed_text_is_literal_everywhere():
    frame = make_frame("throttled", current_room_description="A sign: [bold]EXIT[/bold] [/nope].")
    async with play(FakeSession(make_view(frame=frame)), LARGE) as p:
        assert "[bold]EXIT[/bold] [/nope]." in flat(p.app, "#room")
        assert REDACTED in text(p.app, "#room") and REDACTED in text(p.app, "#exits")
        assert "[code 51]" in flat(p.app, "#comms")
        await p.press("c")
        assert "[one use]" in flat(p.app)


# --- HUD: commands --------------------------------------------------------------------------------


@pytest.mark.parametrize(
    ("key", "command"),
    [
        *((k, MoveCommand(exit_id="x-N")) for k in ("w", "W", "up", "1")),
        *((k, MoveCommand(exit_id="x-W")) for k in ("a", "left", "4")),
        *((k, MoveCommand(exit_id="x-S")) for k in ("s", "down", "3")),
        *((k, MoveCommand(exit_id="x-E")) for k in ("d", "right", "2")),
        ("5", MoveCommand(exit_id="x-UP")),
        ("6", MoveCommand(exit_id="x-DOWN")),
        ("space", ActiveListenCommand()),
        ("full_stop", WaitCommand()),
        ("p", InspectParcelCommand()),
    ],
)
async def test_keys_emit_commands(key, command):
    async with play() as p:
        await p.press(key)
        assert p.session.commands == [command]


async def test_slots_follow_the_current_frame():
    later = make_view(frame=make_frame(exits=make_exits(directions=("W", "UP"))))
    async with play(FakeSession(make_view(), later)) as p:
        await p.press("1")
        await p.press("1")
        assert p.session.commands == [MoveCommand(exit_id="x-N"), MoveCommand(exit_id="x-W")]


async def test_missing_direction_costs_nothing_and_says_so():
    view = make_view(frame=make_frame(exits=make_exits(directions=("W",))))
    async with play(FakeSession(view)) as p:
        await p.press("w")
        assert "north" in text(p.app, "#notice").lower()
        await p.press("5")
        assert "5" in text(p.app, "#notice")
        assert p.session.commands == []


@SIZES
async def test_events_and_errors_stay_until_the_next_action(size):
    view = make_view()
    events = (
        GameEvent(kind="move", turn=4, text="You reach the concourse."),
        GameEvent(kind="intercept", turn=4, text="The guard has you. [STRIKE]", urgent=True),
    )
    outcomes = [
        TurnOutcome(ok=False, error="Badge gate. [Staff] only.", view=view),
        TurnOutcome(ok=True, events=events, view=view),
        TurnOutcome(ok=True, view=view),
    ]
    async with play(FakeSession(view, outcomes=outcomes), size) as p:
        await p.press("5")
        assert "Badge gate. [Staff] only." in text(p.app, "#notice")
        await p.press("full_stop")
        assert text(p.app, "#notice").index("[STRIKE]") >= 0
        assert "Badge gate" not in text(p.app, "#notice")
        await p.press("full_stop")
        assert "[STRIKE]" not in text(p.app, "#notice")


async def test_input_is_ignored_until_the_new_frame_is_drawn():
    async with play() as p:
        hud = p.app.screen
        hud.submit(WaitCommand())
        hud.submit(WaitCommand())
        assert p.session.commands == [WaitCommand()]
        await p.pilot.pause()
        await p.press("full_stop")
        assert len(p.session.commands) == 2


# --- Modals ---------------------------------------------------------------------------------------


@SIZES
@pytest.mark.parametrize(
    ("key", "modal"),
    [
        ("c", CommModal),
        ("h", HardwareModal),
        ("p", ParcelModal),
        ("P", CrackSealModal),
        ("r", RenewModal),
        ("question_mark", HelpModal),
    ],
)
async def test_modals_open_trap_focus_and_close(key, modal, size):
    async with play(size=size) as p:
        await p.press(key)
        assert type(p.app.screen) is modal
        dialog = p.app.screen.query_one("#dialog")
        assert dialog.region in p.app.screen.region
        for _ in range(8):
            await p.press("tab")
            assert p.app.focused is not None and p.app.focused.screen is p.app.screen
        before = list(p.session.commands)
        await p.press("full_stop", "1", "w")
        await p.press("escape")
        assert isinstance(p.app.screen, HudScreen)
        assert p.session.commands == before


async def test_long_dialogs_page_at_80x24_and_fit_at_140x40():
    last = "something urgent that way"
    async with play(size=LARGE) as p:
        await p.press("question_mark")
        assert last in text(p.app)
    async with play() as p:
        await p.press("question_mark")
        assert last not in text(p.app)
        await p.press("pagedown")
        assert last in text(p.app)


async def test_panes_scroll_without_stealing_movement():
    async with play() as p:
        radar, room = (p.app.screen.query_one(s) for s in ("#radar", "#room"))
        assert p.app.focused is radar
        await p.press("tab")
        assert p.app.focused is room
        await p.press("pagedown")
        await p.pilot.pause(0.5)
        assert room.scroll_offset.y > 0 and radar.scroll_offset.y == 0
        await p.press("down")
        assert p.session.commands == [MoveCommand(exit_id="x-S")]


async def test_renew_confirms_once_even_on_a_double_enter():
    async with play() as p:
        await p.press("r")
        assert "40₵" in text(p.app)
        for _ in range(2):
            p.app.screen.focused.press()  # both presses land before the dialog can close
        await p.press("enter")
        assert p.session.commands == [RenewOpticsCommand()]
        assert isinstance(p.app.screen, HudScreen)


async def test_blocked_renewal_explains_itself():
    lease = LeaseView(
        status="FULL LEASE",
        minutes_to_change=None,
        can_renew=False,
        renew_blocked_reason="Nothing is owed yet.",
    )
    async with play(FakeSession(make_view(lease=lease))) as p:
        await p.press("r")
        assert "Nothing is owed yet." in text(p.app)
        await p.press("enter")
        assert p.session.commands == [] and isinstance(p.app.screen, HudScreen)


async def test_crack_defaults_to_cancel_and_needs_confirmation():
    async with play() as p:
        await p.press("P")
        await p.press("enter")
        assert p.session.commands == [] and isinstance(p.app.screen, HudScreen)
        await p.press("P")
        await p.press("down")
        await p.press("enter")
        assert p.session.commands == [CrackSealCommand()]


@pytest.mark.parametrize("keys", [("P",), ("down", "enter")])
async def test_parcel_modal_shows_the_reading_and_leads_to_crack(keys):
    reading = GameEvent(kind="parcel", turn=3, text="The cylinder is warm. 36.8 [C].")
    view = make_view()
    async with play(FakeSession(view, outcomes=[TurnOutcome(ok=True, events=(reading,), view=view)])) as p:
        await p.press("p")
        assert "36.8 [C]." in flat(p.app) and "PARCEL BIOMETRIC FUSE: INTACT" in text(p.app)
        for key in keys:
            await p.press(key)
        assert isinstance(p.app.screen, CrackSealModal)
        assert p.session.commands == [InspectParcelCommand()]


async def test_broken_seal_cannot_be_cracked_again():
    async with play(FakeSession(make_view(seal_intact=False))) as p:
        await p.press("P")
        assert isinstance(p.app.screen, HudScreen) and "already" in text(p.app, "#notice")
        await p.press("p")
        assert "PARCEL BIOMETRIC FUSE: BROKEN" in text(p.app)
        await p.press("P")
        assert isinstance(p.app.screen, ParcelModal)


@SIZES
async def test_comm_options_submit_and_unavailable_ones_say_why(size):
    async with play(size=size) as p:
        await p.press("c")
        shown = flat(p.app)
        assert "The seal is still intact." in shown and "30₵" in shown and "Marrow" in shown
        await p.press("down")
        await p.press("enter")
        assert p.session.commands == [CommActionCommand(contact=ContactId.MARROW, option_id="badge_favor")]


async def test_hardware_swap():
    async with play() as p:
        await p.press("h")
        assert "EQUIPPED" in text(p.app)
        await p.press("enter")
        assert p.session.commands == [SwapHardwareCommand(mod=HardwareMod.THERMAL_STRIP)]


# --- Title, quitting, ending ----------------------------------------------------------------------


@SIZES
async def test_title_offers_continue_only_with_a_checkpoint(size):
    async with play(host=FakeHost(note="Old save [v0] cannot be resumed."), size=size) as p:
        assert isinstance(p.app.screen, TitleScreen)
        assert "2/6 Endings Discovered" in text(p.app) and "Continue" not in text(p.app)
        assert "Old save [v0] cannot be resumed." in text(p.app)
        assert all(b.region in p.app.screen.region for b in p.app.screen.query("Button"))
        await p.press("enter")
        assert p.host.calls == []  # another version of the game may still want that save
        await p.press("down")
        await p.press("enter")
        assert p.host.calls == ["new"] and isinstance(p.app.screen, HudScreen)


async def test_double_enter_on_the_title_starts_one_run():
    async with play(host=FakeHost()) as p:
        button = p.app.focused
        button.press()
        button.press()
        await p.pilot.pause()
        assert p.host.calls == ["new"] and isinstance(p.app.screen, HudScreen)


async def test_continue_is_first_when_there_is_a_save():
    async with play(host=FakeHost(checkpoint=True)) as p:
        await p.press("enter")
        assert p.host.calls == ["resume"] and isinstance(p.app.screen, HudScreen)


async def test_new_run_over_a_save_asks_first():
    async with play(host=FakeHost(checkpoint=True)) as p:
        await p.press("down")
        await p.press("enter")
        assert p.host.calls == []
        await p.press("enter")  # the safe choice is focused
        assert p.host.calls == [] and isinstance(p.app.screen, TitleScreen)
        await p.press("enter")
        await p.press("down")
        await p.press("enter")
        assert p.host.calls == ["new"] and isinstance(p.app.screen, HudScreen)


@pytest.mark.parametrize("checkpoint", [True, False])
async def test_host_errors_leave_the_title_usable(checkpoint):
    async with play(host=FakeHost(checkpoint=checkpoint, error="Ledger [locked].")) as p:
        await p.press("enter")
        assert "Ledger [locked]." in text(p.app)
        await p.press("escape")
        assert isinstance(p.app.screen, TitleScreen)
        p.host.error = None
        await p.press("enter")
        assert isinstance(p.app.screen, HudScreen)


async def test_unreadable_ledger_does_not_crash_the_title():
    host = FakeHost()

    def broken():
        raise GameHostError("Ledger is locked.")

    host.title = broken
    async with play(host=host) as p:
        assert "Ledger is locked." in text(p.app) and "0/6" not in text(p.app)


@pytest.mark.parametrize("key", ["q", "ctrl+q"])
async def test_quit_saves_first(key):
    async with play() as p:
        await p.press(key)
        assert p.session.saves == 1 and not p.app.is_running


async def test_failed_save_offers_to_stay_or_leave():
    session = FakeSession(make_view())
    session.save_error = "Disk is full."
    async with play(session) as p:
        await p.press("q")
        assert "Disk is full." in text(p.app)
        await p.press("enter")
        assert isinstance(p.app.screen, HudScreen)
        await p.press("full_stop")
        assert session.commands == [WaitCommand()]
        await p.press("q")
        await p.press("down")
        await p.press("enter")
        assert not p.app.is_running


def ended():
    view = make_view(summary=SUMMARY)
    return TurnOutcome(ok=True, ending=SUMMARY.ending, view=view)


@SIZES
async def test_ending_debrief(size):
    async with play(FakeSession(make_view(), outcomes=[ended()]), size) as p:
        hud = p.app.screen
        await p.press("d")
        assert isinstance(p.app.screen, EndingScreen)
        hud.submit(WaitCommand())
        assert len(p.session.commands) == 1
        shown = flat(p.app)
        for part in (
            "GHOST COURIER",
            "[Nobody] saw you",
            SUMMARY.outcome_line,
            "03:31",
            "680₵",
            "INTACT",
            "THERMAL STRIP",
            "Kestrel's Basement Clinic",
            "2/6 Endings Discovered",
        ):
            assert part in shown, part
        assert all(b.region in p.app.screen.region for b in p.app.screen.query("Button"))
        await p.press("q")
        assert isinstance(p.app.screen, TitleScreen)


async def test_debrief_can_start_a_new_run():
    async with play(FakeSession(make_view(), outcomes=[ended()])) as p:
        await p.press("d")
        p.session.current = make_view()
        await p.press("enter")
        assert isinstance(p.app.screen, HudScreen) and p.host.calls == ["new", "new"]


async def test_unrecorded_ending_can_be_retried():
    outcomes = [GameHostError("Ledger [busy]."), ended()]
    async with play(FakeSession(make_view(), outcomes=outcomes)) as p:
        await p.press("d")
        assert "Ledger [busy]." in text(p.app)
        await p.press("enter")
        assert p.session.commands == [MoveCommand(exit_id="x-E")] * 2
        assert isinstance(p.app.screen, EndingScreen)


async def test_unrecorded_ending_can_be_abandoned():
    async with play(FakeSession(make_view(), outcomes=[GameHostError("Ledger busy.")])) as p:
        await p.press("d")
        await p.press("down")
        await p.press("enter")
        assert not p.app.is_running


# --- Resizing -------------------------------------------------------------------------------------


async def test_too_small_and_back():
    async with play() as p:
        await p.pilot.resize_terminal(60, 20)
        await p.pilot.pause(0.1)
        assert isinstance(p.app.screen, ResizeScreen) and "80x24" in text(p.app)
        await p.press("full_stop")
        assert p.session.commands == []
        await p.pilot.resize_terminal(*LARGE)
        await p.pilot.pause(0.1)
        assert isinstance(p.app.screen, HudScreen)
        assert p.app.screen.has_class("-tall")
        assert p.app.screen.query_one("#keys").region.bottom == LARGE[1]


async def test_resize_keeps_an_open_modal():
    async with play() as p:
        await p.press("P")
        modal = p.app.screen
        await p.pilot.resize_terminal(79, 24)
        await p.pilot.pause(0.1)
        assert isinstance(p.app.screen, ResizeScreen)
        await p.pilot.resize_terminal(*SMALL)
        await p.pilot.pause(0.1)
        assert p.app.screen is modal and p.app.focused is not None
        await p.press("down")
        await p.press("enter")
        assert p.session.commands == [CrackSealCommand()]


async def test_quit_from_the_resize_view_saves():
    session = FakeSession(make_view())
    session.save_error = "Disk is full."
    async with play(session) as p:
        await p.pilot.resize_terminal(60, 20)
        await p.pilot.pause(0.1)
        await p.press("q")
        assert session.saves == 1 and "Disk is full." in flat(p.app)
        await p.pilot.resize_terminal(*SMALL)
        await p.press("enter")
        assert isinstance(p.app.screen, HudScreen)


async def test_starting_too_small():
    async with play(host=FakeHost(), size=(70, 24)) as p:
        assert isinstance(p.app.screen, ResizeScreen)
        await p.pilot.resize_terminal(*SMALL)
        await p.pilot.pause(0.1)
        assert isinstance(p.app.screen, TitleScreen)


def test_a_low_billing_box_keeps_the_way_to_pay():
    canvas = Canvas(47, 13)
    rect = OcclusionRect(x_pct=0, y_pct=0, w_pct=0.3, h_pct=0.15, banner_text=BILLING_BANNER)
    OcularViewport._draw_bill(canvas, rect, 0, 0, 14, 2)
    shown = "\n".join("".join(cell[0] for cell in row) for row in canvas.cells)
    assert "DELINQUENT" in shown and "[R] PAY 40₵" in shown


async def test_urgent_parcel_news_is_shown():
    news = GameEvent(kind="parcel", turn=4, text="The locker stays shut.", urgent=True)
    view = make_view()
    async with play(FakeSession(view, outcomes=[TurnOutcome(ok=True, events=(news,), view=view)])) as p:
        await p.press("full_stop")
        assert "The locker stays shut." in text(p.app, "#notice")


@SIZES
async def test_new_messages_open_as_a_call_in_the_order_they_came(size):
    before = make_view()
    reply = CommMessage(turn=5, clock_str="02:41", sender="Marrow", text="Word " * 70 + "done.")
    story = CommMessage(turn=5, clock_str="02:41", sender="Sable", text="So that was your price.")
    after = make_view(messages=(*before.messages, reply, story))
    async with play(FakeSession(before, outcomes=[TurnOutcome(ok=True, view=after)]), size) as p:
        await p.press("full_stop")
        shown = flat(p.app, "#dialog")
        assert "INCOMING" in shown and "Four o'clock" not in shown
        assert shown.index("done.") < shown.index("So that was your price.")
        await p.press("enter")
        assert isinstance(p.app.screen, HudScreen)


async def test_quitting_twice_after_a_failed_save_asks_once():
    session = FakeSession(make_view())
    session.save_error = "Disk is full."
    async with play(session) as p:
        await p.press("ctrl+q", "ctrl+q")
        await p.press("enter")
        assert isinstance(p.app.screen, HudScreen)


@SIZES
async def test_debrief_says_what_ended_the_run(size):
    before = make_view()
    caught = GameEvent(kind="intercept", turn=9, text="Intercept: Repo Enforcer.", urgent=True)
    reply = CommMessage(turn=9, clock_str="03:01", sender="Tiko", text="Put it on the mat.")
    after = make_view(events=(caught,), messages=(*before.messages, reply), summary=SUMMARY)
    async with play(FakeSession(before, outcomes=[TurnOutcome(ok=True, view=after)]), size) as p:
        await p.press("full_stop")
        shown = flat(p.app)
        assert "Intercept: Repo Enforcer." in shown and "Put it on the mat." in shown
        assert "Four o'clock" not in shown


async def test_comms_say_what_a_deal_costs_in_time():
    async with play() as p:
        await p.press("c")
        assert "Each deal takes 2 minutes" in flat(p.app)


async def test_renewing_behind_borrowed_hardware_warns_first():
    async with play(FakeSession(make_view("thermal"))) as p:
        await p.press("r")
        assert "will not see it" in flat(p.app)


async def test_every_action_is_saved_and_a_failing_save_does_not_interrupt():
    session = FakeSession(make_view())
    async with play(session) as p:
        await p.press("full_stop")
        assert session.saves == 1
        session.save_error = "Disk is full."
        await p.press("full_stop")
        assert session.saves == 2 and isinstance(p.app.screen, HudScreen)


async def test_a_finished_run_is_not_saved_over():
    async with play(FakeSession(make_view(), outcomes=[ended()])) as p:
        await p.press("d")
        assert p.session.saves == 0


@pytest.mark.parametrize("over", [False, True])
async def test_a_double_enter_on_a_deal_does_not_skip_the_answer(over, monkeypatch):
    monkeypatch.setattr(modals, "READING_SECONDS", 0.5)
    before = make_view()
    reply = CommMessage(turn=5, clock_str="02:41", sender="Marrow", text="Thirty, received.")
    after = make_view(messages=(*before.messages, reply), summary=SUMMARY if over else None)
    async with play(FakeSession(before, outcomes=[TurnOutcome(ok=True, view=after)])) as p:
        await p.press("c")
        await p.press("enter", "enter")
        assert "Thirty, received." in flat(p.app)
        await p.pilot.pause(0.6)
        await p.press("enter")
        assert "Thirty, received." not in flat(p.app, "#dialog" if p.app.screen.query("#dialog") else None)


@SIZES
async def test_comms_open_at_the_top(size):
    async with play(FakeSession(make_view(contacts=CONTACTS * 4)), size) as p:
        await p.press("c")
        shown = flat(p.app)
        assert "Each deal takes" in shown and "Night-shift transit control" in shown
        assert ">> Buy a skybridge override" in shown


async def test_a_choice_far_down_is_still_in_view_when_a_dialog_opens():
    async with play() as p:
        body = [Content("line\n" * 40), modals.Choice("Deep", 1)]
        p.app.push_screen(modals.Dialog("LONG", body, modals.Choice("Close")))
        await p.pilot.pause(0.1)
        assert ">> Deep" in text(p.app)


async def test_exits_follow_a_change_of_height_alone():
    view = make_view(frame=make_frame(exits=make_exits(directions=("E",))))
    async with play(FakeSession(view), (80, 40)) as p:
        await p.pilot.resize_terminal(*SMALL)
        await p.pilot.pause(0.1)
        resized = rows(p.app)
    async with play(FakeSession(view)) as p:
        assert resized == rows(p.app)


@pytest.mark.parametrize(("old", "new"), [(LARGE, SMALL), (SMALL, LARGE)])
async def test_an_open_dialog_follows_the_size_of_the_window(old, new):
    async with play(size=old) as p:
        await p.press("question_mark")
        await p.pilot.resize_terminal(*new)
        await p.pilot.pause(0.1)
        resized = rows(p.app)
    async with play(size=new) as p:
        await p.press("question_mark")
        assert resized == rows(p.app)


async def test_debrief_fits_a_default_windows_terminal():
    long = SUMMARY.model_copy(update={"epilogue": SUMMARY.epilogue * 5})
    over = TurnOutcome(ok=True, view=make_view(summary=long))
    async with play(FakeSession(make_view(), outcomes=[over]), (120, 30)) as p:
        await p.press("d")
        assert "2/6 Endings Discovered" in flat(p.app) and "GHOST COURIER" in flat(p.app)


async def test_title_shows_the_best_ghost_run():
    host = FakeHost()
    async with play(host=host) as p:
        assert "Best Ghost Courier" not in flat(p.app)
    host.info = host.info.model_copy(update={"stats": LedgerStats(best_ghost_minutes=52)})
    async with play(host=host) as p:
        assert "Best Ghost Courier run: 52 minutes" in flat(p.app)
