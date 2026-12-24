# Your Eyes Are On Loan Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** A replayable cyberpunk terminal game whose interface is the player's leased, degrading eyesight.

**Architecture:** An engine owns one immutable `EngineSnapshot`. `world` advances ground truth, `implants` filters it into a `PerceivedFrame`, `narrative` returns text and explicit effects, `tui` renders a sanitized `PlayerView` and emits commands. Tasks 1-4 are disjoint and run concurrently in separate worktrees; Task 5 joins them.

**Tech Stack:** Python 3.12, uv, Textual >= 8.2.8, Pydantic >= 2.10, PyYAML, stdlib sqlite3, pytest, pytest-asyncio, ruff.

**Spec:** `docs/superpowers/specs/eyes-on-loan-spec.md`. Where this plan and the spec differ, this plan wins; differences are listed under "Rulings".

## Global Constraints

- Never edit `src/on_loan/contracts/`, `pyproject.toml`, `uv.lock`, `tests/factories.py`, `tests/test_contracts.py`, or a file owned by another task. If a contract is genuinely broken, stop and report it.
- Test-first: write the test, watch it fail for the right reason, implement, watch it pass.
- Each task's tests must pass without any sibling's implementation. Build inputs from `tests/factories.py` (`make_world(**overrides)`, `make_snapshot(world={...}, **overrides)`, `make_world_data()`); it holds the real 14-node topology.
- Smallest code that fully works. No new dependencies, no speculative options, no wrapper layers. Comment only a why the code cannot show.
- All shared models are frozen; make changes with `model_copy(update=...)`.
- Player-facing text never contains a node id (`N07`) and never hints that an undiscovered path exists.
- Warnings are errors under pytest. Output must be pristine.
- Writing is original, sharp and concrete. No purple prose, no stock cyberpunk cliches, no em-dash-heavy rhythm. Room prose is 2-4 short sentences.
- Verify with `uv run --locked pytest tests/<your file> -q`, then the full `uv run --locked pytest -q`, `uv run --locked ruff check .` and `uv run --locked ruff format --check .`. Independent checks run in parallel; no single measuring script should need more than about a minute.

## Rulings (where this plan departs from the spec)

1. **Seeded variation.** The seed rotates each patrol's starting waypoint and each hazard's phase, not just ambience. Every combination has been checked as solvable without a strike on every route.
2. **A third hazard.** The Underbelly gets an audible steam purge on N08-N12, so the blind route has a real listening decision.
3. **Engine module.** `GameEngine` lives in `src/on_loan/engine.py`; `app.py` holds only the CLI and host wiring.
4. **`perceive()` signature.** Patrol history lives in `GroundTruthState`, keyed by turn, so it is not a separate argument.
5. **Links in the frame.** `PerceivedFrame.links` exists because a map cannot be drawn from nodes alone.
6. **Opaque keys.** The TUI sees grid-position keys and opaque exit ids, never node ids.
7. **Fence, extraction and pickups are comm options** with location requirements, so no extra command types are needed. Arrival at N14 hands off automatically.
8. **Renewal is refused** before the lease bounces and after the VexCorp deal, so the player cannot waste 40 credits (and Ghost Courier) by accident.

## Fixed game data

`tests/factories.py` is the authority for ids, labels, grid, directions, minutes, gates, hazard periods and patrol loops. Directions are unique per node.

**Patrol legibility rule:** a patrol marker shows where it is now, the heading shows where it goes next turn. The move is judged *after* patrols step. So never step where the arrow points; stepping onto the node a patrol is leaving is safe.

**Flags:** `skybridge_override`, `rooftop_hatch_code`, `clue_traded`, `fence_offer`, `vex_offer` is implied by `StoryTrigger.BOUNCE in snapshot.fired` or `BLIND_START in snapshot.fired`.

**Clues:** `parcel_warm`, `parcel_beacon`, `parcel_pulse`.

## Review Focus

- A key pressed twice quickly (Enter on a confirm, R, a move) must not charge or move twice.
- A terminal without truecolor or with a narrow `₵` glyph must still show aligned, readable status text.
- A corrupt, locked or read-only ledger must produce a readable message, not a traceback, and must not be overwritten.
- A player who breaks the seal and then walks to N14 must be told why nothing happens and what still works.
- A blind player who has never seen the map must be able to choose an exit using only what is on screen.

---

### Task 1: Sector 9 world, patrols and solvability

**Files:**
- Create: `src/on_loan/data/sector9.yaml` (replace the stub)
- Modify: `src/on_loan/world/loader.py`, `src/on_loan/world/simulation.py`, `src/on_loan/world/__init__.py`
- Test: `tests/test_world.py`

**Interfaces:**
- Consumes: `on_loan.contracts` world and engine types.
- Produces: exactly the signatures already in the stubs. `load_world() -> WorldData`, `parse_world(text) -> WorldData`, `WorldLoadError`, `WorldSimulation(data)` with `initial_state(seed)`, `check_move(state, exit_id, active_mod) -> MoveCheck`, `advance(state, minutes, edge=None) -> WorldStep`.

**Data:** Author all 14 nodes with real names, `ambient_sound`, `thermal_signature`, `rf_signature` and one distinct `acoustic_cue` per exit (each of the 38 directed exits gets its own line describing what is heard *that way*, so a blind player can tell exits apart). Every non-prose value must equal `tests/factories.py`. Names: Entry Kiosk, Transit Concourse, Skybridge Gate, Atrium Catwalk, Corporate Checkpoint, Kestrel's Basement Clinic, Flooded Culvert, Steam Manifold, Tiko's Pigeon Coop, Neon Scaffolding, Relay Dish Array, Drainage Outfall, Pier Overpass, Pier 9 Drop Locker. Gate `locked_reason` texts: a badge gate at the skybridge, a keypad hatch on the scaffolding. Hazard `cue_live` / `cue_clear` describe what the *next* turn will be. Exit ids in YAML must be opaque. `revision: "sector9-1"`.

- [ ] **Step 1: Loader tests.** `test_packaged_world_matches_the_frozen_topology` (compare every non-prose field with `make_world_data()`, ignoring exit ids), `test_loads_from_any_working_directory` (`monkeypatch.chdir(tmp_path)`), `test_acoustic_cues_are_distinct`, `test_no_player_facing_text_contains_a_node_id`, and one parametrized `test_bad_scenarios_name_the_problem` covering: unknown field, empty patrol waypoints, invalid route tag, edge to a missing node, edge with no return edge, return edge whose direction is not opposite, duplicate grid position, two exits in one direction, duplicate exit id, patrol waypoint not adjacent to the previous one, unknown hazard tag, unreachable node, non-mapping YAML, and a `!!python/object` tag. Each raises `WorldLoadError` whose message contains the offending name.
- [ ] **Step 2:** Run them, see them fail. Implement `loader.py` with `yaml.safe_load`, `importlib.resources.files("on_loan.data")` and Pydantic validation. Run them, see them pass. Commit.
- [ ] **Step 3: Simulation tests.** `initial_state` is deterministic per seed, differs across seeds, records turn 0 in `patrol_history`, and no patrol starts on the start node. `check_move` refuses a locked gate with its `locked_reason`, opens it with the flag, opens the hatch with `RF_SNIFFER` equipped, and gives the *same* error text for a hidden exit without the strip as for a nonsense id. `advance` adds minutes, one turn and one patrol step, sets `last_safe_node_id` to the departure node, appends `route_history` on success only. First intercept by patrol: one strike, position is the departure node, clock is edge minutes + 5, patrols stepped exactly once, `moved` False, `intercepted` True. Same for a live hazard on the edge. Stationary intercept retreats to `last_safe_node_id`. Second strike: two strikes, no retreat, no extra 5 minutes. A patrol leaving the destination this turn does not catch you; one arriving does. History keeps the last 5 turns, keyed.
- [ ] **Step 4:** See them fail, implement `simulation.py`, see them pass. Hazards are judged at `turn + 1`, i.e. the turn number after the action. `advance` emits a `GameEvent` for a move, an intercept (naming the patrol or hazard) and nothing else. Commit.
- [ ] **Step 5: Solvability tests.** Breadth-first search over `WorldSimulation` semantics for Route A (with `skybridge_override`), Route B (no mods, no flags), the thermal vent (with `THERMAL_STRIP`), and Route C (with `rooftop_hatch_code`): for every combination of patrol offsets and that route's own hazard phase, a zero-strike path to the destination exists in under 90 minutes; Route B in 60 or less. Also assert the straight-line minutes: A 26, B 46, vent 32, C 34. Use a small table-driven search (state = node, turn modulo the schedule period), not repeated Pydantic copies, and keep the whole file under about 20 seconds. One test must replay a found path through the real `WorldSimulation` to prove the search and the simulation agree.
- [ ] **Step 6:** Pass, lint, format, commit.

---

### Task 2: Ocular lease and perception filter

**Files:**
- Modify: `src/on_loan/implants/lease.py`, `src/on_loan/implants/perception.py`, `src/on_loan/implants/__init__.py`
- Test: `tests/test_implants.py`

**Interfaces:**
- Consumes: `on_loan.contracts`; `tests/factories.py`.
- Produces: exactly the stub signatures. `LeaseManager` static methods; `viewport_mode(tier, active_mod)`; `perceive(world, lease, active_mod, room_prose) -> PerceivedFrame`.

**Lease rules (exact):**
- Base tier: 3 until the bounce; from `bounce_minute` b: Tier 2 for minutes b..b+11, Tier 1 for b+12..b+23, Tier 0 from b+24. Base decay runs underneath every override.
- Tier 3 override while `minute < renewal_expires_at`, or `minute < kestrel_bypass_expires_at`, or `vexcorp_unlocked`.
- `renew`: `renewal_expires_at = max(minute, existing or 0) + 10`, count +1. `minute` is action completion. `kestrel_bypass`: `minute + 15`, marks used.
- `renew_blocked_reason`: blocked before the bounce, after the VexCorp unlock, or with credits < 40. Otherwise None.
- `initial(start_blind=True)`: grace 0, `bounce_minute=-24`, tier 0. `record_move` after grace is exhausted changes nothing.
- `view`: status `FULL LEASE` / `THROTTLED` / `DELINQUENT` / `REPO BLACKOUT` (append ` (TOP-UP)`, ` (BYPASS)` or ` (VEXCORP)` when an override is what lights Tier 3), and minutes until the tier next actually changes, else None.

**Perception rules (exact):**

| | Tier 3 | Tier 2 | Tier 1 | Tier 0 | THERMAL | RF | DASHCAM |
|---|---|---|---|---|---|---|---|
| viewport_mode | normal | monochrome | monochrome | blackout | thermal | rf | dashcam_lag |
| node labels | `map_label` | `REDACTED` | `REDACTED` | no nodes | `NO_TEXT` | `NO_TEXT` | `map_label` |
| geometry | all | all | current + 1 hop, rest `visible_geometry=False` | none | current + 2 hops, rest False | all False except current | all |
| links | all known | all known | between visible nodes only | none | between visible nodes, plus the vent | none | all known |
| exit label | `node.name` | `REDACTED` | `REDACTED` | `UNMAPPED` | `NO_TEXT` | `NO_TEXT` | `node.name` |
| minutes | `6m` | `6m` | `??m` | `??m` | `??m` | `??m` | `6m` |
| patrols | all, with heading | current + 1 hop, no heading | current + 1 hop, no heading | none | `HEAT`, warm only, 2 hops | `RF`, emitters anywhere | `LAG:-2T` from the snapshot keyed `turn - 2` |
| hazard hint | live/clear cue text for the next turn | `REDACTED` | `REDACTED` | None | None | cue text plus turns until clear | hazard name + ` (timing stale)` |
| room title | real | `REDACTED` | `REDACTED` | `NO SIGNAL` | `NO_TEXT` | `NO_TEXT` | real |

- An equipped mod decides the picture at *any* tier. Occlusions appear only at Tier 1 with `NONE` equipped: 2-3 rects, deterministic from `(seed, turn)`, inside 0..1, not overlapping each other, never covering the current node's grid position, banner `BILLING_BANNER`.
- Hidden edges are absent from exits, slots, links, hop distances and audio unless their mod is equipped. When shown: `is_hidden_shortcut=True`, link kind `vent`.
- Slots are 1..n in fixed order N, E, S, W, UP, DOWN over listed exits only. `locked_reason` is shown at every tier unless the flag is held or `bypass_mod` is equipped.
- Dashcam with no `turn - 2` snapshot: watermark `FEED_WARMUP`, no patrol markers. Otherwise watermark `FEED_DELAY`.
- Markers otherwise: `GUARD`, `DRONE`, `REPO` from `patrol.kind`. Heading is the direction of `next_node`, or `HOLD`.
- `special_tag` for a visible current-node RF or thermal signature under the matching mod.
- Audio is identical at every tier and with every mod: one `exit` cue per listed exit, `contact` cue when someone is here, `ambient` for the room, `patrol` cues within 1 hop (direction is the first step toward it, `HERE` at 0 hops), `hazard` cues for adjacent `audible` hazards using the cue for the next turn. While `world.listening`: patrols within 2 hops with heading in words ("moving E", "holding", or "coming to you" when its `next_node` is the player's node), cues for *all* adjacent hazards, and a `parcel` cue with the 1.1 Hz pump. A patrol whose next node is the player's or that is within 1 hop is `urgent`.
- `lease_warning`: a short line at Tiers 2, 1 and 0; None at Tier 3. `minutes_remaining` never negative.

- [ ] **Step 1: Lease tests** with a bounce at minute 9: tiers at 8, 9, 20, 21, 32, 33; renewal at 10 lights 10..19 and 20 falls back to Tier 2; renewal bought at 30 falls back to Tier 0 at 40, not to where it left off; stacked renewals extend from existing expiry; bypass 15 minutes, once; VexCorp never decays; blocked reasons; blind start; `view` countdowns.
- [ ] **Step 2:** Fail, implement `lease.py`, pass, commit.
- [ ] **Step 3: Perception tests.** A parametrized 4 x 4 matrix asserting every row of the table above. Dashcam: walk a hand-built history and assert positions equal `turn - 2` exactly, and warm-up on turns 0 and 1. Vent hidden with `NONE`, `RF_SNIFFER`, `KID_DASHCAM` at every tier and shown with `THERMAL_STRIP`. `test_hidden_exit_leaves_no_trace`: serialize the whole frame at the culvert and at the outfall and assert the vent's exit id, cue, and any slot gap are absent. `test_no_node_ids_in_frame`: no `N01`..`N14` anywhere in the JSON. Blackout exits still have direction, slot and cue. Listen reveals 2 hops and heading, and stops once the turn advances. Occlusions deterministic and never covering the current node, over 200 seeds.
- [ ] **Step 4:** Fail, implement `perception.py`, pass, lint, format, commit.

---

### Task 3: Narrative, comms, favors, endings and ledger

**Files:**
- Create: `src/on_loan/data/dialogues.yaml` (replace the stub)
- Modify: `src/on_loan/narrative/comms.py`, `endings.py`, `ledger.py`, `__init__.py`
- Test: `tests/test_narrative.py`

**Interfaces:**
- Consumes: `on_loan.contracts`; `tests/factories.py`.
- Produces: exactly the stub signatures.

**Comm options (exact ids, costs, gates):**

| id | contact | cost | needs | effect |
|---|---|---|---|---|
| `vex_transmit` | VEXCORP | FREE | lease bounced or blind start, seal cracked, not transmitted, not fenced | `transmit_manifest` |
| `vex_extract` | VEXCORP | FREE | transmitted, at N05 | `extract` |
| `marrow_override_pay` / `_favor` | MARROW | 30₵ / 1 Owed Favor | flag not held | `skybridge_override` |
| `marrow_sniffer_pay` / `_favor` | MARROW | 30₵ / 1 Owed Favor | at N03 or N10, not owned | `RF_SNIFFER` |
| `kestrel_thermal_favor` / `_clue` | KESTREL | 1 Owed Favor / FREE | at N06, not owned; `_clue` needs any clue and `clue_traded` unset | `THERMAL_STRIP` |
| `kestrel_bypass_favor` / `_clue` | KESTREL | 1 Owed Favor / FREE | at N06, bypass unused, lease bounced, not VexCorp-unlocked; `_clue` as above | `kestrel_bypass` |
| `tiko_hatch` | TIKO | FREE | at N09, flag not held | `rooftop_hatch_code` |
| `tiko_dashcam` | TIKO | 1 Owed Favor | at N09, not owned | `KID_DASHCAM` |
| `tiko_offer` | TIKO | FREE | seal cracked, not transmitted, offer not held | `fence_offer` |
| `tiko_fence` | TIKO | FREE | offer held, at N11, cracked, not transmitted | `fence` |
| `marrow_directions` / `kestrel_directions` / `tiko_directions` | each | FREE | current node is on that contact's patch | reply only |
| `sable_terms` | SABLE | FREE | seal intact | reply only |

- `_clue` options grant `clue_traded` too. Every unavailable option stays listed with a reason, unless showing it would spoil something: hide `_clue` options until a clue is held, hide `tiko_offer`, `tiko_fence` and `vex_extract` until the seal is cracked. `vex_transmit` is listed from the bounce, unavailable until the seal is broken.
- Directions replies are authored per node: the exit direction to take next toward the pier, what it sounds like, and any gate or hazard on it. Marrow covers N01-N05 and N13 (skybridge); Kestrel covers N01, N02, N06, N07, N08, N12 (underbelly, never mentions the vent); Tiko covers N01, N02, N09, N10, N11, N13 (rooftop). The direction word in each reply must match `tests/factories.py`.
- `resolve` re-checks availability itself; an unknown or unavailable option returns `CommRejection`. It never touches state.

**Story beats** (`StoryTrigger`): OPENING is one or two short messages. BOUNCE delivers three: the missed payment, Sable's demand, VEX-09's offer (which says how: crack the seal, then transmit from the comm). BLIND_START covers the premise plus the same demand and offer. TIER_1, TIER_0, FIRST_STRIKE, SEAL_CRACKED (tells the player their remaining choices), TRANSMITTED, LATE.

**Prose:** `room_prose` for all 14 nodes x 4 variants: sighted (normal, monochrome, dashcam), blind (blackout), thermal, rf. Sighted prose must not name a place outright, because Tier 2 redacts names. Prose must be true regardless of where patrols are. Parcel readings: priority thermal (`parcel_warm`), RF (`parcel_beacon`), listening (`parcel_pulse`), then plain sighted or blind with no clue; different text once the seal is broken (what is actually inside).

**Endings (exact):** precedence second strike, then `elapsed_minutes >= cutoff_minutes`, then handoff. Handoffs: `parcel.fenced` -> BLACK_MARKET_FENCE; `parcel.extracted` -> COMPANY_ASSET; at the destination: transmitted -> COMPANY_ASSET, intact -> INDENTURED_EYES if `renewals_purchased >= 1` or `favors_owed >= 2` else GHOST_COURIER, cracked and untransmitted -> None. Rewards: Ghost 600, Indentured 350, Company 0 (eyes restored for 72 hours, account cleared), Fence 900, Repo 0, Missed 0; each with an `outcome_line` naming the gain or loss, and an epilogue of 3-6 sentences.

**Ledger:** tables `on_loan_meta(schema_version)`, `on_loan_runs(run_id PRIMARY KEY, ending, elapsed_minutes, finished_at, summary_json)`, `on_loan_checkpoint(slot PRIMARY KEY CHECK (slot = 1), run_id, snapshot_json)`. Prefixed so `reset` can clear only this app's tables. Creates parent folders on a missing path. Opening a non-SQLite file, a newer schema, or a corrupt database raises `GameHostError` with the path in the message and leaves the file byte-for-byte unchanged. Close every connection (Windows holds file locks). `complete_run` inserts with ON CONFLICT DO NOTHING and deletes the checkpoint only if its `run_id` matches, in one transaction. `stats().discovered` is in `EndingId` order.

- [ ] **Step 1: Endings tests.** All six; one favor versus two; one renewal versus none; second strike beats cutoff beats handoff; arrival at exactly 90 is missed; cracked arrival gives None; `delivery_choices` for intact, cracked, offer held, and transmitted. Fail, implement, pass, commit.
- [ ] **Step 2: Ledger tests** in `tmp_path`: round-trip, idempotent double completion, completion clears its own checkpoint but not another run's, checkpoint equality, wrong revision, corrupt file unchanged, newer schema unchanged, unrelated table survives `reset`, best Ghost time. Fail, implement, pass, commit.
- [ ] **Step 3: Comms tests.** Parametrize the option table: available when its needs are met, a reason when each need fails, and the exact effect. Insufficient credits is rejected. Every node has all four prose variants of 2-4 sentences. Every directions reply contains the right direction word. No player-facing string contains a node id. The vent is never mentioned by text shown without the strip. All story triggers produce text. Summaries add the reward to credits and use place names. Malformed `dialogues.yaml` content raises `ValueError` naming the key. Fail, author the YAML, implement, pass.
- [ ] **Step 4:** Lint, format, commit.

---

### Task 4: Diegetic Textual TUI

**Files:**
- Modify: `src/on_loan/tui/on_loan.tcss`, `viewport.py`, `radar.py`, `modals.py`, `screens.py`, `__init__.py`
- Test: `tests/test_tui.py`

**Interfaces:**
- Consumes: `PlayerView`, `TurnOutcome`, `GameHost`, `GameSession`, `TitleInfo`, `GameHostError` and the command types from `on_loan.contracts`. Nothing from `world`, `implants` or `narrative`.
- Produces: `OnLoanApp(host: GameHost, *, reduced_motion: bool = False)`, which runs title -> HUD -> debrief -> title. Widgets with stable ids for Task 5's tests: `#viewport`, `#radar`, `#status`, `#comms`, `#exits`, `#room`; screens `TitleScreen`, `HudScreen`, `EndingScreen`, `ResizeScreen`; modals `CommModal`, `HardwareModal`, `ParcelModal`, `CrackSealModal`, `RenewModal`, `HelpModal`.

**Behaviour (exact):**
- Theme classes on the HUD screen, exactly one at a time: `mode-normal`, `mode-monochrome`, `mode-blackout`, `mode-thermal`, `mode-rf`, `mode-dashcam` from `frame.viewport_mode`, plus `tier-3`..`tier-0`. Palette per spec section 6, Agent 4.
- Keys: W/A/S/D and arrows move by direction; `1`-`6` by slot; space listens; `.` waits; `R` renew confirm; `H` hardware; `C` comms; `P` parcel; `Shift+P` crack confirm, also reachable as a button inside the parcel modal; `Q` saves and quits, or returns to title from the debrief; `?` help; `M` toggles reduced motion. Enter confirms, Esc cancels or closes. Focus never leaves an open dialog. The crack dialog focuses Cancel first.
- A direction with no listed exit costs nothing and says so. A rejected command shows `outcome.error`. Commands go through one method that ignores input while one is in flight or once the run has ended, so key repeat cannot double-submit from a stale frame.
- The viewport is one custom widget. Map from `frame.nodes` and `frame.links` on the 11 x 7 grid with orthogonal lines; show marker plus heading arrow for patrols, `@` for the player, a distinct glyph for the destination, dotted outlines for `visible_geometry=False`. Occlusion rects are drawn over map cells only. Blackout and occlusion content never leaves the widget. Static animates with a low-rate timer that stops under reduced motion and when the widget is not in blackout.
- Labels wider than their cell are shortened for the map (`REDACTED` becomes a block bar such as `▓▓▓▓`), never overlapping a neighbour.
- Every state is distinguishable without color: text or shape as well.
- Escape all view text before it reaches Rich/Textual markup. `[UNLICENSED LAYER]` and `[R]` look like markup tags; use `Text` or `Content` objects, or `markup=False`.
- Layout at 80x24: every control visible without scrolling (status, map, all six exit lines, footer); the acoustic feed and comm feed may scroll. At 140x40 the same regions breathe. Below 80x24 push `ResizeScreen` with quit and an automatic return; resizing with a modal open must restore that modal.
- `GameHostError` from `submit`, `save`, `new_session` or `resume_session` shows a message and leaves the current screen usable. If Save & Quit fails, offer to stay or quit without saving.
- Title shows `endings_line`, Continue only when `has_checkpoint`, `checkpoint_note` if set, New Run, Quit. New Run with a checkpoint present asks first, since it will replace the save.
- Debrief shows ending title, epilogue, outcome line, clock, credits, renewals, favors, seal, mods, route, `endings_line`, and offers New Run or Title.
- Diegetic labels: `VEYLAN OPTICS OS v4.2`, `EARWARE SONAR`, `PARCEL BIOMETRIC FUSE: INTACT`, `DROP CUTOFF: 04:00`, seal chip `[SEALED]` / `[COMPROMISED]`.

- [ ] **Step 1:** Write `FakeHost` / `FakeSession` test doubles in `tests/test_tui.py` that return `PlayerView`s built directly from contract models (one per tier and mod, with redacted labels, occlusions, six exits, long cues, a hidden-exit case) and record submitted commands.
- [ ] **Step 2: Tests**, each at 80x24 and 140x40 where layout matters: theme class per mode and tier; occlusion banner text rendered inside the viewport region and `#exits` text untouched; blackout static in the viewport while exits and radar stay readable; bracketed labels render literally; every key emits the right command; slot keys follow the current frame; no-exit direction submits nothing; modals open and close by keyboard; crack needs confirmation and defaults to Cancel; rapid double Enter submits once; Continue visibility; new-run confirmation; error paths for each `GameHostError`; ending flow; resize below and back with a modal open; every widget region lies inside the screen; reduced motion stops the timer.
- [ ] **Step 3:** Fail, implement, pass. Commit in reviewable pieces.
- [ ] **Step 4:** Look at it. Export `app.export_screenshot()` SVGs for all six modes at both sizes to a scratch folder outside the repo, inspect them, and fix what looks wrong: misaligned lines, clipped text, weak contrast. Lint, format, commit.

---

### Task 5: Engine, CLI and end-to-end verification (after Tasks 1-4 merge)

**Files:**
- Create: `src/on_loan/engine.py`, `tests/test_engine.py`, `tests/test_e2e_routes.py`, `docs/DEVIATIONS.md`
- Modify: `src/on_loan/app.py`, `README.md`

**Interfaces:**
- Produces: `GameEngine(world_data, narrative, ledger, snapshot)` implementing `GameSession`; `LocalHost(ledger_path, seed, start_blind)` implementing `GameHost`; `main(argv=None) -> int`.

**Turn order:** validate -> resolve immediate effect -> clock and patrols (`advance`) -> lease at the final minute -> ending -> frame. Rejected commands change nothing. Inspecting is free.

- [ ] **Step 1: Engine tests.** Costs of every action; rejected commands leave the snapshot equal; the bounce fires after the second successful move and an intercepted move does not count; one-shot story beats; comm effects applied once; swap to the same or an unowned mod rejected; ending frozen; all six endings through accepted commands from authored data; one favor versus two; one renewal versus none; cracked arrival; arrival at exactly 04:00; save and resume equality of the view; double completion.
- [ ] **Step 2:** Implement, pass, commit.
- [ ] **Step 3: CLI tests.** `--seed`, `--start-blind`, `--ledger-path`, `--reset-ledger` (prints the resolved path, needs a typed `yes`), a corrupt ledger exits non-zero with a readable message. Implement, pass, commit.
- [ ] **Step 4: Pilot tests.** Keyboard-only full runs with a real host and temporary ledger at 80x24 and 140x40: Ghost Courier, Company Asset, Dead Drop Missed; a strict blind Underbelly run choosing exits only from on-screen text; the thermal shortcut; a live route pivot; save, reopen and continue.
- [ ] **Step 5:** Wheel build and run from outside the repo; clean-checkout suite; README; deviations; push.
