"""Command line."""

import argparse
from pathlib import Path

from casefile import ciss, claims, graph, report, run
from casefile.llm import Ollama, Unreachable

ZIP = Path("data/CISS_2022_CSV_files.zip")
AGENT_MODEL = "qwen3.5:9b"
WRITER_MODEL = "gemma3:12b"


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(prog="casefile")
    commands = parser.add_subparsers(dest="command", required=True)
    commands.add_parser("fetch", help="download the crash data")
    build = commands.add_parser("build", help="build the claims")
    build.add_argument("--hard", action="store_true", help="make the planted problems harder")
    split = commands.add_parser("run", help="run one version over a split")
    split.add_argument("--version", choices=graph.VERSIONS, required=True)
    split.add_argument("--split", choices=list(claims.MIX), required=True)
    summary = commands.add_parser("report", help="write the results tables")
    summary.add_argument("--split", choices=list(claims.MIX), required=True)
    for name, text in [
        ("approve", "approve a waiting claim"),
        ("reject", "reject a waiting claim"),
        ("replay", "run a claim again from its last finding-making step"),
    ]:
        commands.add_parser(name, help=text).add_argument("thread", help="e.g. multi-test-001")
    try:
        _run(parser.parse_args(argv))
    except (Unreachable, ValueError) as error:
        raise SystemExit(str(error)) from error


def _run(args: argparse.Namespace) -> None:
    if args.command == "fetch":
        ciss.fetch(ZIP)
        print(f"saved {ZIP}")
    elif args.command == "build":
        writer = Ollama(WRITER_MODEL, temperature=0.7)
        built = claims.build(ciss.load(ZIP), writer, hard=args.hard)
        run.CLAIMS.mkdir(exist_ok=True)
        for split in claims.MIX:
            lines = [c.model_dump_json() + "\n" for c in built if c.split == split]
            (run.CLAIMS / f"{split}.jsonl").write_text("".join(lines))
            print(f"wrote {len(lines)} claims to {run.CLAIMS / split}.jsonl")
    elif args.command == "run":
        run.run_split(args.version, args.split, Ollama(AGENT_MODEL))
    elif args.command == "report":
        report.write(args.split)
        print(f"wrote {run.RESULTS / args.split}/REPORT.md")
    elif args.command == "replay":
        before, after = run.replay(args.thread, Ollama(AGENT_MODEL))
        print(f"before: {before}\nafter:  {after}\nsame:   {before == after}")
    else:
        run.decide(args.thread, args.command)
        print(f"{args.thread}: {args.command} recorded")
