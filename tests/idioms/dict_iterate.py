def main(args: list[str]) -> None:
    d = {"a": 1, "b": 2}
    for k in d:
        print(k)
    for k, v in d.items():
        print(k, v + 1)
    for v in d.values():
        print(v)
    print(len(d), d["a"] + 1, "a" in d)
    d["c"] = 3
    print(d.get("c"), d.get("z", 0))
