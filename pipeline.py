# pipeline.py
import json
import sqlite3
from dataclasses import asdict

from api_post import post_order
from db import init_db, save_order, update_status, save_findings
from models import Order, OrderReview
from llm import review_order


def process_order(
    conn: sqlite3.Connection, order: Order, url: str, api_key: str
) -> int:
    """Save, post and record status; return an exit code (0 = success)."""
    init_db(conn)
    conn.row_factory = sqlite3.Row
    row = conn.execute(
        "select guid, status from order_header where po_number = ?",
        (order.po_number,),
    ).fetchone()

    if row is None:
        save_order(conn, order)  # new order, status 'received'
        review = review_order(order)  # review from Anthropic llm
        if review is not None and review.findings:
            save_findings(conn, order.guid, review.findings)

            if any(f.severity == "high" for f in review.findings):
                update_status(conn, order.guid, "held")
                print("Order held for review:")
                for f in review.findings:
                    print(f"  [{f.severity}] line {f.line_no}: {f.message}")
                return 4  # exit code for held order due to high severity findings
    elif row["status"] in ("received", "approved"):
        order.guid = row["guid"]  # retry: reuse the stored guid
    elif row["status"] == "held":
        print("PO is held for review; approve or reject it first")
        return 4
    elif row["status"] == "rejected":
        print("PO was rejected; it will not be posted")
        return 5
    else:
        print("PO already posted")
        return 3

    payload = json.loads(json.dumps(asdict(order), default=str))
    if not post_order(url, api_key, payload):
        return 1

    if not update_status(conn, order.guid, "posted"):
        print(f"Warning: posted, but could not update status for {order.guid}")
    print("Order posted successfully.")
    return 0
