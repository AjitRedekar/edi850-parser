import sqlite3
import sys
from contextlib import closing

from db import change_held_status

if __name__ == "__main__":
    if len(sys.argv) != 3:
        print(f"Usage: python {sys.argv[0]} <po_number> <by_user>")
        raise SystemExit(1)

    po_number = sys.argv[1]
    by_user = sys.argv[2]
    with closing(sqlite3.connect("orders.db")) as conn:
        if change_held_status(conn, po_number, "rejected", by_user):
            print(f"PO {po_number} rejected; it will be posted on the next run.")
            raise SystemExit(0)

    print(f"PO {po_number} is not held; nothing rejected.")
    raise SystemExit(1)
