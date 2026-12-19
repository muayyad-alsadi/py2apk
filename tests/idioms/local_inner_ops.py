def main(args: list[str]) -> None:
    n = 10
    n -= 3
    n *= 2
    n //= 3
    n %= 3
    x = 5 if n else 6
    print(n, x, not n, 1 << 3, ~1)
    del n
    assert x == 5
    print(x)
