import sqlite3
from db import init_db, update_status, load_status
from models import Order


def reject_order(conn: sqlite3.Connection, order: Order) -> bool:
    """Reject an order by updating its status to 'rejected'."""
    init_db(conn)
    if load_status(conn, order.guid) == "held":
        return update_status(conn, order.guid, "rejected")
    else:
        print("Order is not held; cannot reject.")
        return False
