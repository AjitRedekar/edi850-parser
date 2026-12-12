import sqlite3
from pathlib import Path

import pytest
import requests

from edi850 import parse_850
from fakes import FakeResponse, fake_post_failing, fake_post_ok

from models import Order, Finding, OrderReview
import pipeline
from pipeline import process_order

DATA = Path(__file__).parent / "data"
URL = "https://example.test/orders"


def load(name: str) -> Order:
    """Parse a test file; fail the test clearly if it isn't a valid 850."""
    order = parse_850(DATA / name)
    assert order is not None, f"{name} did not parse"
    return order


@pytest.fixture
def conn():
    connection = sqlite3.connect(":memory:")
    yield connection
    connection.close()


def status_of(conn, po_number):
    return conn.execute(
        "select status from order_header where po_number = ?", (po_number,)
    ).fetchone()[0]


def test_new_order_is_posted(conn, monkeypatch):
    monkeypatch.setattr(requests, "post", fake_post_ok)
    order = load("good.850")
    assert process_order(conn, order, URL, "key") == 0
    assert status_of(conn, order.po_number) == "posted"


def test_failed_post_then_retry(conn, monkeypatch):
    first = load("good.850")
    monkeypatch.setattr(requests, "post", fake_post_failing)
    assert process_order(conn, first, URL, "key") == 1
    assert status_of(conn, first.po_number) == "received"

    retry = load("good.850")  # a new parse: new guid
    monkeypatch.setattr(requests, "post", fake_post_ok)
    assert process_order(conn, retry, URL, "key") == 0
    assert status_of(conn, first.po_number) == "posted"
    assert retry.guid == first.guid  # retry reuses the stored guid


def test_already_posted_is_rejected(conn, monkeypatch):
    monkeypatch.setattr(requests, "post", fake_post_ok)
    process_order(conn, load("good.850"), URL, "key")
    assert process_order(conn, load("good.850"), URL, "key") == 3
    assert conn.execute("select count(*) from order_header").fetchone()[0] == 1


@pytest.fixture(autouse=True)
def no_findings(monkeypatch):
    """By default the model finds nothing; tests that need findings override this."""
    monkeypatch.setattr(
        pipeline, "review_order", lambda order: OrderReview(summary="ok", findings=[])
    )


def fake_review(*findings):
    """Return a fake review_order that reports the given findings."""
    review = OrderReview(summary="test review", findings=list(findings))
    return lambda order: review


def fake_post_must_not_be_called(*args, **kwargs):
    raise AssertionError("post was called for an order that should be held")


def findings_of(conn, guid):
    rows = conn.execute(
        "select line_no, severity, message from review_finding where guid = ?", (guid,)
    ).fetchall()
    return [tuple(row) for row in rows]


def test_high_finding_holds_order(conn, monkeypatch):
    monkeypatch.setattr(
        pipeline,
        "review_order",
        fake_review(
            Finding(line_no=2, severity="high", message="Price is 100x the others")
        ),
    )
    monkeypatch.setattr(requests, "post", fake_post_must_not_be_called)

    order = load("good_hp.850")
    assert process_order(conn, order, URL, "key") == 4
    assert status_of(conn, order.po_number) == "held"
    assert findings_of(conn, order.guid) == [(2, "high", "Price is 100x the others")]


def test_low_finding_is_saved_and_order_posted(conn, monkeypatch):
    monkeypatch.setattr(
        pipeline,
        "review_order",
        fake_review(
            Finding(line_no=None, severity="low", message="Ship-to has no phone")
        ),
    )
    monkeypatch.setattr(requests, "post", fake_post_ok)

    order = load("good.850")
    assert process_order(conn, order, URL, "key") == 0
    assert status_of(conn, order.po_number) == "posted"
    assert findings_of(conn, order.guid) == [(None, "low", "Ship-to has no phone")]


def test_review_unavailable_still_posts(conn, monkeypatch):
    monkeypatch.setattr(pipeline, "review_order", lambda order: None)
    monkeypatch.setattr(requests, "post", fake_post_ok)

    order = load("good.850")
    assert process_order(conn, order, URL, "key") == 0
    assert status_of(conn, order.po_number) == "posted"
    assert findings_of(conn, order.guid) == []


def set_status(conn, po_number, status):
    with conn:
        conn.execute(
            "update order_header set status = ? where po_number = ?",
            (status, po_number),
        )


def review_must_not_be_called(order):
    raise AssertionError("review_order was called for an approved order")


def test_held_order_stays_held_on_rerun(conn, monkeypatch):
    monkeypatch.setattr(
        pipeline,
        "review_order",
        fake_review(Finding(line_no=2, severity="high", message="price")),
    )
    monkeypatch.setattr(requests, "post", fake_post_must_not_be_called)

    assert process_order(conn, load("good_hp.850"), URL, "key") == 4
    assert process_order(conn, load("good_hp.850"), URL, "key") == 4
    assert status_of(conn, load("good_hp.850").po_number) == "held"


def test_approved_order_posts_without_review(conn, monkeypatch):
    monkeypatch.setattr(
        pipeline,
        "review_order",
        fake_review(Finding(line_no=2, severity="high", message="price")),
    )
    order = load("good_hp.850")
    assert process_order(conn, order, URL, "key") == 4
    set_status(conn, order.po_number, "approved")  # what approve.py will do

    monkeypatch.setattr(pipeline, "review_order", review_must_not_be_called)
    monkeypatch.setattr(requests, "post", fake_post_ok)
    assert process_order(conn, load("good_hp.850"), URL, "key") == 0
    assert status_of(conn, order.po_number) == "posted"


def test_rejected_order_is_never_posted(conn, monkeypatch):
    monkeypatch.setattr(
        pipeline,
        "review_order",
        fake_review(Finding(line_no=2, severity="high", message="price")),
    )
    order = load("good_hp.850")
    process_order(conn, order, URL, "key")
    set_status(conn, order.po_number, "rejected")

    monkeypatch.setattr(requests, "post", fake_post_must_not_be_called)
    assert process_order(conn, load("good_hp.850"), URL, "key") == 5
