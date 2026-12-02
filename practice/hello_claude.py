from anthropic import Anthropic
from dotenv import load_dotenv
from dataclasses import asdict
import json

from edi850 import parse_850

load_dotenv()  # load Anthropic api key into the environment
client = Anthropic()  # read Anthropic api key


def processContent(piRole: str, piContent: str, piSystem: str):
    message = client.messages.create(
        model="claude-haiku-5-5",
        max_tokens=300,
        messages=[
            {
                "role": piRole,
                "content": piContent,
            }  # type: ignore
        ],
        system=piSystem,
    )

    return message


# practice#1
# role = "user"
# conetent = "Explain an EDI 850 purchase order in two sentences."
# system = "You are an EDI analyst. Answer in plain English for a warehouse supervisor."
# message = processContent(role, conetent, system)

# practice#2
role = "user"
order = parse_850("tests/data/sample.850")
content = f"Summarize the EDI 850 purchase order. who is ordering? what, how much and anythin unusual. JSON string: {json.dumps(asdict(order), default=str)}"
system = "You are an EDI analyst. Answer in plain English for a warehouse supervisor."
# print(content)

message = processContent(role, content, system)
for block in message.content:
    if block.type == "text":
        print(block.text)

print(message.usage)  # input and outpuc tokens
