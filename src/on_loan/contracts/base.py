from pydantic import BaseModel, ConfigDict

START_CLOCK_MINUTES = 2 * 60 + 30  # 02:30


class FrozenModel(BaseModel):
    """Immutable model. Subclasses use tuples and frozensets only, never lists or dicts."""

    model_config = ConfigDict(frozen=True, extra="forbid")


def clock_str(elapsed_minutes: int) -> str:
    """Elapsed minutes since 02:30 as an in-world HH:MM clock."""
    hours, minutes = divmod(START_CLOCK_MINUTES + elapsed_minutes, 60)
    return f"{hours % 24:02d}:{minutes:02d}"
