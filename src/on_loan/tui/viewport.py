"""The map, as far as the lease allows."""

from __future__ import annotations

import textwrap
from itertools import groupby
from random import Random

from textual.content import Content
from textual.reactive import reactive
from textual.widget import Widget

from on_loan.contracts import OcclusionRect, PerceivedFrame, PerceivedLink, PerceivedNode, ViewportMode

HEADINGS = {"N": "^", "S": "v", "E": ">", "W": "<", "UP": "/", "DOWN": "\\", "HOLD": "="}

UP, DOWN, LEFT, RIGHT = 1, 2, 4, 8
# Indexed by the sum of the arms a cell joins. A four-way cell is two lines passing, not a junction.
PLAIN = " │││─┘┐┤─└┌├─┴┬│"
SHAPES = {
    "open": PLAIN,
    "locked": " ║║║═╝╗╣═╚╔╠═╩╦║",
    "hazard": " ┆┆┆┄┘┐┤┄└┌├┄┴┬┆",
    "vent": " " + ":" * 15,
}
MARKS = {"locked": "X", "hazard": "!", "vent": "~"}

# Grid points a link passes through on its way from its first key to its second. Links missing here
# run straight, or along the upper row and then down. Chosen so that no two links share a run.
BENDS = {
    ("c2r3", "c3r2"): ((3, 3),),
    ("c9r2", "c10r4"): ((9, 4),),
    ("c2r3", "c1r5"): ((2, 5),),
    ("c1r5", "c3r6"): ((1, 6),),
    ("c8r6", "c10r4"): ((10, 6),),
    ("c2r3", "c1r1"): ((2, 2), (1, 2)),
}


class Canvas:
    """A character grid where every cell carries a component class."""

    def __init__(self, width: int, height: int) -> None:
        self.width, self.height = width, height
        self.cells = [[(" ", "")] * width for _ in range(height)]

    def put(self, x: int, y: int, text: str, style: str) -> None:
        if 0 <= y < self.height:
            for i, char in enumerate(text, x):
                if 0 <= i < self.width:
                    self.cells[y][i] = (char, style)

    def content(self, widget: Widget) -> Content:
        rows = []
        for row in self.cells:
            runs = groupby(row, key=lambda cell: cell[1])
            # Full styles, not ".name" spans: Textual drops the background of those.
            parts = (
                ("".join(char for char, _ in run), widget.get_visual_style(name) if name else "")
                for name, run in runs
            )
            rows.append(Content.assemble(*parts))
        return Content("\n").join(rows)


class OcularViewport(Widget):
    COMPONENT_CLASSES = {
        "line",
        "locked",
        "hazard",
        "vent",
        "node",
        "ghost",
        "label",
        "player",
        "goal",
        "patrol",
        "stamp",
        "bill",
        "static",
        "static-dim",
        "static-text",
    }

    frame: reactive[PerceivedFrame | None] = reactive(None)
    tick = reactive(0)

    def on_mount(self) -> None:
        self._timer = self.set_interval(1 / 5, self._advance, pause=True)
        self.watch(self.app, "reduced_motion", self._sync_timer)

    def _advance(self) -> None:
        self.tick += 1

    @property
    def dark(self) -> bool:
        return self.frame is not None and self.frame.viewport_mode is ViewportMode.BLACKOUT

    def watch_frame(self) -> None:
        self._sync_timer()

    def _sync_timer(self) -> None:
        if self.dark and not self.app.reduced_motion:
            self._timer.resume()
        else:
            self._timer.pause()

    def render(self) -> Content:
        canvas = Canvas(*self.size)
        if self.dark:
            self._draw_static(canvas)
        elif self.frame:
            self._draw_map(canvas, self.frame)
        return canvas.content(self)

    def _draw_static(self, canvas: Canvas) -> None:
        rng = Random(self.tick)
        sweep = self.tick % (canvas.height + 4)
        for y in range(canvas.height):
            glyphs = "▓▓▒░" if y == sweep else " ░▒▓" if y % 2 else "  ░▒"
            line = "".join(rng.choices(glyphs, k=canvas.width))
            canvas.put(0, y, line, "static" if y % 2 or y == sweep else "static-dim")
        notice = ("", "NO SIGNAL", "", "OPTIC LEASE", "REPOSSESSED", "")
        top = (canvas.height - len(notice)) // 2
        for y, line in enumerate(notice, top):
            canvas.put((canvas.width - 15) // 2, y, line.center(15), "static-text")

    def _draw_map(self, canvas: Canvas, frame: PerceivedFrame) -> None:
        # The last column keeps room for a label and the last row for the line under a node.
        step_x, step_y = (canvas.width - 8) / 10, (canvas.height - 2) / 6
        room = int(2 * step_x) - 2  # cells right of a node before its nearest possible neighbour

        def at(x: float, y: float) -> tuple[int, int]:
            return 1 + round(x * step_x), round(y * step_y)

        nodes = {node.key: node for node in frame.nodes}
        for node in frame.nodes:
            if not node.visible_geometry:
                x, y = at(node.grid_x, node.grid_y)
                for dy, edge in enumerate(("┌┄┐", "┆ ┆", "└┄┘"), -1):
                    canvas.put(x - 1, y + dy, edge, "ghost")

        self._draw_links(canvas, frame.links, nodes, at)

        for node in frame.nodes:
            x, y = at(node.grid_x, node.grid_y)
            if node.visible_geometry:
                canvas.put(x + 1, y + 1, shorten_label(node.display_label, room), "label")
            if node.patrol_marker:
                marker = shorten_marker(node.patrol_marker, node.patrol_heading, room)
                canvas.put(x + 1, y, marker, "patrol")
            if node.is_destination:
                canvas.put(x, y, "╬", "goal")
            elif node.visible_geometry:
                canvas.put(x, y, "█", "node")

        if frame.status_watermark:
            canvas.put(canvas.width - len(frame.status_watermark), 0, frame.status_watermark, "stamp")

        for rect in frame.occlusions:
            # A node owns the 1/11 by 1/7 of the picture around it, so boxes line up with grid cells.
            left, top = at(rect.x_pct * 11 - 0.5, rect.y_pct * 7 - 0.5)
            right, bottom = at((rect.x_pct + rect.w_pct) * 11 - 0.5, (rect.y_pct + rect.h_pct) * 7 - 0.5)
            self._draw_bill(canvas, rect, max(left, 0), max(top, 0), right, bottom)

        for node in frame.nodes:
            if node.is_current:  # last: nothing may ever hide where you stand
                canvas.put(*at(node.grid_x, node.grid_y), "@", "player")

    @staticmethod
    def _draw_links(
        canvas: Canvas, links: tuple[PerceivedLink, ...], nodes: dict[str, PerceivedNode], at
    ) -> None:
        arms: dict[tuple[int, int], int] = {}
        kinds: dict[tuple[int, int], str] = {}
        marks = []
        for link in links:
            a, b = nodes[link.a_key], nodes[link.b_key]
            path = _trace([at(*point) for point in _route(a, b)])
            for (x, y), (next_x, next_y) in zip(path, path[1:], strict=False):
                out, back = (
                    ((RIGHT, LEFT) if next_x > x else (LEFT, RIGHT))
                    if next_y == y
                    else ((DOWN, UP) if next_y > y else (UP, DOWN))
                )
                arms[x, y] = arms.get((x, y), 0) | out
                arms[next_x, next_y] = arms.get((next_x, next_y), 0) | back
            for cell in path:
                kinds[cell] = link.kind if kinds.get(cell, link.kind) == link.kind else "open"
            if link.kind in MARKS:
                # Beside the right-hand node, where neither label nor patrol marker can cover it.
                marks.append((path[-2] if b.grid_x >= a.grid_x else path[1], link.kind))
        for (x, y), mask in arms.items():
            kind = kinds[x, y]
            canvas.put(x, y, SHAPES[kind][mask], "line" if kind == "open" else kind)
        for (x, y), kind in marks:
            canvas.put(x, y, MARKS[kind], kind)

    @staticmethod
    def _draw_bill(canvas: Canvas, rect: OcclusionRect, left: int, top: int, right: int, bottom: int) -> None:
        # Wide enough for its longest word, even where the map is small.
        width = min(max(right - left, 13), canvas.width)
        left = min(left, canvas.width - width)
        height = min(bottom, canvas.height) - top
        if height < 1:
            return
        text = [
            row for part in rect.banner_text.split("//") for row in textwrap.wrap(part.strip(), width - 2)
        ]
        framed = len(text) <= height - 2
        body = height - 2 if framed else height  # too low for a full border: keep the words
        last = max(body, 3)  # the third row is the price, so a low box drops the first row, not that one
        text = [""] * ((body - len(text)) // 2) + text[:last][-body:]
        text += [""] * (body - len(text))
        lines = [f"┃{line.center(width - 2)}┃" for line in text]
        if framed:
            lines = [f"┏{'━' * (width - 2)}┓", *lines, f"┗{'━' * (width - 2)}┛"]
        for y, line in enumerate(lines, top):
            canvas.put(left, y, line, "bill")


def _route(a: PerceivedNode, b: PerceivedNode) -> list[tuple[int, int]]:
    start, end = (a.grid_x, a.grid_y), (b.grid_x, b.grid_y)
    if bends := BENDS.get((a.key, b.key)):
        return [start, *bends, end]
    if bends := BENDS.get((b.key, a.key)):
        return [start, *reversed(bends), end]
    corner = (end[0] if start[1] < end[1] else start[0], min(start[1], end[1]))
    return [start, corner, end]


def _trace(points: list[tuple[int, int]]) -> list[tuple[int, int]]:
    """Every cell along an orthogonal polyline, each once."""
    path = [points[0]]
    for to_x, to_y in points[1:]:
        x, y = path[-1]
        while (x, y) != (to_x, to_y):
            x += (to_x > x) - (to_x < x)
            y += (to_y > y) - (to_y < y)
            path.append((x, y))
    return path


def shorten_label(label: str, room: int) -> str:
    if label.startswith("["):
        return ("▒" if "NO TEXT" in label else "▓") * 4
    return label[:room]


def shorten_marker(marker: str, heading: str | None, room: int) -> str:
    """Kind and heading in at most `room` cells: GUARD>, G+R>, LAG:-2T, (RF)."""
    if marker == "RF":
        return "(RF)"
    arrow = HEADINGS.get(heading, "")
    if len(marker) + len(arrow) > room:
        kinds = marker.split("+")
        marker = "+".join(kind[0] for kind in kinds) if len(kinds) > 1 else marker.split(":")[0]
    return (marker + arrow)[:room]
