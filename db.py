import sqlite3
from contextlib import closing

from datetime import date
from decimal import Decimal


from models import Address, Order, OrderLine, Finding

MIGRATIONS = [
    # version 1: initial schema
    """
    create table if not exists order_header (
        guid text primary key,
        po_number text unique not null,
        po_date text,
        ship_name text,
        ship_address text,
        ship_city text,
        ship_state text,
        ship_zip text,
        declared_line_count integer
        
        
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
    create table if not exists review_finding (
        guid text not null references order_header
        , line_no integer
        , severity text not null check (severity in ('low', 'medium', 'high'))
        , message text not null
    );
    """,
    # version 2: add status column to order_header
    """
    alter table order_header add column status text not null default 'received'
    check (status in ('received', 'posted', 'failed', 'held', 'approved', 'rejected'));
    """,
    # version 3: add approved_by and approved_at columns to order_header
    """
    alter table order_header add column approved_by text;
    alter table order_header add column approved_at text;
    """,
    # version 4: faster lookups of held orders
    """
    create index if not exists idx_order_status on order_header (status);
    """,
]


def init_db(conn: sqlite3.Connection) -> None:
    """Bring the database up to the latest schema version."""
    current = conn.execute("pragma user_version").fetchone()[0]
    for version, script in enumerate(MIGRATIONS[current:], start=current + 1):
        try:
            conn.executescript(
                f"begin;\n{script}\npragma user_version = {version};\ncommit;"
            )
        except sqlite3.Error:
            conn.rollback()
            raise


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


def change_held_status(
    conn: sqlite3.Connection, po_number: str, new_status: str, by_user: str
) -> bool:
    """Move a held order to 'approved' or 'rejected'; False if it isn't held."""
    with conn:
        cursor = conn.execute(
            "update order_header set status = ?, approved_by = ?, approved_at = datetime('now')"
            " where po_number = ? and status = 'held'",
            (new_status, by_user, po_number),
        )
    return cursor.rowcount == 1


def save_findings(conn: sqlite3.Connection, guid: str, findings: list[Finding]) -> None:
    """Save the findings from an order review."""
    with conn:
        conn.execute("delete from review_finding where guid = ?", (guid,))
        conn.executemany(
            "insert into review_finding (guid, line_no, severity, message) "
            "values (?, ?, ?, ?)",
            [
                (
                    guid,
                    f.line_no,
                    f.severity,
                    f.message,
                )
                for f in findings
            ],
        )


def approve_order(guid: str) -> bool:
    """Approve an order by updating its status to 'approved'."""
    with closing(sqlite3.connect("orders.db")) as conn:
        if load_status(conn, guid) == "held":
            return update_status(conn, guid, "approved")
        else:
            print("Order is not held; cannot approve.")
            return False


def reject_order(guid: str) -> bool:
    """Reject an order by updating its status to 'rejected'."""
    with closing(sqlite3.connect("orders.db")) as conn:
        if load_status(conn, guid) == "held":
            return update_status(conn, guid, "rejected")
        else:
            print("Order is not held; cannot reject.")
            return False
