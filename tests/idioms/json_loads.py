import json
def main(args: list[str]) -> None:
    data = json.loads('{"a": [1, 2.5, -3e2, true, null, "x\\u00e9\\n"], "b": {"c": "d"}, "big": 12345678901, "e": [], "f": {}}')
    print(data)
    print(data["b"]["c"], data["a"][0], len(data["a"]))
    print(data.get("zz"), "b" in data, "q" in data)
    for key in data:
        print(key)
    temp: float = data["a"][1]
    print(temp + 1)
    name: str = data["b"]["c"]
    print(name.upper())
    for x in data["a"]:
        print(x)
