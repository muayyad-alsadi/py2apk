import json
def main(args: list[str]) -> None:
    data = json.loads('{"s": "a,b", "l": [3, 1], "d": {"k": 5, "z": 1.5}, "n": null, "names": ["x", "y"]}')
    print(data["s"].upper(), data["s"].split(","), data["s"] + "!")
    for k, v in data["d"].items():
        print(k, v)
    data["l"].append(4)
    data["new"] = 7
    print(data["l"], data["new"], data.get("no", 3), data.get("names"))
    n: int = data["d"]["k"]
    z: float = data["d"]["z"]
    names: list[str] = data["names"]
    rec: dict[str, float] = data["d"]
    print(n + 1, z * 2, names[0], ",".join(names), rec["z"])
    if data["n"] is None:
        print("none")
    if data["l"]:
        print("full")
    if data["d"]["k"] == 5 and data["d"]["k"] > 4:
        print("five")
    total = data["d"]["k"] + data["d"]["z"]
    print(total, int(data["d"]["z"]), float(data["d"]["k"]), str(data["d"]["k"]), round(data["d"]["z"], 1))
    print([x * 2 for x in data["l"]], max(data["l"]), sorted(names), f"{data['d']['z']:.2f} {data['s']}")
