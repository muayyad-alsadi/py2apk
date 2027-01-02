"""Bytes percent formatting including %b (PEP 461)."""

from __future__ import annotations


def main(args: list[str]) -> None:
    print("b_basic", b"hi %b %d" % (b"world", 42))
    print("b_s_alias", b"%s=%x" % (b"k", 255))
    print("b_pct", b"100%% %04d %.1f" % (7, 2.5))
    raw = b"\x80\xff"
    out = b"pre:%b:post" % raw
    print("b_nonutf8", len(out), out[4], out[5])
    m: dict[bytes, object] = {b"k": b"val", b"n": 9}
    print("b_map", b"%(k)b=%(n)d" % m)
