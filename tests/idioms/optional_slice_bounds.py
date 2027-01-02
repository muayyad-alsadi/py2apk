"""Optional runtime None slice bounds (int | None)."""

from __future__ import annotations


def _slice_list(xs: list[int], lo: int | None, hi: int | None, st: int | None) -> list[int]:
    return xs[lo:hi:st]


def _slice_str(s: str, lo: int | None, hi: int | None) -> str:
    return s[lo:hi]


def _slice_bytes(b: bytes, lo: int | None, hi: int | None) -> bytes:
    return b[lo:hi]


def main(args: list[str]) -> None:
    xs = [0, 1, 2, 3, 4]
    none_i: int | None = None
    two: int | None = 2
    four: int | None = 4
    neg: int | None = -1

    print("list_opt", _slice_list(xs, none_i, two, none_i), _slice_list(xs, two, none_i, none_i))
    print("list_step", _slice_list(xs, none_i, none_i, neg), _slice_list(xs, none_i, four, two))
    print("str_opt", _slice_str("hello", none_i, two), _slice_str("hello", two, none_i))
    print("bytes_opt", _slice_bytes(b"abcde", none_i, two), _slice_bytes(b"abcde", two, none_i))

    ys = [0, 1, 2, 3, 4]
    ys[none_i:two] = [9, 8]
    print("store_opt", ys)

    zs = [0, 1, 2, 3, 4]
    del zs[none_i:four:two]
    print("del_opt", zs)
