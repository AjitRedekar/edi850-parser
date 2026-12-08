from anthropic import Anthropic
from dotenv import load_dotenv
from dataclasses import asdict
import json

from edi850 import parse_850
from llm import review_order

load_dotenv()  # load Anthropic api key into the environment
client = Anthropic()  # read Anthropic api key


def summarize_order(token_limit: int, content: str, system: str):
    message = client.messages.create(
        model="claude-haiku-5-5",
        max_tokens=token_limit,
        messages=[
            {
                "role": "user",
                "content": content,
            }
        ],
        system=system,
    )

    return message


# practice#1
# conetent = "Explain an EDI 850 purchase order in two sentences."
# system = "You are an EDI analyst. Answer in plain English for a warehouse supervisor."
# token_limit = 300
# message = summarize_order(token_limit, conetent, system)


# practice#2
def practice2():
    token_limit = 2000
    order = parse_850("tests/data/sample.850")
    content = (
        "Summarize the EDI 850 purchase order: who is ordering. what,"
        " how much and anything unusual.\n\n"
        f"<order>\n{json. dumps(asdict(order), default=str)} \n</order> "
    )
    system = (
        "You are an EDI analyst. Answer in plain English for a warehouse supervisor."
    )
    # print(content)

    message = summarize_order(token_limit, content, system)

    if message.stop_reason == "max_tokens":
        print("Warning: response was cut off by max_tokens")

    for block in message.content:
        if block.type == "text":
            print(block.text)

    print(message.stop_reason, message.usage)  # input and outpuc tokens


def practice3():
    for i in range(1, 3):
        print(f"attempt: {i}")
        order = parse_850("tests/data/good.850")
        if order:
            review = review_order(order)
            if review is not None:
                print(review.summary)
                for finding in review.findings:
                    print(
                        f"Line {finding.line_no}: {finding.severity} - {finding.message}"
                    )


def practice4():
    order = parse_850("tests/data/good_hp.850")
    if order:
        review = review_order(order)
        if review is not None:
            print(review.summary)
            for finding in review.findings:
                print(
                    f"Severity: {finding.severity}, Finding#: {finding.line_no}, Message: {finding.message}"
                )


practice4()
