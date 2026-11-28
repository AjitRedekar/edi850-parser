import sqlite3
import json

from datetime import date
from decimal import Decimal

from models import Address, Order, OrderLine
from api_post import post_order

SCHEMA = """
create table if not exists order_header (
    guid text primary key,
    po_number text unique not null,
    po_date text,
    ship_name text,
    ship_address text,
    ship_city text,
    ship_state text,
    ship_zip text,
    declared_line_count integer,
    status text  not null default 'received'
    check (status in ('received', 'posted', 'failed'))
);
create table if not exists order_line (
    guid text not null references order_header
    , line_no integer not null
    , qty integer not null
    , uom text
    , price text not null
    , item text
    , description text
    , primary key (guid, line_no)
);
"""


def init_db(conn: sqlite3.Connection) -> None:
    """Create the tables if they don't exist yet."""
    conn.executescript(SCHEMA)


def save_order(conn: sqlite3.Connection, order: Order) -> None:
    """Save the order header and its lines as one transaction."""
    with conn:
        conn.execute(
            "INSERT INTO order_header "
            "(guid, po_number, po_date, "
            "ship_name, ship_address, ship_city, ship_state, ship_zip, "
            "declared_line_count, status) "
            "VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?,?)",
            (
                order.guid,
                order.po_number,
                order.po_date.isoformat() if order.po_date else None,
                order.ship_to.name,
                order.ship_to.address,
                order.ship_to.city,
                order.ship_to.state,
                order.ship_to.zip,
                order.declared_line_count,
                "received",
            ),
        )
        for line in order.lines:
            conn.execute(
                "insert into order_line (guid, line_no, qty, uom, price, item, description)"
                "values (?,?,?,?,?,?,?)",
                (
                    order.guid,
                    line.line_no,
                    line.qty,
                    line.uom,
                    str(line.price),
                    line.item,
                    line.description,
                ),
            )


def load_order(conn: sqlite3.Connection, guid: str) -> Order | None:

    conn.row_factory = sqlite3.Row

    header = conn.execute(
        "select * from order_header where guid =?", (guid,)
    ).fetchone()

    if header is None:
        return None

    order = Order(
        guid=header["guid"],
        po_number=header["po_number"],
        po_date=(date.fromisoformat(header["po_date"]) if header["po_date"] else None),
        ship_to=Address(
            name=header["ship_name"],
            address=header["ship_address"],
            city=header["ship_city"],
            state=header["ship_state"],
            zip=header["ship_zip"],
        ),
        declared_line_count=header["declared_line_count"],
    )

    for row in conn.execute(
        "select * from order_line where guid =? order by line_no", (guid,)
    ):
        order.lines.append(
            OrderLine(
                line_no=row["line_no"],
                qty=row["qty"],
                uom=row["uom"],
                price=Decimal(row["price"]),
                item=row["item"],
                description=row["description"],
            )
        )
    return order


def order_summary(conn: sqlite3.Connection) -> list[tuple[str, str, int]]:
    conn.row_factory = sqlite3.Row
    po_summary = []
    for row in conn.execute(
        "select h.guid, h.po_number, count(l.line_no) as line_count "
        "from order_header h "
        "left outer join order_line l on h.guid = l.guid "
        "group by h.guid "
        "order by po_number "
    ):
        po_summary.append(
            (
                row["guid"],
                row["po_number"],
                row["line_count"],
            )
        )

    return po_summary


def update_status(conn: sqlite3.Connection, guid: str, status: str) -> bool:
    """Set the order's status; return False if no order has that guid."""
    with conn:
        cursor = conn.execute(
            "update order_header set status = ? where guid = ?",
            (status, guid),
        )
    return cursor.rowcount == 1


def process_order(conn, order, url, api_key) -> int:
    """Save, post and record status; return an exit code (0 = success)."""

    init_db(conn)
    conn.row_factory = sqlite3.Row
    row = conn.execute(
        "select guid, status from order_header where po_number = ?",
        (order.po_number,),
    ).fetchone()

    if row is None:
        save_order(conn, order)  # new order, status 'received'
        guid = order.guid
    elif row["status"] == "received":
        guid = row["guid"]  # earlier post failed: retry it
    else:
        print("PO already posted")  # status 'posted': genuine duplicate
        raise SystemExit(3)

    payload = json.loads(json.dumps(asdict(order), default=str))

    if post_order(url, api_key, payload):
        # Post the order to the API endpoint
        if not update_status(conn, guid, "posted"):
            print(f"Warning: posted, but could not update status for {guid}")
        print("Order posted successfully.")
    else:
        raise SystemExit(1)  # Exit the program if the order post fails
