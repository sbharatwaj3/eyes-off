"""Title, HUD, debrief and the app that moves between them."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from contextlib import suppress
from time import monotonic

from textual import events
from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Horizontal, Vertical, VerticalScroll
from textual.content import Content
from textual.geometry import Size
from textual.reactive import reactive
from textual.screen import Screen
from textual.widgets import Button, Static

from on_loan.contracts import (
    ActiveListenCommand,
    CrackSealCommand,
    GameEvent,
    GameHost,
    GameHostError,
    GameSession,
    InspectParcelCommand,
    LedgerStats,
    MoveCommand,
    PlayerCommand,
    RenewOpticsCommand,
    RunSummary,
    TitleInfo,
    TurnOutcome,
    ViewportMode,
    WaitCommand,
)

from .modals import (
    MENU_KEYS,
    Choice,
    CommModal,
    CrackSealModal,
    Dialog,
    HardwareModal,
    HelpModal,
    IncomingModal,
    ParcelModal,
    RenewModal,
    SaveFailedModal,
    just_arrived,
)
from .radar import (
    INK,
    TALL,
    ExitBar,
    Pane,
    StatusStrip,
    key_chip,
    lines,
    message_lines,
    show_room,
    show_sonar,
)
from .viewport import OcularViewport

MIN_WIDTH, MIN_HEIGHT = 80, 24

EYE = """\
            ▄▄▄▄████████▄▄▄▄
       ▄▄███▀▀   ▄▄▄▄▄▄   ▀▀▓▓▒▄▄
    ▄██▀▀      ▄███▀▀███▄      ▀▒▒░
  ██▀          ████  ████         ░ ░
    ▀██▄▄      ▀███▄▄███▀      ▄▒░░
       ▀▀███▄▄   ▀▀▀▀▀▀   ▄▄▓▒▒▀░
            ▀▀▀▀████████▀▀▀▒"""

KEYS = (
    ("WASD 1-6", "MOVE"),
    ("SPC", "LISTEN"),
    (".", "WAIT"),
    ("R", "RENEW"),
    ("H", "MODS"),
    ("C", "COMMS"),
    ("P", "PARCEL"),
    ("Q", "QUIT"),
    ("?", "HELP"),
)

COMPASS_WORDS = {"N": "north", "E": "east", "S": "south", "W": "west"}


def too_small(size: Size) -> bool:
    return size.width < MIN_WIDTH or size.height < MIN_HEIGHT


def read_title(host: GameHost) -> tuple[TitleInfo, str]:
    """Title info and its endings line. An unreadable ledger is reported, never assumed empty."""
    try:
        info = host.title()
    except GameHostError as error:
        # has_checkpoint: a save may exist, so New Run must still ask before replacing it.
        info = TitleInfo(stats=LedgerStats(), has_checkpoint=True, checkpoint_note=str(error))
        return info, "Run ledger unreadable"
    return info, info.stats.endings_line


class TitleScreen(Screen[None]):
    COMPONENT_CLASSES = INK
    BINDINGS = [
        *MENU_KEYS,
        Binding("q,Q", "app.quit", show=False),
        Binding("question_mark", "app.help", show=False),
    ]
    AUTO_FOCUS = "Choice"

    def compose(self) -> ComposeResult:
        self.info, endings = read_title(self.app.host)
        with Vertical(id="title"):
            yield Static(Content(EYE), id="eye")
            yield Static(Content("Y O U R   E Y E S   A R E   O N   L O A N"), id="logo")
            yield Static(Content("VEYLAN OPTICS OS v4.2 // SECTOR 9 // DROP CUTOFF: 04:00"), id="tagline")
            if best := self.info.stats.best_ghost_minutes:
                endings += f"\nBest Ghost Courier run: {best} minutes"
            yield Static(Content(endings), id="endings")
            if self.info.checkpoint_note:
                yield Static(Content(self.info.checkpoint_note), id="note")
            if self.info.has_checkpoint:
                yield Choice("Continue", "resume")
            yield Choice("New Run", "new")
            yield Choice("Quit", "quit")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if self.app.screen is not self:
            return  # a second Enter, after the first already moved on
        if event.button.result == "quit":
            self.app.exit()
        elif event.button.result == "resume":
            self.app.open_run(self.app.host.resume_session)
        else:
            self.app.new_run(self.info)


class EndingScreen(Screen[None]):
    COMPONENT_CLASSES = INK
    BINDINGS = [*MENU_KEYS, Binding("q,Q,escape", "title", show=False)]
    AUTO_FOCUS = "Choice"

    def __init__(self, summary: RunSummary, last_words: Sequence[Content] = ()) -> None:
        super().__init__()
        self.summary = summary
        self.arrived = monotonic()
        self.last_words = last_words  # what caught you, or the reply to the deal that ended the run

    def compose(self) -> ComposeResult:
        run = self.summary
        self.info, endings = read_title(self.app.host)
        mods = ", ".join(m.replace("_", " ") for m in run.mods_used if m != "NONE") or "none"
        facts = (
            ("CLOCK", run.final_clock),
            ("CREDITS", f"{run.credits_remaining}₵"),
            ("RENEWALS PAID", str(run.renewals_purchased)),
            ("FAVORS OWED", str(run.favors_owed)),
            ("PARCEL SEAL", "INTACT" if run.seal_intact else "BROKEN"),
            ("HARDWARE USED", mods),
            ("ROUTE", " > ".join(run.route_nodes)),
        )
        with Vertical(id="debrief") as box:
            box.border_title = Content("RUN DEBRIEF")
            with VerticalScroll(classes="body", can_focus=False):
                yield Static(Content(run.ending_title), id="ending")
                if self.last_words:
                    yield Static(lines(self.last_words), id="last-words")
                yield Static(Content(run.epilogue))
                yield Static(Content(run.outcome_line), id="outcome")
                for name, value in facts:
                    with Horizontal(classes="fact"):
                        yield Static(Content(name), classes="fact-name")
                        yield Static(Content(value), classes="fact-value")
                yield Static(Content(endings), id="endings")
            yield Choice("New Run", "new")
            yield Choice("Title", "title")

    def on_mount(self) -> None:
        self.set_class(self.app.size.height >= TALL, "-tall")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if self.app.screen is not self or just_arrived(self.arrived):
            return  # a second Enter, after the first already moved on, or before anyone could read this
        if event.button.result == "new":
            self.app.new_run(self.info)
        else:
            self.action_title()

    def action_title(self) -> None:
        if self.app.screen is self:
            self.app.switch_screen(TitleScreen())


class ResizeScreen(Screen[None]):
    """Covers everything, dialogs included, until the terminal is big enough again."""

    COMPONENT_CLASSES = INK
    BINDINGS = [Binding("q,Q", "app.quit", show=False)]

    def compose(self) -> ComposeResult:
        yield Static(
            Content.assemble(
                ("EYEPIECE TOO SMALL\n", ".warn"),
                f"Needs {MIN_WIDTH}x{MIN_HEIGHT}.\nWiden the window to go on.\nQ saves and quits.",
            )
        )

    def on_resize(self) -> None:
        self._leave_if_roomy()

    def on_screen_resume(self) -> None:
        self._leave_if_roomy()

    def _leave_if_roomy(self) -> None:
        if self.app.screen is self and not too_small(self.app.size):
            self.dismiss()


class HudScreen(Screen[None]):
    COMPONENT_CLASSES = INK
    AUTO_FOCUS = "#radar"
    BINDINGS = [
        # Priority, or a focused pane would scroll instead of letting the player walk.
        Binding("w,W,up", "go('N')", show=False, priority=True),
        Binding("a,A,left", "go('W')", show=False, priority=True),
        Binding("s,S,down", "go('S')", show=False, priority=True),
        Binding("d,D,right", "go('E')", show=False, priority=True),
        *(Binding(str(slot), f"slot({slot})", show=False) for slot in range(1, 7)),
        Binding("space", "listen", show=False),
        Binding("full_stop", "wait", show=False),
        Binding("r,R", "renew", show=False),
        Binding("h,H", "hardware", show=False),
        Binding("c,C", "comms", show=False),
        Binding("p", "parcel", show=False),
        # Textual reports Shift+P as "P"; terminals with extended keys may say "shift+p".
        Binding("P,shift+p", "crack", show=False),
        Binding("q,Q", "save_quit", show=False),
        Binding("m,M", "motion", show=False),
        Binding("question_mark", "app.help", show=False),
    ]

    def __init__(self, session: GameSession) -> None:
        super().__init__()
        self.session = session
        self.view = session.view()
        self._busy = False

    def compose(self) -> ComposeResult:
        yield StatusStrip(id="status")
        with Horizontal(id="sight"):
            yield OcularViewport(id="viewport")
            with Vertical(id="side"):
                yield Pane("radar")
                yield Pane("room")
                yield Pane("comms")
        with Vertical(id="deck"):
            yield ExitBar(id="exits")
            yield Pane("notice")
        yield Static(
            Content.assemble(*(part for key, word in KEYS for part in (key_chip(key), f" {word} "))),
            id="keys",
        )

    def on_mount(self) -> None:
        self.set_class(self.app.size.height >= TALL, "-tall")
        self.show_view()
        self.show_notice([event for event in self.view.events if event.turn == self.view.turn])
        if self.view.turn == 0 and self.view.messages:
            self.app.push_screen(IncomingModal(self.view.messages))

    def on_resize(self) -> None:
        self.query_one(StatusStrip).show(self.view)
        self.query_one(ExitBar).refresh(layout=True)  # its rows depend on the height of the terminal

    # --- drawing

    def show_view(self) -> None:
        view, frame = self.view, self.view.frame
        # The enum says "dashcam_lag"; the theme class is mode-dashcam.
        wanted = {f"mode-{frame.viewport_mode.value.removesuffix('_lag')}", f"tier-{frame.optics_tier.value}"}
        stale = {c for c in self.classes if c.startswith(("mode-", "tier-"))}
        self.remove_class(*(stale - wanted))
        self.add_class(*wanted)
        self.query_one(StatusStrip).show(view)
        self.query_one(OcularViewport).frame = frame
        self.query_one(ExitBar).show(frame.exits, blind=frame.viewport_mode is ViewportMode.BLACKOUT)
        show_sonar(self.query_one("#radar", Pane), view)
        show_room(self.query_one("#room", Pane), view)
        self.query_one("#comms", Pane).show("COMM FEED", message_lines(reversed(view.messages)))

    def show_notice(self, events: Sequence[GameEvent] = (), problem: str = "") -> None:
        """What just happened. Stays until the next action replaces it."""
        # Urgent first; comm replies last, since the feed repeats them.
        ranked = sorted(events, key=lambda e: (not e.urgent, e.kind == "comm"))
        parts = [Content.assemble(("REFUSED ", ".warn"), problem)] if problem else []
        parts += [
            Content.assemble(("!! " if e.urgent else "> ", ".warn" if e.urgent else ".accent"), e.text)
            for e in ranked
        ]
        if self.view.frame.lease_warning:
            parts.append(Content.assemble(("SIGHT ", ".accent"), self.view.frame.lease_warning))
        notice = self.query_one("#notice", Pane)
        notice.body.update(lines(parts))
        notice.scroll_home(animate=False)

    # --- commands

    def submit(self, command: PlayerCommand) -> TurnOutcome | None:
        """The only way to act. Input that predates the frame on screen is dropped, not queued."""
        if self._busy or self.view.summary:
            return None
        self._busy = True
        self.call_after_refresh(self._ready)
        try:
            outcome = self.session.submit(command)
        except GameHostError as error:
            self.app.push_screen(
                Dialog(
                    "RUN NOT RECORDED",
                    [Content(str(error)), Content("The run is over but could not be written down.")],
                    Choice("Retry", command),
                    Choice("Quit without recording it", "quit"),
                ),
                self._after_failed_record,
            )
            return None
        # Compared with the last view, not taken from the outcome, so a retried ending has them too.
        fresh = outcome.view.events[len(self.view.events) :]
        news = outcome.view.messages[len(self.view.messages) :]
        self.view = outcome.view
        if self.view.summary:
            caught = [Content.styled(e.text, ".warn") for e in fresh if e.kind == "intercept"]
            self.app.switch_screen(EndingScreen(self.view.summary, caught + message_lines(news)))
            return outcome
        with suppress(GameHostError):  # a closed window loses nothing; Q reports a save that cannot be made
            self.session.save()
        self.show_view()
        # The parcel dialog shows a reading itself.
        events = () if isinstance(command, InspectParcelCommand) and outcome.ok else outcome.events
        self.show_notice(events, "" if outcome.ok else outcome.error or "Not possible.")
        if news:
            self.app.push_screen(IncomingModal(news))
        return outcome

    def _ready(self) -> None:
        self._busy = False

    def _after_failed_record(self, choice: object) -> None:
        if choice == "quit":
            self.app.exit()
        elif choice:
            self.submit(choice)

    def action_go(self, direction: str) -> None:
        for exit in self.view.frame.exits:
            if exit.direction == direction:
                self.submit(MoveCommand(exit_id=exit.exit_id))
                return
        self.show_notice(problem=f"No way {COMPASS_WORDS[direction]} from here. No time lost.")

    def action_slot(self, slot: int) -> None:
        for exit in self.view.frame.exits:
            if exit.slot == slot:
                self.submit(MoveCommand(exit_id=exit.exit_id))
                return
        self.show_notice(problem=f"No exit {slot} here. No time lost.")

    def action_listen(self) -> None:
        self.submit(ActiveListenCommand())

    def action_wait(self) -> None:
        self.submit(WaitCommand())

    def action_renew(self) -> None:
        self.app.push_screen(RenewModal(self.view), lambda yes: yes and self.submit(RenewOpticsCommand()))

    def action_hardware(self) -> None:
        self.app.push_screen(HardwareModal(self.view), lambda command: command and self.submit(command))

    def action_comms(self) -> None:
        self.app.push_screen(CommModal(self.view), lambda command: command and self.submit(command))

    def action_parcel(self) -> None:
        outcome = self.submit(InspectParcelCommand())
        if outcome and outcome.ok and not self.view.summary:
            reading = "\n".join(e.text for e in outcome.events if e.kind == "parcel")
            self.app.push_screen(ParcelModal(self.view, reading), lambda crack: crack and self.action_crack())

    def action_crack(self) -> None:
        if not self.view.seal_intact:
            self.show_notice(problem="The seal is already broken.")
            return
        self.app.push_screen(CrackSealModal(), lambda yes: yes and self.submit(CrackSealCommand()))

    def action_motion(self) -> None:
        self.app.reduced_motion = not self.app.reduced_motion
        state = "reduced" if self.app.reduced_motion else "full"
        self.show_notice([GameEvent(kind="system", turn=self.view.turn, text=f"Motion: {state}.")])

    def action_save_quit(self) -> None:
        if any(isinstance(s, SaveFailedModal) for s in self.app.screen_stack):
            return  # Ctrl+Q again: already asking
        try:
            self.session.save()
        except GameHostError as error:
            self.app.push_screen(SaveFailedModal(str(error)), lambda leave: leave and self.app.exit())
        else:
            self.app.exit()


class OnLoanApp(App[None]):
    """Title -> HUD -> debrief -> title, driven entirely through a GameHost."""

    CSS_PATH = "on_loan.tcss"
    TITLE = "Your Eyes Are On Loan"
    ENABLE_COMMAND_PALETTE = False

    reduced_motion = reactive(False)

    def __init__(self, host: GameHost, *, reduced_motion: bool = False) -> None:
        super().__init__()
        self.host = host
        self.set_reactive(OnLoanApp.reduced_motion, reduced_motion)

    def on_mount(self) -> None:
        self.push_screen(TitleScreen())
        self._fit_terminal(self.size)

    def on_resize(self, event: events.Resize) -> None:
        if len(self.screen_stack) > 1:  # a first resize can arrive before on_mount pushes the title
            self._fit_terminal(event.size)  # self.size is still the old one here

    def _fit_terminal(self, size: Size) -> None:
        for screen in self.screen_stack:
            screen.set_class(size.height >= TALL, "-tall")
            for body in screen.query(".body"):  # sized in vh, which still means the old size here
                body.call_after_refresh(body.refresh, layout=True)
        if too_small(size) and not any(isinstance(s, ResizeScreen) for s in self.screen_stack):
            self.push_screen(ResizeScreen())

    def watch_reduced_motion(self, reduced: bool) -> None:
        self.animation_level = "none" if reduced else "full"

    def new_run(self, info: TitleInfo) -> None:
        if not (info.has_checkpoint or info.checkpoint_note):
            self.open_run(self.host.new_session)
            return
        self.push_screen(
            Dialog(
                "REPLACE SAVED RUN",
                [Content("There is a saved run. The new one will take its place.")],
                Choice("Keep the saved run"),
                Choice("Start over", True),
            ),
            lambda yes: yes and self.open_run(self.host.new_session),
        )

    def open_run(self, factory: Callable[[], GameSession]) -> None:
        try:
            hud = HudScreen(factory())
        except GameHostError as error:
            self.push_screen(Dialog("NO SIGNAL FROM THE LEDGER", [Content(str(error))], Choice("Close")))
            return
        self.switch_screen(hud)

    def action_help(self) -> None:
        self.push_screen(HelpModal())

    def action_page(self, pages: int) -> None:
        for body in self.screen.query(".body"):
            body.scroll_relative(y=pages * max(body.size.height - 1, 1), animate=False)

    async def action_quit(self) -> None:
        """Ctrl+Q and the resize view: never lose a run without saying so."""
        for screen in self.screen_stack:
            if isinstance(screen, HudScreen):
                screen.action_save_quit()
                return
        self.exit()
