def main(args: list[str]) -> None:
    first, *rest = [1, 2, 3, 4]
    print(first, rest, len(rest))
    *init, last = "a b c".split()
    print(init, last)
    a, *mid, z = 1, 2, 3, 4
    print(a, mid, z)
    h, *t = "xyz"
    print(h, t)
    one, *none = [5]
    print(one, none)
    rest.append(9)
    print(rest)
    x, *y = (1, "q", "w")
    print(x, y)
    try:
        p, q, *r = [1]
        print(p, q, r)
    except ValueError:
        print("short")
