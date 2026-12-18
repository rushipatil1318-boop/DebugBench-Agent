"""Run a single reproduction check, a model experiment or an offline report."""

import argparse
import json
import subprocess
import sys
from pathlib import Path

from .data import ROOT, catalog
from .experiment import execute
from .providers import Chat
from .report import report
from .runner import check_docker

PILOT = [f"youtube-dl-{i}" for i in [1, 3, 4, 5, 6, 7, 11, 16]] + ["tqdm-3", "PySnooper-3"]


def main():
    parser = argparse.ArgumentParser(
        prog="python -m debugbench",
        description="Reproduce a Python bug and check whether a proposed fix passes its tests.",
        epilog="First run: python -m debugbench controls --cases youtube-dl-5 --out runs/first",
    )
    parser.add_argument(
        "command",
        choices=["list", "controls", "pilot", "run", "report"],
        help="List bugs, check failures, propose edits, test patches or rebuild a report",
    )
    parser.add_argument(
        "--cases", nargs="+", help="Case IDs, or 'sample' for the ten bugs in the pilot"
    )
    parser.add_argument("--limit", type=int, help="Stop after this many selected cases")
    parser.add_argument("--out", type=Path, help="Directory to save, resume or read a run")
    parser.add_argument(
        "--models",
        nargs="+",
        choices=["ollama", "api"],
        default=["ollama"],
        help="Use local Ollama by default. Hosted models also need --allow-api",
    )
    parser.add_argument(
        "--strategies",
        nargs="+",
        choices=["S1", "S2", "S3"],
        help="S1 uses the log, S2 adds source context and S3 can call tools",
    )
    parser.add_argument(
        "--require-tool", action="store_true", help="Ask S3 to use a tool on its first turn"
    )
    parser.add_argument("--steps", type=int, default=6, help="Maximum S3 turns per attempt (1-12)")
    parser.add_argument(
        "--ablations", action="store_true", help="Repeat S3 with each tool removed in turn"
    )
    parser.add_argument(
        "--trusted-python",
        type=Path,
        help="Run trusted upstream code on the host for controls or pilot only",
    )
    parser.add_argument(
        "--allow-api", action="store_true", help="Allow remote prompts and possible charges"
    )
    args = parser.parse_args()
    args.out = args.out or ROOT / "runs" / ("run" if args.command == "report" else args.command)
    if args.command == "report":
        report(args.out)
        return
    cases = catalog()
    if args.cases == ["sample"] or (args.command == "pilot" and not args.cases):
        args.cases = PILOT
    if args.cases:
        missing = set(args.cases) - {c.id for c in cases}
        if missing:
            parser.error(f"Unknown cases: {sorted(missing)}")
        cases = [c for c in cases if c.id in args.cases]
    if args.limit is not None:
        if args.limit < 1:
            parser.error("Use a positive --limit")
        cases = cases[: args.limit]
    if args.command == "list":
        for case in cases:
            print(case.id, *case.tests)
        return
    if args.trusted_python and args.command not in ("controls", "pilot"):
        parser.error("Candidate execution requires Docker")
    args.strategies = args.strategies or (
        ["S1", "S2"] if args.command == "pilot" else ["S1", "S2", "S3"]
    )
    if args.ablations and "S3" not in args.strategies:
        parser.error("Ablations require S3")
    if args.require_tool and args.steps < 2:
        parser.error("--require-tool needs at least two turns")
    if not 1 <= args.steps <= 12:
        parser.error("--steps must be between 1 and 12")
    if args.command != "controls" and "api" in args.models and not args.allow_api:
        parser.error("API requests require --allow-api and can incur costs")
    chats = (
        []
        if args.command == "controls"
        else [Chat(m, args.require_tool) for m in dict.fromkeys(args.models)]
    )
    if args.trusted_python:
        version = subprocess.check_output(
            [str(args.trusted_python.absolute()), "--version"], text=True
        )
        image = "trusted " + version.strip()
    else:
        image = check_docker()
    try:
        execute(args, cases, chats, image)
    finally:
        if (args.out / "run.json").exists():
            report(args.out)
    if not any(
        json.loads(p.read_text())["status"] == "eligible" for p in args.out.glob("*/control.json")
    ):
        sys.exit("No eligible bugs. Inspect control.json for details.")


if __name__ == "__main__":
    main()
