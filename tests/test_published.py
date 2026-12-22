"""Cross-check the published rows against the case list and the saved Docker outcomes."""

import csv
import hashlib
import json
from collections import Counter

from debugbench.data import ROOT, catalog
from debugbench.runner import Result, verdict
from tools.collect import CONDITIONS


def test_published_results_cover_all_eligible_cases():
    data = json.loads((ROOT / "site/ollama.json").read_text())
    controls = data["controls"]
    assert set(controls) == {case.id for case in catalog()}
    eligible = {name for name, row in controls.items() if row["status"] == "eligible"}
    expected = {(name, label) for name in eligible for label in CONDITIONS}
    attempts = data["attempts"]
    assert len(eligible) == 42
    assert len(attempts) == len(expected)
    assert {(a["case"], a["condition"]) for a in attempts} == expected
    assert Counter(a["status"] for a in attempts) == {
        "fixed": 1,
        "target_failed": 38,
        "invalid": 88,
        "rejected": 167,
    }
    with (ROOT / "site/ollama.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    assert rows == [
        {k: "" if v is None else str(v) for k, v in attempt.items()} for attempt in attempts
    ]


def test_only_verified_fix_preserves_existing_passes():
    data = json.loads((ROOT / "site/ollama.json").read_text())
    (fix,) = [row for row in data["attempts"] if row["status"] == "fixed"]
    assert (fix["case"], fix["condition"]) == ("youtube-dl-37", "S2")
    case = next(c for c in catalog() if c.id == fix["case"])
    outcomes = json.loads((ROOT / "evidence/docker/outcomes.json").read_text())
    before = Result(outcomes["buggy"], {})
    after = Result(outcomes["candidate"], {})
    assert len(before.passed()) == 23
    assert len(after.passed()) == fix["passing"] == 24
    assert before.outcomes[case.tests[0]] == "failed"
    assert verdict(case, before, after)["status"] == "fixed"
    assert outcomes["candidate"] == outcomes["reference"]


def test_review_reasons_cover_each_ollama_attempt_once():
    with (ROOT / "evidence/docker/review.csv").open() as stream:
        rows = list(csv.DictReader(stream))
    data = json.loads((ROOT / "site/ollama.json").read_text())
    assert [(r["case"], r["condition"], r["status"]) for r in rows] == [
        (r["case"], r["condition"], r["status"]) for r in data["attempts"]
    ]
    assert Counter(row["reason"] for row in rows) == {
        "test path": 157,
        "other disallowed path": 10,
        "source text missing or ambiguous": 42,
        "other invalid response": 46,
        "tested": 39,
    }


def test_report_references_the_current_script_and_styles():
    site = ROOT / "site"
    page = (site / "index.html").read_text()
    for asset in ("style.css", "results.js"):
        digest = hashlib.sha256((site / asset).read_bytes()).hexdigest()[:8]
        assert f'"{asset}?v={digest}"' in page
