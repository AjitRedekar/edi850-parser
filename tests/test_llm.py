import anthropic
import pytest
import httpx2

import llm
from edi850 import parse_850
from pathlib import Path
from models import Finding, OrderReview

DATA = Path(__file__).parent / "data"


class FakeBlock:
    def __init__(self, text):
        self.type = "text"
        self.text = text


class FakeMessage:
    def __init__(self, text, stop_reason="end_turn"):
        self.content = [FakeBlock(text)]
        self.stop_reason = stop_reason


class FakeParsedResponse:
    """Stands in for the response from client.messages.parse."""

    def __init__(self, parsed_output, stop_reason="end_turn"):
        self.parsed_output = parsed_output
        self.stop_reason = stop_reason


@pytest.fixture
def order():
    parsed = parse_850(DATA / "good.850")
    assert parsed is not None
    return parsed


def test_summary_returns_model_text(monkeypatch: pytest.MonkeyPatch, order: llm.Order):
    sent = {}

    def fake_create(**kwargs):
        sent.update(kwargs)
        return FakeMessage("Order from ACME for 3 items.")

    monkeypatch.setattr(llm.client.messages, "create", fake_create)

    result = llm.summarize_order(order)
    assert result == "Order from ACME for 3 items."
    assert "4500123462" in sent["messages"][0]["content"]  # the order was sent


def test_api_error_returns_none(monkeypatch: pytest.MonkeyPatch, order: llm.Order):

    def fake_create(**kwargs):
        request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
        raise anthropic.APIConnectionError(request=request)

    monkeypatch.setattr(llm.client.messages, "create", fake_create)

    result = llm.summarize_order(order)
    assert result is None


def test_max_tokens_warning(
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
    order: llm.Order,
):

    def fake_create(**kwargs):

        return FakeMessage("partial", stop_reason="max_tokens")

    monkeypatch.setattr(llm.client.messages, "create", fake_create)

    result = llm.summarize_order(order)
    assert result == "partial"
    assert "max_tokens" in capsys.readouterr().out


def test_no_text_returns_none(monkeypatch: pytest.MonkeyPatch, order: llm.Order):

    def fake_create(**kwargs):
        return FakeMessage("", stop_reason="end_turn")

    monkeypatch.setattr(llm.client.messages, "create", fake_create)

    result = llm.summarize_order(order)
    assert result is None


@pytest.fixture
def order_to_review():
    parsed = parse_850(DATA / "good_hp.850")
    assert parsed is not None
    return parsed


def test_review_order_returns_findings(monkeypatch, order_to_review):
    monkeypatch.setenv("ANTHROPIC_API_KEY", "test-key")
    expected = OrderReview(
        summary="Order from ACME for 3 items.",
        findings=[Finding(line_no=2, severity="high", message="Price is too high")],
    )

    def fake_parse(**kwargs):
        return FakeParsedResponse(expected)

    monkeypatch.setattr(llm.client.messages, "parse", fake_parse)
    result = llm.review_order(order_to_review)
    assert result == expected


def test_review_without_key_returns_none(monkeypatch, order_to_review):
    monkeypatch.delenv("ANTHROPIC_API_KEY", raising=False)
    assert llm.review_order(order_to_review) is None


def test_api_error_in_review_order_returns_none(
    monkeypatch: pytest.MonkeyPatch, order_to_review: llm.Order
):

    def fake_parse(**kwargs):
        request = httpx2.Request("POST", "https://api.anthropic.com/v1/messages")
        raise anthropic.APIConnectionError(request=request)

    monkeypatch.setattr(llm.client.messages, "parse", fake_parse)

    result = llm.review_order(order_to_review)
    assert result is None
