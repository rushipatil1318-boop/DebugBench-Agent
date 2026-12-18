"""Check which attempts count and preserve review notes when reports are rebuilt."""

import json

import pandas as pd

from debugbench.experiment import write_json
from debugbench.report import paired, report, summarize


def test_matched_ablations():
    data = pd.DataFrame(
        [
            ["a", "S3", "fixed"],
            ["a", "S3-without-search", "invalid"],
            ["b", "S3", "fixed"],
            ["c", "S3-without-search", "fixed"],
            ["d", "S3", "provider_error"],
            ["d", "S3-without-search", "fixed"],
        ],
        columns=["case", "condition", "status"],
    )
    data["backend"], data["model"] = "local", "one"
    row = paired(data).iloc[0]
    assert row["removed"] == "search" and row.pairs == 1 and row.delta_pp == 100


def test_scoring_denominators():
    data = pd.DataFrame(
        {"status": ["fixed", "invalid", "rejected", "provider_error", "test_error"]}
    )
    for key in ["backend", "model", "condition"]:
        data[key] = "test"
    for key in ["steps", "elapsed_s", "input_tokens", "output_tokens", "blocked_previews"]:
        data[key] = 1
    data["cost_usd"] = None
    data["off_context"] = False
    row = summarize(data, False).iloc[0]
    assert row.scored == 4 and row.rate_pct == 25
    assert row.provider_errors == row.test_errors == row.invalid == row.blocked == 1
    assert pd.isna(row.estimated_usd)


def test_reports_keep_notes_and_escape_html(tmp_path):
    write_json(tmp_path / "run.json", {"mode": "pilot", "cases": ["a"]})
    write_json(tmp_path / "a/control.json", {"case": "a", "status": "eligible"})
    write_json(
        tmp_path / "a/local/S1/attempt.json",
        dict(
            case="a",
            model="<script>bad()</script>",
            backend="local",
            strategy="S1",
            status="invalid",
            elapsed_s=2.3,
            steps=1,
            blocked_previews=0,
        ),
    )
    report(tmp_path)
    page = (tmp_path / "report.html").read_text()
    assert "<script>bad()" not in page
    assert "Strategy" in page and "Total time (s)" in page
    assert "elapsed_s" in pd.read_csv(tmp_path / "attempts.csv").columns
    notes = tmp_path / "review_queue.csv"
    frame = pd.read_csv(notes)
    frame["review_notes"] = "checked"
    frame.to_csv(notes, index=False)
    report(tmp_path)
    assert pd.read_csv(notes).iloc[0].review_notes == "checked"
    assert (tmp_path / "comparison.png").stat().st_size > 1000


def test_evidence_has_no_synthetic_fixes():
    from debugbench.data import ROOT

    evidence = ROOT / "evidence"
    controls = json.loads((evidence / "controls.json").read_text())
    eligible = {r["case"] for r in controls if r["status"] == "eligible"}
    assert len(controls) == 48 and len(eligible) == 42
    rows = json.loads((evidence / "proposals.json").read_text())
    assert len(rows) == len({(r["case"], r["strategy"]) for r in rows}) == 30
    assert all(r["case"] in eligible for r in rows)
    assert all(
        r["reviewed_replay"]["status"] == "target_failed"
        for r in rows
        if r["status"] == "applicable"
    )
