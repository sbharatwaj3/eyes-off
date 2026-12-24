"""Dialogs. Each one dismisses with a result once, or with None when cancelled."""

from __future__ import annotations

from collections.abc import Sequence
from time import monotonic

from textual.app import ComposeResult
from textual.binding import Binding
from textual.containers import Vertical, VerticalScroll
from textual.content import Content
from textual.screen import ModalScreen
from textual.widget import Widget
from textual.widgets import Button, Static

from on_loan.contracts import (
    COMM_MINUTES,
    CRACK_MINUTES,
    RENEW_MINUTES,
    RENEWAL_COST,
    SWAP_MINUTES,
    CommActionCommand,
    CommMessage,
    HardwareMod,
    PlayerView,
    SwapHardwareCommand,
)

from .radar import INK, TALL, lines, message_lines

READING_SECONDS = 0.5  # a key meant for the last screen must not dismiss news unread

# Priority, or a dialog's scrolling body takes the arrows and its choices cannot be reached.
MENU_KEYS = [
    Binding("up,left", "app.focus_previous", show=False, priority=True),
    Binding("down,right", "app.focus_next", show=False, priority=True),
    Binding("pageup", "app.page(-1)", show=False, priority=True),
    Binding("pagedown", "app.page(1)", show=False, priority=True),
]


def just_arrived(since: float) -> bool:
    return monotonic() - since < READING_SECONDS


class Choice(Button):
    """A one-line button that carries its result and marks focus with a pointer, not only color."""

    def __init__(self, label: str, result: object = None, *, disabled: bool = False) -> None:
        super().__init__(Content(label), disabled=disabled, compact=True)
        self.result = result
        self.active_effect_duration = 0  # the effect swallows key presses while it lasts

    def render(self) -> Content:
        return Content.assemble(">> " if self.has_focus else "   ", self.label)


class Dialog(ModalScreen[object]):
    COMPONENT_CLASSES = INK
    BINDINGS = [*MENU_KEYS, Binding("escape", "close", show=False)]
    AUTO_FOCUS = "Choice"

    def __init__(self, title: str, body: list[Content | Widget], *choices: Choice) -> None:
        super().__init__()
        self.heading = title
        self.body = [part if isinstance(part, Widget) else Static(part) for part in body]
        self.choices = choices

    def compose(self) -> ComposeResult:
        with Vertical(id="dialog") as box:
            box.border_title = Content(self.heading)
            yield VerticalScroll(*self.body, classes="body", can_focus=False)
            yield from self.choices

    def on_mount(self) -> None:
        self.set_class(self.app.size.height >= TALL, "-tall")
        # Seen through the same eyes as the screen underneath.
        self.add_class(*(c for c in self.app.screen_stack[-2].classes if c.startswith("mode-")))
        self.call_after_refresh(self._show_top)

    def _show_top(self) -> None:
        """Focus scrolls to the first open choice; go back up as far as that choice stays in view."""
        self.query_one(".body").scroll_home(animate=False)
        if self.focused:
            self.focused.scroll_visible(animate=False)

    def finish(self, result: object) -> None:
        # A second key press can arrive after this dialog is off the stack. It must not count, and
        # must not pop whatever is underneath.
        if self.app.screen is self:
            self.dismiss(result)

    def on_button_pressed(self, event: Button.Pressed) -> None:
        self.finish(event.button.result)

    def action_close(self) -> None:
        self.finish(None)


class IncomingModal(Dialog):
    """New messages, in the order they came. The feed on the HUD is too small to carry the story."""

    def __init__(self, messages: Sequence[CommMessage]) -> None:
        super().__init__("INCOMING", [Content("\n\n").join(message_lines(messages))], Choice("Close"))
        self.arrived = monotonic()

    def finish(self, result: object) -> None:
        if not just_arrived(self.arrived):
            super().finish(result)


class SaveFailedModal(Dialog):
    def __init__(self, error: str) -> None:
        super().__init__(
            "SAVE FAILED",
            [Content(error), Content("Quitting now loses this run.")],
            Choice("Stay in the run"),
            Choice("Quit without saving", True),
        )


class RenewModal(Dialog):
    def __init__(self, view: PlayerView) -> None:
        lease = view.lease
        body = [Content.assemble("Sight: ", (lease.status, ".emph"), f"   Balance: {view.credits}₵")]
        if lease.can_renew:
            body.append(
                Content(
                    f"{RENEWAL_COST}₵ buys 10 minutes of full sight. The payment takes {RENEW_MINUTES} "
                    "minute to clear. Paid renewals go on your record."
                )
            )
            if view.frame.active_mod is not HardwareMod.NONE:
                body.append(
                    Content.assemble(("NOTE ", ".warn"), "Borrowed hardware is wired in. You ")
                    + Content("will not see it until you swap back to your own optics (H).")
                )
            choices = [Choice(f"Pay {RENEWAL_COST}₵", True), Choice("Cancel")]
        else:
            body.append(Content.assemble(("REFUSED ", ".warn"), lease.renew_blocked_reason or ""))
            choices = [Choice("Close")]
        super().__init__("EMERGENCY RENEWAL", body, *choices)


class HardwareModal(Dialog):
    def __init__(self, view: PlayerView) -> None:
        body: list[Content | Widget] = [
            Content(f"One slot. A swap takes {SWAP_MINUTES} minute, and each strip replaces what you see.")
        ]
        for item in view.hardware:
            name = "Bare Veylan optics" if item.mod is HardwareMod.NONE else item.name
            if item.active:
                name += "  (EQUIPPED)"
            body.append(Choice(name, SwapHardwareCommand(mod=item.mod), disabled=item.active))
            body.append(Static(Content(item.description), classes="note"))
        super().__init__("HARDWARE SLOT", body, Choice("Close"))


class CommModal(Dialog):
    def __init__(self, view: PlayerView) -> None:
        body: list[Content | Widget] = [
            Content(f"Each deal takes {COMM_MINUTES} minutes, and patrols move while you talk.")
        ]
        for contact in view.contacts:
            body.append(Content.assemble((contact.name, ".accent"), f"  {contact.subtitle}"))
            for option in contact.options:
                command = CommActionCommand(contact=contact.contact, option_id=option.id)
                label = f"{option.label}  ({option.cost_summary})"
                body.append(Choice(label, command, disabled=not option.available))
                if option.unavailable_reason:
                    body.append(Static(Content(f"NO: {option.unavailable_reason}"), classes="note"))
        body += [
            Content.assemble(("\nLOG, NEWEST FIRST", ".accent")),
            lines(message_lines(reversed(view.messages))),
        ]
        super().__init__("COMM DIALER // FAVOR LEDGER", body, Choice("Close"))


class ParcelModal(Dialog):
    """Dismisses with True to go on to the crack confirmation."""

    BINDINGS = [Binding("P,shift+p", "crack", show=False)]

    def __init__(self, view: PlayerView, reading: str) -> None:
        self.sealed = view.seal_intact
        fuse = ("INTACT", ".accent") if self.sealed else ("BROKEN", ".warn")
        body = [
            Content.assemble("PARCEL BIOMETRIC FUSE: ", fuse),
            Content(reading),
            Content.assemble(("\nWAYS TO END THE RUN", ".accent")),
            *(Content(f"- {choice}") for choice in view.delivery_choices),
        ]
        choices = [Choice("Close")]
        if self.sealed:
            choices.append(Choice("Crack the seal (Shift+P)", True))
        super().__init__("PARCEL INSPECTION", body, *choices)

    def action_crack(self) -> None:
        if self.sealed:
            self.finish(True)


class CrackSealModal(Dialog):
    def __init__(self) -> None:
        body = [
            Content.assemble(("THIS CANNOT BE UNDONE.", ".warn")),
            Content(
                f"Cracking the fuse takes {CRACK_MINUTES} minute. Sable will not pay for an open "
                "cylinder. Sending the manifest to VexCorp is a separate step."
            ),
        ]
        super().__init__("CRACK BIOMETRIC SEAL", body, Choice("Cancel"), Choice("Crack the seal", True))


HELP = """\
W A S D / arrows  north, west, south, east
1-6               take the exit with that number, UP and DOWN too
SPACE             listen: 1 minute, two hops and patrol headings
.                 wait: 2 minutes
R  renew sight    H  swap hardware     C  comms and favors
C deals take 2 minutes each, even the free ones.
P  parcel         SHIFT+P  crack the seal (also a button under P)
M  less motion    Q  save and quit
TAB, PGUP, PGDN   pick a pane and scroll it

MAP
@ you    ╬ drop    █ place    ┆ ┆ too far to resolve
▓▓▓▓ sign not licensed    ▒▒▒▒ sign this eye cannot read
═X═ locked    ┄!┄ hazard    ::~ vent
GUARD> is a patrol and where it steps next. G+R is two of them.
^ north  v south  > east  < west  / up  \\ down  = holding
Patrols move as you move. Do not step where one points.

SONAR
[N] an exit that way    !N! something urgent that way"""


class HelpModal(Dialog):
    def __init__(self) -> None:
        super().__init__("FIELD CARD", [Content(HELP)], Choice("Close"))
