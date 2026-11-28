import sqlite3
from pathlib import Path

import pytest

from db import init_db, load_order, save_order, order_summary, process_order
from edi850 import parse_850
from models import Order

DATA = Path(__file__).parent / "data"


@pytest.fixture
def conn():
    """A fresh, empty in-memory database for each test."""
    connection = sqlite3.connect(":memory:")
    init_db(connection)
    yield connection
    connection.close()


def test_save_and_load_round_trip(conn):
    order = parse_850(DATA / "good.850")
    save_order(conn, order)
    assert load_order(conn, order.guid) == order


def test_load_unknown_guid_returns_none(conn):
    assert load_order(conn, "no-such-guid") is None


def test_duplicate_PO_error_raise(conn):
    order = parse_850(DATA / "good.850")
    save_order(conn, order)

    with pytest.raises(sqlite3.IntegrityError):
        save_order(conn, order)

    count = conn.execute("select count(*) from order_header").fetchone()[0]
    assert count == 1


def test_order_summary(conn):
    order = parse_850(DATA / "bad.850")  # 2 lines saved, CTT says 3
    save_order(conn, order)
    save_order(conn, Order(guid="g0", po_number="0000000001"))  # no lines

    assert order_summary(conn) == [
        ("g0", "0000000001", 0),
        (order.guid, "4500123456", 2),
    ]
