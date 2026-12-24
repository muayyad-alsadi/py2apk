import math
import math as m
from dataclasses import dataclass
from math import inf, isfinite, isinf, isnan, nan
from math import inf as pos_inf


@dataclass
class Limits:
    hi: float = math.inf
    lo: float = -math.inf


BIG_INF: float = math.inf
BAD_NAN: float = math.nan


def shadow_math(math: int) -> int:
    return math + 1


def default_inf(x: float = inf) -> float:
    return x


def main(args: list[str]) -> None:
    _ = args
    print("consts", math.inf, -math.inf, math.nan, inf, nan, pos_inf, m.inf, BIG_INF, BAD_NAN)
    print("overflow", 1e400, -1e400, 1e999)
    lim = Limits()
    print("dc", lim.hi, lim.lo, default_inf(), shadow_math(41))
    print("text", str(math.inf), repr(-math.inf), f"{math.nan}", f"{math.inf:.2f}", "%s" % math.inf)
    print("sci", str(1e20), str(1e-5), repr(1.5), bool(math.inf), bool(math.nan), bool(0.0))
    for raw in ("inf", "-inf", "+inf", "INF", "infinity", "-Infinity", "  nan  ", "-nan", "+NaN", "1_000.5"):
        print("parse", raw.strip(), float(raw))
    for bad in ("1.5f", "1.5d", "0x1p3", "infx", ""):
        try:
            parsed_bad = float(bad)
            print("bad-unexpected", bad, parsed_bad)
        except ValueError:
            print("bad-ok", bad)
    for x in (0.0, 1.5, math.inf, -math.inf, math.nan):
        print("pred", x, math.isinf(x), math.isnan(x), math.isfinite(x), isinf(x), isnan(x), isfinite(x))
    print("int-pred", math.isinf(1), math.isnan(1), math.isfinite(1))
    print("cmp", math.inf == math.inf, math.inf > 1.0, math.nan == math.nan, math.nan != math.nan, math.nan < 1.0)
    try:
        n_nan = int(math.nan)
        print("unexpected-nan", n_nan)
    except ValueError:
        print("int-nan-ve")
    try:
        n_inf = int(math.inf)
        print("unexpected-inf", n_inf)
    except OverflowError:
        print("int-inf-oe")
    print("mod", math.isnan(math.inf % 2.0), math.isnan(1.0 % math.nan), math.isnan(math.inf // 2.0), 1.0 // math.inf)
