GLOBAL_SPEC: str = ">6d"


def fmt_param(x: int, spec: str) -> str:
    return format(x, spec)


def fmt_fstr(x: int, spec: str) -> str:
    return f"{x:{spec}}"


def main(args: list[str]) -> None:
    _ = args
    spec = "05d"
    print("local", format(42, spec), f"{42:{spec}}")
    print("param", fmt_param(7, ">4d"), fmt_fstr(7, "<4d"))
    print("global", f"{12:{GLOBAL_SPEC}}")
    align = ">"
    w = 5
    print("composed", f"{42:{align}5}", f"{3.14159:{align}8.2f}", f"{42:0{w}d}")
    print("types", format(True, "d"), format("hi", "^6s"), format(3.5, "+.2f"), format(42, ""))
    print("none-empty", format(None, ""))
    print("zero-group", f"{1234:0=9,d}", f"{1234.5:0=10,.1f}")
    print("pct-int", "%d" % 3.9, "%i" % 4.2)
    bad_spec = "bad!"
    try:
        bad1 = format(42, bad_spec)
        print("unexpected-1", bad1)
    except ValueError:
        print("bad-spec-ve")
    s_spec = "s"
    try:
        bad2 = format(None, s_spec)
        print("unexpected-2", bad2)
    except TypeError:
        print("none-spec-te")
