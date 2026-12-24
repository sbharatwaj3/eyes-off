"""A player with no map: decides from the PlayerView alone, by ear and by asking Kestrel."""

import re

from on_loan.contracts import PlayerView

OPPOSITE = {"N": "S", "S": "N", "E": "W", "W": "E", "UP": "DOWN", "DOWN": "UP"}
SPOKEN = {"north": "N", "south": "S", "east": "E", "west": "W", "up": "UP", "down": "DOWN"}


class BlindBot:
    """Yields one decision per view: "ask", "listen", or a direction to walk."""

    def __init__(self) -> None:
        self.way: str | None = None  # where Kestrel said to go from here
        self.came_from: str | None = None
        self.asked = False
        self.heading: str | None = None
        self.moves = 0
        self.strikes = 0
        self.heard = False

    def decide(self, view: PlayerView) -> str:
        moves = sum(e.kind == "move" for e in view.events)
        if moves > self.moves:
            self.moves, self.way, self.came_from = moves, None, OPPOSITE[self.heading]
        if view.strikes > self.strikes:  # driven back: this is a different room now
            self.strikes, self.way, self.came_from, self.asked = view.strikes, None, None, False
        if self.asked:
            reply = next(m.text.lower() for m in reversed(view.messages) if "Kestrel" in m.sender)
            word = re.search(r"\b(north|south|east|west|up|down)\b", reply)
            self.way, self.asked = SPOKEN[word[1]], False

        cues = view.frame.audio_cues
        patrols = [c for c in cues if c.kind == "patrol"]
        near = [c for c in patrols if c.distance_hops <= 1]
        if self.moves == 0 and self.way:
            # Nothing patrols the kiosk. Directions in hand, wait until the jingling Enforcer has gone by.
            jingling = any("keys" in c.text for c in patrols)
            self.heard |= jingling
            if jingling or not self.heard:
                return "listen"
        if not view.frame.listening and (near or self.way):
            return "listen"
        coming = any("coming to you" in c.text for c in patrols)
        if self.way is None:
            if coming and self.came_from:
                return self._walk(self.came_from)
            self.asked = True
            return "ask"
        blocked = any(
            c.direction == self.way or (c.direction == "HERE" and f"moving {self.way}" in c.text)
            for c in patrols
        ) or any(c.kind == "hazard" and c.direction == self.way and "scream" in c.text for c in cues)
        if not blocked:
            return self._walk(self.way)
        return self._walk(self.came_from) if coming and self.came_from else "listen"

    def _walk(self, direction: str) -> str:
        self.heading = direction
        return direction
