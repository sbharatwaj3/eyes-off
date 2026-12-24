# MASTER EXECUTION PROMPT: ON-LOAN — "Your Eyes Are On Loan" Diegetic Cyberpunk Terminal Experience

> **EXECUTION DIRECTIVE FOR CLAUDE CODE**
> Build the complete project described here in the current repository. Begin with Wave 0 and use the listed Superpowers skills where installed. Make routine, reversible decisions during the run. Surface a concrete blocker only when progress requires missing authorization, credentials, or an unavailable dependency. Report any verification you could not perform.

### Repository and orchestration rules

- Read the current directory's instructions and inspect Git status first. Initialize Git only for a new project. Work from the current authorized base or an isolated integration branch. Preserve existing work, never switch or commit over unrelated changes, and keep integration local unless the user explicitly requests a push or PR.
- In Wave 0, freeze the shared data types, cross-module API signatures, fixture data, and file ownership together. Register module shells so each worktree compiles and tests independently from the same base. When authors need shared data, publish a minimal synthetic fixture with realistic identities, states, and failure cases before dispatch. The lead may amend a demonstrated contract defect and communicate the exact change to affected agents.
- Dispatch the four independent workstreams concurrently when available. Use the spec and code review steps from subagent-driven development for their results. If a skill or concurrent dispatch is unavailable or the installed workflow requires sequential execution, keep the same module boundaries, apply the workflow directly in supported batches, and record the fallback. Never relaunch a completed workstream because it is waiting for merge.
- Run focused checks before merging, then run the full suite with the real application entry point from a clean checkout. Report commands, actual results, the platform and terminal tested, and remaining checks. Clean up only worktrees created for this job once their work is integrated.

---

## 1. Required Skills & Orchestration Lifecycle

Invoke the following skills explicitly at each phase—do not skip verification or TDD gates:

1. **Wave 0 — Repo Scaffold, `CLAUDE.md`, and Frozen Contracts (Single Context, Integration Branch)**
   - Scaffold a packaged Python 3.12 project via `uv` with a build backend, the dependencies in Section 3, committed `uv.lock`, minimal importable module stubs, and the shared fixture. Verify resolution before dispatch.
   - Write `CLAUDE.md` (Section 8), save this spec to `docs/superpowers/specs/eyes-on-loan-spec.md`, implement the contracts and interfaces in Section 5 before writing feature logic, verify `uv run --locked pytest` passes on a contract sanity test, and commit to the integration branch (`chore: freeze contracts and scaffold project`).
2. **Wave 1A — Planning (`superpowers:writing-plans`)**
   - Invoke `superpowers:writing-plans` to write `docs/superpowers/plans/eyes-on-loan-plan.md`.
   - Partition implementation into **4 strictly disjoint workstreams** (Agents 1–4 in Section 6) plus **Wave 2: Engine Integration & Full-Run Pilot Verification**. Every task must list exact file paths and exact `uv run --locked pytest` commands.
3. **Wave 1B — Isolated Worktrees (`superpowers:using-git-worktrees`)**
   - Invoke `superpowers:using-git-worktrees` to create 4 isolated branches/worktrees rooted at the Wave 0 commit:
     - `wt-world` (`feat/world`) → Agent 1
     - `wt-implants` (`feat/implants`) → Agent 2
     - `wt-narrative` (`feat/narrative`) → Agent 3
     - `wt-tui` (`feat/tui`) → Agent 4
4. **Wave 1C — Parallel Execution (`superpowers:dispatching-parallel-agents` + `superpowers:subagent-driven-development`)**
   - Dispatch all 4 workstreams concurrently via `superpowers:dispatching-parallel-agents`, with spec and code review for each result.
   - Every subagent MUST strictly enforce `superpowers:test-driven-development` (RED → GREEN → REFACTOR).
   - If a TUI design skill (e.g., `tui-design-skill`) is installed in the environment, Agent 4 MUST invoke it before authoring Textual widgets/TCSS; otherwise follow Section 7 verbatim.
   - If any async Textual, Pydantic, or route-solvability bug arises, invoke `superpowers:systematic-debugging`.
5. **Wave 1D — Contract Compliance Review (`superpowers:requesting-code-review`)**
   - Invoke `superpowers:requesting-code-review` on each worktree before merging into the integration branch. Reject any worktree that modified `src/on_loan/contracts/` or edited another agent's files.
6. **Wave 2 — Integration, End-to-End Verification & Finish**
   - Merge all four branches cleanly into the integration branch. Implement `src/on_loan/app.py`, CLI entry point `on-loan`, README, and `tests/test_e2e_routes.py` using `superpowers:test-driven-development`.
   - Invoke `superpowers:verification-before-completion`: run `uv run --locked pytest -v`, `uv run --locked ruff check .`, and confirm automated headless Textual `Pilot` tests successfully play through multiple complete routes and reach distinct endings without layout panics at `80x24` and `140x40`.
   - Invoke `superpowers:finishing-a-development-branch` to clean up temporary worktrees and report exact run commands.

---

## 2. Project Concept & Complete Game Semantics

**Your Eyes Are On Loan** is a tight, replayable, atmospheric cyberpunk terminal game where **the terminal interface itself is your character's cybernetic field of view**.

### 2.1 Premise, Clock & Central Dilemma
- **Setting:** **Sector 9** — one dense, rain-slicked vertical megablock (14 interconnected nodes).
- **Clock:** Starts at **02:30** (`0` elapsed minutes). Drop cutoff is **04:00** (`90` minutes). Every committed gameplay action uses the time cost listed in Section 2.6.
- **Starting Kit:** `110₵` credits, sealed parcel (`seal_intact = True`), **Veylan Optics Gen-2** ocular subscription at **Tier 3 (Full Lease)** for the first 2 moves.
- **The Inciting Incident (Move 2):** Your ocular payment bounces immediately after the second successful movement action, even if the player backtracks. Your eyes throttle to **Tier 2** immediately, degrade to **Tier 1** 12 in-game minutes later, and hit **Tier 0 (Repo Blackout)** 12 minutes after that unless you pay predatory renewal top-ups (`[R]` Pay `40₵` for +10 minutes of Tier 3 vision) or take your employer's offer.
- **The Sealed Parcel's Secret:** Inside the biometric-sealed cylinder is a **cryo-stabilized ocular cortex module** (`36.8°C` warm signature detectable by Thermal Strip, faint `1.1 Hz` micro-pump pulse audible on Active Listen, muted VexCorp telemetry beacon visible on RF Sniffer) belonging to a corporate whistleblower who faked their death.
- **The Dilemma:**
  - **VexCorp Dispatch (`VEX-09`):** Messages you right as your lease bounces: *"Crack the biometric seal (`Shift+P`) and transmit the manifest. We restore 72 hours of Tier-3 Optics immediately and clear your account."*
  - **The Client (`Sable` at Node `N14`):** *"Keep the fuse intact. If that seal breaks, you get zero credits—and Repo keeps your eyes."*

### 2.2 The 4 Diegetic Sensory Channels
Hardware state literally governs what renders on screen via a strict `GroundTruthState → perceive() → PerceivedFrame` filter pipeline:

1. **OPTICS (Spatial Map Panel — Left/Center Primary Pane):**
   - **Tier 3 (`FULL_LEASE`):** Full neon ANSI block map—street/node names, elevation markers, patrol positions & facing cones, hazard warnings, exact travel minutes.
   - **Tier 2 (`THROTTLED`):** Street names and hazard metadata redact to `[UNLICENSED LAYER]`, palette desaturates to cold monochrome gray-cyan, patrols render only within 1 hop.
   - **Tier 1 (`DELINQUENT`):** Intrusive corporate billing banners (`OPTIC-LEASE DELINQUENT // [R] PAY 40₵ FOR 10 MIN`) spawn as physical `OcclusionRect` boxes blotting out rectangular regions of the map; distant nodes collapse to sparse dotted outlines.
   - **Tier 0 (`REPO_BLACKOUT`):** Map panel collapses entirely into animated dead scanline static (`░▒▓`). Navigation remains 100% playable via **Audio Radar**, **Comm Directions**, and player memory.
2. **AUDIO / SONAR RADAR (Always-On Earware — Right Upper Pane):**
   - Directional compass (`N / S / E / W / UP / DOWN`) + timestamped acoustic feed (`[N · 1 hop] heavy cyber-boot cadence`, `[E · 1 hop] wet grate + 60Hz transformer hum`).
   - `Space` (**Active Listen**, +1 min): Expands acoustic clarity to 2 hops, reveals patrol movement direction, and picks up the parcel's `1.1 Hz` pump hum.
3. **BORROWED / BLACK-MARKET HARDWARE (1 Active Slot, swappable via `H`):**
   - `NONE`: Standard Veylan Optics optics (subject to lease tier decay).
   - `THERMAL_STRIP` *(obtained from Dr. Kestrel at `N06`)*: Blinds text signs, cameras, and keypads, **reveals** warm bodies through walls (2 hops), unlocks hidden warm steam-vent shortcut (`N07 → N12`, saving 14 min), and exposes the parcel's `36.8°C` living signature.
   - `RF_SNIFFER` *(obtained from Marrow at `N03` or dead-drop `N10`)*: Strips physical wall geometry, **reveals** automated drone sweep timers, silent alarm tripwires, and wireless hatch relays on Route C.
   - `KID_DASHCAM` *(borrowed from Tiko at `N09`)*: Restores grainy monochrome map layout regardless of Optics Tier, **on a strict 2-turn temporal lag** (renders patrol coordinates from `turn - 2` with `[FEED DELAY: -2T]` overlay), forcing predictive routing.
4. **COMM & FAVOR LEDGER (`C` — Right Lower Pane / Modal):**
   - **VexCorp Dispatch (`VEX-09`):** Pushes renewal warnings, offers the Seal-Crack buyout, tracks Repo alert level.
   - **Marrow (Night-Shift Transit Controller):** Trades Skybridge badge override or RF Sniffer access for `30₵` or an **Owed Favor**.
   - **Dr. Kestrel (Basement Implant Medic at `N06`):** Loans the **Thermal Strip** or performs a 1-time 15-minute black-market optic bypass in exchange for an **Owed Favor** (or parcel clue).
   - **Tiko (Rooftop Pigeon-Runner at `N09`):** Gives rooftop hatch code, loans **2-Turn Lag Dashcam** for a favor, and—if the seal is cracked—offers a black-market fence buyer at `N11`.

### 2.3 Sector 9 Map — 14 Concrete Nodes & 3 Distinct Routes
All 3 routes connect **`N01` (Courier Entry Kiosk)** to **`N14` (Pier 9 Drop Locker)** with cross-links so players can pivot mid-run when vision fails:

- **Shared Spine:** `N01` (Entry Kiosk) → `N02` (Transit Concourse — first arrival is normally Move 1).
- **Route A — The Skybridge (Fast ~22–28 min, Vision-Dependent):**
  `N02 → N03 (Skybridge Gate) → N04 (Atrium Catwalk) → N05 (Corporate Checkpoint) → N13 (Pier Overpass) → N14`.
  Bright, fast, heavily patrolled, badge gates & laser trips; punishing below Tier 2 unless you buy renewals or Marrow's code.
- **Route B — The Service Underbelly (Slow ~42–52 min, Audio & Thermal Heaven):**
  `N02 → N06 (Kestrel's Basement Clinic) → N07 (Flooded Culvert) → N08 (Steam Manifold) → N12 (Drainage Outfall) → N14`.
  Pitch-dark culverts navigable completely blind at Tier 0 via Audio Radar alone. `THERMAL_STRIP` reveals hidden bypass edge `N07 → N12` (cutting 14 min).
- **Route C — The Rooftop Relay (Medium ~32–38 min, Favor & Borrowed Hardware Route):**
  `N02 → N09 (Tiko's Pigeon Coop) → N10 (Neon Scaffolding) → N11 (Relay Dish Array — also Tiko's Fence Drop) → N13 → N14`.
  Automated sweep drones + locked rooftop hatch; thrives on Tiko's hatch code, `RF_SNIFFER` drone timing, or `KID_DASHCAM` prediction.
- **Cross-Links (Mid-Run Pivots):** `N03 ↔ N09` (fire escape), `N06 ↔ N09` (service elevator), `N08 ↔ N11` (exhaust shaft).

### 2.4 Patrols, Detection & 6 Endings
- **Patrols:** 3 deterministic patrol actors (Skybridge Corporate Guard, Rooftop Sweep Drone, Repo Enforcer roaming Concourse/Overpass) advance along defined waypoint loops each turn. Entering a patrol's occupied node (or an active laser/drone sweep without timing/bypass) triggers an **Intercept Warning** (+1 strike, forced retreat +5 min); 2 strikes = `REPO_FLATLINED`.
- **6 Tracked Endings (persisted in SQLite Run Ledger):**
  1. `GHOST_COURIER` — Reached `N14` before `04:00` with the seal intact, zero paid renewals, and fewer than two outstanding favors.
  2. `INDENTURED_EYES` — Reached `N14` before `04:00`, `seal_intact = True`, paid ≥ 1 renewal or accrued ≥ 2 owed favors.
  3. `COMPANY_ASSET` — Cracked seal (`Shift+P`) and transmitted manifest to VexCorp, then reached `N14` or extracted at `N05`.
  4. `BLACK_MARKET_FENCE` — Cracked seal, rejected VexCorp, fenced parcel via Tiko at `N11` before `04:00`.
  5. `REPO_FLATLINED` — Intercepted twice by patrols / Repo enforcers.
  6. `DEAD_DROP_MISSED` — Clock reached `04:00` (`>= 90` min) before completing drop.

### 2.5 Controls
- `W/A/S/D` or Arrow Keys: Move along directional exits (works even at Tier 0 blackout!).
- `1`–`6`: Select a numbered exit from the current exit list. The list includes `UP` and `DOWN` and remains usable while blind.
- `Space`: Active Listen (+1 min; sharpens Audio Radar to 2 hops & reveals patrol headings).
- `.`: Wait in place (+2 min; lets patrols cycle past). `W` always moves north.
- `R`: Pay `40₵` for Emergency 10-Min Tier-3 Vision Top-Up.
- `H`: Open Borrowed Hardware Mod switcher modal.
- `C`: Open Comm Dialer & Favor Ledger modal.
- `P`: Non-destructive Parcel Inspection (text adapts to active sensory hardware).
- `Shift+P`: Crack Biometric Seal (opens confirmation modal; irreversible).
- `Q`: Save & quit during play, return to the title from the ending. The title offers Continue and New Run when a checkpoint exists.
- `Enter` confirms the focused action, `Esc` cancels or closes a modal, and `?` opens key help. Keep focus inside dialogs. Require explicit confirmation to crack the seal and offer an equivalent button where the terminal cannot distinguish `Shift+P`.

### 2.6 Turn, Lease, and Ending Rules

- The engine owns all state changes. Validate a command, resolve its immediate action, advance the clock, step patrols, apply interception and retreat cost if any, update the lease at the final elapsed minute, and evaluate the ending. Build the new player-facing frame from the committed state. Rejected commands have zero cost and no side effects. Approaching an unknown hazard is a valid risk.
- Move uses the edge minutes. Wait costs 2 minutes, Active Listen 1, a successful comm option 2, and swapping to a different owned mod, buying a renewal, or cracking the seal each costs 1. Opening a pane, reading, inspecting the parcel, canceling, and redisplaying a frame are free. Each timed action advances one turn, even if it lasts several minutes. A move that is blocked or intercepted does not count toward the two successful moves.
- Advance patrols once per timed turn. Evaluate the destination (or current node for a stationary action) against post-turn occupancy and that turn's defined hazard phase. A first intercept retreats to the most recent safe departure point and adds five minutes without stepping patrols again. A second strike ends the run. Define the entry node as the fallback safe point. Test a stationary-action intercept. Warn about predictable hazards through the equipped senses before commitment.
- Record the minute of the second successful move. Base sight is Tier 2 for the following 12 minutes, Tier 1 for the next 12, and Tier 0 afterward. Base decay continues behind temporary overrides. A paid renewal extends Tier 3 expiry by ten minutes from the later of action completion or existing paid expiry. Kestrel's 15-minute Tier 3 bypass starts at action completion and is available once. The VexCorp deal grants Tier 3 through the end of the run. For all timed grants, the expiry minute itself is outside the grant. Deliver each tier or lease warning once per applicable transition.
- Resolve payment, debt, flags, and hardware grants as one transaction. Require presence where an option says pickup. Reserve the single equipped slot for one owned mod. Thermal and RF override the live map. Dashcam uses recorded geometry and patrol snapshots explicitly keyed to current turn minus two. If no such snapshot exists, show the feed as warming up with no patrol positions. Active Listen stays visible through free interactions and expires on the next timed action.
- Bind player actions to the exits listed in the current frame. Give every listed exit an actionable direction, slot, and acoustic cue at Tier 0. Hide undiscovered paths from text, layout, help, focus, and UI selection. A known path still needs its gate and equipment requirements satisfied.
- Ending precedence is second strike, then cutoff at 90 minutes or later, then a valid handoff. For an intact on-time handoff, Ghost Courier and Indentured Eyes divide at two favors or any paid renewal. Cracking the seal has its own confirmation and stays separate from transmitting the manifest or handing over the parcel. A cracked parcel without a corporate deal cannot complete at N14. Corporate extraction at N05 requires transmission. Fencing at N11 requires Tiko's offer, a cracked seal, and an untransmitted manifest. Show the player remaining delivery choices after a broken seal. Freeze the run after the ending.

### 2.7 Scenario and Content Coverage

- Keep the cold open brief, then surface the missed payment, client demand, and employer offer before the player must decide. Add Sable to the authored messages and contract. Define each outcome's reward or loss, including the credit reward for an intact delivery. The game can reveal the parcel's contents through the stated sensory clues or opening it.
- Give each route a meaningful decision and the clues needed to make it. The Underbelly must be clearable from the blind start using numbered/directional exits, audio cues, zero mods, and zero paid renewals. Avoid requiring knowledge of hidden node IDs. Verify a cross-link actually lets players pivot mid-run.
- Use the seed for reproducible ambient details and occlusions. Preserve route solvability across seeds. Blind challenge starts at Tier 0 with no grace period. Paid and earned recovery actions are still available. Its strict blind playthrough uses zero of them.
- Use original setting, branding, and written dialogue. The Audio Radar is a readable in-world sensor feed.

---

## 3. Tech Stack & Tooling

- **Language:** Python `3.12+` managed via `uv`.
- **Dependencies:**
  - `textual>=8.2.8` (reactive TCSS, ModalScreens, headless `Pilot` testing)
  - `pydantic>=2.10` (strict frozen data contracts)
  - `pyyaml>=6.0` (authored world graph & sensory-adaptive narrative YAML)
  - Stdlib `sqlite3` (persistent Run Ledger at `~/.on_loan/ledger.db`, injectable path for tests)
- **Dev Dependencies:** `pytest`, `pytest-asyncio`, `ruff`.
- **CLI Entry Point:** Package `on-loan` using `[project.scripts]` (flags: `--seed <int>`, `--start-blind`, `--ledger-path <path>`, `--reset-ledger`). Include both YAML files and the TCSS in the wheel and load them as package resources independent of the working directory. Use `uv sync --locked`, `uv run --locked on-loan`, and a wheel install smoke test from outside the repository. Runtime needs no network once installed.

### 3.1 Save and Resume

- Keep completed summaries and one resumable run in the configured SQLite database. Save & Quit stores the versioned, validated engine checkpoint, including run identity, seed, mutable world state, lease and equipped mod, timestamped patrol history, discovered clues, flags, comms, favors, route history, and any remaining timers. Store the scenario revision to detect incompatible saves. Continue restores the same next decision and frame. Start a new run only on explicit selection when a save exists.
- Completing the run inserts the final entry and clears the associated checkpoint atomically. A stable run ID makes that operation idempotent. Use parameterized SQLite access and a schema version. A missing database initializes on a normal start. A corrupt or newer store yields a useful error and stays intact. If a save fails, report the error while leaving the current run available.
- Reset applies only to the resolved ledger path and requires explicit confirmation showing the path. Reset the app's tables within a transaction. Leave unrelated tables alone and never wipe an arbitrary file. Tests and automated smoke runs use temporary ledgers.

---

## 4. Repository Layout & Strict Disjoint File Ownership

```text
eyes-on-loan/
├── CLAUDE.md
├── pyproject.toml
├── uv.lock
├── README.md
├── docs/
│   └── superpowers/
│       ├── specs/eyes-on-loan-spec.md
│       └── plans/eyes-on-loan-plan.md
├── src/
│   └── on_loan/
│       ├── __init__.py
│       ├── data/
│       │   ├── sector9.yaml        # AGENT 1 ONLY
│       │   └── dialogues.yaml      # AGENT 3 ONLY
│       ├── app.py                 # WAVE 2: GameEngine + Textual App wiring + CLI
│       ├── contracts/             # WAVE 0 FROZEN — READ-ONLY FOR ALL WAVE 1 AGENTS
│       │   ├── __init__.py
│       │   ├── base.py
│       │   ├── world.py
│       │   ├── sensory.py
│       │   ├── narrative.py
│       │   └── commands.py
│       ├── world/                 # AGENT 1 ONLY
│       │   ├── __init__.py
│       │   ├── loader.py
│       │   └── simulation.py
│       ├── implants/              # AGENT 2 ONLY
│       │   ├── __init__.py
│       │   ├── lease.py
│       │   └── perception.py
│       ├── narrative/             # AGENT 3 ONLY
│       │   ├── __init__.py
│       │   ├── comms.py
│       │   ├── endings.py
│       │   └── ledger.py
│       └── tui/                   # AGENT 4 ONLY
│           ├── __init__.py
│           ├── on_loan.tcss
│           ├── viewport.py
│           ├── radar.py
│           ├── modals.py
│           └── screens.py
└── tests/
    ├── test_contracts.py          # WAVE 0
    ├── test_world.py              # AGENT 1
    ├── test_implants.py           # AGENT 2
    ├── test_narrative.py          # AGENT 3
    ├── test_tui.py                # AGENT 4
    └── test_e2e_routes.py         # WAVE 2
```

**IRONCLAD RULE:** Wave 1 agents may READ `src/on_loan/contracts/*`, but MUST NEVER edit `src/on_loan/contracts/*`, `pyproject.toml`, or another agent's files.

---

## 5. Frozen Contracts (`src/on_loan/contracts/`) — Write & Commit in Wave 0

The code below defines the baseline contracts. During Wave 0 publish these types together with the following required additions, plus typed public interfaces and fixtures that let every agent test without sibling implementation code.

- Add a top-level engine snapshot holding world, lease, active hardware, comm and favor records, action and route history, discovery flags, successful move count, last safe node, seed, end state, and patrol snapshots keyed by turn. Keep absolute lease deadlines and one-shot effects in the snapshot. Route and patrol data also need explicit hazard timing, gates, fallback behavior, and stable exit identities.
- Define a sanitized player view composed of the sensory frame plus the visible credit, parcel and lease statuses, safe messages, active dialogue choices, and ledger/ending summaries as appropriate. The TUI consumes only this view and emits validated commands. Use opaque exit IDs rather than destination node IDs in the player view and move command. Keep real node identities internal when a destination is undiscovered.
- Use frozen Pydantic models with immutable collections or defensively owned copies for shared state. Frozen Pydantic models alone do not freeze nested lists and mappings. Publish how commands deserialize, including a discriminated command union, and how results carry the next state, ordered typed events and errors, and applicable ending. Use separate serialization for checkpoints. Ensure loaded YAML is parsed safely and validated with clear errors for unknown fields, empty patrols, invalid tags, and broken links.
- Separate current inputs from rendering and external side effects. World and perception can be tested independently, narrative returns explicit effects, and the engine applies each effect exactly once. No worker should need to import another worker's unfinished implementation to test its own behavior.

### `src/on_loan/contracts/base.py`
```python
from pydantic import BaseModel, ConfigDict


class FrozenModel(BaseModel):
    model_config = ConfigDict(frozen=True, extra="forbid")
```

### `src/on_loan/contracts/world.py`
```python
from __future__ import annotations
from enum import Enum
from pydantic import Field
from .base import FrozenModel


class Direction(str, Enum):
    NORTH = "N"
    SOUTH = "S"
    EAST = "E"
    WEST = "W"
    UP = "UP"
    DOWN = "DOWN"


class RouteTag(str, Enum):
    SPINE = "spine"
    SKYBRIDGE = "skybridge"
    UNDERBELLY = "underbelly"
    ROOFTOP = "rooftop"


class Edge(FrozenModel):
    to_node: str
    direction: Direction
    travel_minutes: int = Field(ge=1)
    requires_flag: str | None = None  # e.g., "rooftop_hatch_code", "skybridge_override"
    hidden_unless_mod: str | None = None  # e.g., "THERMAL_STRIP" for N07->N12 steam vent
    hazard_tag: str | None = None  # e.g., "trip_laser", "drone_sweep"
    acoustic_cue: str  # heard even at Tier 0


class Node(FrozenModel):
    id: str  # "N01".."N14"
    name: str
    route: RouteTag
    grid_x: int  # 0..10 logical map coordinates
    grid_y: int  # 0..6 logical map coordinates
    elevation: int  # -1 (underbelly), 0 (street), 1 (skybridge), 2 (rooftop)
    ambient_sound: str
    thermal_signature: str | None = None
    rf_signature: str | None = None
    contact_present: str | None = None  # e.g., "kestrel", "tiko", "marrow"
    pickup_mod: str | None = None
    edges: tuple[Edge, ...] = ()


class Patrol(FrozenModel):
    id: str
    name: str
    kind: str  # "guard", "drone", "repo"
    waypoints: tuple[str, ...] = Field(min_length=1)
    waypoint_index: int = 0
    thermal_warm: bool = True
    rf_emitting: bool = True
    acoustic_signature: str

    @property
    def current_node(self) -> str:
        return self.waypoints[self.waypoint_index % len(self.waypoints)]

    @property
    def next_node(self) -> str:
        return self.waypoints[(self.waypoint_index + 1) % len(self.waypoints)]


class ParcelState(FrozenModel):
    seal_intact: bool = True
    manifest_transmitted: bool = False
    fenced: bool = False
    thermal_temp_c: float = 36.8


class GroundTruthState(FrozenModel):
    turn: int = 0
    elapsed_minutes: int = 0  # 0 = 02:30, 90 = 04:00 cutoff
    cutoff_minutes: int = 90
    current_node_id: str = "N01"
    visited_nodes: tuple[str, ...] = ("N01",)
    credits: int = 110
    intercept_strikes: int = 0
    unlocked_flags: frozenset[str] = frozenset()
    owned_mods: tuple[str, ...] = ("NONE",)
    parcel: ParcelState = Field(default_factory=ParcelState)
    nodes: tuple[Node, ...]
    patrols: tuple[Patrol, ...]
    last_active_listen_turn: int = -99
```

### `src/on_loan/contracts/sensory.py`
```python
from __future__ import annotations
from enum import Enum
from pydantic import Field
from .base import FrozenModel


class OpticsTier(int, Enum):
    REPO_BLACKOUT = 0
    DELINQUENT = 1
    THROTTLED = 2
    FULL_LEASE = 3


class HardwareMod(str, Enum):
    NONE = "NONE"
    THERMAL_STRIP = "THERMAL_STRIP"
    RF_SNIFFER = "RF_SNIFFER"
    KID_DASHCAM = "KID_DASHCAM"


class LeaseState(FrozenModel):
    tier: OpticsTier = OpticsTier.FULL_LEASE
    grace_moves_remaining: int = 2
    bounce_minute: int | None = None
    renewal_expires_at: int | None = None
    renewals_purchased: int = 0
    vexcorp_unlocked: bool = False
    kestrel_bypass_expires_at: int | None = None
    kestrel_bypass_used: bool = False


class OcclusionRect(FrozenModel):
    x_pct: float  # 0.0..1.0 relative viewport placement
    y_pct: float
    w_pct: float
    h_pct: float
    banner_text: str


class PerceivedExit(FrozenModel):
    direction: str
    exit_id: str
    label: str  # real name or "[UNLICENSED LAYER]" / "[UNMAPPED]"
    travel_minutes_display: str  # "6m" or "??m"
    locked_reason: str | None = None
    hazard_hint: str | None = None
    is_hidden_shortcut: bool = False


class PerceivedNode(FrozenModel):
    id: str
    grid_x: int
    grid_y: int
    display_label: str
    is_current: bool
    is_destination: bool
    visible_geometry: bool
    patrol_marker: str | None = None  # "GUARD", "DRONE", "HEAT", "RF", "LAG:-2T"
    special_tag: str | None = None


class AudioCue(FrozenModel):
    direction: str
    distance_hops: int
    text: str
    urgent: bool = False


class PerceivedFrame(FrozenModel):
    clock_str: str  # "02:30".."04:00"
    minutes_remaining: int
    optics_tier: OpticsTier
    active_mod: HardwareMod
    viewport_mode: str  # "normal", "monochrome", "blackout", "thermal", "rf", "dashcam_lag"
    status_watermark: str | None = None  # e.g., "[FEED DELAY: -2T]"
    current_room_title: str
    current_room_description: str
    nodes: tuple[PerceivedNode, ...]
    exits: tuple[PerceivedExit, ...]
    occlusions: tuple[OcclusionRect, ...] = ()
    audio_cues: tuple[AudioCue, ...] = ()
    lease_warning: str | None = None
```

### `src/on_loan/contracts/narrative.py`
```python
from __future__ import annotations
from enum import Enum
from pydantic import Field
from .base import FrozenModel


class ContactId(str, Enum):
    VEXCORP = "vexcorp"
    MARROW = "marrow"
    KESTREL = "kestrel"
    TIKO = "tiko"
    SABLE = "sable"


class EndingId(str, Enum):
    GHOST_COURIER = "GHOST_COURIER"
    INDENTURED_EYES = "INDENTURED_EYES"
    COMPANY_ASSET = "COMPANY_ASSET"
    BLACK_MARKET_FENCE = "BLACK_MARKET_FENCE"
    REPO_FLATLINED = "REPO_FLATLINED"
    DEAD_DROP_MISSED = "DEAD_DROP_MISSED"


class FavorRecord(FrozenModel):
    contact: ContactId
    description: str
    cost_credits: int = 0
    is_owed_favor: bool = False


class CommMessage(FrozenModel):
    turn: int
    clock_str: str
    sender: str
    text: str
    urgent: bool = False


class DialogueOption(FrozenModel):
    id: str
    label: str
    cost_summary: str  # e.g., "30₵", "1 Owed Favor", "FREE"
    available: bool = True
    unavailable_reason: str | None = None


class RunSummary(FrozenModel):
    run_id: int | None = None
    ending: EndingId
    ending_title: str
    epilogue: str
    final_clock: str
    credits_remaining: int
    renewals_purchased: int
    favors_owed: int
    seal_intact: bool
    mods_used: tuple[str, ...]
    route_nodes: tuple[str, ...]
```

### `src/on_loan/contracts/commands.py`
```python
from __future__ import annotations
from typing import Literal
from .base import FrozenModel
from .narrative import ContactId, EndingId


class MoveCommand(FrozenModel):
    kind: Literal["move"] = "move"
    exit_id: str


class ActiveListenCommand(FrozenModel):
    kind: Literal["listen"] = "listen"


class WaitCommand(FrozenModel):
    kind: Literal["wait"] = "wait"


class RenewOpticsCommand(FrozenModel):
    kind: Literal["renew"] = "renew"


class SwapHardwareCommand(FrozenModel):
    kind: Literal["swap_mod"] = "swap_mod"
    mod_name: str


class CommActionCommand(FrozenModel):
    kind: Literal["comm"] = "comm"
    contact: ContactId
    option_id: str


class InspectParcelCommand(FrozenModel):
    kind: Literal["inspect_parcel"] = "inspect_parcel"


class CrackSealCommand(FrozenModel):
    kind: Literal["crack_seal"] = "crack_seal"


PlayerCommand = (
    MoveCommand
    | ActiveListenCommand
    | WaitCommand
    | RenewOpticsCommand
    | SwapHardwareCommand
    | CommActionCommand
    | InspectParcelCommand
    | CrackSealCommand
)


class TurnOutcome(FrozenModel):
    ok: bool
    event_log: tuple[str, ...]
    ending_triggered: EndingId | None = None
```

---

## 6. Parallel Agent Workstream Specifications (Wave 1)

### Agent 1 — Sector 9 World, Patrols & Solvability (`src/on_loan/world/` + `src/on_loan/data/sector9.yaml`)
- **`src/on_loan/data/sector9.yaml`:** Author all 14 nodes (`N01`–`N14`), exact coordinates (`grid_x`, `grid_y`) that lay out cleanly on an ASCII map with zero overlapping coordinates, all 3 routes + 3 cross-links, vivid concrete acoustic/thermal/RF cues, and 3 patrol schedules.
- **`loader.py`:** Validates YAML against `Node` and `Patrol` Pydantic schemas, asserts graph connectivity and edge symmetry (except intentional one-way drops if clearly documented).
- **`simulation.py` (`WorldSimulation`):**
  - Advances clock, executes `move` (checking `requires_flag` and `hidden_unless_mod`), `wait` (+2 min), and `listen` (+1 min).
  - Steps patrols deterministically each turn; detects collisions/hazards, increments `intercept_strikes`, pushes player back +5 min on Strike 1, flags `REPO_FLATLINED` on Strike 2.
  - Maintains a rolling history snapshot of patrol positions (last 5 turns) so Agent 2's `KID_DASHCAM` can read exact `turn - 2` positions cleanly.
- **Required TDD Tests (`tests/test_world.py`):**
  - Graph integrity test (all 14 nodes reachable, zero dangling edge IDs).
  - **Solvability proofs:** Prove graph and patrol feasibility for routes A–C and the Thermal shortcut with isolated fixtures that explicitly grant required flags and equipment. In Wave 2, prove full-run solvability with the actual acquisition costs, lease, narrative choices, and patrol schedule. The Underbelly proof starts blind and uses zero mods and no paid renewals.

### Agent 2 — Ocular Lease & Sensory Perception Filter (`src/on_loan/implants/`)
- **`lease.py` (`LeaseManager`):**
  - Handles the Move-2 subscription bounce (`FULL_LEASE → THROTTLED`), time-based decay (`THROTTLED → DELINQUENT → REPO_BLACKOUT` every 12 minutes), `[R]` `40₵` renewal top-up (+10 min at `FULL_LEASE`, increments `renewals_purchased`), Kestrel's 15-min black-market bypass, and VexCorp permanent unlock when `manifest_transmitted = True`.
- **`perception.py` (`PerceptionPipeline`):**
  - Pure deterministic function: `perceive(world: GroundTruthState, lease: LeaseState, active_mod: HardwareMod, patrol_history: list[dict[str, str]], room_prose: str) -> PerceivedFrame`.
  - Implements exact visual redactions per tier (`[UNLICENSED LAYER]` at Tier 2, 2–3 deterministic `OcclusionRect` billing popups at Tier 1, `viewport_mode = "blackout"` at Tier 0).
  - Implements exact hardware overrides (`THERMAL_STRIP` shows `HEAT` markers through 2 hops & exposes hidden `N07 → N12` steam vent; `RF_SNIFFER` strips wall geometry and marks `RF` drones + trip hazards; `KID_DASHCAM` restores geometry at any tier using the snapshot keyed to `turn - 2` with `[FEED DELAY: -2T]`).
  - Builds directional `AudioCue` list from adjacent nodes (1 hop normally, 2 hops + patrol heading immediately after Active Listen).
- **Required TDD Tests (`tests/test_implants.py`):**
  - Exhaustive matrix tests across all 4 `OpticsTier` × 4 `HardwareMod` states.
  - Verifies `KID_DASHCAM` strictly lags patrols by 2 turns.
  - Verifies `THERMAL_STRIP` exposes hidden shortcut `N07 → N12` while `NONE` hides it.
  - Verifies Tier 0 blackout still emits accurate directional `AudioCue` entries so blind navigation works.

### Agent 3 — Narrative, Comms, Favors & SQLite Run Ledger (`src/on_loan/narrative/` + `src/on_loan/data/dialogues.yaml`)
- **`src/on_loan/data/dialogues.yaml`:** Sharp, grounded, non-cliché cyberpunk noir writing (no purple prose). Includes:
  - Room descriptions with variants for **sighted** vs. **blind/audio-only** vs. **thermal** vs. **RF** perception.
  - Contact dialogue options for `VEXCORP`, `MARROW`, `KESTREL`, `TIKO` (including location-aware options like picking up `THERMAL_STRIP` at `N06` or `KID_DASHCAM` at `N09`, and calling contacts remotely for turn-by-turn acoustic directions to the next node!).
  - Sensory-adaptive Parcel Inspection descriptions (`NONE` sighted, `NONE` blind, `THERMAL_STRIP` `36.8°C` reveal, `RF_SNIFFER` beacon reveal, Active Listen `1.1 Hz` hum reveal).
  - Distinct, punchy epilogues for all 6 `EndingId` values.
- **`comms.py` (`NarrativeEngine`):** Resolves contact options, deducts credits or logs `FavorRecord`, grants flags (`skybridge_override`, `rooftop_hatch_code`) or hardware mods, injects scripted VexCorp escalation messages on Move 2 and Tier 0 blackout, and evaluates parcel-crack consequences.
- **`endings.py`:** Pure ending evaluator checking `GroundTruthState`, `LeaseState`, and `list[FavorRecord]` against all 6 ending conditions.
- **`ledger.py` (`RunLedger`):** Lightweight `sqlite3` store saving completed `RunSummary` rows and querying unlocked endings (`X/6 Endings Discovered`) and best Ghost Courier finish time.
- **Required TDD Tests (`tests/test_narrative.py`):** All 6 ending evaluation paths, favor/credit validation, parcel-inspection sensory variants, SQLite round-trip persistence in `tmp_path`.

### Agent 4 — Diegetic Textual TUI (`src/on_loan/tui/`)
- **`on_loan.tcss`:** High-contrast diegetic cyberpunk styling with reactive theme classes switched automatically on the root screen based on `PerceivedFrame.viewport_mode` and `PerceivedFrame.optics_tier`:
  - `.mode-normal` (electric cyan `#00F0FF`, acid yellow `#FCEE0A`, magenta warnings on `#090B12`)
  - `.mode-monochrome` (desaturated cold slate/cyan for Tier 2 throttled)
  - `.mode-blackout` (stark amber/crimson earware-only radar against dead static viewport)
  - `.mode-thermal` (deep indigo background with hot orange/white heat signatures)
  - `.mode-rf` (emerald phosphor grid with pulsing RF beacon glyphs)
  - `.mode-dashcam` (grainy phosphor gray-green with `[FEED DELAY: -2T]` top-right stamp)
- **`viewport.py` (`OcularViewport`):** Custom Textual widget rendering the 14-node Sector 9 ASCII/Unicode block map, directional exits, patrol indicators, and physically overlaying `OcclusionRect` billing popups (red bordered warning boxes with `OPTIC-LEASE DELINQUENT // [R] PAY 40₵`) on top of the map at Tier 1—and animated static scanlines at Tier 0.
- **`radar.py` (`AudioRadarPanel` + `StatusStrip` + `CommFeedPanel`):** Always-visible earware compass (`N/S/E/W/UP/DOWN`), scrolling acoustic event feed, live clock (`02:30 / 04:00`), credit balance, lease countdown bar, active mod chip, and parcel seal indicator (`[SEALED]` vs `[COMPROMISED]`).
- **`modals.py`:** Clean keyboard-first Textual `ModalScreen` components for Comm Dialer (`C`), Hardware Switcher (`H`), Parcel Inspector & Crack-Seal Confirmation (`P` / `Shift+P`), and Emergency Renewal Confirmation (`R`).
- **`screens.py`:** Main HUD layout + stark noir Title Screen (showing unlocked endings count from Run Ledger and Continue when a valid checkpoint exists) + Ending Debrief Screen displaying epilogue, route stats, and replay prompt.
- **Required TDD Tests (`tests/test_tui.py`):** Async Textual `Pilot` tests verifying:
  - CSS class switching across Tier 3 → Tier 2 → Tier 1 (`OcclusionRect` visible) → Tier 0 (`blackout`). Static and occlusions stay in the map and never obscure actionable controls or confirmation text.
  - All modals (`C`, `H`, `P`, `R`) open and close cleanly via keyboard.
  - Zero crashes or clipped controls at `80x24` and `140x40`. Below the supported size, show a resize view with quit and resume actions. Test resize while a modal is open.

---

## 7. TUI Visual & Aesthetic Guardrails

- **The Terminal *Is* the Interface:** Avoid generic "game stats" boxes—style every label like diegetic firmware (`VEYLAN OPTICS OS v4.2`, `EARWARE SONAR`, `PARCEL BIOMETRIC FUSE: INTACT`, `DROP CUTOFF: 04:00`).
- **Playable Blind:** At Tier 0 (`REPO_BLACKOUT`), the Exit Selector bar and Audio Radar MUST remain crisp and actionable so a player who listens carefully and calls contacts can genuinely complete the delivery blind.
- **Responsive Layout:** Must fit cleanly on `80x24` (compact single-line footer, scrollable secondary panes, concise map grid) and breathe nicely on `140x40`. Provide a reduced-motion setting that keeps cue text and game actions intact, and distinguish each status using text or shape as well as color.

---

## 8. `CLAUDE.md` Content (Write in Wave 0)

```markdown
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
```

---

## 9. Final Acceptance Criteria

- [ ] `uv run --locked pytest -v` and `uv run --locked ruff check .` pass with zero failures and zero lint errors.
- [ ] All 4 `OpticsTier` levels and all 4 `HardwareMod` modes visibly transform the terminal UI (redactions, billing occlusion boxes, blackout static, thermal heat view, RF beacons, and 2-turn dashcam lag).
- [ ] Automated `Pilot` end-to-end tests in `tests/test_e2e_routes.py` complete full playthroughs reaching at least 3 distinct endings (`GHOST_COURIER`, `COMPANY_ASSET`, and `DEAD_DROP_MISSED`).
- [ ] SQLite Run Ledger persists completed runs and displays `X/6 Endings Discovered` on the title/ending screens.
- [ ] Clean keyboard-only playability at both `80x24` and `140x40` terminal dimensions.
- [ ] Engine playthroughs reach all six endings from authored fixtures via accepted commands. Test one favor versus two, one paid renewal versus none, cracked-seal rejection, and a would-be delivery that reaches exactly 04:00.
- [ ] From a blind start, the normal keyboard UI completes the Underbelly using zero mods and zero paid renewals. A separate playthrough demonstrates the Thermal shortcut and a live route pivot.
- [ ] A save after the lease drops resumes with the same frame, clock, patrol history, and available actions. A repeat submit or reload cannot duplicate a completed run or a charge.
- [ ] Verify `uv sync --locked`, build the wheel, and run the installed command from another directory using a temporary ledger. Confirm packaged YAML and TCSS load. Document actual terminal/platform results, controls, save location, launch commands, and any unverified behavior.

## 10. Implementation References

- [Textual keyboard and Pilot tests](https://textual.textualize.io/guide/testing/)
- [uv locking and syncing](https://docs.astral.sh/uv/concepts/projects/sync/)
- [uv packaging](https://docs.astral.sh/uv/guides/package/)
- [Pydantic model immutability](https://docs.pydantic.dev/latest/concepts/models/#faux-immutability)
