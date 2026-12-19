def pair(n: int) -> tuple[int, str]:
    return n, "x"
def main(args: list[str]) -> None:
    a, b = pair(2)
    t = pair(3)
    print(a + 1, b, t[0], t[1])
    for n, s in [(1, "a"), (2, "b")]:
        print(n, s)
