count = 1


def scaled(x: int, *, k: int = 10) -> int:
    return x * k


def bump() -> int:
    global count
    count += 1
    return scaled(3, k=count)


def read_only() -> int:
    return scaled(1, k=scaled(2, k=count))


def in_list() -> list[int]:
    return [scaled(x, k=count) for x in [1, 2]]


def own_local(count: int) -> int:
    return scaled(1, k=count)


def main(args: list[str]) -> None:
    print(bump())
    print(read_only())
    print(in_list()[1])
    print(own_local(7))
    print(scaled(5, k=count))


if __name__ == "__main__":
    main([])
