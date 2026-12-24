from collections.abc import Iterator


def gen_ints() -> Iterator[int]:
    yield 10
    yield 20


def gen_strs() -> Iterator[str]:
    yield "a"
    yield "b"


def empty_gen() -> Iterator[int]:
    if False:
        yield 1


def pep479_gen() -> Iterator[int]:
    yield next(empty_gen())


def raise_key_gen() -> Iterator[int]:
    if True:
        raise KeyError("k")
    yield 1


def consume_two(a: Iterator[int], b: Iterator[str]) -> str:
    return f"{next(a)}:{next(b)}:{next(a, -1)}:{next(b, 'z')}"


def side(log: list[str], val: int) -> int:
    log.append("side")
    return val




def main(args: list[str]) -> None:
    _ = args
    g = gen_ints()
    print("next", next(g), next(g), next(g, -1), next(g, -2))
    print("two", consume_two(gen_ints(), gen_strs()))
    print("genexpr", next((x for x in [1, 2, 3, 4] if x > 2), -1))
    print("empty", next(empty_gen(), 99))
    log: list[str] = []
    g2 = gen_ints()
    print("eager", next(g2, side(log, 0)), log)
    try:
        next(empty_gen())
    except StopIteration:
        print("stop-ok")
    try:
        next(pep479_gen())
    except RuntimeError:
        print("pep479-ok")
    try:
        next(raise_key_gen(), 0)
    except KeyError:
        print("keyerr-prop")
    it_list = iter([4, 5])
    print("iter-list", next(it_list), next(it_list), next(it_list, -1))
    it_str = iter("xy")
    print("iter-str", next(it_str), next(it_str), next(it_str, "!"))
    it_self = iter(gen_ints())
    print("iter-idem", next(it_self))
    count = 0

    def next_num() -> int:
        nonlocal count
        v = count
        count += 1
        return v

    it_sent = iter(next_num, 3)
    out: list[int] = []
    for v in it_sent:
        out.append(v)
    print("iter-sent", out)
