"""Title, story pages, the game screen and the ending."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from time import monotonic

from textual.app import App, ComposeResult
from textual.binding import Binding
from textual.containers import Vertical, VerticalScroll
from textual.content import Content
from textual.screen import ModalScreen, Screen
from textual.widgets import Button, Static

from on_loan.contracts import BLIND, BLURRY, CLEAR, Card, EndingView, Host, HostError, Session, View

from .widgets import INK, Pick, Picture

MIN_WIDTH, MIN_HEIGHT = 80, 24
READING_SECONDS = 0.4  # a key meant for the last page must not close this one unread
MOST_CHOICES = 9

EYE = """\
           ▄▄▄▄████████▄▄▄▄
      ▄▄███▀▀   ▄▄▄▄▄▄   ▀▀███▄▄
   ▄██▀▀      ▄███▀▀███▄      ▀▀██▄
  ██          ████  ████          ██
   ▀██▄▄      ▀███▄▄███▀      ▄▄██▀
      ▀▀███▄▄   ▀▀▀▀▀▀   ▄▄███▀▀
           ▀▀▀▀████████▀▀▀▀"""

# One little drawing for each page of the intro.
PICTURES = (
    """\
      ▄▄      ▄▄▄▄
  ▄▄▄▄██  ▄▄▄ █ ▄█  ▄▄
  █ ▄███▄▄█ █▄█▄ █▄▄██▄▄
  █▄ █ ▄█ ▄ █ █ ▄█ ▄█ ▄█""",
    """\
     ▄▄▄██████▄▄▄
  ▄██▀  ▄████▄  ▀██▄
  ▀██▄  ▀████▀  ▄██▀     $ $ $
     ▀▀▀██████▀▀▀""",
    """\
     ▄█▄
     ▀█▀ ▄▄▄
    ▄███▄███        $110
   ▄▀ █ ▀▀▀▀
     █ █""",
    """\
  ▄▄▄▄▄▄▄▄▄▄▄▄
  █  1 BOX   █   bzzt!
  █  $600    █      bzzt!
  ▀▀▀▀▀▀▀▀▀▀▀▀""",
    """\
     ▄▄
   ◄█●█▄▄▄▄
     ▀█████▀▀      coo!
       █ █""",
)

ARROWS = [
    Binding("up", "app.move(-1)", show=False, priority=True),
    Binding("down", "app.move(1)", show=False, priority=True),
    Binding("pageup", "app.page(-1)", show=False, priority=True),
    Binding("pagedown", "app.page(1)", show=False, priority=True),
]
NUMBERS = [Binding(str(n), f"app.number({n})", show=False) for n in range(1, MOST_CHOICES + 1)]


class Page(ModalScreen[object]):
    """A box with something to read and one or more lines to pick. Closes with the picked result."""

    COMPONENT_CLASSES = INK
    BINDINGS = [
        *ARROWS,
        *NUMBERS,
        Binding("escape", "leave", show=False),
        Binding("h,H", "hint", show=False),
        Binding("q,Q", "app.leave", show=False),
    ]
    AUTO_FOCUS = "Pick"

    def __init__(self, title: str, text: str | Content, *picks: Pick, picture="", can_leave=True, hint=""):
        super().__init__()
        self.hint = hint
        self.heading, self.text, self.picks, self.picture = title, text, picks, picture
        self.can_leave = can_leave
        self.opened = monotonic()

    def compose(self) -> ComposeResult:
        with Vertical(id="page") as box:
            box.border_title = Content(f" {self.heading} ")
            with VerticalScroll(classes="body", can_focus=False):
                if self.picture:
                    yield Static(Content(self.picture), classes="picture")
                yield Static(self.text if isinstance(self.text, Content) else Content(self.text))
            with VerticalScroll(classes="picks", can_focus=False):
                yield from self.picks

    def on_mount(self) -> None:
        self.call_after_refresh(show_keys, self, len(self.picks))

    def on_resize(self) -> None:
        self.call_after_refresh(show_keys, self, len(self.picks))

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.close(event.button.result)

    def action_hint(self) -> None:
        if self.hint:
            self.app.push_screen(Page("TIKO SAYS", self.hint, Pick("OK")))

    def action_leave(self) -> None:
        if self.can_leave:
            self.close(None)

    def close(self, result: object) -> None:
        # A second key press can arrive after this page has gone: it must not close the one below.
        if self.app.screen is self and monotonic() - self.opened >= READING_SECONDS:
            self.dismiss(result)


def show_keys(screen: Screen, picks: int) -> None:
    """Under the box: which keys do something here."""
    more = any(body.max_scroll_y for body in screen.query(".body"))
    keys = " ▼ there is more to read " if more else " ▲ ▼ to choose, ENTER to pick " if picks > 1 else ""
    for box in screen.query("#page"):
        box.border_subtitle = Content(keys)


def card_page(card: Card, picture: str = "", button: str = "OK") -> Page:
    text = Content.assemble(card.text, *(("\n\n★ ", ".emph"), (card.now, ".emph")) if card.now else ())
    return Page(card.title, text, Pick(button), picture=picture)


class TitleScreen(Screen[None]):
    COMPONENT_CLASSES = INK
    BINDINGS = [*ARROWS, *NUMBERS, Binding("q,Q", "app.leave", show=False)]
    AUTO_FOCUS = "Pick"

    def compose(self) -> ComposeResult:
        try:
            self.info, note = self.app.host.title(), ""
        except HostError as error:
            self.info, note = None, str(error)
        with Vertical(id="title"):
            yield Static(Content(EYE), id="eye")
            yield Static(Content("Y O U R   E Y E S   A R E   O N   L O A N"), id="logo")
            yield Static(Content("One box. One night. Don't let them turn your eyes off."), id="tagline")
            if self.info and (note := self.info.note) or note:
                yield Static(Content(note), id="note")
            if self.info and self.info.can_continue:
                yield Pick("Continue", "continue")
            yield Pick("Play", "play")
            if self.info:
                found = sum(is_found for _, _, is_found in self.info.endings)
                yield Pick(f"Endings: {found} of {len(self.info.endings)} found", "endings")
            yield Pick("Quit", "quit")
            yield Static(Content("▲ ▼ to choose     ENTER to pick"), id="keys")

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if self.app.screen is not self:
            return
        match event.button.result:
            case "continue":
                self.app.start(self.app.host.resume)
            case "play":
                self.app.play()
            case "endings":
                self.app.push_screen(endings_page(self.info.endings))
            case "quit":
                self.app.exit()


def endings_page(endings: Sequence[tuple[str, str, bool]]) -> Page:
    parts = []
    for title, hint, found in endings:
        parts.append(
            Content.assemble(("★ ", ".emph"), (title, ".emph"))
            if found
            else Content.assemble(("? ", ".faint"), (hint, ".faint"))
        )
    return Page("ENDINGS", Content("\n").join(parts), Pick("Back"))


class GameScreen(Screen[None]):
    COMPONENT_CLASSES = INK
    BINDINGS = [
        *ARROWS,
        *NUMBERS,
        Binding("h,H", "hint", show=False),
        Binding("question_mark", "help", show=False),
        Binding("q,Q", "app.leave", show=False),
    ]
    AUTO_FOCUS = None

    def __init__(self, session: Session) -> None:
        super().__init__()
        self.session = session
        self.view = session.view()
        self.shown = monotonic()
        self.cards: list[Card] = []  # still to be read

    def compose(self) -> ComposeResult:
        yield Static(id="status")
        yield Static(id="goal")
        yield Picture(id="map")
        yield Static(id="place")
        yield VerticalScroll(Static(id="text"), id="story", can_focus=False)
        yield Static(id="ask")
        with Vertical(id="choices"):
            for _ in range(MOST_CHOICES):
                yield Pick()

    def on_mount(self) -> None:
        self.show()
        if self.view.save_problem:
            self.not_saved()

    def on_resize(self) -> None:
        self.show(keep_focus=True)

    # --- drawing

    def show(self, keep_focus: bool = False) -> None:
        view = self.view
        self.set_classes(f"eyes-{view.eyes}")
        wide = self.app.size.width
        self.query_one("#status", Static).update(status_line(view))
        self.query_one("#goal", Static).update(Content.assemble((" YOUR GOAL  ", ".emph"), view.goal))
        self.query_one(Picture).show(view.map)
        self.query_one("#place", Static).update(rule(view.title, wide))
        text = Content(view.text)
        if view.news:
            text = Content.assemble((view.news, ".emph"), "\n", text)
        if view.things:
            names = ", ".join(t.split(":")[0] for t in view.things)
            text = Content.assemble(text, "\n", (f"You have: {names}", ".accent"))
        self.query_one("#text", Static).update(text)
        self.query_one("#ask", Static).update(rule("WHAT DO YOU DO?", wide, "H help   ? rules   Q quit"))
        picks = list(self.query(Pick))
        choices = () if view.scene or view.ending else view.choices
        for number, pick in enumerate(picks, 1):
            pick.display = number <= len(choices)
            if pick.display:
                pick.offer(choices[number - 1], number)
                pick.refresh(layout=True)
        if choices and not (keep_focus and isinstance(self.focused, Pick) and self.focused.display):
            picks[self.first_pick()].focus()

    def first_pick(self) -> int:
        """The line that is bright first: the first road if it is SAFE, else waiting, else any SAFE line."""
        choices = self.view.choices
        stay = [i for i, choice in enumerate(choices) if choice.action == "stay"]
        safe = [i for i, choice in enumerate(choices) if choice.status == "SAFE"]
        return next((i for i in (0, *stay, *safe) if i in safe), 0)

    def on_screen_resume(self) -> None:
        self.shown = monotonic()
        self.next_page()

    # --- playing

    def not_saved(self) -> None:
        self.cards.append(Card("NOT SAVED", f"{self.view.save_problem}\n\nYou can still play on."))

    def next_page(self) -> None:
        """Show what is waiting, one page at a time: cards, then the open conversation or the end."""
        if self.app.screen is not self:
            return
        view = self.view
        if self.cards:
            self.app.push_screen(card_page(self.cards.pop(0)))
        elif view.ending:
            self.app.switch_screen(EndingScreen(self.session, view.ending))
        elif view.scene:
            picks = []
            for number, choice in enumerate(view.choices, 1):
                pick = Pick()
                pick.offer(choice, number)
                picks.append(pick)
            self.app.push_screen(
                Page(view.scene.title, view.scene.text, *picks, can_leave=False, hint=self.session.hint()),
                self.answer,
            )

    def on_button_pressed(self, event: Button.Pressed) -> None:
        # A second tap of the same key was meant for the last list, and here it could walk into DANGER.
        if monotonic() - self.shown >= READING_SECONDS:
            self.answer(event.button.result)

    def answer(self, action: object) -> None:
        if not isinstance(action, str):
            return
        self.shown = monotonic()
        outcome = self.session.act(action)
        new_problem = outcome.view.save_problem and not self.view.save_problem
        self.view = outcome.view
        self.cards += outcome.cards
        if new_problem:
            self.not_saved()
        self.show()
        self.next_page()  # does nothing while a page is still closing: resuming calls it again

    def action_hint(self) -> None:
        self.app.push_screen(Page("TIKO SAYS", self.session.hint(), Pick("OK")))

    def action_help(self) -> None:
        text = self.session.how_to_play()
        if self.view.things:
            text += "\n\nYOU HAVE\n" + "\n".join(f"- {thing}" for thing in self.view.things)
        self.app.push_screen(Page("HOW TO PLAY", text, Pick("OK")))


def rule(left: str, width: int, right: str = "") -> Content:
    line = "─" * max(width - len(left) - len(right) - (6 if right else 4), 0)
    return Content.assemble(
        ("─ ", ".faint"), (left, ".accent"), (f" {line}", ".faint"), (f" {right} " if right else "", ".faint")
    )


def status_line(view: View) -> Content:
    """Only what the player has been told about: practice shows one thing, and the night shows the rest."""
    word = {CLEAR: "CLEAR", BLURRY: "BLURRY", BLIND: "OFF"}[view.eyes]
    ink = {CLEAR: ".good", BLURRY: ".emph", BLIND: ".warn"}[view.eyes]
    parts: list = [" EYES ", (word, ink)]
    if view.practice:
        return Content.assemble(" PRACTICE     ", *parts)
    if view.lives < 2:  # first, so that a narrow window never cuts it off
        parts = [("LAST CHANCE!", ".warn"), " ", *parts]
    if view.eyes_minutes is not None:
        left = view.eyes_minutes
        unit = " min" if view.lives == 2 else ""  # LAST CHANCE! needs the room
        parts.append(f" ({left}{unit} left)" if view.eyes == CLEAR else f" (OFF in {left}{unit})")
    parts += [
        "  TIME LEFT ",
        (f"{view.minutes_left} min", ".warn" if view.minutes_left <= 15 else ".emph"),
    ]
    parts += ["  MONEY ", (f"${view.money}", ".emph")]
    if view.promises:
        parts += ["  PROMISES ", (str(view.promises), ".emph")]
    return Content.assemble(*parts)


class EndingScreen(Screen[None]):
    COMPONENT_CLASSES = INK
    BINDINGS = [*ARROWS, *NUMBERS, Binding("q,Q,escape", "title", show=False)]
    AUTO_FOCUS = "Pick"

    def __init__(self, session: Session, ending: EndingView) -> None:
        super().__init__()
        self.session, self.ending = session, ending
        self.opened = monotonic()

    def compose(self) -> ComposeResult:
        end = self.ending
        with Vertical(id="page") as box:
            box.border_title = Content(" THE END ")
            with VerticalScroll(classes="body", can_focus=False):
                yield Static(
                    Content.assemble((end.title.upper(), ".emph"), ("   ★ NEW!" if end.new else "", ".good"))
                )
                yield Static(Content(f"\n{end.text}\n\nYou finish with ${end.money}."))
                if end.echoes:
                    yield Static(Content.assemble(("\nBECAUSE OF YOU", ".accent")))
                    yield Static(Content("\n".join(f"• {line}" for line in end.echoes)), id="echoes")
            if self.session.turning_points():
                yield Pick("Go back in time and choose differently", "back")
            yield Pick("Start a new night", "new")
            yield Pick("Back to the title", "title")

    def on_mount(self) -> None:
        self.call_after_refresh(show_keys, self, 3)

    def on_resize(self) -> None:
        self.call_after_refresh(show_keys, self, 3)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        if self.app.screen is not self or monotonic() - self.opened < READING_SECONDS:
            return
        match event.button.result:
            case "back":
                # The latest choices are the likeliest ones, so they come first.
                points = [Pick(label, point) for point, label in reversed(self.session.turning_points())]
                self.app.push_screen(
                    Page("GO BACK TO...", "Pick a choice. You go back to just before you made it.", *points),
                    self.go_back,
                )
            case "new":
                self.app.play()
            case "title":
                self.action_title()

    def go_back(self, point: object) -> None:
        if isinstance(point, int):
            self.app.start(lambda: self.session.back_to(point))

    def action_title(self) -> None:
        if self.app.screen is self:
            self.app.switch_screen(TitleScreen())


class SmallScreen(Screen[None]):
    BINDINGS = [Binding("q,Q", "app.leave", show=False)]

    def compose(self) -> ComposeResult:
        yield Static(Content("This window is too small.\nPlease make it bigger.\n\nQ to quit"))

    def on_resize(self) -> None:
        self.check()

    def on_screen_resume(self) -> None:
        self.check()

    def check(self) -> None:
        if self.app.screen is self and not self.app.too_small():
            self.dismiss()


class OnLoanApp(App[None]):
    CSS_PATH = "on_loan.tcss"
    TITLE = "Your Eyes Are On Loan"
    ENABLE_COMMAND_PALETTE = False

    def __init__(self, host: Host, *, start_blind: bool = False) -> None:
        super().__init__()
        self.host, self.start_blind = host, start_blind

    def on_mount(self) -> None:
        self.push_screen(TitleScreen())
        self.check_size()

    def on_resize(self) -> None:
        if len(self.screen_stack) > 1:  # the first resize can come before the title is there
            self.call_after_refresh(self.check_size)

    def too_small(self) -> bool:
        return self.size.width < MIN_WIDTH or self.size.height < MIN_HEIGHT

    def check_size(self) -> None:
        if self.too_small() and not any(isinstance(s, SmallScreen) for s in self.screen_stack):
            self.push_screen(SmallScreen())

    # --- starting

    def play(self) -> None:
        """Ask only what has to be asked: nothing at all the very first time."""
        try:
            info = self.host.title()
        except HostError as error:
            self.push_screen(Page("NOT POSSIBLE", str(error), Pick("OK")))
            return
        if info.can_continue:
            self.push_screen(
                Page(
                    "START AGAIN?",
                    "You are in the middle of a night. If you start again, that night is gone.",
                    Pick("Go on with my night", "continue"),
                    Pick("Start again", "again"),
                ),
                lambda pick: (
                    self.start(self.host.resume)
                    if pick == "continue"
                    else self.choose_start(info.played)
                    if pick
                    else None
                ),
            )
        elif info.note:
            self.push_screen(
                Page(
                    "START A NEW GAME?",
                    f"{info.note}\n\nIf you start a new night, that saved game is gone.",
                    Pick("No, leave it"),
                    Pick("Start a new night", "again"),
                ),
                lambda pick: self.choose_start(info.played) if pick else None,
            )
        else:
            self.choose_start(info.played)

    def choose_start(self, played: bool) -> None:
        if self.start_blind:
            self.start(lambda: self.host.new(practice=False, blind=True))
            return
        if not played:
            self.tell_intro()
            return
        self.push_screen(
            Page(
                "A NEW NIGHT",
                "Where do you want to start?",
                Pick("At the shop. I know how to play", "night"),
                Pick("From the very beginning, with the practice", "practice"),
                Pick("HARD: at the shop, with my eyes already off", "hard"),
            ),
            lambda pick: (
                self.tell_intro()
                if pick == "practice"
                else self.start(lambda: self.host.new(practice=False, blind=pick == "hard"))
                if pick
                else None
            ),
        )

    def tell_intro(self) -> None:
        pages = self.host.intro()

        def turn(number: int) -> Callable[[object], None]:
            def then(result: object) -> None:
                if number == len(pages):
                    self.start(lambda: self.host.new(practice=True, blind=False))
                elif result:
                    picks = [Pick("Next", "next") if number + 1 < len(pages) else Pick("Let's go!", "next")]
                    page = Page(
                        pages[number].title,
                        pages[number].text,
                        *picks,
                        picture=PICTURES[number % len(PICTURES)],
                    )
                    self.push_screen(page, turn(number + 1))

            return then

        turn(0)("next")

    def start(self, make: Callable[[], Session]) -> None:
        try:
            screen = GameScreen(make())
        except HostError as error:
            self.push_screen(Page("NOT POSSIBLE", str(error), Pick("OK")))
            return
        self.switch_screen(screen)

    # --- keys that work everywhere

    def action_number(self, number: int) -> None:
        picks = [p for p in self.screen.query(Pick) if p.display]
        if number <= len(picks) and not picks[number - 1].disabled:
            picks[number - 1].press()

    def action_move(self, step: int) -> None:
        """Down reads on to the end of the text and only then moves to the next line. Up is the reverse."""
        picks = [p for p in self.screen.query(Pick) if p.display and not p.disabled]
        body = next(iter(self.screen.query(".body")), None)
        at = picks.index(self.focused) if self.focused in picks else -1
        if body and step > 0 and body.scroll_offset.y < body.max_scroll_y:
            body.scroll_relative(y=2, animate=False)
        elif body and step < 0 and at <= 0 and body.scroll_offset.y > 0:
            body.scroll_relative(y=-2, animate=False)
        elif picks:
            picks[(at + step) % len(picks)].focus()

    def action_page(self, pages: int) -> None:
        for body in self.screen.query(".body, #story"):
            body.scroll_relative(y=pages * max(body.size.height - 1, 1), animate=False)

    def action_leave(self) -> None:
        """Every action is saved already, so there is nothing to ask unless saving failed."""
        game = next((s for s in self.screen_stack if isinstance(s, GameScreen)), None)
        if game is None or not game.view.save_problem:
            self.exit()
            return
        if isinstance(self.screen, Page) and self.screen.heading == "QUIT?":
            return  # already asking
        self.push_screen(
            Page(
                "QUIT?",
                f"{game.view.save_problem}\n\nIf you quit now, this night is lost.",
                Pick("Stay"),
                Pick("Quit", "quit"),
            ),
            lambda pick: self.exit() if pick else None,
        )

    async def action_quit(self) -> None:
        self.action_leave()
