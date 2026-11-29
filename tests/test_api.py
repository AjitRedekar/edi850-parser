import requests

from api_post import post_order
from fakes import FakeResponse


def test_post_success(monkeypatch):
    calls = []

    def fake_post(url, json, headers, timeout):
        calls.append({"url": url, "json": json, "headers": headers})
        return FakeResponse(200, {"ok": True})

    monkeypatch.setattr(requests, "post", fake_post)

    result = post_order("https://example.test/orders", "key-123", {"po_number": "1"})

    assert result is True
    assert len(calls) == 1
    assert calls[0]["headers"]["Authorization"] == "Bearer key-123"
    assert calls[0]["json"] == {"po_number": "1"}


def test_post_server_error_returns_false(monkeypatch):
    calls = []

    def fake_post(url, json, headers, timeout):
        calls.append({"url": url, "json": json, "headers": headers})
        return FakeResponse(500, {})

    monkeypatch.setattr(requests, "post", fake_post)

    result = post_order("https://example.test/orders", "key-321", {"po_number": "1"})

    assert result is False
    assert len(calls) == 1
    assert calls[0]["headers"]["Authorization"] == "Bearer key-321"
    assert calls[0]["json"] == {"po_number": "1"}


def test_post_timeout_returns_false(monkeypatch, capsys):
    def fake_post(*args, **kwargs):
        raise requests.Timeout("too slow")

    monkeypatch.setattr(requests, "post", fake_post)

    result = post_order("https://example.test/orders", "key", {"po_number": "1"})

    assert result is False
    assert "safe to retry" in capsys.readouterr().out
