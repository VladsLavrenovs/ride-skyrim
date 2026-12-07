# Skyrim notes

Findings about driving the player from the hub. Phase 1b fills in the answers below.

## How speed control works (current approach)

- The plugin sets the player's **base `SpeedMult`** actor value:
  `SpeedMult = (speed_kmh / world_scale) / kmh_at_speedmult_100 * 100`, clamped to
  `[min_speedmult, max_speedmult]`.
- Movement speed is cached by the game, so after each change the plugin nudges
  `CarryWeight` by +0.1/−0.1 (temporary modifier). That's the usual refresh trick.
- Changes smaller than 0.25 SpeedMult points are skipped, to avoid needless refreshes.
- It runs on the game's main thread: a background thread queues a task through the SKSE task
  interface at about 20 Hz. Only one task is queued at a time, so nothing piles up during
  loading screens.
- **Staleness** uses the plugin's own receive time (never the hub's `t`):
  - no packet for `stale_after_s` (2 s): target speed 0, so the character stops;
  - no packet for `release_after_s` (10 s), or an `idle` packet: control is released and
    `SpeedMult` goes back to its original value.
- **Save hygiene:** on every save (including autosaves) the original `SpeedMult` is restored
  before the game writes, then re-applied on the next tick. Our value never gets baked into a
  save.
- **Measured speed:** horizontal path length of the player's position over a 1 s window,
  converted with `units_per_meter` (default 70, i.e. 1 unit ≈ 1.428 cm). Position jumps of
  more than 50 m in one tick (fast travel, doors) reset the window.

The player still has to be moving: for now, use **auto-move** (default key `C`) with
**Always Run** on. The autopilot (Phase 3/4) replaces this.

## Phase 1b test procedure

### Install

1. Download the latest `CardioHub-skse-<sha>` artifact from the
   [skyrim-plugin workflow](https://github.com/VladsLavrenovs/ride-skyrim/actions/workflows/skyrim-plugin.yml)
   (you need to be signed in to GitHub).
2. In MO2: *Install a new mod from an archive*, pick the zip, name it `Cardio Hub (dev)`, and
   enable it. It contains `SKSE/Plugins/CardioHub.dll` and `CardioHub.toml`.
3. Single-PC mode needs no firewall change (`127.0.0.1`). In split mode, allow
   `SkyrimSE.exe` inbound on UDP 47800 when Windows asks.

### Run

1. Launch Skyrim through SKSE from MO2. Check
   `Documents/My Games/Skyrim Special Edition/SKSE/CardioHub.log` for
   `Listening for hub packets on UDP port 47800`.
2. Load a save on a long, flat, straight road, in third person. For example, the road south
   from the Whiterun stables towards Riverwood.
   Turn on god mode (`tgm`) so nothing interrupts the run.
3. Turn on Always Run, face down the road, and press auto-move.
4. In a terminal on the hub machine (or this PC):

   ```powershell
   cd hub
   uv run cardio-hub fake-send --profile sweep
   ```

   The sweep holds 3, 5, 8, 10, 15, 20, 25, 30, 35, 40 km/h for 15 s each (about 3 minutes).
   Steer to stay on the road; **don't sprint**.
5. Copy the CSV out (it's rewritten every game launch) and analyse it:

   ```powershell
   uv run cardio-hub calib-report "$env:USERPROFILE\Documents\My Games\Skyrim Special Edition\SKSE\CardioHub_calibration.csv"
   ```

6. Put the recommended `kmh_at_speedmult_100` into `CardioHub.toml` (in the MO2 mod folder),
   restart the game, run the sweep again, and check that the errors are now within a few
   percent.
7. Repeat once with **walking** (Always Run off) using `--profile walk`; walk speed has its
   own base, and the report lists walking rows separately.

Other useful runs:
- `uv run cardio-hub fake-send --speed 25 --duration 120`: hold one speed to eyeball it.
- `uv run cardio-hub fake-send --profile ride`: build-up / hold / stop; shows responsiveness.
- Stop the sender mid-run (Ctrl+C): the character should stop within about 2 s, and
  `SpeedMult` should return to normal after 10 s (see `CardioHub.log`).

## Phase 1b questions

| # | Question | Answer |
|---|---|---|
| 1 | Is `SpeedMult` + refresh smooth and controllable from 3 to 40 km/h? Lag? Linear? | _todo_ |
| 2 | Measured km/h per `SpeedMult` point (`kmh_at_speedmult_100`)? Is 70 units/m right? | _todo_ |
| 3 | Does an AI-driven player (`SetPlayerAIDriven` + travel package) respect `SpeedMult`? | _todo: needs a test ESP with a travel package_ |
| 4 | How do walk/run/sprint animations look at these speeds (foot sliding)? | _todo_ |

**Checking the 70 units/m assumption (question 2):** time the run between two fixed points
whose real-world distance is known in game units (e.g. with `player.getpos x` at each end),
or compare against a known in-game distance. If the CSV's measured speed and the stopwatch
disagree, adjust `units_per_meter`.

## Not yet decided

- Tourist mode technique (Phase 3).
- HUD technology (Phase 3).
- Fallback if `SpeedMult` proves unusable: direct velocity scaling.
