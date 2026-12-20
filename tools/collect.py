"""Audit Docker run directories and export a small, public results table."""

import argparse
import csv
import json
from pathlib import Path

from debugbench.data import catalog
from debugbench.runner import Result, verdict

CONDITIONS = ["S1", "S2", "S3"] + [
    f"S3-without-{tool}" for tool in ("read_file", "search", "run_tests", "pdb")
]


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def audit(case, before, path):
    row = read(path)
    label = row["strategy"]
    if row.get("omitted"):
        label += "-without-" + row["omitted"]
    if row["case"] != case.id or label != path.parent.name or row["mode"] != "evaluation":
        raise ValueError(f"Mismatched record in {path}")
    if row["status"] in {"provider_error", "test_error"}:
        raise ValueError(f"Unscored attempt in {path}")
    passing = None
    if row["status"] not in {"invalid", "rejected"}:
        result = Result(**read(path.with_name("test.json")))
        checked = verdict(case, before, result)
        if any(row[key] != value for key, value in checked.items()):
            raise ValueError(f"Verdict disagrees with test outcomes in {path}")
        passing = len(result.passed())
    # Keep raw replies, resource URLs and untrusted logs out of the web directory.
    return dict(
        case=case.id,
        condition=label,
        status=row["status"],
        steps=row["steps"],
        tool_calls=sum("tool" in turn for turn in row["turns"]),
        seconds=row["elapsed_s"],
        input_tokens=row["input_tokens"],
        output_tokens=row["output_tokens"],
        cost_usd=row.get("cost_usd"),
        off_context=row.get("off_context"),
        blocked_previews=row["blocked_previews"],
        passing=passing,
    )


def collect(roots):
    catalog_by_id = {c.id: c for c in catalog()}
    attempts, controls, builds = [], {}, []
    settings = None
    for root in roots:
        config = read(root / "run.json")
        cases = config.pop("cases")
        builds.append(dict(cases=cases, image=config.pop("image")))
        model = config["models"][0]
        if (
            config["mode"] != "run"
            or len(config["models"]) != 1
            or not config["ablations"]
            or config["steps"] != 6
            or config["require_tool"]
        ):
            raise ValueError(f"Expected a single-model, six-turn Docker run in {root}")
        if settings and config != settings:
            raise ValueError("Mixed model or harness configurations")
        settings = config
        for name in cases:
            if name in controls:
                raise ValueError(f"Duplicate case {name}")
            case = catalog_by_id[name]
            folder = root / name
            control = read(folder / "control.json")
            controls[name] = dict(status=control["status"])
            if control["status"] != "eligible":
                continue
            before = Result(**read(folder / "before.json"))
            reference = Result(**read(folder / "reference.json"))
            if (
                not any(before.outcomes[t] == "failed" for t in case.tests)
                or not set(case.tests) <= reference.passed()
                or not before.passed() - set(case.tests)
            ):
                raise ValueError(f"Invalid reproduction control for {name}")
            controls[name].update(before=len(before.passed()), reference=len(reference.passed()))
            for label in CONDITIONS:
                path = folder / model["backend"] / label / "attempt.json"
                if not path.exists():
                    raise ValueError(f"Incomplete run, missing {path}")
                raw = read(path)
                if (raw["model"], raw["backend"]) != (model["name"], model["backend"]):
                    raise ValueError(f"Unexpected model in {path}")
                attempts.append(audit(case, before, path))
    if set(controls) != set(catalog_by_id) or not attempts:
        raise ValueError("Expected the complete catalog and at least one scored case")
    return dict(
        model=model["name"],
        backend=model["backend"],
        code_sha256=settings["code_sha256"],
        host=settings["host"],
        builds=builds,
        controls=controls,
        attempts=attempts,
    )


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roots", nargs="+", type=Path)
    parser.add_argument("--out", type=Path, required=True, help="Output prefix without extension")
    args = parser.parse_args()
    data = collect(args.roots)
    args.out.parent.mkdir(parents=True, exist_ok=True)
    args.out.with_suffix(".json").write_text(json.dumps(data, indent=2) + "\n")
    with args.out.with_suffix(".csv").open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=data["attempts"][0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(data["attempts"])
    print(f"Checked {len(data['controls'])} cases and {len(data['attempts'])} attempts")


if __name__ == "__main__":
    main()
