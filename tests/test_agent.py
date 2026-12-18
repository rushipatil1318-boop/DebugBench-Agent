"""Use scripted replies to exercise real MCP calls without contacting a model."""

import asyncio
import json
import sys
from unittest.mock import Mock

import httpx
import pytest
from mcp.shared.memory import create_connected_server_and_client_session

from debugbench import __main__, runner
from debugbench.context import Index
from debugbench.data import catalog
from debugbench.edits import Rejected
from debugbench.experiment import attempt, conditions, propose
from debugbench.providers import Chat, Reply
from debugbench.runner import Result
from debugbench.tools import TOOLS, create_server

PATCH = {"edits": [dict(path="youtube_dl/a.py", old="return 1", new="return 2")]}
SEARCH = {"tool": "search", "arguments": {"query": "return 1"}}


class Script:
    model = "test"
    backend = "ollama"
    require_tool = False

    def __init__(self, *responses):
        self.responses = iter(responses)
        self.prompts = []

    def complete(self, messages, schema=None):
        self.prompts.append(list(messages))
        return Reply(json.dumps(next(self.responses)), 5, 4)

    def cost(self, sent, received):
        return 0


@pytest.fixture
def index(tmp_path):
    (tmp_path / "youtube_dl").mkdir()
    (tmp_path / "youtube_dl/a.py").write_text("def read():\n    return 1\n")
    return Index(tmp_path, "youtube_dl")


def test_mcp_with_real_transport(index):
    async def check():
        async with create_connected_server_and_client_session(
            create_server(index, catalog()[0], "pdb")
        ) as session:
            assert {t.name for t in (await session.list_tools()).tools} == set(TOOLS) - {"pdb"}
            ok = await session.call_tool("read_file", arguments={"path": "youtube_dl/a.py"})
            assert "def read" in ok.content[0].text
            blocked = await session.call_tool("read_file", arguments={"path": "../tests.py"})
            assert blocked.isError

    asyncio.run(check())


def test_tool_loop(index):
    chat = Script(SEARCH, PATCH)
    trace = {}
    _, diff = asyncio.run(propose(chat, index, catalog()[0], "error", "S3", None, trace, 3))
    assert "return 2" in diff
    assert trace["steps"] == 2 and trace["input_tokens"] == 10
    assert "a.py:2" in trace["turns"][0]["observation"]


def test_ablation_and_budget(index):
    assert len(list(conditions(["S1", "S2", "S3"], True))) == 7
    with pytest.raises(Rejected):
        asyncio.run(propose(Script(SEARCH), index, catalog()[0], "log", "S3", "search", {}, 3))
    with pytest.raises(ValueError, match="Step limit"):
        asyncio.run(propose(Script(SEARCH), index, catalog()[0], "log", "S3", None, {}, 1))


def test_pilot_cannot_run_edits(index, monkeypatch):
    spy = Mock(side_effect=AssertionError("Unexpected candidate execution"))
    monkeypatch.setattr(runner, "run", spy)
    case = catalog()[0]
    before = Result({case.tests[0]: "failed"}, {case.tests[0]: "read()"})
    for strategy in ("S1", "S2"):
        chat = Script(PATCH)
        result = attempt(
            case, before, chat, index, strategy, None, index.tree / strategy, 2, pilot=True
        )
        assert result["status"] == "applicable"
        assert ("def read" in str(chat.prompts)) == (strategy == "S2")
    spy.assert_not_called()


def test_original_only_mcp_does_not_apply_edits(index, monkeypatch):
    spy = Mock(side_effect=AssertionError("Unexpected candidate execution"))
    monkeypatch.setattr(runner, "run", spy)

    async def check():
        server = create_server(index, catalog()[0], trusted_python="unused")
        async with create_connected_server_and_client_session(server) as session:
            tools = await session.list_tools()
            descriptor = next(t for t in tools.tools if t.name == "run_tests")
            assert "edits" not in descriptor.inputSchema.get("properties", {})

    asyncio.run(check())
    spy.assert_not_called()


def test_api_cost_and_usage(monkeypatch):
    monkeypatch.setenv("API_MODEL", "test")
    monkeypatch.setenv("API_KEY", "dummy")
    monkeypatch.delenv("API_INPUT_USD_PER_MILLION", raising=False)
    assert Chat("api").cost(100, 50) is None
    monkeypatch.setenv("API_INPUT_USD_PER_MILLION", "2")
    monkeypatch.setenv("API_OUTPUT_USD_PER_MILLION", "5")
    chat = Chat("api")
    assert chat.cost(100, 50) == 0.00045 and chat.cost(None, 10) is None
    fake = Mock(
        return_value=httpx.Response(
            200,
            json={
                "usage": {"prompt_tokens": 12, "completion_tokens": 9},
                "choices": [{"message": {"content": "{}"}}],
            },
        )
    )
    monkeypatch.setattr(httpx, "post", fake)
    assert chat.complete([]) == Reply("{}", 12, 9)
    assert "dummy" not in str(fake.call_args.kwargs["json"])


def test_local_provider(monkeypatch):
    monkeypatch.setenv("OLLAMA_URL", "http://127.0.0.1:11434")
    fake = Mock(
        return_value=httpx.Response(
            200, json={"prompt_eval_count": 5, "eval_count": 2, "message": {"content": "{}"}}
        )
    )
    monkeypatch.setattr(httpx, "post", fake)
    assert Chat("ollama").complete([]) == Reply("{}", 5, 2)
    assert fake.call_args.kwargs["headers"] == {}


@pytest.mark.parametrize(
    "argv",
    [
        ["run", "--models", "api"],
        ["run", "--trusted-python", "python"],
        ["run", "--steps", "13"],
        ["pilot", "--ablations"],
    ],
)
def test_invalid_cli_combinations(monkeypatch, argv):
    monkeypatch.setattr(sys, "argv", ["debugbench", *argv])
    with pytest.raises(SystemExit) as exc:
        __main__.main()
    assert exc.value.code == 2
