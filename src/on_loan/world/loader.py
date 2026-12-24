from __future__ import annotations

from on_loan.contracts import WorldData


class WorldLoadError(ValueError):
    """The scenario file is malformed; the message names the offending item."""


def parse_world(text: str) -> WorldData:
    """Safely parse and validate scenario YAML."""
    raise NotImplementedError


def load_world() -> WorldData:
    """Load the packaged sector9.yaml, independent of the working directory."""
    raise NotImplementedError
