"""First-class runtime slice objects and multi-index tuple subscripts."""

from __future__ import annotations


class Grid:
    data: dict[tuple[int, int], int]

    def __init__(self) -> None:
        self.data = {}

    def __getitem__(self, key: tuple[int, int]) -> int:
        return self.data[key]

    def __setitem__(self, key: tuple[int, int], val: int) -> None:
        self.data[key] = val

    def __delitem__(self, key: tuple[int, int]) -> None:
        del self.data[key]


def _apply_slice(xs: list[int], s: slice) -> list[int]:
    return xs[s]


def main(args: list[str]) -> None:
    s1 = slice(1, 5, 2)
    s2 = slice(1, 5, 2)
    s3 = slice(3)
    print("slice_attrs", s1.start, s1.stop, s1.step, s3.start, s3.stop, s3.step)
    print("slice_eq", s1 == s2, s1 == s3, str(s1))
    print("slice_indices", s1.indices(10), slice(None, None, -1).indices(4))

    xs = [0, 1, 2, 3, 4, 5]
    print("slice_read", _apply_slice(xs, s1), "abcdef"[s1])

    xs[s1] = [10, 20]
    print("slice_store", xs)

    del xs[s1]
    print("slice_del", xs)

    d: dict[tuple[int, int], str] = {}
    d[1, 2] = "a"
    d[3, 4] = "b"
    print("dict_tup", d[1, 2], len(d))
    del d[1, 2]
    print("dict_tup_del", len(d))

    g = Grid()
    g[2, 3] = 99
    print("grid_get", g[2, 3])
    del g[2, 3]
    print("grid_del", len(g.data))
