"""Command line."""

import argparse
from pathlib import Path

from casefile import ciss

ZIP = Path("data/CISS_2022_CSV_files.zip")


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="casefile")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("fetch", help="download the crash data")
    parser.parse_args(argv)
    ciss.fetch(ZIP)
    print(f"saved {ZIP}")
