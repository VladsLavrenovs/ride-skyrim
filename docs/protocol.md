# Cardio Hub protocol (v1)

Keep this file in sync with section 4 of `PROJECT_PLAN.md`. Any breaking change to a packet
bumps `"v"`.

## Hub → Skyrim live packet

UDP, JSON, 10 Hz. Default target `<gaming-pc-ip>:47800` (`127.0.0.1` in single-PC mode).

| Field | Type | Notes |
|---|---|---|
| `v` | int | Protocol version, `1` |
| `seq` | int | Monotonically increasing; receiver drops packets with `seq` ≤ last seen |
| `t` | float | Hub wall clock (Unix seconds). Logging only, never used for staleness |
| `mode` | string | `"ride"` \| `"walk"` \| `"idle"` |
| `power_w` | int | Measured power |
| `cadence_rpm` | int | |
| `hr_bpm` | int \| null | `null` when no HR source |
| `speed_kmh` | float | Hub-computed (physics for ride, belt speed for walk) |
| `grade_pct` | float | Last grade received from Skyrim (echo) |
| `distance_m` | float | Session distance |
| `kcal` | float | Session calories |
| `erg_target_w` | int \| null | `null` when ERG is released |
| `session_id` | string \| null | e.g. `"2026-12-05T21-50-00"` |
| `paused` | bool | |

**Staleness:** the receiver judges freshness by its own receive time. No packet for > 2 s
means data is lost and the character coasts to a stop.

## Skyrim → Hub telemetry

UDP, JSON, 2–5 Hz, to `<hub-ip>:47801`.

```json
{ "v": 1, "t": 1733425000.2, "pos": [0.0, 0.0, 0.0], "grade_pct": 1.8,
  "cell": "WhiterunExterior03", "route": "whiterun_riverwood", "waypoint": 3 }
```

Grade is used for **speed physics only**, never for trainer resistance.

## Control API

HTTP on the hub, bound to `127.0.0.1` by default (`api_bind` in config for split mode).
Write endpoints require the `X-Cardio-Token` header matching `api_token`.

- `POST /session/start {"mode": "ride" | "walk"}`
- `POST /session/stop`
- `POST /erg {"watts": int}`
- `GET /status`

The Skyrim → hub `erg_delta` UDP command carries the same token (format defined in Phase 3).
