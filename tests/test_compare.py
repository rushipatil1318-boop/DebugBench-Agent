"""Do not let incomplete or mismatched runs look like paired results."""

from copy import deepcopy

import pytest

from debugbench.data import ROOT
from tools.collect import read
from tools.compare import paired_rows


def inputs():
    baseline = read(ROOT / "site/ollama.json")
    # A test double only. No hosted results are written to the evidence directory.
    remote = deepcopy(baseline)
    remote.update(backend="api", model="fixture")
    return baseline, remote


def test_paired_fixes_and_unknown_cost():
    baseline, remote = inputs()
    fix = next(row for row in remote["attempts"] if row["status"] == "fixed")
    fix.update(status="target_failed", cost_usd=None)
    rows = paired_rows(baseline, remote)
    local, api = [r for r in rows if r["condition"] == "S2"]
    assert local["cases"] == api["cases"] == 42
    assert local["only_this_model"] == 1
    assert api["fixed"] == api["both_models"] == 0
    assert api["api_cost_usd"] is None
    assert api["attempts_with_usage"] == 40


def test_pairing_refuses_mismatched_results():
    baseline, remote = inputs()
    remote["attempts"].pop()
    with pytest.raises(ValueError, match="Missing"):
        paired_rows(baseline, remote)
    remote["controls"].pop("youtube-dl-37")
    with pytest.raises(ValueError, match="Control"):
        paired_rows(baseline, remote)
    remote["code_sha256"] = "different"
    with pytest.raises(ValueError, match="controller"):
        paired_rows(baseline, remote)
