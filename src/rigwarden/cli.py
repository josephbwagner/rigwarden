"""Command-line entry point. Subcommands are added as features are implemented."""

import argparse
from collections.abc import Sequence

from rigwarden import __version__


def build_parser() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(
        prog="rigwarden",
        description="Offline-first Linux HF station toolkit.",
    )
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    return parser


def main(argv: Sequence[str] | None = None) -> int:
    parser = build_parser()
    parser.parse_args(argv)
    parser.print_help()
    return 0
