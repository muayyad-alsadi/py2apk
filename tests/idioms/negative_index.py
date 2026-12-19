def main(args: list[str]) -> None:
    a = [1, 2, 3]
    i = -2
    print(a[-1], a[i], "abc"[-1])
    a[-1] = 9
    a[i] += 5
    print(a[2], a[1])
    b = [1]
    b.append(4)
    print(b[-1], b[i])
    b[-1] = 7
    print(b[1])
    t = (4, 5)
    print(t[-1])
