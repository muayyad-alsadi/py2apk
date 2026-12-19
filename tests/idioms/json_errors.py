import json
from json import JSONDecodeError
def check(text: str):
    try:
        print(json.loads(text))
    except json.JSONDecodeError as e:
        print(e, e.msg, e.pos, e.lineno, e.colno)
def main(args: list[str]) -> None:
    for text in ["", "{", "[1", "[1 2]", '{"a" 1}', '"abc', "nul", "1 2", "{1:2}", "\n\n  x", "-", '"\\x"', "01"]:
        check(text)
    try:
        json.loads("x")
    except ValueError as e:
        print("value error", e)
