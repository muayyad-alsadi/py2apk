import json
def load(text: str) -> dict:
    return json.loads(text)
def main(args: list[str]) -> None:
    data = load('{"current": {"t": 21.5, "n": 3, "name": "x"}, "days": [1, 2]}')
    current: dict = data["current"]
    t: float = current["t"]
    n: int = data["current"]["n"]
    name: str = current["name"]
    print(t, n, name, len(data["days"]), data["days"][1])
    print(json.dumps({"a": 1, "b": "c"}))
