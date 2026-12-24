# Your Eyes Are On Loan

A cyberpunk terminal game where the screen is your character's eyesight, and the lease on those eyes has just bounced.

It is 02:30 in Sector 9. You have a sealed cylinder, 110₵ and until 04:00 to reach Pier 9. Two moves in, your payment fails. Signs go first, then the map fills with billing notices, then everything goes dark. You can pay to see, borrow someone else's hardware, take your employer's offer, or learn to walk by ear.

## Play

You need [uv](https://docs.astral.sh/uv/). It uses a Python 3.12 or newer that you already have, or downloads one.

```
git clone https://github.com/sbharatwaj3/eyes-on-loan
cd eyes-on-loan
uv sync --locked
uv run --locked on-loan
```

The game needs no network once installed. Use a terminal of at least 80x24; 140x40 is roomier.

| Flag | What it does |
|---|---|
| `--start-blind` | Challenge mode: your optics are gone from the first minute |
| `--seed N` | Replay a specific night. Patrol positions and hazard timing depend on the seed |
| `--reduced-motion` | No animated static (`M` toggles it in game) |
| `--ledger-path PATH` | Use a different save file |
| `--reset-ledger` | Erase run history and the saved run, after you type `yes` |

**"An Application Control policy has blocked this file" (error 4551):** Windows Smart App Control rejects the unsigned Python that uv downloads. Install Python from [python.org](https://www.python.org/downloads/), delete the `.venv` folder, and run the game again.

## Controls

| Key | Action | Cost |
|---|---|---|
| `W` `A` `S` `D` / arrows | Move north, west, south, east | the exit's minutes |
| `1`-`6` | Take a numbered exit, including up and down | the exit's minutes |
| `Space` | Active Listen: hear two hops out and which way patrols are heading | 1 min |
| `.` | Wait | 2 min |
| `C` | Comms: call contacts, trade, ask for directions | 2 min per deal |
| `H` | Switch borrowed hardware | 1 min |
| `R` | Pay 40₵ for ten minutes of full sight | 1 min |
| `P` | Inspect the parcel | free |
| `Shift+P` | Break the seal (asks first; also a button under `P`) | 1 min |
| `?` / `M` / `Q` | Help / reduced motion / save and quit | free |

## How not to get caught

- Patrols move one step for every timed action you take, whatever it costs in minutes.
- Your move is judged **after** they step. The place a patrol is leaving is safe. The place it is heading for is not.
- Lasers, drone sweeps and steam purges run on a cycle. The cue always describes your *next* action.
- One intercept throws you back and costs five minutes. The second ends the run.
- Blind? Listen, then move. Call whoever works the ground you are standing on and ask the way.

There are three routes, several ways to cross between them, and six endings. The title screen counts the endings you have found.

## Saves

Run history and one saved run live in `~/.on_loan/ledger.db` (on Windows, `C:\Users\<you>\.on_loan\ledger.db`). The game saves after every action, so closing the window loses nothing; `Q` saves and quits. Continue appears on the title screen, and starting a new run asks before it replaces a saved one. A file the game does not recognise is reported and never overwritten.

## Tested on

Windows 11 with Python 3.12 and 3.14: in the Claude desktop app's terminal panel, and driven key by key through a Windows console at 80x24, 120x30 and 140x40. Windows Terminal, macOS and Linux have not been tried.

## Development

```
uv run --locked pytest -v
uv run --locked ruff check .
```

`world/` holds the truth, `implants/` turns it into what the player perceives, `narrative/` holds the writing, deals, endings and saves, `tui/` draws only the sanitized view, and `engine.py` is the one place state changes. The map is `src/on_loan/data/sector9.yaml` and all the writing is in `src/on_loan/data/dialogues.yaml`.

Design documents: [spec](docs/superpowers/specs/eyes-on-loan-spec.md), [plan](docs/superpowers/plans/eyes-on-loan-plan.md), and [where the game departs from the spec](docs/DEVIATIONS.md).
