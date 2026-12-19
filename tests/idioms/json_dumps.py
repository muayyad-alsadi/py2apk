import json
def main(args: list[str]) -> None:
    print(json.dumps({"a": 1, "b": [1, 2.5, None, True], "c": "q\"\n\u00e9\\"}))
    print(json.dumps([1, 2, 3]))
    print(json.dumps({"a": 1, "b": [1, 2], "e": []}, indent=2))
    print(json.dumps("hi"), json.dumps(3), json.dumps(1.5), json.dumps(False), json.dumps(None))
    print(json.dumps(json.loads("[1e100, 1e-7, 0.1, 100000000000000000000.0]")))
