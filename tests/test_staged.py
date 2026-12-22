"""The model host can pause for a test result without billing the first turn twice."""

import json
from unittest.mock import patch

import pytest

from debugbench import tools
from debugbench.context import Index
from debugbench.data import catalog
from debugbench.providers import Chat, Reply
from tools import suggest
from tools.azure_run import MeteredChat


def test_preview_waits_for_the_matching_docker_result(tmp_path, monkeypatch):
    monkeypatch.setenv("API_BASE", "https://example.openai.azure.com/openai/v1")
    monkeypatch.setenv("API_MODEL", "gpt-4.1-mini")
    monkeypatch.setenv("API_KEY", "unused")
    monkeypatch.setenv("API_INPUT_USD_PER_MILLION", "0.40")
    monkeypatch.setenv("API_OUTPUT_USD_PER_MILLION", "1.60")
    monkeypatch.setattr(suggest, "WORK", tmp_path / "suggestions")
    monkeypatch.setattr("tools.azure_run.time.sleep", lambda _: None)
    case = catalog()[0]
    source = tmp_path / case.package
    source.mkdir()
    (source / "parser.py").write_text("value = 1\n")
    index = Index(tmp_path, case.package)
    control = dict(failure="AssertionError", outcomes={}, errors={}, debug="")
    meter = MeteredChat(tmp_path / "usage.json")
    args = meter, (case, control, index), "S3", None
    edits = [dict(path=f"{case.package}/parser.py", old="value = 1", new="value = 2")]
    calls = [
        Reply(json.dumps(dict(tool="run_tests", arguments=dict(edits=edits))), 150, 20),
        Reply(json.dumps(dict(edits=edits)), 215, 26),
    ]
    with (
        patch.object(tools, "runner", suggest.RecordedTests),
        patch.object(tools, "plan", suggest.preview_plan),
        patch.object(Chat, "complete", side_effect=calls),
    ):
        pending = suggest.suggest(*args, {})["preview"]
        assert pending["edits"] == edits
        assert meter.requests == 1
        assert suggest.suggest(*args, {"wrong": {}})["preview"] == pending
        assert meter.requests == 1
        result = dict(outcomes={case.tests[0]: "passed"}, errors={})
        response = suggest.suggest(*args, {pending["key"]: result})
        assert response["status"] == "applicable"
        assert response["tools"] == ["run_tests"]
        assert response["steps"] == meter.requests == 2
        assert response["input_tokens"] == meter.sent == 365
        assert response["cost_usd"] == pytest.approx(meter.spent)
        assert (source / "parser.py").read_text() == "value = 1\n"
