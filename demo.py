"""Run the portfolio demo step by step, pausing so you can talk over each step.

Usage (from the project folder, with your .env in place):
    python demo.py

The demo starts from an empty orders.db. If you want to keep your current
orders.db, rename it first; the script asks before deleting it.
"""

import os
import subprocess
import sys
from pathlib import Path

DB = Path("orders.db")
HELD_PO = "4500123462"


def banner(text: str) -> None:
    print("\n" + "=" * 70)
    print(f"  {text}")
    print("=" * 70)


def pause() -> None:
    input("\n[Enter for next step] ")


def run(args: list[str], env: dict | None = None) -> int:
    print(f"\n$ python {' '.join(args)}\n", flush=True)
    result = subprocess.run([sys.executable, *args], env=env)
    print(f"\n(exit code {result.returncode})")
    return result.returncode


def reset_db() -> None:
    if DB.exists():
        DB.unlink()


def main() -> None:
    if DB.exists():
        answer = input(f"{DB} exists and will be deleted for the demo. Continue? [y/N] ")
        if answer.strip().lower() != "y":
            raise SystemExit("Demo cancelled.")
    reset_db()

    banner("1. The test suite: parser, rules, database, API and LLM, all offline")
    subprocess.run([sys.executable, "-m", "pytest", "-q"])
    pause()

    banner("2. A clean order: rules pass, the AI review finds nothing, order is posted")
    run(["main.py", "tests/data/good.850"])
    pause()

    banner("3. Same order with one price 100x too high: valid for every rule")
    reset_db()
    run(["main.py", "tests/data/good_hp.850"])
    pause()

    banner("4. A person approves the held order")
    run(["approve.py", HELD_PO, "ajit"])
    pause()

    banner("5. Next run posts the approved order, without a second AI review")
    run(["main.py", "tests/data/good_hp.850"])
    pause()

    banner("6. AI unavailable (no API key): the order is processed on rules alone")
    reset_db()
    no_ai = dict(os.environ, ANTHROPIC_API_KEY="")
    run(["main.py", "tests/data/good.850"], env=no_ai)

    reset_db()
    banner("Demo finished")


if __name__ == "__main__":
    main()
