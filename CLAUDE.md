# EYES OFF — Agent Operating Rules

## The one rule above all
Someone who has never seen the game, and reads like an eight-year-old, must always know three things: what the goal is, what they can do now, and why something happened. The puzzle may be hard. The question may never be unclear.

- Everything the player can do is a line in one list. No action hides behind a key.
- Every road says `SAFE`, `DANGER`, `LOCKED` or `?`. The label and the rule are the same function (`world.danger`), so a label is never wrong.
- New ideas come one at a time, from a character, at the moment they matter.
- Every choice that gives a flag shows up again: in what you can do, in the ending, or in a "because of you" line.
- Short words and short sentences. `tests/test_rules.py` checks the reading level.

## Architecture
- `world/` holds the truth; `implants/` turns it into what the player can see or hear; `narrative/` picks texts, answers, hints and endings; `engine.py` is the only place state changes; `tui/` draws a `View` and sends back an action, and never sees a `State`.
- A save is the list of actions. It is replayed on load, and "go back in time" replays a part of it. So the engine must stay deterministic, and `revision` in `story.yaml` must change whenever the rules, the map or the choices do.
- All writing and all branching is in `data/story.yaml`; the maps are in `data/city.yaml`. `docs/STORY.md` explains them.
- The tunnels must stay winnable on every night with the eyes off from the start, without paying or owing anyone. The tests check all nights.

## Verification Commands
- Run full test suite: `uv run --locked pytest`
- Lint check: `uv run --locked ruff check .`
- Launch game: `uv run --locked eyesoff`
- Launch hard mode: `uv run --locked eyesoff --start-blind`
