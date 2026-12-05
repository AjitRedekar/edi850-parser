from anthropic import Anthropic
from dataclasses import asdict

import json

from models import Order

client = Anthropic()  # read Anthropic api key


def summarize_order(order: Order) -> str | None:
    if order is None:
        print("No order to summarize.")
        return None

    content = (
        "Summarize the EDI 850 purchase order: who is ordering. what,"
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
