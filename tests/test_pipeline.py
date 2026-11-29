import sqlite3
from pathlib import Path

import pytest
import requests

from edi850 import parse_850
from fakes import FakeResponse, fake_post_failing, fake_post_ok
from pipeline import process_order

DATA = Path(__file__).parent / "data"
URL = "https://example.test/orders"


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
    order = parse_850(DATA / "good.850")
    assert process_order(conn, order, URL, "key") == 0
    assert status_of(conn, order.po_number) == "posted"


def test_failed_post_then_retry(conn, monkeypatch):
    first = parse_850(DATA / "good.850")
    monkeypatch.setattr(requests, "post", fake_post_failing)
    assert process_order(conn, first, URL, "key") == 1
    assert status_of(conn, first.po_number) == "received"

    retry = parse_850(DATA / "good.850")  # a new parse: new guid
    monkeypatch.setattr(requests, "post", fake_post_ok)
    assert process_order(conn, retry, URL, "key") == 0
    assert status_of(conn, first.po_number) == "posted"
    assert retry.guid == first.guid  # retry reuses the stored guid


def test_already_posted_is_rejected(conn, monkeypatch):
    monkeypatch.setattr(requests, "post", fake_post_ok)
    process_order(conn, parse_850(DATA / "good.850"), URL, "key")
    assert process_order(conn, parse_850(DATA / "good.850"), URL, "key") == 3
    assert conn.execute("select count(*) from order_header").fetchone()[0] == 1
