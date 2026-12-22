"""Verify a batch of public proposed edits without model or cloud access."""

import hashlib
import json
import sys
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from debugbench import runner
from debugbench.data import ROOT, catalog
from debugbench.edits import materialize, plan
from debugbench.experiment import describe_run, write_json
from tools.azure_run import MODEL, STRATEGIES, reproduce
from tools.collect import CONDITIONS, collect, read
from tools.compare import paired_rows
from tools.suggest import fingerprint

OUT = ROOT / "runs/azure"


def validate_edits(index, request):
    changes, diff = plan(index.tree, index.package, request["edits"])
    return changes, diff


def evaluate(case, batch, baseline):
    with TemporaryDirectory() as temp:
        match = reproduce(case, Path(temp), baseline["controls"][case.id], OUT)
        if not match:
            return
        _, before, index = match
        for request in batch["previews"]:
            if request["case"] != case.id:
                continue
            key = fingerprint(dict(case=case.id, edits=request["edits"]))
            if request["key"] != key:
                raise ValueError("Preview mismatch")
            changes, _ = validate_edits(index, request)
            with TemporaryDirectory() as folder:
                tree = materialize(index.tree, Path(folder) / "preview", changes)
                result = runner.run(tree, case.tests)
                write_json(OUT / "previews" / f"{key}.json", vars(result))
        for row in batch["rows"]:
            if row["case"] != case.id:
                continue
            label = row["condition"]
            if label not in CONDITIONS:
                raise ValueError("Invalid condition")
            target = OUT / case.id / "api" / label
            target.mkdir(parents=True, exist_ok=False)
            strategy, _, omit = label.partition("-without-")
            record = dict(row)
            record.update(
                model=MODEL,
                backend="api",
                mode="evaluation",
                strategy=strategy,
                omitted=omit or None,
                turns=[{"tool": tool} for tool in row["tools"]],
            )
            if row["status"] == "applicable":
                start = time.monotonic()
                changes, diff = validate_edits(index, row)
                (target / "candidate.diff").write_text(diff)
                with TemporaryDirectory() as folder:
                    tree = materialize(index.tree, Path(folder) / "candidate", changes)
                    result = runner.run(tree, case.suite(index.tree))
                    write_json(target / "test.json", vars(result))
                record.update(runner.verdict(case, before, result))
                record["test_s"] = round(time.monotonic() - start, 3)
                record["elapsed_s"] = round(row["elapsed_s"] + record["test_s"], 3)
            elif row["status"] not in ("invalid", "rejected"):
                raise ValueError("Unscored response")
            write_json(target / "attempt.json", record)


def main():
    if OUT.exists():
        raise FileExistsError("Keep the previous run by moving runs/azure before replaying")
    source = Path(sys.argv[1]).read_bytes()
    if hashlib.sha256(source).hexdigest() != sys.argv[2]:
        raise ValueError("Unexpected proposal file")
    batch = json.loads(source)
    baseline = read(ROOT / "site/ollama.json")
    cases = catalog()
    image = runner.check_docker()
    args = SimpleNamespace(
        command="run", steps=6, strategies=STRATEGIES, ablations=True, require_tool=False
    )
    model = SimpleNamespace(backend="api", model=MODEL, base="Azure", rates=(0.4, 1.6))
    config = describe_run(args, cases, [model], image)
    if config["code_sha256"] != baseline["code_sha256"]:
        raise ValueError("Different harness")
    write_json(OUT / "run.json", config)
    write_json(OUT / "usage.json", batch["usage"])
    with ThreadPoolExecutor(max_workers=4) as pool:
        list(pool.map(lambda case: evaluate(case, batch, baseline), cases))
    print("Docker checked", len(batch["rows"]), "attempts and", len(batch["previews"]), "previews")
    if len(batch["rows"]) == len(CONDITIONS) * 42 and not batch["previews"]:
        paired_rows(baseline, collect([OUT]))
        print("Verified all pairs")


if __name__ == "__main__":
    main()
