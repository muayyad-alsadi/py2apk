def step(log: list[str], tag: str, val: int) -> int:
    log.append(tag)
    return val


def sep_fn(log: list[str], text: str) -> str:
    log.append("sep:" + text)
    return text


def end_fn(log: list[str], text: str) -> str:
    log.append("end:" + text)
    return text


def boom(log: list[str], tag: str) -> int:
    log.append(tag)
    raise ValueError("boom:" + tag)


def boom_str(log: list[str], tag: str) -> str:
    log.append(tag)
    raise ValueError("boom:" + tag)


def boom_bool(log: list[str], tag: str) -> bool:
    log.append(tag)
    raise ValueError("boom:" + tag)


class Box:
    def __init__(self, n: int) -> None:
        self.n = n

    def bump(self) -> int:
        self.n += 1
        return self.n

    def __str__(self) -> str:
        return f"Box({self.n})"


def maybe_str(flag: bool, text: str) -> str | None:
    return text if flag else None


def main(args: list[str]) -> None:
    _ = args
    log: list[str] = []
    print(1, step(log, "a", 2))
    print(step(log, "b1", 10), step(log, "b2", 20), step(log, "b3", 30))
    print(sep=sep_fn(log, "|"), end=end_fn(log, "!\n"))
    print(1, sep=sep_fn(log, ","))
    print(1, 2, 3, sep=sep_fn(log, "-"))
    print("kw-order", end=end_fn(log, "\n"), sep=sep_fn(log, ":"))
    print("log1", log)

    xs = [1, 2, 3]
    print("alias", xs, xs.pop())
    b = Box(1)
    print("box", b, b.bump())
    b2 = Box(10)
    print("star-box", b2, *[b2.bump()])

    log2: list[str] = []
    try:
        print("should-not-print", boom(log2, "arg"))
    except ValueError as e:
        print("caught-arg", e, log2)
    try:
        print("should-not-print", sep=boom_str(log2, "sep"))
    except ValueError as e:
        print("caught-sep", e, log2)
    try:
        print("should-not-print", end=boom_str(log2, "end"))
    except ValueError as e:
        print("caught-end", e, log2)
    try:
        print("should-not-print", flush=boom_bool(log2, "flush"))
    except ValueError as e:
        print("caught-flush", e, log2)

    print("none-kw", 1, 2, sep=None, end=None)
    print("maybe-none", 3, 4, sep=maybe_str(False, ","), end=maybe_str(False, "!"))
    print("maybe-val", 5, 6, sep=maybe_str(True, "|"), end=maybe_str(True, "\n"))
    print("flush-file", 7, flush=True, file=None)
