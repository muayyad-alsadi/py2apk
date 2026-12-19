def main(args: list[str]) -> None:
    xs: list[int] = []
    xs.append(1)
    ys = []
    ys.append("a")
    d: dict[str, int] = {}
    d["a"] = 1
    e = {}
    e["b"] = 2
    print(len(xs), ys[0], d["a"], e["b"])
