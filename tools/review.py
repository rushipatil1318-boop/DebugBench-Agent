"""Explain where attempted edits stopped without publishing the model's raw text."""

import argparse
import csv
import json
from pathlib import Path, PurePosixPath

from tools.collect import collect, read


def review_reason(row):
    reason = row.get("reason", "")
    if row["status"] == "rejected":
        if reason == "Only production Python files in the package are allowed":
            edits = json.loads(row["turns"][-1]["reply"])["edits"]
            for edit in edits:
                if isinstance(edit, dict) and isinstance(edit.get("path"), str):
                    parts = PurePosixPath(edit["path"]).parts
                    if any(part.lower().startswith("test") for part in parts):
                        return "test path"
            return "other disallowed path"
        return "other policy rule"
    if row["status"] == "invalid":
        if reason.startswith("Anchor must match exactly once"):
            return "source text missing or ambiguous"
        if reason.startswith("Step limit"):
            return "turn limit"
        return "other invalid response"
    return "tested"


def review(roots):
    data = collect(roots)
    records = {}
    for root in roots:
        for path in root.glob(f"*/{data['backend']}/*/attempt.json"):
            records[path.parents[2].name, path.parent.name] = read(path)
    for row in data["attempts"]:
        case, condition = row["case"], row["condition"]
        reason = review_reason(records[case, condition])
        yield dict(case=case, condition=condition, status=row["status"], reason=reason)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("roots", nargs="+", type=Path)
    parser.add_argument("--out", type=Path, required=True)
    args = parser.parse_args()
    rows = list(review(args.roots))
    with args.out.open("w", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=rows[0], lineterminator="\n")
        writer.writeheader()
        writer.writerows(rows)


if __name__ == "__main__":
    main()
