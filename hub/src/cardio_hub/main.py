"""`cardio-hub` command-line entry point."""

from __future__ import annotations

import argparse
import sys
from collections.abc import Sequence
from pathlib import Path

from cardio_hub import __version__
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

    print(f"'{args.command}' is not implemented yet (Phase 1).", file=sys.stderr)
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
