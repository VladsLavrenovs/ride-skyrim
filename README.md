# Skyrim Cardio Hub

Ride your smart trainer or walk on your walking pad through Skyrim at realistic speeds.

A small **hub** reads your indoor training devices (smart trainer, walking pad, heart-rate
monitor), holds ERG power, logs honest calories, and streams live data to an **SKSE plugin**
that moves your character along Skyrim's roads.

> **Status: early development (Phase 0).** Nothing is usable yet. See
> [PROJECT_PLAN.md](PROJECT_PLAN.md) for the roadmap.

## Repository layout

| Path | What | License |
|---|---|---|
| `hub/` | Cardio Hub, Python 3.12+ (`uv`) | MIT |
| `skyrim-plugin/` | SKSE plugin, C++20, CommonLibSSE-NG | GPL-3.0-or-later |
| `routes/` | Route definitions (JSON) | MIT |
| `docs/` | Protocol and research notes | MIT |

## Development

### Hub

```sh
cd hub
uv sync
uv run cardio-hub --version
uv run ruff check . && uv run ruff format --check .
uv run pytest
```

### SKSE plugin (Windows)

Requirements: Visual Studio 2022+ with the "Desktop development with C++" workload,
CMake 3.25+, Ninja, and [vcpkg](https://github.com/microsoft/vcpkg) with `VCPKG_ROOT` set.

```powershell
git submodule update --init --recursive
cd skyrim-plugin
cmake --preset release
cmake --build --preset release
```

The DLL lands in `skyrim-plugin/build/release/CardioHub.dll`. CI builds it on every push
and uploads it as an artifact, so you don't need MSVC to get a build.

## Safety

Use at your own risk. Exercise equipment can hurt you. ERG auto-release when you stop
pedalling is on by default.
