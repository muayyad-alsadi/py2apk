from contextlib import suppress


class Bag:
    tag: str

    def __init__(self, tag: str) -> None:
        self.tag = tag

    def __enter__(self) -> str:
        return self.tag

    def __exit__(self, exc_type: object, exc_value: object, tb: object) -> bool:
        return False


class Holder:
    total: int

    def __init__(self, n: int) -> None:
        acc = 0
        for i in range(n):
            try:
                if i == 1:
                    raise ValueError("skip")
                v = i * 10
            except ValueError:
                acc += v
            else:
                acc += v
        self.total = acc

    def compute(self) -> int:
        res = 0
        for i in range(3):
            if i == 0:
                carried = 5
            res += carried
        return res


def loop_try_types() -> None:
    for i in range(3):
        try:
            if i == 1:
                raise ValueError("one")
            iv = i + 10
            fv = float(i) + 0.5
            bv = i == 0
            sv: str | None = "ok" if i == 0 else None
            lv = [i, i + 1]
        except ValueError:
            print("exc", iv, fv, bv, sv, len(lv))
        else:
            print("ok", iv, fv, bv, sv, len(lv))


def loop_while_with_suppress() -> None:
    i = 0
    while i < 3:
        with Bag("b") as name:
            if i == 0:
                wval = name + "0"
            print("with", i, wval)
        with suppress(ValueError):
            if i == 1:
                raise ValueError("sup")
            sval = i + 100
        print("sup", i, sval)
        i += 1


def loop_nested_and_control() -> None:
    out = 0
    for i in range(4):
        try:
            try:
                if i == 1:
                    raise ValueError("inner")
                nv = i * 3
            except ValueError:
                out += nv
            if i == 2:
                continue
            if i == 3:
                break
        finally:
            out += 1
        try:
            second = i + 1
        finally:
            out += second
    print("ctrl", out, nv)


def born_in_branches() -> None:
    for i in range(2):
        try:
            if i == 0:
                raise ValueError("e")
        except ValueError:
            eborn = 42
        else:
            elseborn = 77
        finally:
            fborn = 99
    print("branches", eborn, elseborn, fborn)

    for i in range(3):
        if i == 0:
            ifborn = 123
        fval = i + 1
    print("if_for", ifborn, fval)


def main(args: list[str]) -> None:
    loop_try_types()
    loop_while_with_suppress()
    loop_nested_and_control()
    born_in_branches()
    h = Holder(3)
    print("holder", h.total, h.compute())
