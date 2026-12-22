"""Budget tests never contact Azure or run a model."""

import pytest

from debugbench.providers import Chat, Reply
from tools.azure_run import LIMIT, MeteredChat
from tools.collect import read


@pytest.fixture
def chat(monkeypatch, tmp_path):
    monkeypatch.setenv("API_BASE", "https://example.openai.azure.com/openai/v1")
    monkeypatch.setenv("API_MODEL", "gpt-4.1-mini")
    monkeypatch.setenv("API_KEY", "unused")
    monkeypatch.setenv("API_INPUT_USD_PER_MILLION", "0.40")
    monkeypatch.setenv("API_OUTPUT_USD_PER_MILLION", "1.60")
    return MeteredChat(tmp_path / "usage.json")


def test_actual_usage_replaces_reservation(chat, monkeypatch):
    monkeypatch.setattr(Chat, "complete", lambda self, messages: Reply("{}", 100, 25))
    chat.complete([])
    usage = read(chat.ledger)
    assert usage["estimated_usd"] == pytest.approx(0.00008)
    assert usage["reserved_usd"] == 0
    assert usage["requests"] == 1


def test_pending_work_counts_towards_limit(chat):
    chat.spent = LIMIT - 0.003
    chat.reserve([])
    with pytest.raises(RuntimeError, match="stopped"):
        chat.reserve([])
    assert chat.stopped


def test_uncertain_charges_stop_other_requests(chat, monkeypatch):
    monkeypatch.setattr(Chat, "complete", lambda self, messages: Reply("{}", 20, None))
    with pytest.raises(RuntimeError, match="Missing usage"):
        chat.complete([])
    assert read(chat.ledger)["reserved_usd"] > 0
    with pytest.raises(RuntimeError, match="stopped"):
        chat.reserve([])
