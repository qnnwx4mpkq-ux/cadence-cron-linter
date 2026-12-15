"""Command-line interface for Cadence."""
from __future__ import annotations

import argparse
import sys
from typing import Optional

from .core import CronError, parse, render_json, render_text

__version__ = "0.1.0"


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="cadence",
        description="Validate cron expressions and explain them in plain English.",
    )
    parser.add_argument("--version", action="version", version=f"cadence {__version__}")
    sub = parser.add_subparsers(dest="command", required=True)

    for name, help_text in (
        ("check", "validate a cron expression"),
        ("explain", "explain and validate a cron expression"),
    ):
        cmd = sub.add_parser(name, help=help_text)
        cmd.add_argument("expression", help="5-field cron expression or @macro")
        cmd.add_argument("-f", "--format", choices=["text", "json"], default="text")
        cmd.add_argument(
            "--no-next", action="store_true",
            help="skip computing upcoming run times",
        )
        cmd.add_argument(
            "--fail-on-warning", action="store_true",
            help="exit 1 if lint reports any warning (for CI)",
        )
    return parser


def main(argv: Optional[list[str]] = None) -> int:
    args = build_parser().parse_args(argv)
    if args.command in ("check", "explain"):
        try:
            schedule = parse(args.expression)
        except CronError as exc:
            print(f"error: invalid cron expression: {exc}", file=sys.stderr)
            return 2
        if args.format == "json":
            print(render_json(schedule))
        else:
            print(render_text(schedule, with_next=not args.no_next))
        if args.fail_on_warning:
            from .core import lint

            if lint(schedule):
                return 1
        return 0
    return 2


if __name__ == "__main__":
    raise SystemExit(main())
