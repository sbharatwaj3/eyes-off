# ON-LOAN — Agent Operating Rules

## Architecture Invariants
- `src/on_loan/contracts/` is FROZEN after Wave 0. Parallel agents MUST NOT edit `src/on_loan/contracts/`, `pyproject.toml`, or sibling module directories.
- Strict separation of concerns: `world/` holds objective ground truth; `implants/` transforms ground truth into `PerceivedFrame`; `tui/` renders only the sanitized public player view and never inspects hidden `GroundTruthState` directly.
- Narrative prose must stay sharp, concrete, and atmospheric—avoid generic cyberpunk clichés or walls of text (keep room descriptions to 2–4 punchy sentences).
- Route B (Service Underbelly) MUST remain mathematically completable before 04:00 at Optics Tier 0 with zero paid renewals.

## Verification Commands
- Run full test suite: `uv run --locked pytest -v`
- Lint check: `uv run --locked ruff check .`
- Launch game: `uv run --locked on-loan`
- Launch blind challenge mode: `uv run --locked on-loan --start-blind`
