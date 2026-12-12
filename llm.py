import os
import anthropic
import json
from dataclasses import asdict


from models import Order, OrderReview

client = anthropic.Anthropic()  # read Anthropic api key


SYSTEM_PROMPT = """You review EDI 850 purchase orders for a warehouse.

Report anything a supervisor should check before the order is picked:
- quantities or prices that look wrong compared with the other lines
- units of measure that don't fit the item description
- missing or inconsistent information

Do not report things that are normal for a purchase order.
If nothing looks unusual, return an empty findings list."""


def summarize_order(order: Order) -> str | None:

    content = (
        "Summarize the EDI 850 purchase order: who is ordering, what,"
        " how much and anything unusual.\n\n"
        f"<order>\n{json.dumps(asdict(order), indent=2, default=str)} \n</order> "
    )
    try:
        message = client.messages.create(
            model="claude-haiku-5-5",
            max_tokens=2000,
            messages=[
                {
                    "role": "user",
                    "content": content,
                }
            ],
            system="You are an EDI analyst. Answer in plain English for a warehouse supervisor.",
        )
    except anthropic.APIError as e:
        print(f"Summary unavailable: {e}")
        return None

    if message.stop_reason == "max_tokens":
        print("Warning: response was cut off by max_tokens")

    text = "".join(block.text for block in message.content if block.type == "text")
    return text or None


def review_order(order: Order) -> OrderReview | None:
    if not os.environ.get("ANTHROPIC_API_KEY"):
        print("ANTHROPIC_API_KEY not set; skipping order review.")
        return None
    content = (
        "Review this EDI 850 purchase order.\n\n"
        f"<order>\n{json.dumps(asdict(order), indent=2, default=str)} \n</order> "
    )
    try:
        response = client.messages.parse(
            model="claude-haiku-5-5",
            max_tokens=2000,
            system=SYSTEM_PROMPT,
            messages=[{"role": "user", "content": content}],
            output_format=OrderReview,
        )
    except anthropic.APIError as e:
        print(f"Order review unavailable: {e}")
        return None

    if response.stop_reason == "max_tokens":
        print("Warning: response was cut off by max_tokens")

    if response.parsed_output is None:
        print("Order review unavailable: no structured result returned")

    return response.parsed_output  # an OrderReview object, not text
