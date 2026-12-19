def port(p: int | None) -> int:
    return p or 80
def main(args: list[str]) -> None:
    path = ""
    print(path or "/", port(None), port(8), port(0))
    name = "x" or "y"
    n = 0 or 5
    print(name, n, "a" and "b", 3 and 0)
    t = None or "z"
    print(t)
