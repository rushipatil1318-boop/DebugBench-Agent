"""Compile each IntroClass program and compare its answers on two recorded inputs."""

import argparse
import json
import re
import subprocess
import tempfile
from pathlib import Path

HERE = Path(__file__).resolve().parent


def answers(kind, text):
    # Ignore interactive prompts but keep repeated answers so duplicates still fail.
    patterns = {
        "median": r"(-?\d+) is the median",
        "smallest": r"(-?\d+) is the smallest",
        "grade": r"student has (?:an ([a-d]) grade|(failed) the course)",
        "digits": r"-?\d\n",
    }
    return re.findall(patterns[kind], text.lower())


def replay(case, work, debug, symbols):
    name = case["name"]
    src = HERE / (name + ".c")
    binary = work / "program"
    subprocess.run(["gcc", "-O0", "-g", str(src), "-lm", "-o", str(binary)], check=True)
    records = []
    for test in case["tests"]:
        result = subprocess.run(
            [str(binary)],
            input=test["stdin"],
            timeout=3,
            text=True,
            capture_output=True,
            check=True,
        )
        kind = name.split("-")[0]
        expected = answers(kind, test["expected"])
        observed = answers(kind, result.stdout)
        passed = bool(expected) and observed == expected
        records.append(dict(test=test["id"], passed=passed, expected=expected, observed=observed))
        if not passed and symbols:
            cmd = [
                "gdb",
                "-nx",
                "-q",
                "--batch",
                "-iex",
                "set auto-load off",
                "-ex",
                "info line main",
                "-ex",
                "list main",
                str(binary),
            ]
            proc = subprocess.run(
                cmd, cwd=work, capture_output=True, text=True, timeout=12, check=True
            )
            if "main" not in proc.stdout:
                raise RuntimeError("Missing GDB symbols")
            records[-1]["symbols"] = proc.stdout.replace(str(HERE), "extensions/c")
        if not passed and debug:
            (work / "input.txt").write_text(test["stdin"])
            last_scan = max(
                i for i, line in enumerate(src.read_text().splitlines(), 1) if "scanf" in line
            )
            args = [
                "gdb",
                "-nx",
                "-q",
                "--batch",
                "-iex",
                "set auto-load off",
                "-ex",
                f"break {src.name}:{last_scan + 1}",
                "-ex",
                "run < input.txt",
                "-ex",
                "bt",
                "-ex",
                "info locals",
                str(binary),
            ]
            proc = subprocess.run(args, cwd=work, capture_output=True, text=True, timeout=12)
            if proc.returncode or "#0" not in proc.stdout:
                raise RuntimeError(f"GDB could not collect frames: {proc.stderr[-500:]}")
            records[-1]["gdb"] = proc.stdout.replace(str(HERE), "extensions/c")
    return dict(program=name, tests=records)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--symbols", action="store_true", help="Locate main for each mismatch")
    parser.add_argument("--gdb", action="store_true", help="Inspect locals after the last input")
    parser.add_argument("--out", type=Path, default=Path("runs/c.json"))
    args = parser.parse_args()
    with tempfile.TemporaryDirectory() as tmp:
        rows = [
            replay(c, Path(tmp), args.gdb, args.symbols)
            for c in json.loads((HERE / "cases.json").read_text())
        ]
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.write_text(json.dumps(rows, indent=2) + "\n")
    for row in rows:
        print(row["program"], *("pass" if t["passed"] else "fail" for t in row["tests"]))


if __name__ == "__main__":
    main()
