# tests/fakes.py
import requests


class FakeResponse:
    """Stands in for requests.Response: only the parts post_order uses."""

    def __init__(self, status_code, body):
        self.status_code = status_code
        self._body = body
        self.text = str(body)

    def raise_for_status(self):
        if self.status_code >= 400:
            raise requests.HTTPError(f"{self.status_code} error")

    def json(self):
        return self._body


def fake_post_ok(*args, **kwargs):
    """Pretend the server accepted the order."""
    return FakeResponse(200, {"ok": True})


def fake_post_failing(*args, **kwargs):
    """Pretend the server could not be reached."""
    raise requests.ConnectionError("server down")
