import asyncio
import json

class Log:
    items: list[str]

    def __init__(self) -> None:
        self.items = []


class Box:
    d: dict[str, int]

    def __init__(self, a: dict[str, int], b: dict[str, int]) -> None:
        self.d = a | b


class PropHolder:
    _d: dict[str, int]
    _s: set[int]
    log: Log
    d_sets: int
    s_sets: int

    def __init__(self, log: Log) -> None:
        self._d = {"a": 1}
        self._s = {1}
        self.log = log
        self.d_sets = 0
        self.s_sets = 0

    @property
    def d(self) -> dict[str, int]:
        self.log.items.append("get_d")
        return dict(self._d)

    @d.setter
    def d(self, value: dict[str, int]) -> None:
        self.d_sets += 1
        self._d = value

    @property
    def s(self) -> set[int]:
        self.log.items.append("get_s")
        return set(self._s)

    @s.setter
    def s(self, value: set[int]) -> None:
        self.s_sets += 1
        self._s = value


def get_box(b: Box, log: Log) -> Box:
    log.items.append("recv")
    return b


def get_idx(log: Log) -> int:
    log.items.append("idx")
    return 0


def mutate_param(m: dict[str, int]) -> None:
    m |= {"p": 9}


async def async_rhs() -> dict[str, int]:
    return {"z": 7}


async def run_async() -> dict[str, int]:
    m = {"a": 1}
    alias = m
    m |= await async_rhs()
    return alias


def show_dict(tag: str, d: dict[str, int]) -> None:
    parts = [f"{k}={v}" for k, v in d.items()]
    print(tag, ",".join(parts))


def main(args: list[str]) -> None:
    d1 = {"a": 1, "b": 2}
    d2 = {"b": 20, "c": 3}
    show_dict("12", d1 | d2)
    show_dict("21", d2 | d1)
    show_dict("chain", d1 | d2 | {"d": 4})
    show_dict("orig1", d1)
    show_dict("orig2", d2)
    show_dict("unpack", {**d1, **d2})

    show_dict("r_empty", d1 | {})
    show_dict("l_empty", {} | d1)

    mixed = {"x": 1} | {"y": "q"}
    print("mixed", mixed["x"], mixed["y"])

    bx = Box({"a": 1}, {"b": 2})
    show_dict("field_init", bx.d)

    m = {"a": 1}
    m_alias = m
    m |= {"b": 2}
    m |= {}
    m |= m
    show_dict("local", m_alias)

    mutate_param(m)
    show_dict("param", m_alias)

    log = Log()
    bx_alias = bx.d
    get_box(bx, log).d |= {"c": 3}
    show_dict("field_ior", bx_alias)

    rows = [{"k": 1}, {"k": 2}]
    row0 = rows[0]
    rows[get_idx(log)] |= {"m": 5}
    show_dict("sub_ior", row0)

    nl = {"u": 1}
    nl_alias = nl

    def update_nl() -> None:
        nonlocal nl
        nl |= {"v": 2}

    update_nl()
    show_dict("nonlocal", nl_alias)

    ph = PropHolder(log)
    ph.d |= {"b": 2}
    ph.s |= {2}
    show_dict("prop_d", ph._d)
    print("prop_s", 1 in ph._s, 2 in ph._s, ph.d_sets, ph.s_sets)
    print("hits", ",".join(log.items))

    show_dict("async", asyncio.run(run_async()))

    j1 = json.loads('{"a": 1}')
    j2 = json.loads('{"b": 2}')
    j3 = j1 | j2
    print("json", j3["a"], j3["b"])
