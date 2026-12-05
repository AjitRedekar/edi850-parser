from anthropic import Anthropic
from dotenv import load_dotenv
from dataclasses import asdict
import json

from edi850 import parse_850

load_dotenv()  # load Anthropic api key into the environment
client = Anthropic()  # read Anthropic api key


def summarize_order(content: str) -> str:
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

    if message.stop_reason == "max_tokens":
        print("Warning: response was cut off by max_tokens")

    return_message = "<summary>\n"
    for block in message.content:
        if block.type == "text":
            return_message += block.text
            return_message += "\n"
    return_message += "</summary>"

    return_message += (
        f"\n\n<usage_info>{message.usage} </usage_info>"  # input and output tokens
    )

    return return_message
