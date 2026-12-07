"""`cardio-hub` command-line entry point."""

from __future__ import annotations

import argparse
import asyncio
import sys
from collections.abc import Sequence
from pathlib import Path

from cardio_hub import __version__, calibration, fake_sender, stream
from cardio_hub.config import ConfigError, load_config


def _build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="cardio-hub", description=__doc__)
    parser.add_argument("--version", action="version", version=f"cardio-hub {__version__}")
    parser.add_argument(
        "--config",
        type=Path,
        default=Path("config.toml"),
        help="path to config.toml (default: ./config.toml)",
    )
    sub = parser.add_subparsers(dest="command")
    sub.add_parser("check-config", help="validate the config file and exit")
    fake = sub.add_parser(
        "fake-send", help="stream a scripted speed profile to Skyrim (no devices needed)"
    )
    fake.add_argument("--host", default="127.0.0.1", help="Skyrim PC address")
    fake.add_argument("--port", type=int, default=47800)
    group = fake.add_mutually_exclusive_group()
    group.add_argument("--profile", choices=sorted(fake_sender.PROFILES), default="sweep")
    group.add_argument("--speed", type=float, help="constant speed in km/h instead of a profile")
    fake.add_argument("--duration", type=float, default=60.0, help="seconds, with --speed")
    fake.add_argument("--mode", choices=["ride", "walk"], help="default: walk for walk profile")
    fake.add_argument("--rate", type=float, default=10.0, help="packets per second")
    fake.add_argument("--loop", action="store_true", help="repeat the profile until Ctrl+C")
    calib = sub.add_parser(
        "calib-report", help="analyse CardioHub_calibration.csv from the Skyrim plugin"
    )
    calib.add_argument("csv", type=Path)
    sub.add_parser("probe", help="print live device data (Phase 1)")
    erg = sub.add_parser("erg", help="set an ERG target on the trainer (Phase 1)")
    erg.add_argument("watts", type=int)
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = _build_parser()
    args = parser.parse_args(argv)

    if args.command is None:
        parser.print_help()
        return 0

    if args.command == "check-config":
        try:
            load_config(args.config)
        except FileNotFoundError:
            print(f"error: {args.config} not found", file=sys.stderr)
            return 1
        except ConfigError as exc:
            print(f"error: {exc}", file=sys.stderr)
            return 1
        print(f"{args.config}: OK")
        return 0

    if args.command == "fake-send":
        return _fake_send(args)

    if args.command == "calib-report":
        try:
            rows = calibration.read_rows(args.csv)
        except FileNotFoundError:
            print(f"error: {args.csv} not found", file=sys.stderr)
            return 1
        except (KeyError, ValueError) as exc:
            print(f"error: {args.csv} is not a CardioHub calibration CSV ({exc})", file=sys.stderr)
            return 1
        print(calibration.format_report(calibration.analyse(rows)))
        return 0

    print(f"'{args.command}' is not implemented yet (Phase 1).", file=sys.stderr)
    return 2


def _fake_send(args: argparse.Namespace) -> int:
    if args.speed is not None:
        profile = fake_sender.constant(args.speed, args.duration)
        name = f"{args.speed:g} km/h for {args.duration:g} s"
    else:
        profile = fake_sender.PROFILES[args.profile]
        name = f"profile '{args.profile}' ({fake_sender.profile_duration(profile):g} s)"
    mode = args.mode or ("walk" if args.profile == "walk" and args.speed is None else "ride")
    print(f"Sending {name}, mode={mode}, to {args.host}:{args.port} at {args.rate:g} Hz")

    last_speed: list[float] = [-1.0]

    def on_tick(elapsed: float, state: stream.LiveState) -> None:
        if state.speed_kmh != last_speed[0]:
            last_speed[0] = state.speed_kmh
            print(f"  t={elapsed:6.1f}s  speed={state.speed_kmh:5.1f} km/h", flush=True)

    async def go() -> int:
        with stream.LiveSender(args.host, args.port) as sender:
            return await fake_sender.run(
                sender, profile, mode=mode, rate_hz=args.rate, loop=args.loop, on_tick=on_tick
            )

    try:
        sent = asyncio.run(go())
    except KeyboardInterrupt:
        print("Stopped.")
        return 0
    print(f"Done, {sent} packets sent.")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
