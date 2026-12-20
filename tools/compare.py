"""Pair a complete API evaluation with the published Docker baseline."""

import argparse
import csv
from collections import Counter
from pathlib import Path
from statistics import median

from debugbench.data import ROOT
from tools.collect import CONDITIONS, collect, read


def paired_rows(local, remote):
    if local["backend"] != "ollama" or remote["backend"] != "api":
        raise ValueError("Expected an Ollama baseline and a hosted API run")
    if local["code_sha256"] != remote["code_sha256"]:
        raise ValueError("The controller, sandbox or case manifest changed")
    if local["controls"] != remote["controls"]:
        raise ValueError("Control statuses or passing test counts differ")

    eligible = {c for c, row in local["controls"].items() if row["status"] == "eligible"}
    expected = {(c, label) for c in eligible for label in CONDITIONS}
    for data in (local, remote):
        rows = data["attempts"]
        if len(rows) != len(expected) or {(r["case"], r["condition"]) for r in rows} != expected:
            raise ValueError("Missing or repeated case/condition")
        if any(r["status"] in {"provider_error", "test_error"} for r in rows):
            raise ValueError("Resolve provider and runner errors before comparing models")

    results = []
    for label in CONDITIONS:
        groups = [
            [r for r in data["attempts"] if r["condition"] == label] for data in (local, remote)
        ]
        fixed = [{r["case"] for r in rows if r["status"] == "fixed"} for rows in groups]
        pairs = zip((local, remote), groups, fixed, fixed[::-1], strict=True)
        for data, rows, wins, other in pairs:
            counts = Counter(r["status"] for r in rows)
            tokens = [
                r["input_tokens"] + r["output_tokens"]
                for r in rows
                if r["input_tokens"] is not None and r["output_tokens"] is not None
            ]
            prices = [r["cost_usd"] for r in rows]
            results.append(
                dict(
                    condition=label,
                    backend=data["backend"],
                    model=data["model"],
                    cases=len(rows),
                    fixed=len(wins),
                    only_this_model=len(wins - other),
                    both_models=len(wins & other),
                    rejected=counts["rejected"],
                    invalid=counts["invalid"],
                    median_seconds=round(median(r["seconds"] for r in rows), 3),
                    attempts_with_usage=len(tokens),
                    median_tokens=median(tokens) if tokens else None,
                    api_cost_usd=round(sum(prices), 6) if None not in prices else None,
                )
            )
    return results


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("api_run", type=Path)
    args = parser.parse_args()
    baseline = read(ROOT / "site/ollama.json")
    rows = paired_rows(baseline, collect([args.api_run]))
    dest = args.api_run / "paired_models.csv"
    with dest.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)
    print(f"Saved {dest}")


if __name__ == "__main__":
    main()
