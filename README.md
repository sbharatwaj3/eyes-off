# Eyes Off

A choose-your-own-adventure sneaking game for the terminal. The screen is your eyesight, and the rent on your eyes is late.

In this city nobody owns their eyes. They rent them from a company called VEX. Tonight you take one job: bring one box to Pier 9 in 75 minutes. Three ways across the city, 20 endings, and everyone you meet remembers what you did.

You need no instructions. The game starts with a short practice, and a friend tells you everything on the way.

## Play

You need [uv](https://docs.astral.sh/uv/). It uses a Python 3.12 or newer that you already have, or downloads one.

```
git clone https://github.com/sbharatwaj3/eyes-on-loan
cd eyes-on-loan
uv tool install --editable .
eyesoff
```

`eyesoff` now works from any folder (if the command is not found, run `uv tool update-shell` and open a new terminal). It runs the game from the folder you cloned, so keep that folder. To remove the command: `uv tool uninstall eyesoff`. To play without installing: `uv run --locked eyesoff`.

The game needs no network once installed. Use a terminal of at least 80x24; 140x40 is roomier.

| Flag | What it does |
|---|---|
| `--start-blind` | Hard mode: your eyes are off from the first minute |
| `--seed N` | Play a certain night again |
| `--ledger-path PATH` | Use a different save file |
| `--reset-ledger` | Erase the endings you found and the saved night, after you type `yes` |

**"An Application Control policy has blocked this file" (error 4551):** Windows Smart App Control rejects the unsigned Python that uv downloads. Install Python from [python.org](https://www.python.org/downloads/), delete the `.venv` folder, and run the game again.

## How it works

Everything you can do is in one list. Arrow keys and Enter, a number, or the mouse. `H` asks your friend Tiko what to do, `?` shows the rules, `Q` quits.

- Every road says **SAFE** or **DANGER**. Everyone takes one step whenever you walk or wait, so danger walks away if you let it.
- When your eyes go blurry you lose the names of places, and you go by the sounds. When they go off, roads say **?** until you stop and listen.
- You can be caught once. The second time the night is over.
- After an ending you can go back to any choice and take the other way.

The full story, with every secret in it, is in [docs/STORY.md](docs/STORY.md).

## Saves

The game saves after every action in `~/.on_loan/ledger.db` (on Windows, `C:\Users\<you>\.on_loan\ledger.db`), so closing the window loses nothing. A file the game does not know is reported and left as it is.

## Tested on

Windows 11 with Python 3.12 and 3.14. macOS and Linux have not been tried.

## Development

```
uv run --locked pytest
uv run --locked ruff check .
```

`world/` holds the truth, `implants/` turns it into what you can see or hear, `narrative/` picks the texts, answers and endings, `engine.py` is the one place where anything changes, and `tui/` draws it. The maps are in `src/on_loan/data/city.yaml`, and the whole story with all its branches is in `src/on_loan/data/story.yaml`.

The game began from a [written spec](docs/superpowers/specs/eyes-on-loan-spec.md). [Where it went another way](docs/DEVIATIONS.md) says what changed and why.
