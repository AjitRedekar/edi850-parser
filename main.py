# standard library imports
import sys
import json
import os
import sqlite3
from dataclasses import asdict
from dotenv import load_dotenv
from contextlib import closing

load_dotenv()  # Load environment variables from .env file

# custom imports
from edi850 import parse_850

from validate import validate_order
from pipeline import process_order
from llm import summarize_order, review_order


def print_po_lines(po_lines):
    """Print PO1 details as an aligned table."""

    print(f"{'Line':>4} {'Qty':>5} {'UOM':<4} {'Price':>8} {'Cost':>10}")

    for line in po_lines:
        print(
            f"{line.line_no:>4} {line.qty:>5} {line.uom:<4} "
            f"{line.price:>8.2f} {line.extended_value() :>10.2f}"
        )  # total price


def print_problems(problems):
    """Prints problems detected during validation."""
    if len(problems) > 0:
        print("problem/s detected as below:")
        for problem in problems:
            print(problem)


if __name__ == "__main__":
    try:
        pi_input_file = sys.argv[1]
        pi_output_file = sys.argv[2] if len(sys.argv) > 2 else "order.json"

    except IndexError:
        print(
            f"Missing input 850 file path as parameter. Usage: {sys.argv[0]} <path_to_850_file>"
        )
        raise SystemExit(1)  # Exit the program if no file path is provided

    url = os.environ.get(
        "ORDER_API_URL", "https://httpbin.org/post"
    )  # Default to httpbin for testing
    api_key = os.environ.get("ORDER_API_KEY")  # None if not found.
    if not api_key:
        print("Missing ORDER_API_KEY in environment variables.")
        raise SystemExit(1)  # Exit the program if the API key is not found

    try:
        order = parse_850(pi_input_file)
    except OSError as e:
        print(f"File Access Error: {e}")
        raise SystemExit(1)  # Exit the program if the file is not found

    if order is None:
        print(f"File {pi_input_file} is not a valid 850 EDI file.")
        raise SystemExit(1)  # Exit the program if the file is not a valid 850 EDI file

    print(
        f"Total lines processed: {len(order.lines)} for PO number: {order.po_number} under guid: {order.guid}"
    )
    print_po_lines(order.lines)

    with open(pi_output_file, "w") as out:
        json.dump(asdict(order), out, indent=2, default=str)

    problems = validate_order(order)
    print_problems(problems)
    if len(problems) > 0:
        print("order not posted due to problems detected.")
        raise SystemExit(2)  # exit the program if validation failed

    if os.environ.get("ANTHROPIC_API_KEY"):
        # summary = summarize_order(order)
        # if summary:
        #     print(summary)

        review = review_order(order)
        if review:
            print(review.summary)
            for finding in review.findings:
                print(
                    f"Severity: {finding.severity}, Finding#: {finding.finding_no}, Message: {finding.message}"
                )

    else:
        print("ANTHROPIC_API_KEY not set; skipping summary.")

    with closing(sqlite3.connect("orders.db")) as conn:
        exit_code = process_order(conn, order, url, api_key)
    raise SystemExit(exit_code)
