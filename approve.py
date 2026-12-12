import sys
from db import approve_order

if __name__ == "__main__":
    try:
        guid = sys.argv[1]
    except IndexError:
        print(f"Missing order guid as parameter. Usage: {sys.argv[0]} <order_guid>")
        raise SystemExit(1)  # Exit the program if no guid is provided

    approve_order(guid)
