def main(args: list[str]) -> None:
    xs = [3, 1]
    xs.append(2)
    xs.sort()
    print(xs[0], len(xs), 2 in xs)
    xs.extend([5, 6])
    print(xs.pop(), len(xs), xs.index(2))
    xs.insert(0, 9)
    xs.remove(1)
    print(xs[0], len(xs))
    xs.reverse()
    ys = xs + [1]
    print(len(ys), xs[0])
    xs.clear()
    print(len(xs))
    print([1, 2, 3])
    print({"a": 1})
