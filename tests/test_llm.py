import anthropic
import pytest
import httpx2

import llm
from edi850 import parse_850
from pathlib import Path

DATA = Path(__file__).parent / "data"


class FakeBlock:
    def __init__(self, text):
        self.type = "text"
        self.text = text


class FakeMessage:
    def __init__(self, text, stop_reason="end_turn"):
        self.content = [FakeBlock(text)]
        self.stop_reason = stop_reason


def test_summary_returns_model_text(monkeypatch):
    sent = {}

    def fake_create(**kwargs):
        sent.update(kwargs)
        return FakeMessage("Order from ACME for 3 items.")

    monkeypatch.setattr(llm.client.messages, "create", fake_create)

    order = parse_850(DATA / "good.850")
    assert order is not None  # narrow Order | None to Order

    result = llm.summarize_order(order)
    assert result == "Order from ACME for 3 items."
    assert "4500123462" in sent["messages"][0]["content"]  # the order wasas sent]


def test_api_error_returns_none(monkeypatch):

    def fake_create(**kwargs):
        request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
        raise anthropic.APIConnectionError(request=request)

    monkeypatch.setattr(llm.client.messages, "create", fake_create)

    order = parse_850(DATA / "good.850")
    assert order is not None  # narrow Order | None to Order

    result = llm.summarize_order(order)
    assert result is None


def test_max_tokens_warning(monkeypatch, capsys):
    sent = {}

    def fake_create(**kwargs):
        sent.update(kwargs)
        return FakeMessage("partial", stop_reason="max_tokens")

    monkeypatch.setattr(llm.client.messages, "create", fake_create)

    order = parse_850(DATA / "good.850")
    assert order is not None  # narrow Order | None to Order

    result = llm.summarize_order(order)
    assert result == "partial"
    assert "max_tokens" in capsys.readouterr().out


def test_no_text_returns_none(monkeypatch):
    sent = {}

    def fake_create(**kwargs):
        sent.update(kwargs)
        return FakeMessage("", stop_reason="end_turn")

    monkeypatch.setattr(llm.client.messages, "create", fake_create)

    order = parse_850(DATA / "good.850")
    assert order is not None  # narrow Order | None to Order

    result = llm.summarize_order(order)
    assert result is None
