"""Everything that keeps working when the eyes do not: status, sonar, exits, comms."""

from __future__ import annotations

from collections.abc import Iterable

from textual.app import RenderResult
from textual.containers import VerticalScroll
from textual.content import Content
from textual.widget import Widget
from textual.widgets import Static

from on_loan.contracts import AudioCue, OpticsTier, PerceivedExit, PlayerView

# Component classes every screen defines, so view text can be styled without going through markup.
INK = {"accent", "emph", "warn", "faint"}

DIRECTIONS = ("N", "E", "S", "W", "UP", "DOWN")
TALL = 34  # rows from which exits get a second line for their full cue
CUE_ORDER = ("hazard", "patrol", "parcel", "contact", "ambient", "exit")
LEASE_BAR = 8


def lines(parts: Iterable[Content]) -> Content:
    return Content("\n").join(parts)


def key_chip(text: str) -> Content:
    return Content.styled(text, ".accent").stylize("reverse")


def clip(text: str, width: int) -> str:
    return text if len(text) <= width else text[: max(width - 2, 0)].rstrip() + ".."


class StatusStrip(Static):
    def show(self, view: PlayerView) -> None:
        frame, lease = view.frame, view.lease
        wide = self.app.size.width >= 120
        left = lease.minutes_to_change
        filled = LEASE_BAR if left is None else min(left, LEASE_BAR)
        if frame.optics_tier is OpticsTier.REPO_BLACKOUT:
            filled = 0
        bar = "█" * filled + "░" * (LEASE_BAR - filled)
        gap = "   " if wide else "  "
        seal = "[SEALED]" if view.seal_intact else "[COMPROMISED]"
        fuse = "PARCEL BIOMETRIC FUSE: " if wide else ""
        first = Content.assemble(
            ("VEYLAN OPTICS OS v4.2", ".accent"),
            gap,
            (frame.clock_str, ".emph"),
            f"{gap}DROP CUTOFF: 04:00",
            f" ({frame.minutes_remaining}m left)" if wide else "",
            gap,
            (f"{view.credits}₵", ".emph"),
            gap,
            (f"HITS {view.strikes}/2", ".warn" if view.strikes else ""),
            f"{gap}FAVORS {view.favors_owed}",
        )
        second = Content.assemble(
            (f"EYES T{frame.optics_tier.value} {lease.status}", ".emph"),
            " ",
            (bar, ".accent"),
            f" {left}m" if left is not None else "",
            f"{gap}MOD {frame.active_mod.value.replace('_', ' ')}",
            f"{gap}{fuse}",
            (seal, ".accent" if view.seal_intact else ".warn"),
        )
        self.update(lines((first, second)))


class ExitBar(Widget):
    """One line per exit, two when there is height for it. Its cues are the game at Tier 0."""

    exits: tuple[PerceivedExit, ...] = ()
    blind = False

    def show(self, exits: tuple[PerceivedExit, ...], blind: bool) -> None:
        self.exits, self.blind = exits, blind
        self.refresh(layout=True)

    def render(self) -> RenderResult:
        # A dark map gives up two rows, so up to four exits can spell out their cues in any terminal.
        tall = self.app.size.height >= TALL or (self.blind and len(self.exits) <= 4)
        width = self.size.width or self.app.size.width
        label_width = max((len(e.label) for e in self.exits), default=0)
        rows = []
        for exit in self.exits:
            head = f" {exit.direction:<4} {exit.label:<{label_width}} {exit.travel_minutes_display:>3} "
            notes = []
            if exit.locked_reason:
                notes.append((f"LOCKED {exit.locked_reason}", ".warn"))
            if exit.hazard_hint:
                notes.append((f"! {exit.hazard_hint}", ".warn"))
            if exit.is_hidden_shortcut:
                notes.append(("VENT", ".accent"))
            if not tall:
                notes.append((exit.acoustic_cue, ""))
            room = width - len(head) - 3
            row = [key_chip(f" {exit.slot} "), (head, ".emph")]
            for text, style in notes:
                if room > 4:
                    text = clip(text, room)
                    row += [(text, style), "  "]
                    room -= len(text) + 2
            rows.append(Content.assemble(*row))
            if tall:
                rows.append(Content(" " * 9 + clip(exit.acoustic_cue, width - 9)))
        return lines(rows)


class Pane(VerticalScroll):
    """A titled readout. Focus it with Tab to scroll; it never takes the movement keys."""

    def __init__(self, id: str) -> None:
        self.body = Static()
        super().__init__(self.body, id=id)

    def show(self, title: str, parts: Iterable[Content]) -> None:
        self.border_title = Content(title)
        self.body.update(lines(parts))
        self.scroll_home(animate=False)


def compass(view: PlayerView) -> Content:
    """[N] has an exit, !N! has something urgent, a bare letter has neither."""
    exits = {e.direction for e in view.frame.exits}
    urgent = {c.direction for c in view.frame.audio_cues if c.urgent}
    marks = []
    for direction in DIRECTIONS:
        if direction in urgent:
            marks.append((f"!{direction}!", ".warn"))
        elif direction in exits:
            marks.append((f"[{direction}]", ".accent"))
        else:
            marks.append((f" {direction} ", ".faint"))
    return Content.assemble(*(part for mark in marks for part in (mark, " ")))


def cue_line(cue: AudioCue) -> Content:
    where = "HERE" if cue.distance_hops == 0 else f"{cue.direction} {cue.distance_hops} hop"
    if cue.distance_hops > 1:
        where += "s"
    kind = "" if cue.kind in ("exit", "ambient") else f"{cue.kind.upper()} "
    style = ".warn" if cue.urgent else ".accent"
    return Content.assemble((f"{'!! ' if cue.urgent else ''}[{where}] {kind}", style), cue.text)


def show_sonar(pane: Pane, view: PlayerView) -> None:
    cues = sorted(view.frame.audio_cues, key=lambda c: (not c.urgent, CUE_ORDER.index(c.kind)))
    title = "EARWARE SONAR" + (" // LISTENING" if view.frame.listening else "")
    pane.show(title, [compass(view), *map(cue_line, cues)])


def show_room(pane: Pane, view: PlayerView) -> None:
    frame = view.frame
    parts = [Content(frame.current_room_description)]
    parts += [Content.assemble(("TRACE ", ".accent"), n.special_tag) for n in frame.nodes if n.special_tag]
    if not view.seal_intact:
        parts += [Content.assemble(("STILL OPEN ", ".warn"), choice) for choice in view.delivery_choices]
    pane.show(frame.current_room_title, parts)


def message_lines(view: PlayerView) -> list[Content]:
    """Newest first, so the top of the feed is always the news."""
    return [
        Content.assemble(
            (f"{'!! ' if m.urgent else ''}{m.clock_str} {m.sender}: ", ".warn" if m.urgent else ".accent"),
            m.text,
        )
        for m in reversed(view.messages)
    ]
