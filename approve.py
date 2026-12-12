import sqlite3
from db import init_db, update_status, load_status
from models import Order


def approve_order(conn: sqlite3.Connection, order: Order) -> bool:
    """Approve an order by updating its status to 'approved'."""
    init_db(conn)
    if load_status(conn, order.guid) == "held":
        return update_status(conn, order.guid, "approved")
    else:
        print("Order is not held; cannot approve.")
        return False
