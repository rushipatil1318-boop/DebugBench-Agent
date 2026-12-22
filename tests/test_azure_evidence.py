"""Reconcile the paired results, proposal archive and measured API usage."""

import csv
import hashlib

import pytest

from debugbench.data import ROOT, catalog
from debugbench.runner import Result, verdict
from tools.collect import read
from tools.compare import paired_rows

SITE = ROOT / "site"
EVIDENCE = ROOT / "evidence/azure"


def csv_rows(file):
    with file.open() as stream:
        return list(csv.DictReader(stream))


def public_rows(rows):
    return [{k: "" if v is None else str(v) for k, v in row.items()} for row in rows]


def test_both_models_cover_the_same_pairs():
    local = read(SITE / "ollama.json")
    remote = read(SITE / "azure.json")
    pairs = paired_rows(local, remote)
    assert len(remote["attempts"]) == 294
    assert csv_rows(SITE / "azure.csv") == public_rows(remote["attempts"])
    assert csv_rows(SITE / "paired_models.csv") == public_rows(pairs)


def test_archive_and_token_costs_match():
    source = SITE / "proposals.json"
    expected = (ROOT / "evidence/batch.sha256").read_text().strip()
    assert hashlib.sha256(source.read_bytes()).hexdigest() == expected
    batch = read(source)
    assert not batch["previews"]
    rows = read(SITE / "azure.json")["attempts"]
    proposals = {(r["case"], r["condition"]): r for r in batch["rows"]}
    assert len(proposals) == len(batch["rows"]) == len(rows)
    for row in rows:
        proposal = proposals[row["case"], row["condition"]]
        for field in ("input_tokens", "output_tokens", "steps", "cost_usd", "off_context"):
            assert row[field] == proposal[field]
        assert row["tool_calls"] == len(proposal["tools"])
        if proposal["status"] in ("rejected", "invalid"):
            assert row["status"] == proposal["status"]
            assert row["passing"] is None
        else:
            assert proposal["edits"]
            assert row["status"] in ("fixed", "target_failed", "regression")
    usage = read(EVIDENCE / "usage.json")
    assert batch["usage"] == usage["total"]
    assert usage["total"]["reserved_usd"] == 0
    assert usage["total"]["estimated_usd"] <= usage["total"]["limit_usd"]
    scored = usage["scored"]
    assert sum(r["steps"] for r in rows) == scored["requests"]
    assert sum(r["cost_usd"] for r in rows) == pytest.approx(scored["estimated_usd"])
    for key in ("input_tokens", "output_tokens"):
        assert sum(r[key] for r in rows) == scored[key]
        assert sum(usage[k][key] for k in ("scored", "smoke", "expired")) == usage["total"][key]
    for key in ("scored", "smoke", "expired", "total"):
        item = usage[key]
        cost = (0.4 * item["input_tokens"] + 1.6 * item["output_tokens"]) / 1e6
        assert item["estimated_usd"] == pytest.approx(cost)


@pytest.mark.parametrize(
    ("name", "status"), [("youtube-dl-29", "fixed"), ("youtube-dl-5", "target_failed")]
)
def test_two_different_date_bugs(name, status):
    case = next(c for c in catalog() if c.id == name)
    reports = read(EVIDENCE / f"{name}.json")
    before = Result(reports["buggy"], {})
    after = Result(reports["candidate"], {})
    reference = Result(reports["reference"], {})
    assert verdict(case, before, after)["status"] == status
    assert verdict(case, before, reference)["status"] == "fixed"
