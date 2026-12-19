def total(d: dict[str, int]) -> int:
    n = 0
    for k, v in d.items():
        n += v
    return n + d["a"]
def main(args: list[str]) -> None:
    print(total({"a": 1, "b": 2}))
