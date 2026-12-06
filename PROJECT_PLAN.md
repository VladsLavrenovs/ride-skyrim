# Skyrim Cardio Hub — Project Plan

> A single "cardio hub" that reads my indoor training devices (Wahoo KICKR CORE 2, KingSmith walking pad, Apple Watch HR), holds ERG power, logs realistic calories, and streams live data into a **Skyrim Anniversary Edition mod** so I can ride or walk through Skyrim at realistic speeds.

This file is the source of truth for Claude Code. Read it fully before starting any phase. Work **phase by phase**, and do not start a phase before the previous phase's acceptance criteria pass.

---

## 1. Goals

1. **One hub for all cardio devices.** Trainer, walking pad and HR in one service, with one data format and one log format.
2. **Realistic calories.** Bike calories come from measured work (kJ), and walk calories from a standard walking formula. No inflated fitness-app numbers.
3. **Skyrim as the world.** I ride or walk along in-game roads in third person, with my speed driven by real watts or real belt speed, and with no risk of dying.
4. **Simple ERG.** The trainer holds a target wattage that I set. Terrain does **not** change resistance.
5. **Analysis-friendly logs.** Every session produces files I can upload to Claude chat for trend analysis.
6. **Public-ready by design.** Built for my setup first, but structured so anyone with a smart trainer and Skyrim AE can install, configure and extend it (see section 9). Prior art to learn from: **GTBikeV** (GTA V smart-trainer mod with autodrive and FIT export). No finished Skyrim equivalent found.

### Non-goals (for now)
- No terrain-driven resistance (no SIM mode).
- No multiplayer.
- No use of Zwift assets, models or private APIs.
- No reliance on the Zwift Companion app (its HR relay is closed).

---

## 2. Hardware & environment

| Device | Role | Connection |
|---|---|---|
| Wahoo KICKR CORE 2 + Zwift Cog | Power, cadence, speed, ERG control | **Wi-Fi via Wahoo Direct Connect (DirCon)**. Core 2 has no Ethernet dongle port; DirCon over Wi-Fi only. |
| Apple Watch SE | Heart rate | Bluetooth LE, via an HR-broadcast app (HeartCast / HeartBLE / similar) acting as a standard BLE HR strap |
| KingSmith walking pad | Belt speed, distance | Bluetooth LE (protocol TBD: FTMS or KingSmith proprietary) |
| Mac Mini M4 | **Runs the Cardio Hub** (has built-in Bluetooth) | LAN |
| Gaming PC (Windows, dual boot) | **Runs Skyrim AE (Steam) + mods via MO2** | LAN. **No Bluetooth.** |

The gaming PC has no Bluetooth, so **all device I/O happens on the Mac Mini**. The PC only receives a UDP stream.

**Supported deployment modes (both must work):**
- **Split mode (my setup):** hub on another machine (Mac/Linux/homelab), Skyrim PC receives UDP over LAN.
- **Single-PC mode (most public users):** hub runs on the same Windows PC as Skyrim (BLE via PC Bluetooth or a USB dongle, or ANT+ stick), streaming to `127.0.0.1`. Shipped as a single `.exe`.

---

## 3. Architecture

```
Apple Watch ──BLE──┐
Walking pad ──BLE──┤
                   ├──► Mac Mini: CARDIO HUB (Python) ──UDP (LAN)──► Windows PC: Skyrim AE + SKSE plugin
KICKR CORE 2 ─Wi-Fi┘          │   ▲
                              │   └── control: ERG target, mode (ride/walk), session start/stop
                              ▼
                  sessions/  (CSV per second + summary JSON)  ──► upload to Claude for analysis
```

### Components
1. **`hub/`: Cardio Hub (Python 3.12+, managed with `uv`)**
   - Device adapters behind a **plugin interface** (entry points), so others can add devices without touching the core:
     - **`ftms_ble`: primary, generic path.** Standard Bluetooth FTMS covers most smart trainers (Wahoo, Tacx, Elite, JetBlack, Saris, etc.) and many treadmills.
     - `kickr_dircon`: Wahoo Wi-Fi/Direct Connect (FTMS tunnelled over TCP), used in my setup.
     - `antplus_fec`: ANT+ FE-C via USB stick (later; lots of users have ANT+ dongles).
     - `hr_ble`: standard BLE heart rate (chest straps, Apple Watch broadcast apps).
     - `walkingpad_ble`: KingSmith / FTMS treadmills.
     - `fake`: scripted data for tests and demo without hardware.
   - ERG controller.
   - Physics model: power → speed.
   - Calorie engine.
   - Session logger.
   - UDP broadcaster + small control API.
   - Simple local web dashboard (optional, later phase).
2. **`skyrim-plugin/`: SKSE plugin (C++23, CommonLibSSE-NG as a git submodule, CMake + vcpkg)**
   - UDP listener thread.
   - Player speed control, tourist mode (god mode + non-hostile), autopilot along roads, HUD.
3. **`.github/workflows/`: CI**
   - Windows runner builds the SKSE DLL on every push and uploads it as an artifact (the dev on the Mac doesn't need MSVC).
   - Linux/macOS runner runs hub tests and lint.

### Repo layout
```
skyrim-cardio-hub/
├── PROJECT_PLAN.md          ← this file
├── README.md
├── hub/
│   ├── pyproject.toml
│   ├── config.example.toml
│   ├── src/cardio_hub/
│   │   ├── main.py
│   │   ├── config.py
│   │   ├── devices/{base.py, kickr_dircon.py, ftms.py, hr_ble.py, walkingpad_ble.py, fake.py}
│   │   ├── erg.py
│   │   ├── physics.py
│   │   ├── calories.py
│   │   ├── logger.py
│   │   ├── stream.py        (UDP out + control in)
│   │   └── dashboard/       (later)
│   └── tests/
├── skyrim-plugin/
│   ├── CMakeLists.txt
│   ├── vcpkg.json
│   ├── src/{main.cpp, UdpListener.*, Movement.*, TouristMode.*, Autopilot.*, Hud.*, Config.*}
│   ├── config/CardioHub.toml          (deployed to Data/SKSE/Plugins/)
│   ├── papyrus/                       (only if needed, e.g. AI packages)
│   └── data/                          (ESP/ESL with travel packages, waypoints)
├── routes/                            (route definitions, JSON; community-contributed, schema-validated in CI)
├── packaging/                         (PyInstaller spec for hub .exe, FOMOD installer for MO2/Vortex)
├── docs/{protocol.md, dircon-notes.md, skyrim-notes.md}
└── .github/workflows/{hub.yml, skyrim-plugin.yml}
```

---

## 4. Data contracts

### 4.1 Hub → Skyrim live packet (UDP, JSON, 10 Hz)
Default target: `<gaming-pc-ip>:47800`. Keep it small and versioned.

```json
{
  "v": 1,
  "seq": 18342,              // monotonically increasing; receiver drops out-of-order packets
  "t": 1733425000.123,       // hub wall clock, for logging only (see staleness rule below)
  "mode": "ride",            // "ride" | "walk" | "idle"
  "power_w": 182,
  "cadence_rpm": 88,
  "hr_bpm": 141,
  "speed_kmh": 29.4,         // hub-computed (physics for ride, belt speed for walk)
  "grade_pct": 1.8,          // last grade received from Skyrim (echo, for logging)
  "distance_m": 4210.5,
  "kcal": 212.4,
  "erg_target_w": 180,
  "session_id": "2026-12-05T21-50-00",
  "paused": false
}
```

**Staleness rule:** the receiver judges freshness by its **own receive time**, never by `t`. The Mac and PC clocks are not synchronized. If no packet has arrived for > 2 s, the plugin treats data as lost and coasts to a stop.

### 4.2 Skyrim → Hub telemetry (UDP, JSON, 2–5 Hz)
Lets the hub use terrain slope for **speed physics only** (never for trainer resistance).

```json
{ "v": 1, "t": 1733425000.2, "pos": [x, y, z], "grade_pct": 1.8, "cell": "WhiterunExterior03", "route": "whiterun_riverwood", "waypoint": 3 }
```

### 4.3 Control API (hub)
Small HTTP (FastAPI) or UDP command channel on the Mac Mini. It controls trainer resistance, so it must not be open to anything on the network: bind to `127.0.0.1` by default (set `api_bind` to the LAN interface for split mode) and require a shared `api_token` header on all write endpoints. The Skyrim → hub `erg_delta` UDP command carries the same token.
- `POST /session/start {mode}` / `POST /session/stop`
- `POST /erg {watts}` (also +/- hotkeys in Skyrim that send `erg_delta`)
- `GET /status`

### 4.4 Session logs
Directory: `~/cardio-hub/sessions/<session_id>/`
- `samples.csv`: 1 Hz rows: `t, elapsed_s, mode, power_w, cadence_rpm, hr_bpm, speed_kmh, grade_pct, distance_m, kcal_cum, erg_target_w`
- `summary.json`: duration, distance, avg/max power, normalized power (bike), avg/max HR, total kJ, total kcal, kcal method, avg speed, route, and the user config snapshot (weight etc.)
- `activity.fit`: FIT export for Strava (see 4.5).
- `route.png`: the session's route drawn on a Skyrim map image (see 4.5).

Summaries should be readable enough to paste or upload into Claude chat directly.

### 4.5 FIT export + Strava ("Skyrim on Strava")
Goal: every session can be uploaded to Strava with power, HR, cadence, speed, distance, calories **and a map track shaped like the route I rode in Skyrim**. This works the same way Zwift places its fictional Watopia world on real-world coordinates.

- **Writer:** Python FIT encoder (candidate: `fit-tool`; verify that it writes valid activity files). Messages: `file_id`, `record` (1 Hz: timestamp, position_lat/long, altitude, distance, speed, power, heart_rate, cadence), `lap`, `session`, `activity`. Validate output with Garmin's FIT SDK tools / FitCSVTool in tests.
- **Sport type:** `cycling` / sub-sport `virtual_activity` for rides; `walking` (indoor/virtual) for walks. This makes Strava treat them as **Virtual Ride / Virtual Walk**.
- **Calories:** write `total_calories` from our calorie engine so Strava shows our number, not its own estimate.
- **Fake GPS ("Skyrim projection"):**
  - Convert Skyrim world `(x, y, z)` from the telemetry (4.2) to metres (5.3, times `world_scale`), then to lat/lon offsets from a configurable **anchor point**: `lat = anchor_lat + north_m / 111_320`, `lon = anchor_lon + east_m / (111_320 * cos(anchor_lat))`. Altitude = z in metres plus an offset.
  - **The anchor must be in open ocean, far from land and real roads** (default e.g. an empty spot in the Baltic Sea or the Atlantic; configurable). That way the track never matches real Strava segments or leaderboards. Never anchor it on real roads.
  - Distance in the FIT comes from the hub's physics distance, not from the fake GPS, so the numbers stay honest. **Verify** that Strava uses the FIT `distance` stream for virtual activities instead of recalculating distance from the GPS points. If it recalculates, scale the fake track so its length matches the physics distance.
  - Walk-mode sessions without Skyrim (just the walking pad) export without GPS.
- **Skyrim map image:** Strava will only draw the line on its own (ocean) map. So also render `route.png`: the track drawn on a Skyrim world-map image (I supply the map image; coordinate calibration via 2–3 known landmarks, e.g. Whiterun, Solitude, Windhelm). I add it to the Strava activity as a photo manually.
- **Upload:** first manual (drag `activity.fit` into Strava). Later (Phase 7) optional automatic upload via the Strava API (`POST /uploads`, OAuth app on my account), with the title like "Skyrim: Whiterun → Riverwood" and `route.png` path printed for manual photo add.
- **Done when:** a test ride's `activity.fit` passes FIT validation, imports into Strava as a Virtual Ride with correct power/HR/cadence/kcal, and its map line has the shape of the Skyrim route.

---

## 5. Core formulas

### 5.1 Power → speed (ride mode)
Energy-based integration each tick (`dt = 0.1 s`). Inertia, coasting and hills fall out naturally, with no per-tick root solving:

```
P_wheel  = P_meas * (1 - drivetrain_loss)
F_resist = m*g*Crr*cos(θ) + m*g*sin(θ) + 0.5*ρ*CdA*v²
KE      += (P_wheel - F_resist*v) * dt
KE       = max(KE, 0)
v        = sqrt(2*KE / m_eff)
```
Defaults (configurable): `Crr=0.004`, `CdA=0.32` (road bike, hoods), `ρ=1.225`, `g=9.81`, `drivetrain_loss=0.025`, `m = rider_kg + bike_kg (8.5)`, `m_eff = m + 1.5` (wheel rotational inertia).
- **Why not a simple lag filter:** `v += (v_target - v) * 0.15` per tick makes a 30 km/h → 0 coast take about 2 s. A real bike coasts for 30 s or more. The energy model gets this right.
- **Zero speed:** at `v = 0` the `F_resist*v` term is 0, so standing starts work without dividing by zero. On a downhill with `P = 0`, gravity accelerates the rider, as it should.
- `θ = atan(grade_eff)`, where `grade_eff = grade * grade_scale`. Grade comes from Skyrim telemetry, smoothed (rolling ~3 s) and clamped to ±15%.
- **`grade_scale`** (default `0.5`): Skyrim roads are often steeper than real roads, and in ERG mode a 15% climb at 180 W is about 5 km/h. This affects **speed only**, never trainer resistance. Set to `1.0` for full realism, `0` for a flat world.
- **Unit tests:** steady-state speed on the flat matches a known reference (e.g. 200 W, 75 kg rider, defaults, flat ≈ 34 km/h); a coast from 30 km/h takes > 20 s to drop below 10 km/h.

### 5.2 Calories
- **Ride:** `kcal = total_kJ` (assumes ~24% gross efficiency, the standard cycling rule of thumb: 1 kJ of mechanical work ≈ 1 kcal burned). Store `kJ` too.
- **Walk:** ACSM walking equation:
  `VO2 (ml/kg/min) = 3.5 + 0.1·v + 1.8·v·grade`, where `v` is in m/min and `grade` is a fraction,
  `kcal/min = VO2 · weight_kg / 1000 · 5`.
  - **`grade` is the walking pad's real incline** (0 for flat pads), **never Skyrim's terrain grade**. The belt doesn't tilt when the character climbs a hill, so using in-game grade would inflate calories.
  - The walking equation is valid for about 3–6 km/h. Above **8 km/h** use the ACSM running equation (`VO2 = 3.5 + 0.2·v + 0.9·v·grade`). Between 6 and 8 km/h use walking unless cadence/stride data says otherwise; log which equation was used.
- Both the ride and walk numbers are **gross** calories (they include resting metabolism), so they are directly comparable.
- **HR cross-check (optional, logged separately, never the primary number):** Keytel et al. HR-based estimate, so I can compare methods.

### 5.3 Skyrim units
- Commonly cited: **1 Skyrim unit ≈ 1.428 cm (≈ 70 units per metre)**. **Verify in phase 3** by measuring a known distance in game.
- Skyrim is small at real scale: Whiterun → Riverwood is roughly 1–2 km, so about 3 minutes at 30 km/h.
- **`world_scale`** (default 1.0) defines how many real metres one in-game metre is worth:
  - **In-game movement speed** = `speed_kmh / world_scale`. With `world_scale = 4`, a 30 km/h ride moves the character at 7.5 km/h of in-game ground speed, so routes take 4× longer.
  - **Fake GPS track** (4.5) is stretched by `world_scale`, so the Strava map line length matches the distance ridden.
  - **Logged/FIT distance, speed and calories always come from the physics model** and are never affected by `world_scale`.

---

## 6. Phases

Each phase has a deliverable and acceptance criteria. Write tests where possible (I have a QA background, so test the hub with the `fake` device adapter).

### Phase 0: Repo + CI skeleton
- Monorepo layout above, `uv` project for hub, CMake/vcpkg project for plugin (CommonLibSSE-NG template targeting AE).
- GitHub Actions: `hub.yml` (ruff + pytest), `skyrim-plugin.yml` (windows-latest, build DLL, upload artifact).
- **Done when:** both workflows are green and the empty plugin DLL downloads as an artifact.

### Phase 1: Device spikes (highest risk, do first)
1. **KICKR over Wi-Fi (DirCon)**
   - Discover via mDNS/zeroconf service `_wahoo-fitness-tnp._tcp` (default TCP port seen in the wild: 36866).
   - DirCon tunnels BLE GATT over TCP (discover services → characteristics → enable notifications → read/write). Use reference implementations to get the message framing right: **github.com/Berg0162/DirCon** and **qdomyos-zwift**'s dircon code. Document findings in `docs/dircon-notes.md`.
   - Subscribe to FTMS (service `0x1826`), Indoor Bike Data (`0x2AD2`), and parse power + cadence + speed.
   - **First thing to prove:** that the KICKR CORE 2 accepts a DirCon connection from a third-party client at all.
   - **Risk:** Wahoo "secure pairing" on Core 2. Setting up Wi-Fi via the Wahoo app should handle it. If DirCon from a third-party client is refused, **fallback = BLE FTMS from the Mac Mini via `bleak`**. Keep the device interface identical so the fallback is a config switch.
   - **Connection limits:** find out how many simultaneous DirCon/BLE clients the trainer accepts, and whether the Wahoo or Zwift app (on a phone, tablet or other machine) holds the FTMS control point and blocks ERG. Document it in `docs/dircon-notes.md` and in troubleshooting.
   - **macOS + `bleak` notes:** CoreBluetooth hides MAC addresses and gives each device a per-Mac UUID, so match devices by advertised name and/or service UUID, never by address. The terminal (dev) or the bundled app (release) needs macOS Bluetooth permission; document the prompt in the README.
2. **Apple Watch HR**
   - Watch runs HeartCast/HeartBLE. Mac Mini reads the standard Heart Rate service (`0x180D`) and measurement (`0x2A37`) via `bleak`.
   - Bonus test: KICKR CORE 2 HR bridging. Check whether HR shows up on the DirCon link. If yes, support it as an alternative HR source.
3. **ERG**
   - FTMS Control Point (`0x2AD9`): Request Control (`0x00`), Start/Resume (`0x07`), Set Target Power (`0x05`, sint16 watts). Confirm the trainer holds the target.
- **Done when:** `uv run cardio-hub probe` prints live watts, cadence, HR at ≥ 1 Hz, and `cardio-hub erg 150` makes the trainer hold ~150 W.

### Phase 1b: Skyrim movement spike (can run in parallel with Phase 1)
The device protocols (FTMS, DirCon) are proven, with reference code. The real unknowns are on the Skyrim side, so test them before building the full hub.
- Minimal `fake` sender: a script that streams 4.1 packets with a scripted speed profile (e.g. 0 → 10 → 30 → 0 km/h) over UDP.
- Bare SKSE plugin: UDP listener + apply speed to the player. No HUD, no tourist mode, no config UI.
- Answer and document in `docs/skyrim-notes.md`:
  1. Does `SpeedMult` (+ refresh trick) give smooth, controllable speed from 3 to 40 km/h? How laggy is it? Is it linear?
  2. What's the in-game speed per `SpeedMult` %, measured (also verifies 5.3)?
  3. **Autopilot check:** with `SetPlayerAIDriven` and a hand-placed travel package (a test ESP is fine), does the AI-driven player respect `SpeedMult`, or does the AI pick its own walk/run speed?
  4. How do walk/run/sprint animations look at these speeds (foot sliding)?
- **Done when:** the scripted profile visibly changes player speed in game, and questions 1–4 have written answers. If `SpeedMult` or AI-driven movement fails, pick the fallback (direct velocity scaling, custom movement) **before** Phase 3.

### Phase 2: Hub MVP
- Device abstraction + `fake` adapter (scripted power/HR profiles for tests).
- ERG controller (set, +/- 5 W/10 W steps, ramp-in over 3 s, safety: auto-release ERG if cadence = 0 for > 5 s, re-engage on pedalling).
- Physics (5.1), calories (5.2), session logger (4.4), UDP stream (4.1), control API (4.3).
- Reconnect logic for every device (drops are common with Wi-Fi trainers).
- **Done when:** a 20-min ride logs a correct `samples.csv` + `summary.json`, kcal ≈ kJ, unit tests pass for physics/calories with known reference values, and simulated device drops recover automatically.

### Phase 3: Skyrim MVP (ride on foot first, no bike model)
- SKSE plugin with a UDP listener on a background thread, feeding the latest packet into a thread-safe struct consumed on the game's main thread.
- Apply the staleness rule (4.1): coast to a stop by receive time, ignore out-of-order `seq`.
- **Tourist mode** (toggle hotkey + config): god mode (equivalent of `tgm`) and NPCs/creatures non-hostile to the player (e.g. friendly faction / combat-ignore approach). Pick the cleanest technique and document it in `docs/skyrim-notes.md`. God mode alone isn't enough; also cover:
  - fall damage and drowning,
  - scripted/world attacks (random dragon attacks, ambush events, vampire attacks on towns),
  - crime and bounty (e.g. bumping into NPCs, trespassing on the route),
  - **save hygiene:** tourist mode is runtime-only. Turn it off when a session ends and on save, so god mode and faction changes are never baked into the user's save file. Re-apply on load if a session is active.
- **Speed control:** use the technique chosen in Phase 1b. Calibrate so displayed km/h = real ground speed / `world_scale` (5.3).
- Force third-person camera while a session is active.
- Send telemetry (4.2) back to the hub (position + computed grade from z-delta over distance).
- **HUD:** watts, HR, cadence, km/h, distance, kcal, ERG target. Start with a minimal overlay (e.g. ImGui-based SKSE overlay or a SkyUI widget, whichever is simplest and stable on AE).
- **Autopilot prototype:** one hard-coded travel package from Whiterun's gate to Riverwood, driven at hub speed. This is the riskiest part of the project, so prove it here; Phase 4 then generalizes it into routes.
- **Note: ESP work is Windows-only.** Travel packages, XMarkers and waypoints need the Creation Kit or xEdit, which run on the gaming PC, not the Mac. CI builds the DLL but not the ESP. Commit the ESP (and an xEdit-readable export if possible) to `skyrim-plugin/data/`.
- **Done when:** pedalling harder visibly speeds me up in game, the HUD matches the hub, I cannot die or get attacked in tourist mode, a save made during a session loads cleanly with tourist mode off, and the autopilot prototype reaches Riverwood at hub speed.

### Phase 4: Autopilot on roads + routes
- Generalize the Phase 3 autopilot prototype: player is AI-driven along roads using Skyrim's own pathfinding (e.g. `Game.SetPlayerAIDriven(true)` + a travel package to an XMarker, chained waypoint to waypoint). Speed still comes from the hub.
- Route files in `routes/*.json`: `{ id, name, waypoints: [editorId|formId...], approx_km }`.
- Starter routes: Whiterun → Riverwood, Riverwood → Helgen, Whiterun loop, Solitude → Dragon Bridge, Windhelm → Kynesgrove.
- Hotkeys: pause autopilot (free steer), resume, next route, ERG +/-.
- **FIT export (4.5):** `activity.fit` with fake-GPS Skyrim track + `route.png` on the Skyrim map. (A basic FIT export without GPS can already be added at the end of Phase 2.)
- **Done when:** I can start a session, pick a route, and pedal from Whiterun to Riverwood without touching the keyboard, then upload the FIT to Strava and see the route shape.

### Phase 5: Walk mode (walking pad)
- Identify the KingSmith model's protocol. Check FTMS first; otherwise KingSmith's proprietary BLE protocol (candidate library: `ph4-walkingpad`).
- Walk mode: `speed_kmh` = belt speed 1:1, walking animation, ACSM calories, HR from the watch.
- **Done when:** a walking session moves my character at belt speed and logs correctly.

### Phase 6: Bicycle model + riding animation
- Source: build in Blender from a **CC0 / permissively licensed** bicycle model, or use an existing Nexus bicycle mod if its permissions allow. **No Zwift assets.**
- Approach options (spike, then pick one):
  - a) Bicycle as a "mount" (reskinned horse skeleton) with custom rider animation.
  - b) Bicycle as an attached object on the player + custom pedalling animation (via the animation framework I already use with MO2, e.g. Nemesis/Pandora/OAR).
- Pedalling animation speed tied to `cadence_rpm`.
- **Done when:** in third person I see my character on a bike, pedalling at roughly my cadence.

### Phase 7: Analysis + dashboards
- `cardio-hub report --last 7d` produces a markdown summary (kcal per day/week, distance, avg HR at given watts, HR drift) for pasting into Claude chat.
- Optional: Grafana + InfluxDB/Prometheus on the homelab.
- Optional: automatic Strava upload via the Strava API (4.5).
- **Done when:** the weekly report generates from the logged sessions.

### Phase 8: Public release v0.1
- Single-PC mode verified on a Windows PC with a USB Bluetooth dongle and generic FTMS trainer path.
- PyInstaller `.exe`, FOMOD package, MCM menu, first-run wizard.
- README, CONTRIBUTING, devices.md, CREDITS, LICENSE, issue templates.
- Tagged GitHub Release built by CI; Nexus page with screenshots/GIF.
- **Done when:** a fresh Windows install with Skyrim AE + MO2 can go from download to riding Whiterun → Riverwood by following only the README.

---

## 7. Configuration (`hub/config.toml`)
This is the shape of `config.example.toml` as committed to the repo. **Personal values (weight, height, age, sex) stay blank in the example** and are only filled in the user's own untracked `config.toml` (gitignored) or via the first-run wizard.

```toml
[user]
weight_kg = 0        # required; hub refuses to start a session while 0
height_cm = 0
age = 0
sex = ""             # "male" | "female" (used only by the Keytel HR cross-check)
bike_kg = 8.5

[network]
skyrim_host = "127.0.0.1"     # gaming PC IP in split mode
skyrim_port = 47800
telemetry_port = 47801
api_bind = "127.0.0.1"        # set to LAN interface IP in split mode
api_port = 8080
api_token = ""                # generated on first run if empty

[trainer]
adapter = "kickr_dircon"      # "ftms_ble" (generic default for public) | "kickr_dircon" | "antplus_fec"
name_filter = "KICKR CORE"

[hr]
source = "ble"                # "ble" | "kickr_bridge"
name_filter = ""

[walkingpad]
enabled = false
protocol = "auto"             # "ftms" | "kingsmith" | "auto"
incline_pct = 0               # fixed incline for pads that don't report it (5.2)

[physics]
crr = 0.004
cda = 0.32
drivetrain_loss = 0.025
grade_scale = 0.5     # speed-only hill effect (5.1); 1.0 = full realism, 0 = flat
world_scale = 1.0     # real metres per in-game metre (5.3)

[fit]
enabled = true
anchor_lat = 0.0      # TODO: pick a point in open ocean, far from land/roads
anchor_lon = 0.0
altitude_offset_m = 100
skyrim_map_image = "" # path to a Skyrim world map image for route.png

[strava]
auto_upload = false   # Phase 7

[erg]
default_w = 150
step_w = 5
```

---

## 8. Risks & open questions
| Risk | Mitigation |
|---|---|
| DirCon secure pairing blocks third-party clients | BLE FTMS from the Mac Mini as fallback (same interface) |
| Wi-Fi trainer connection drops | Auto-reconnect; hub keeps last state; Skyrim coasts to a stop when there's no data for > 2 s |
| Apple Watch HR app stops broadcasting in background | Start a workout on the watch app (most broadcast apps require it); log HR gaps |
| `SpeedMult` is non-linear or laggy | Found out in Phase 1b. Calibrate with a lookup table; fallback to direct velocity scaling |
| AI-driven player ignores hub speed (picks own walk/run) | Phase 1b test + Phase 3 prototype before routes are built |
| Steep Skyrim roads make ERG rides crawl | `grade_scale` (speed-only) |
| Tourist mode leaks into save files | Runtime-only; off on save/session end, re-applied on load |
| Third-party apps hold the FTMS control point | Document connection limits; detect and report "control refused" clearly |
| Control API abused on LAN | Bind to localhost by default; token on write endpoints |
| ESP/CK work can't be done on the Mac | Do it on the gaming PC; commit ESP to repo |
| AE game updates break the SKSE plugin | Use CommonLibSSE-NG + Address Library; pin game version in MO2 (or downgrade patcher) |
| Skyrim map is small at real speeds | Route chaining, loops, optional `world_scale` |
| Walking pad protocol unknown | Phase 5 spike; sniff with nRF Connect if needed |

Open questions to resolve during the work:
- Exact KingSmith walking pad model.
- Which HUD approach is most stable on my current AE version + mod list.
- Whether KICKR HR bridging works over DirCon.

---

## 9. Public release design
Applies from Phase 0 onward (cheap to do early, expensive to retrofit).

- **Distribution:** source on **GitHub**, end-user releases on **Nexus Mods** (Skyrim Special Edition section) as a FOMOD installer for MO2/Vortex. GitHub Releases built by CI on tags.
- **Dependencies (declared on Nexus):** SKSE64, Address Library for SKSE Plugins, (if used) SkyUI for MCM. Use CommonLibSSE-NG so one DLL works across SE/AE versions where possible.
- **In-game settings:** an **MCM menu** (via SkyUI MCM or MCM Helper) for mode, ERG step, tourist mode, HUD layout, route selection, hotkeys. TOML stays as the backing store for power users.
- **Hub packaging:** PyInstaller single `.exe` for Windows (single-PC mode), plus `uv`/pip install and a Docker image for split mode. First-run setup wizard in the dashboard: scan devices → pick trainer/HR → enter weight → test ERG.
- **Device support matrix:** `docs/devices.md` table (device, protocol, status, tested-by). Community fills it in via PRs.
- **Routes:** JSON schema in `routes/schema.json`, validated in CI. README section "How to record and submit a route".
- **Assets & licensing:**
  - Code: **MIT** for the hub, routes and docs (root `LICENSE`). The **SKSE plugin is GPL-3.0-or-later** (`skyrim-plugin/LICENSE`),
    because the maintained CommonLibSSE-NG fork (github.com/alandtse/CommonLibSSE-NG, git submodule in `skyrim-plugin/lib/`) is GPL-3.0.
    The hub and plugin only talk over UDP, so the hub can stay MIT. (The original MIT-licensed CharmedBaryon NG is unmaintained since 3.7.0.)
  - Only own-made or CC0/permissively licensed models, textures, animations; list sources in `CREDITS.md`.
  - Never redistribute Bethesda game files or Zwift assets.
- **Strava safety defaults:** ocean anchor + virtual activity type on by default; README explains why (no real-world segment pollution).
- **Safety disclaimer:** README note on trainer/exercise safety (use at own risk, ERG auto-release on stop is on by default).
- **Game-update resilience:** CI matrix builds against supported game versions; README lists tested versions; pin note for MO2 users after AE updates.
- **Contributing:** `CONTRIBUTING.md`, issue templates (bug report incl. hub log + `CardioHub.log`, device support request, route submission), code of conduct.
- **Docs:** README with GIF demo, quick start for both deployment modes, FAQ, troubleshooting (firewall/UDP, Bluetooth, DirCon).
- **Telemetry:** none. All data stays local unless the user enables Strava upload.

## 10. Conventions for Claude Code
- Hub: Python 3.12+, `uv`, `asyncio` throughout, `bleak` (BLE), `zeroconf` (mDNS), `fastapi` (control API), `ruff` + `pytest`. Type hints everywhere.
- Plugin: C++23 (required by CommonLibSSE-NG v19), CommonLibSSE-NG, `spdlog` logging to `Documents/My Games/Skyrim Special Edition/SKSE/CardioHub.log`, config via TOML.
- Every device adapter must work against the `fake` adapter in tests; never require hardware in CI.
- Keep `docs/protocol.md` in sync with section 4 whenever packet formats change, and bump `"v"`.
- Small commits per step; update this plan's phase checkboxes as phases complete.

## 11. Progress
- [ ] Phase 0: Repo + CI skeleton
- [ ] Phase 1: Device spikes (DirCon, HR, ERG)
- [ ] Phase 1b: Skyrim movement spike
- [ ] Phase 2: Hub MVP
- [ ] Phase 3: Skyrim MVP
- [ ] Phase 4: Autopilot + routes
- [ ] Phase 5: Walk mode
- [ ] Phase 6: Bike model + animation
- [ ] Phase 7: Analysis + dashboards
- [ ] Phase 8: Public release v0.1
