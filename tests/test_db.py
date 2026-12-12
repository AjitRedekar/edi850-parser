import sqlite3
from pathlib import Path

import pytest

from db import (
    MIGRATIONS,
    init_db,
    load_order,
    save_order,
    order_summary,
    update_status,
    change_held_status,
)
from edi850 import parse_850
from models import Order

DATA = Path(__file__).parent / "data"


def load(name: str) -> Order:
    """Parse a test file; fail the test clearly if it isn't a valid 850."""
    order = parse_850(DATA / name)
    assert order is not None, f"{name} did not parse"
    return order


@pytest.fixture
def conn():
    """A fresh, empty in-memory database for each test."""
    connection = sqlite3.connect(":memory:")
    init_db(connection)
    yield connection
    connection.close()


def test_save_and_load_round_trip(conn):
    order = load("good.850")
    save_order(conn, order)
    assert load_order(conn, order.guid) == order


def test_load_unknown_guid_returns_none(conn):
    assert load_order(conn, "no-such-guid") is None


def test_duplicate_PO_error_raise(conn):
    order = load("good.850")
    save_order(conn, order)

    with pytest.raises(sqlite3.IntegrityError):
        save_order(conn, order)

    count = conn.execute("select count(*) from order_header").fetchone()[0]
    assert count == 1


def test_order_summary(conn):
    order = load("bad.850")  # 2 lines saved, CTT says 3
    save_order(conn, order)
    save_order(conn, Order(guid="g0", po_number="0000000001"))  # no lines

    assert order_summary(conn) == [
        ("g0", "0000000001", 0),
        (order.guid, "4500123456", 2),
    ]


def test_held_order_can_be_approved(conn):
    order = load("good.850")

    save_order(conn, order)
    update_status(conn, order.guid, "held")

    if order.po_number:
        assert change_held_status(conn, order.po_number, "approved", "by_test") is True
        assert (
            change_held_status(conn, order.po_number, "approved", "by_test") is False
        )  # already approved


def test_only_held_orders_can_change(conn):
    order = load("good.850")
    save_order(conn, order)  # status 'received'
    if order.po_number:
        assert change_held_status(conn, order.po_number, "approved", "by_test") is False


def test_upgrade_keeps_existing_orders():
    conn = sqlite3.connect(":memory:")

    # A database as it was at version 1, holding one order
    conn.executescript(MIGRATIONS[0])
    conn.execute("pragma user_version = 1")
    order = load("good.850")
    conn.execute(
        "insert into order_header (guid, po_number) values (?, ?)",
        (order.guid, order.po_number),
    )
    conn.commit()

    init_db(conn)

    assert conn.execute("pragma user_version").fetchone()[0] == len(MIGRATIONS)
    row = conn.execute(
        "select po_number, status, approved_by from order_header where guid = ?",
        (order.guid,),
    ).fetchone()
    assert row == (order.po_number, "received", None)
    conn.close()


def test_init_db_twice_changes_nothing(conn):
    init_db(conn)
    assert conn.execute("pragma user_version").fetchone()[0] == len(MIGRATIONS)
