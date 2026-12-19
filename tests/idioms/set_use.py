def main(args: list[str]) -> None:
    s = {1, 2}
    s.add(3)
    n = 0
    for x in s:
        n += x
    print(n, len(s), 3 in s)
