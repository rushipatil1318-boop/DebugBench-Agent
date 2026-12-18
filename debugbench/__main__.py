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
    parser = argparse.ArgumentParser(prog="python -m debugbench")
    parser.add_argument("command", choices=["list", "controls", "pilot", "run", "report"])
    parser.add_argument(
        "--cases", nargs="+", help="Case IDs, or the word sample for the 10-case pilot"
    )
    parser.add_argument("--limit", type=int)
    parser.add_argument("--out", type=Path)
    parser.add_argument("--models", nargs="+", choices=["ollama", "api"], default=["ollama"])
    parser.add_argument("--strategies", nargs="+", choices=["S1", "S2", "S3"])
    parser.add_argument(
        "--require-tool", action="store_true", help="Constrain S3 to start with a tool call"
    )
    parser.add_argument("--steps", type=int, default=6)
    parser.add_argument("--ablations", action="store_true")
    parser.add_argument(
        "--trusted-python", type=Path, help="Controls or pilot only. Never executes model edits."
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
