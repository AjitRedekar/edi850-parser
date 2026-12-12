# EDI 850 Order Pipeline with AI Review

[![Watch the 2-minute demo](https://img.youtube.com/vi/ziudlScV0ek/hqdefault.jpg)](https://youtu.be/ziudlScV0ek)

▶ **[Watch the 2-minute demo](https://youtu.be/ziudlScV0ek)**: an AI review catches a price error that no business rule can, and holds the order for approval.

A Python pipeline that reads X12 EDI 850 purchase orders, validates them with business rules, has an LLM (Claude) review them for anything unusual, stores them in SQLite and posts them to a REST API. Orders the model flags as high risk are held until a person approves or rejects them.

```text
850 file ─► parse ─► validate ─► save ─► AI review ─┬─► post ─► mark 'posted'
                        │                           │
                  rule failure:               high finding:
                  rejected (exit 2)           'held' (exit 4)
                                                    │
                                    person runs approve.py ─► posted on next run
                                    person runs reject.py  ─► never posted
```

## How decisions are made

| Source | Example | Action |
| --- | --- | --- |
| Business rules | Quantity of 0, CTT line count mismatch | **Rejected** automatically; not saved or posted |
| AI finding, severity `high` | A price 100× higher than the other lines | **Held** for a person to approve or reject |
| AI finding, `low` or `medium` | Minor inconsistency | **Posted**; the finding is stored for reference |
| AI review unavailable | No API key, API outage | **Posted**; the rules have already passed |

The model never decides on its own. Rules handle what can be checked exactly; the model flags what is hard to write a rule for, and a person makes the final call on anything it flags as high risk. The pipeline keeps working when the AI service is down.

## Features

- **Map-driven parsing.** Segment positions live in a mapping table (`edi_maps.py`), so a new field is one map entry, not new code. Item numbers are found by their qualifier (`VP`), not by a fixed position.
- **Tolerant of messy data.** A bad or truncated PO1 drops that line with a message instead of producing a wrong line. Short segments, a PID before any PO1, and bill-to (BT) addresses are handled without overwriting the ship-to.
- **Rule-based validation.** Quantity or price of zero or less, missing ship-to name or city, and a CTT line count that doesn't match the lines kept, so a dropped line is always reported.
- **AI review with structured output.** Claude returns its findings as typed objects (Pydantic models: line number, severity, message), not free text, so the pipeline can act on them.
- **Human in the loop.** High-severity findings hold the order; `approve.py` and `reject.py` record who decided and when.
- **Exact money handling.** Prices use `Decimal`, never floating point, in memory and in the database. Totals are calculated in code, never taken from the model.
- **Retry-safe storage.** Each order has a status. A failed post leaves it `received` and the next run retries with the same GUID; a posted PO is never sent twice.
- **Schema migrations.** The database records its schema version (`PRAGMA user_version`) and upgrades itself without losing data.
- **No secrets in code.** API URLs and keys come from environment variables, loaded from a git-ignored `.env` file.
- **Tested offline.** The pytest suite fakes the REST API and the LLM and uses in-memory databases, so it runs in about a second, costs nothing and needs no network.

## Quick start

Requires Python 3.10 or later.

```bash
python -m venv .venv
source .venv/Scripts/activate        # Git Bash on Windows; use .venv\Scripts\activate in PowerShell
pip install -r requirements.txt

cp .env.example .env                 # then fill in your keys
python main.py tests/data/good.850
```

## Configuration

Settings are read from environment variables. Copy `.env.example` to `.env` and fill in the values. `.env` is listed in `.gitignore` and must never be committed.

| Variable | Required | Default | Purpose |
| --- | --- | --- | --- |
| `ORDER_API_URL` | No | `https://httpbin.org/post` | Endpoint the order is posted to |
| `ORDER_API_KEY` | Yes | none | Sent as `Authorization: Bearer <key>` |
| `ANTHROPIC_API_KEY` | No | none | Enables the AI summary and review; without it, orders are processed on rules alone |

## Usage

### Process an order

```bash
python main.py <path_to_850_file> [output_json_file]
```

The second argument is optional and defaults to `order.json`. Orders are stored in `orders.db` in the current folder.

### Decide on a held order

```bash
python approve.py <po_number> <your_name>
python reject.py  <po_number> <your_name>
```

Only an order with status `held` can be approved or rejected. An approved order is posted the next time `main.py` runs for it, without being reviewed again.

### Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Order posted (or a held order, once approved, posted on a later run) |
| 1 | File, configuration or API error; a failed post can be retried by running again |
| 2 | Validation problems found; order not saved or posted |
| 3 | This PO has already been posted |
| 4 | Order held for review: high-severity AI finding, or still awaiting a decision |
| 5 | Order was rejected and will not be posted |

### Order lifecycle

| From | Event | To |
| --- | --- | --- |
| (new) | Rules pass, no high finding, post succeeds | `posted` |
| (new) | Rules pass, post fails | `received` |
| (new) | Rules pass, high AI finding | `held` |
| `received` | Rerun | `posted` |
| `held` | `approve.py` | `approved` |
| `held` | `reject.py` | `rejected` (final) |
| `approved` | Rerun: no review, post | `posted` |
| `posted` | Rerun | no change (exit 3) |

### Sample: an order held for review

`tests/data/good_hp.850` is a clean order with one price changed from 408.00 to 40800.00. That price passes every rule, because it is positive and well formed. The AI review catches it:

```text
Order held for review:
  [high] line 2: Line 2 (WC-2040, WIDGET MOUNTING KIT) is priced at 40800.00 per CA
         for 20 CA, a total of 816,000.00. Lines 1 and 3 are about 70 to 103 per EA.
         Confirm the unit price and UOM, since a missing decimal or wrong unit could
         explain it.
```

For the unchanged `good.850`, the review reports no findings and the order is posted.

## Project structure

```text
edi850-parser/
├── main.py          # command line: arguments, configuration, printing, exit codes
├── pipeline.py      # process_order: save, review, hold or post, record status
├── llm.py           # summarize_order and review_order (Claude API)
├── edi850.py        # parse_850 and the segment-mapping functions
├── edi_maps.py      # header and detail mapping tables
├── models.py        # Order, Address, OrderLine (dataclasses); Finding, OrderReview (Pydantic)
├── validate.py      # validate_order: business rules
├── db.py            # SQLite: migrations, save/load, status changes, findings
├── api_post.py      # post_order: REST call with error handling
├── approve.py       # approve a held order
├── reject.py        # reject a held order
├── requirements.txt
├── .env.example
└── tests/
    ├── fakes.py         # fake HTTP responses shared by the tests
    ├── test_parser.py
    ├── test_validate.py
    ├── test_db.py
    ├── test_api.py
    ├── test_llm.py
    ├── test_pipeline.py
    └── data/            # sample 850 files, including deliberately broken ones
```

## Database

| Table | Contents |
| --- | --- |
| `order_header` | One row per order: PO details, ship-to, `status`, and who decided on it and when (`approved_by`, `approved_at`) |
| `order_line` | One row per line, keyed by the header's `guid` and `line_no` |
| `review_finding` | The AI review's findings for each order: line number (empty for the whole order), severity, message |

- `guid` is the primary key; `po_number` is unique, so a resent PO is detected.
- Header and lines are saved in one transaction, so a header is never stored without its lines.
- Status changes on held orders are a single conditional `UPDATE`, so only a `held` order can be approved or rejected.
- Schema changes are applied as numbered migrations; each runs in its own transaction with the version number.

## AI usage

- Model: `claude-haiku-5-5`, the smallest and cheapest current Claude model, which is sufficient for this review.
- `review_order` uses structured outputs: the response is constrained to the `OrderReview` schema and returned as a Python object.
- Every API error, and a missing API key, makes the review return nothing instead of stopping the pipeline.
- The model's output varies between runs. Tests therefore never check what the model says, only how the code handles each kind of answer: findings, no findings, a cut-off response, or an error.

## Running the tests

```bash
python -m pytest -v
```

The tests never call a real API or touch `orders.db`: the REST API and the LLM are replaced with fakes using pytest's `monkeypatch`, and databases are created in memory.

`tests/data/` holds one file per case:

| File | What it checks |
| --- | --- |
| `good.850` | A clean order that passes validation |
| `good_hp.850` | A clean order with one price 100× too high: passes rules, flagged by the AI review |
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
- PO numbers are unique across all senders; a production version would key on sender ID plus PO number.
- A corrected resend of a held PO is treated as the same order; a production version would compare content and review the new version.
- The AI review's quality has been checked by hand on sample files, not yet measured with a formal evaluation set.
