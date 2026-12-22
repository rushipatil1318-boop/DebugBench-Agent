"""Generate edits on a model host that has no Docker daemon.

The model host reads Docker observations. A preview pauses that conversation
until a separate Docker job returns the test result for the exact proposed edit.
"""

import argparse
import asyncio
import hashlib
import json
import os
import re
import time
from concurrent.futures import ThreadPoolExecutor
from contextvars import ContextVar
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest.mock import patch

from debugbench import tools
from debugbench.context import Index
from debugbench.data import ROOT, catalog, prepare
from debugbench.edits import Rejected, plan
from debugbench.experiment import conditions, propose, write_json
from debugbench.providers import Reply, action
from debugbench.runner import Result
from tools.azure_run import MODEL, STRATEGIES, MeteredChat
from tools.collect import read

WORK = ROOT / "runs/suggestions"
ACTIVE = ContextVar("active")
CHECK = dict(input_tokens=13, output_tokens=1)


class PreviewNeeded(RuntimeError):
    pass


def fingerprint(obj):
    data = json.dumps(obj, sort_keys=True).encode()
    return hashlib.sha256(data).hexdigest()


def preview_plan(tree, package, edits):
    result = plan(tree, package, edits)
    ACTIVE.get().edits = edits
    return result


class RecordedTests:
    @staticmethod
    def run(tree, tests, debug=False):
        attempt = ACTIVE.get()
        if tests != attempt.case.tests:
            raise ValueError("Different target tests")
        if tree == attempt.index.tree:
            raw = attempt.control
            return Result(raw["outcomes"], raw["errors"], raw["debug"] if debug else "")
        preview = dict(case=attempt.case.id, edits=attempt.edits)
        key = fingerprint(preview)
        if key in attempt.results:
            return Result(**attempt.results[key])
        # solve() will ask for the next turn. Pause before sending anything.
        attempt.pending = dict(key=key, **preview)
        return Result({}, {})


class Conversation:
    require_tool = False

    def __init__(self, meter, item, results, folder):
        self.meter = meter
        self.case, self.control, self.index = item
        self.results = results
        self.folder = folder
        self.turn = 0
        self.pending = None

    def cost(self, sent, received):
        return self.meter.cost(sent, received)

    def complete(self, messages):
        if self.pending:
            raise PreviewNeeded()
        path = self.folder / f"turn-{self.turn}.json"
        self.turn += 1
        stamp = fingerprint(messages)
        if path.exists():
            old = read(path)
            if old["prompt"] != stamp:
                raise RuntimeError("Prompt changed while resuming")
            return Reply(**old["reply"])
        reply = self.meter.complete(messages)
        write_json(path, dict(prompt=stamp, reply=vars(reply)))
        return reply


def prepare_case(case, temp, control):
    tree, _ = prepare(case, temp / case.id)
    return case, control, Index(tree, case.package)


def suggest(meter, item, strategy, omit, results):
    case, control, index = item
    label = strategy + ("-without-" + omit if omit else "")
    folder = WORK / case.id / label
    dest = folder / "result.json"
    if dest.exists():
        return read(dest)
    chat = Conversation(meter, item, results, folder)
    token = ACTIVE.set(chat)
    trace = dict(blocked_previews=0, off_context=None)
    start = time.monotonic()
    elapsed = folder / "elapsed.json"
    previous = read(elapsed) if elapsed.exists() else 0
    try:
        log = control["failure"]
        changes, _ = asyncio.run(propose(chat, index, case, log, strategy, omit, trace, 6))
        nearby = {f.path for f in index.related(log)}
        trace["off_context"] = bool(set(changes) - nearby) if nearby else None
        trace["status"] = "applicable"
        trace["edits"] = action(trace["turns"][-1]["reply"])["edits"]
    except PreviewNeeded:
        write_json(elapsed, previous + time.monotonic() - start)
        return dict(preview=chat.pending)
    except Rejected:
        trace["status"] = "rejected"
    except (ValueError, TypeError):
        trace["status"] = "invalid"
    finally:
        ACTIVE.reset(token)
    trace["elapsed_s"] = round(previous + time.monotonic() - start, 3)
    trace["case"] = case.id
    trace["condition"] = label
    trace["tools"] = [t["tool"] for t in trace.pop("turns") if "tool" in t]
    trace.pop("model_s")
    write_json(dest, trace)
    return trace


def meter_for_run():
    endpoint = os.environ["API_BASE"]
    if not re.fullmatch(r"https://[a-z0-9-]+\.openai\.azure\.com/openai/v1", endpoint):
        raise ValueError("Expected Azure")
    os.environ.update(
        API_MODEL=MODEL,
        API_AUTH="api-key",
        API_INPUT_USD_PER_MILLION="0.40",
        API_OUTPUT_USD_PER_MILLION="1.60",
    )
    meter = MeteredChat(WORK / "usage.json")
    if meter.ledger.exists():
        old = read(meter.ledger)
        if old["reserved_usd"]:
            raise RuntimeError("Review outstanding reservations before resuming")
        meter.spent = old["estimated_usd"]
        meter.requests = old["requests"]
        meter.sent = old["input_tokens"]
        meter.received = old["output_tokens"]
    else:
        meter.requests = 1
        meter.sent, meter.received = CHECK["input_tokens"], CHECK["output_tokens"]
        meter.spent = meter.cost(meter.sent, meter.received)
        meter.save()
    return meter


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-api", action="store_true", required=True)
    parser.add_argument("--ablations", action="store_true")
    parser.add_argument("--no-tools", action="store_true")
    args = parser.parse_args()
    controls = {}
    for path in sorted((ROOT / "evidence/observations").glob("*.json")):
        controls.update(read(path))
    expected = read(ROOT / "site/ollama.json")["controls"]
    if set(controls) != {k for k, v in expected.items() if v["status"] == "eligible"}:
        raise ValueError("Incomplete observation set")
    results = {}
    for path in sorted((ROOT / "evidence/previews").glob("*.json")):
        results.update(read(path))
    meter = meter_for_run()
    with TemporaryDirectory() as temp, ThreadPoolExecutor(max_workers=4) as pool:
        jobs = [
            pool.submit(prepare_case, c, Path(temp), controls[c.id])
            for c in catalog()
            if c.id in controls
        ]
        items = [j.result() for j in jobs]
        print("Prepared", len(items), "pinned source trees")
        rows, previews = [], {}
        with (
            patch.object(tools, "runner", RecordedTests),
            patch.object(tools, "plan", preview_plan),
        ):
            selected = STRATEGIES[:2] if args.no_tools else STRATEGIES
            for strategy, omit in conditions(selected, args.ablations):
                jobs = [
                    pool.submit(suggest, meter, item, strategy, omit, results) for item in items
                ]
                for job in jobs:
                    row = job.result()
                    if "preview" in row:
                        request = row["preview"]
                        previews[request["key"]] = request
                    else:
                        rows.append(row)
                print(strategy, omit, len(rows), "completed", len(previews), "pending", meter.spent)
                write_json(
                    WORK / "batch.json",
                    dict(rows=rows, previews=list(previews.values()), usage=read(meter.ledger)),
                )


if __name__ == "__main__":
    main()
