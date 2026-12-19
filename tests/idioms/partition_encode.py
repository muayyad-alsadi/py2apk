def main(args: list[str]) -> None:
    h, _, b = b"ab--cd".partition(b"--")
    print(h.decode("utf-8"), b.decode())
    a, sep, c = "k=v=w".partition("=")
    print(a, sep, c)
    print(len("hé".encode("utf-8")), len("a".encode()))
