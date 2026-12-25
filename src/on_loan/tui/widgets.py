from __future__ import annotations

from rich.cells import cell_len
from textual.content import Content
from textual.geometry import Size
from textual.widget import Widget
from textual.widgets import Button

from on_loan.contracts import Choice, Map

INK = {"accent", "emph", "warn", "good", "faint"}
STATUS_INK = {"SAFE": ".good", "DANGER": ".warn", "?": ".emph", "LOCKED": ".faint"}


class Pick(Button):
    """One line you can pick. The bright one with the arrow is the one ENTER takes."""

    def __init__(self, label: str = "", result: object = None, number: int = 0) -> None:
        super().__init__(label, compact=True)
        self.result, self.number, self.right = result, number, Content("")
        self.active_effect_duration = 0  # the effect swallows key presses while it lasts
        self.styles.line_pad = 0  # the stylesheet does not accept a zero here

    def offer(self, choice: Choice, number: int) -> None:
        self.result, self.number = choice.action, number
        self.label = Content(choice.label)
        self.disabled = not choice.enabled
        status = Content("")
        if choice.status:
            # At most "DANGER collector": the column is as wide as that.
            text = f"{choice.status} {choice.why}".strip()
            status = Content.styled(f"{text:<16}", STATUS_INK[choice.status])
        elif choice.why:
            status = Content.styled(choice.why, ".warn")
        gap = "  " if choice.cost and status.plain else ""
        self.right = Content.assemble(choice.cost, gap, status)

    def get_content_height(self, container: Size, viewport: Size, width: int) -> int:
        return self.line(width).plain.count("\n") + 1

    def render(self) -> Content:
        return self.line(self.content_size.width)

    def line(self, width: int) -> Content:
        left = Content.assemble(
            "► " if self.has_focus else "  ", f"{self.number}  " if self.number else "", self.label
        )
        gap = width - cell_len(left.plain) - cell_len(self.right.plain)
        if not self.right.plain:
            return left
        # Plain when focused: the bright bar has its own ink, and the words say it all.
        right = Content(self.right.plain) if self.has_focus else self.right
        if gap < 1:  # a long line keeps its cost, on a second row
            return Content.assemble(left, "\n     ", right)
        return Content.assemble(left, " " * gap, right)


class Picture(Widget):
    """The city map, or the dark."""

    COMPONENT_CLASSES = {"line", "name", "number", "you", "goal", "danger", "friend", "ad", "dark", "message"}

    def __init__(self, **kwargs) -> None:
        super().__init__(**kwargs)
        self.map: Map | None = None

    def show(self, map: Map | None) -> None:
        self.map = map
        self.refresh()

    def render(self) -> Content:
        width, height = self.size
        if self.map is None:
            words = ["", "YOUR EYES ARE OFF", "", "You can't see the map. You can still LISTEN.", ""]
            rows = [w.center(width) for w in words]
            rows = ["░" * width] * ((height - len(rows)) // 2) + rows
            rows += ["░" * width] * (height - len(rows))
            rows = rows[:height]
            styled = (
                Content.styled(r, self.get_visual_style("dark" if "░" in r else "message")) for r in rows
            )
            return Content("\n").join(styled)
        map_width = min(max(len(row) for row in self.map.rows) + 6, width)  # room for a tag at the right edge
        left = max((width - map_width) // 2, 0)
        cells = [[(char, "line") for char in row.ljust(map_width)] for row in self.map.rows]
        for row in cells:
            for x, (char, _) in enumerate(row):
                if char.isalnum() or char == "░":
                    row[x] = (char, "name")
        for tag in self.map.tags:
            for x, char in enumerate(tag.text, min(tag.x, map_width - len(tag.text))):
                if x >= 0:
                    cells[tag.y][x] = (char, tag.kind)
        top = max((height - len(cells)) // 2, 0)
        lines = [Content("")] * top
        for row in cells[: height - top]:
            parts: list = [" " * left]
            x = 0
            while x < len(row):
                end = x
                while end < len(row) and row[end][1] == row[x][1]:
                    end += 1
                text = "".join(char for char, _ in row[x:end])
                parts.append((text, self.get_visual_style(row[x][1])))
                x = end
            lines.append(Content.assemble(*parts))
        return Content("\n").join(lines)
