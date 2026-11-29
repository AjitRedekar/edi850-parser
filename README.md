# EDI 850 Order Pipeline

A Python pipeline that reads X12 EDI 850 purchase orders, validates them, stores them in SQLite and posts them to a REST API. A failed post can be safely re-run without creating a duplicate.

```text
850 file ──► parse ──► validate ──► save (SQLite) ──► post (REST API) ──► mark as posted
              │           │              │                 │
         bad segments  problems     duplicate PO       failure leaves
         skipped with  reported,    rejected           status 'received'
         a message     not posted                      so a re-run retries
```

## Features

- **Map-driven parsing.** Segment positions live in a mapping table (`edi_maps.py`), so a new field is one map entry, not new code. Item numbers are found by their qualifier (`VP`), not by a fixed position.
- **Tolerant of messy data.** A bad or truncated PO1 drops that line with a message instead of producing a wrong line. Short segments, a PID before any PO1, and bill-to (BT) addresses are all handled without overwriting the ship-to.
- **Validation before posting.** Quantity or price of zero or less, missing ship-to name or city, and a CTT line count that doesn't match the lines kept. The CTT check means a dropped line is always reported.
- **Exact money handling.** Prices use `Decimal`, never floating point, both in memory and in the database.
- **Retry-safe storage.** Each order is saved with a status. If the post fails, the order stays `received` and the next run retries it using the same GUID; a posted PO is never sent twice.
- **No secrets in code.** The API URL and key come from environment variables, loaded from a git-ignored `.env` file.
- **Tested.** 30 pytest tests, including fake API servers and in-memory databases, so the suite runs offline in under a second.

## Quick start

Requires Python 3.10 or later.

```bash
python -m venv .venv
source .venv/Scripts/activate        # Git Bash on Windows; use .venv\Scripts\activate in PowerShell
pip install -r requirements.txt

cp .env.example .env                 # then put your API key in .env
python main.py tests/data/good.850
```

## Configuration

Settings are read from environment variables. Copy `.env.example` to `.env` and fill in the values. `.env` is listed in `.gitignore` and must never be committed.

| Variable | Required | Default | Purpose |
| --- | --- | --- | --- |
| `ORDER_API_URL` | No | `https://httpbin.org/post` | Endpoint the order is posted to |
| `ORDER_API_KEY` | Yes | none | Sent as `Authorization: Bearer <key>` |

## Usage

```bash
python main.py <path_to_850_file> [output_json_file]
```

The second argument is optional and defaults to `order.json`. Orders are stored in `orders.db` in the current folder.

### Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Order posted (or a previously failed post retried successfully) |
| 1 | File, configuration or API error; a failed post can be retried by running again |
| 2 | Validation problems found; order not saved or posted |
| 3 | This PO has already been posted |

### Sample output

```text
Total lines processed: 3 for PO number: 4500123462 under guid: GU_e5f7dd21-b6ef-46af-9b27-3fe98c6d97f0
Line   Qty UOM     Price       Cost
   1    54 EA     102.50    5535.00
   2    20 CA     408.00    8160.00
   3     5 EA      70.25     351.25
Order posted successfully.
```

`order.json` (shortened):

```json
{
  "po_number": "4500123462",
  "po_date": "2026-10-15",
  "ship_to": {
    "name": "ACME RETAIL DC 7",
    "address": "1200 INDUSTRIAL PKWY",
    "city": "COLUMBUS",
    "state": "OH",
    "zip": "43215"
  },
  "lines": [
    {
      "line_no": 1,
      "qty": 54,
      "uom": "EA",
      "price": "102.50",
      "item": "WC-1001",
      "description": "BLUE WIDGET 10MM"
    }
  ],
  "guid": "GU_e5f7dd21-b6ef-46af-9b27-3fe98c6d97f0",
  "declared_line_count": 3
}
```

Prices are written as strings (`"102.50"`) so no precision is lost between systems.

A file that fails validation stops before anything is saved:

```text
problem/s detected as below:
Line 3: quantity is 0
order not posted due to problems detected.
```

## Project structure

```text
edi850-parser/
├── main.py          # command line: arguments, configuration, printing, exit codes
├── pipeline.py      # process_order: save, post and record status
├── edi850.py        # parse_850 and the segment-mapping functions
├── edi_maps.py      # header and detail mapping tables
├── models.py        # dataclasses: Order, Address, OrderLine
├── validate.py      # validate_order: business rules
├── db.py            # SQLite: init_db, save_order, load_order, update_status, order_summary
├── api_post.py      # post_order: REST call with error handling
├── requirements.txt
├── .env.example
└── tests/
    ├── fakes.py         # fake HTTP responses shared by the tests
    ├── test_parser.py
    ├── test_validate.py
    ├── test_db.py
    ├── test_api.py
    ├── test_pipeline.py
    └── data/            # sample 850 files, including deliberately broken ones
```

## Database

Two tables: `order_header` (one row per order, with `status`) and `order_line` (one row per line, keyed by the header's `guid`).

- `guid` is the primary key; `po_number` is unique, so a resent PO is detected.
- `status` is `received`, `posted` or `failed`. It is set to `posted` only after the API accepts the order.
- Header and lines are saved in one transaction, so a header is never stored without its lines.

## Running the tests

```bash
python -m pytest -v
```

The tests never call a real API or touch `orders.db`: API calls are replaced with fakes using pytest's `monkeypatch`, and databases are created in memory.

`tests/data/` holds one file per edge case:

| File | What it checks |
| --- | --- |
| `good.850` | A clean order that passes validation |
| `sample.850` | A line with quantity 0 (caught by validation) |
| `bad.850`, `bad_price.850` | Non-numeric quantity or price: line dropped, CTT mismatch reported |
| `short_po1.850`, `short_n4.850` | Truncated segments |
| `early_pid.850`, `no_pid.850` | PID before any PO1; PO1 without a PID |
| `bill_to.850`, `empty_n1.850` | Bill-to party after ship-to; empty N1 |
| `not_850.850` | A different transaction set (810) |

## Known limitations

- One ST/SE transaction per file.
- Ship-to (`N1*ST`) is the only party stored; other parties are read but ignored.
- X12 004010 with `*` element and `~` segment delimiters, one segment per line.
- PO numbers are unique across all senders; a production version would make the key the sender ID plus the PO number.
- Schema changes need a fresh `orders.db`; database migrations are not implemented yet.

## Next steps

- Use an LLM to explain each order in plain English and flag unusual values.
- Support multiple transactions per file and other parties (bill-to, ship-from).
