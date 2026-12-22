"""Run the paired Azure experiment with a shared estimate of token spend."""

import argparse
import json
import os
import re
import subprocess
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path
from tempfile import TemporaryDirectory
from types import SimpleNamespace

from debugbench import runner
from debugbench.context import Index
from debugbench.data import ROOT, catalog, prepare
from debugbench.experiment import attempt, conditions, describe_run, write_json
from debugbench.providers import Chat, action
from tools.collect import collect, read
from tools.compare import paired_rows

OUT = ROOT / "runs/azure"
LIMIT = 1.00
MODEL = "gpt-4.1-mini"
STRATEGIES = ["S1", "S2", "S3"]


class MeteredChat(Chat):
    """Reserve room for concurrent replies before sending another prompt."""

    def __init__(self, ledger):
        super().__init__("api")
        self.ledger = ledger
        self.lock = threading.Lock()
        self.spent = self.pending = self.next_start = 0.0
        self.requests = self.sent = self.received = 0
        self.stopped = False

    def save(self):
        write_json(
            self.ledger,
            dict(
                requests=self.requests,
                input_tokens=self.sent,
                output_tokens=self.received,
                estimated_usd=round(self.spent, 8),
                reserved_usd=round(self.pending, 8),
                limit_usd=LIMIT,
                rates_per_million=self.rates,
            ),
        )

    def reserve(self, messages):
        # A byte per token overestimates these English prompts. Allow extra space for
        # chat formatting and the full 1,200-token reply allowed by Chat.complete.
        size = len(json.dumps(messages, ensure_ascii=False).encode())
        reserve = self.cost(size + 512, 1200)
        with self.lock:
            if self.stopped or self.spent + self.pending + reserve > LIMIT:
                self.stopped = True
                raise RuntimeError("Experiment stopped before another request")
            self.pending += reserve
            start = max(time.monotonic(), self.next_start)
            self.next_start = start + 1.05
            self.save()
        return start, reserve

    def complete(self, messages, schema=None):
        if schema:
            raise ValueError("This run only uses the standard chat format")
        start, reserve = self.reserve(messages)
        time.sleep(max(0, start - time.monotonic()))
        try:
            for wait in (10, 30, 60, None):
                if self.stopped:
                    raise RuntimeError("Run stopped")
                try:
                    reply = super().complete(messages)
                    break
                except RuntimeError as exc:
                    if str(exc) != "api HTTP 429" or wait is None:
                        raise
                    time.sleep(wait)
            cost = self.cost(reply.input_tokens, reply.output_tokens)
            if cost is None:
                raise RuntimeError("Missing usage, stopping before more requests")
            with self.lock:
                self.requests += 1
                self.sent += reply.input_tokens
                self.received += reply.output_tokens
                self.spent += cost
                self.pending -= reserve
                self.save()
                if cost > reserve:
                    raise RuntimeError("Token usage exceeded the reservation")
            return reply
        except Exception:
            # Unknown charges stay reserved. Never retry a timeout or partial reply.
            self.stopped = True
            raise


def connect():
    endpoint = os.environ["API_BASE"]
    if not re.fullmatch(r"https://[a-z0-9-]+\.openai\.azure\.com/openai/v1", endpoint):
        raise ValueError("Expected an Azure OpenAI v1 endpoint")
    token = subprocess.check_output(
        [
            "az",
            "account",
            "get-access-token",
            "--resource",
            "https://cognitiveservices.azure.com",
            "--query",
            "accessToken",
            "-o",
            "tsv",
        ],
        text=True,
    ).strip()
    os.environ.update(
        API_MODEL=MODEL,
        API_KEY=token,
        API_AUTH="bearer",
        API_INPUT_USD_PER_MILLION="0.40",
        API_OUTPUT_USD_PER_MILLION="1.60",
    )
    chat = MeteredChat(OUT / "usage.json")
    reply = chat.complete([{"role": "user", "content": 'Return this JSON only: {"ok":true}'}])
    if action(reply.text) != {"ok": True}:
        raise RuntimeError("The Azure smoke test failed")
    write_json(OUT / "smoke.json", read(chat.ledger))
    print(f"Azure smoke test passed. Estimate including smoke test: ${chat.spent:.7f}")
    return chat


def reproduce(case, temp, expected, output):
    folder = output / case.id
    try:
        buggy, fixed = prepare(case, temp / case.id)
        before, after, row = runner.controls(case, buggy, fixed)
        write_json(folder / "before.json", vars(before))
        write_json(folder / "reference.json", vars(after))
    except (OSError, RuntimeError, ValueError, KeyError) as exc:
        row = dict(case=case.id, status="error", detail=str(exc)[:1200])
    write_json(folder / "control.json", row)
    if row["status"] != expected["status"]:
        raise RuntimeError(f"Different control for {case.id}")
    if row["status"] == "eligible":
        counts = len(before.passed()), len(after.passed())
        if counts != (expected["before"], expected["reference"]):
            raise RuntimeError(f"Different passing tests for {case.id}")
        return case, before, Index(buggy, case.package)


def evaluate(chat, item, strategy, omit):
    case, before, index = item
    label = strategy + ("-without-" + omit if omit else "")
    target = OUT / case.id / chat.backend / label
    row = attempt(case, before, chat, index, strategy, omit, target, 6)
    print(f"{label} {case.id} {row['status']}  running estimate ${chat.spent:.5f}")
    if row["status"] in ("provider_error", "test_error"):
        chat.stopped = True
        raise RuntimeError(f"Unscored attempt for {case.id} in {label}")


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--allow-api", action="store_true", help="Send billable requests to Azure")
    options = parser.parse_args()
    output = OUT if options.allow_api else ROOT / "runs/azure-check"
    output.mkdir(parents=True, exist_ok=False)
    cases = catalog()
    baseline = read(ROOT / "site/ollama.json")
    args = SimpleNamespace(command="run", steps=6, strategies=STRATEGIES, ablations=True)
    args.require_tool = False
    image = runner.check_docker()
    if describe_run(args, cases, [], image)["code_sha256"] != baseline["code_sha256"]:
        raise ValueError("Harness differs from the published baseline")
    with TemporaryDirectory() as temp, ThreadPoolExecutor(max_workers=4) as pool:
        controls = [
            pool.submit(reproduce, c, Path(temp), baseline["controls"][c.id], output)
            for c in cases
        ]
        eligible = [item for job in controls if (item := job.result()) is not None]
        print(f"Matched all {len(cases)} controls, {len(eligible)} eligible")
        if not options.allow_api:
            print("Stopping before authentication. No prompts sent.")
            return
        chat = connect()
        config = describe_run(args, cases, [chat], image)
        config["models"][0].pop("base")
        write_json(OUT / "run.json", config)
        # Finish the primary comparison before spending any credit on ablations.
        for strategy, omit in conditions(STRATEGIES, True):
            jobs = [pool.submit(evaluate, chat, item, strategy, omit) for item in eligible]
            for job in jobs:
                job.result()
    data = collect([OUT])
    paired_rows(baseline, data)
    print(f"Audited {len(data['attempts'])} attempts. Total estimate ${chat.spent:.6f}")


if __name__ == "__main__":
    main()
