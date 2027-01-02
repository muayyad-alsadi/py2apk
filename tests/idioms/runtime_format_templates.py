"""Runtime non-literal format templates, *args/**kwargs in str.format, dynamic %."""

from __future__ import annotations


def _fmt_pair(tmpl: str, a: int, b: str) -> str:
    return tmpl.format(a, b)


def _fmt_map(tmpl: str, m: dict[str, object]) -> str:
    return tmpl.format_map(m)


def _pct_dyn(tmpl: str, a: int, b: str) -> str:
    return tmpl % (a, b)


def main(args: list[str]) -> None:
    print("rt_fmt", _fmt_pair("{}={}", 7, "ok"), _fmt_pair("{1}:{0:03d}", 5, "x"))
    m: dict[str, object] = {"k": "v", "n": 4}
    print("rt_map", _fmt_map("{k}={n}", m))
    print("rt_pct", _pct_dyn("%d:%s", 9, "hi"))

    vals = [10, 20]
    kw: dict[str, object] = {"tag": "end"}
    print("rt_star", "{0}+{1}:{tag}".format(*vals, **kw))

    dyn_t: tuple[int, ...] = (3, 4)
    print("rt_varlen_pct", "%d+%d" % dyn_t)
