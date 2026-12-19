"""Helpers the compiler calls. This is not a CPython module.

``slice_start`` and ``slice_stop`` are ``slice.indices``. ``present`` is
``0`` when the bound was missing. ``chr`` is a stub: the compiler replaces
that method with the one-character ``String`` sequence. ``next_or`` is a
stub too: the compiler writes a method that returns the next item, or
``default`` at the end. ``Error`` is the
throwable ``raise`` builds. ``cause`` starts null. ``raise Error() from other``
is the only writer.
"""

from collections.abc import Iterator
from typing import cast

from java.lang import (
    Character,
    Double,
    Exception,  # noqa: A004
    Float,
    IllegalArgumentException,
    Integer,
    NullPointerException,
    Object,
    Runnable,
    String,
    StringBuilder,
    Throwable,
)
from java.math import BigDecimal, MathContext, RoundingMode
from java.util import Locale, NoSuchElementException
from java.util.concurrent import ExecutorService, Semaphore
from java.util.concurrent.atomic import AtomicBoolean

double = float


class Error(Exception):
    cause: Exception


class Promise:
    value: Object
    error: Throwable
    sem: Semaphore
    settled: AtomicBoolean
    published: AtomicBoolean

    def __init__(self) -> None:
        self.value = cast(Object, None)
        self.error = cast(Throwable, None)
        self.sem = Semaphore(0)
        self.settled = AtomicBoolean(False)
        self.published = AtomicBoolean(False)

    def _claim(self) -> bool:
        return self.settled.compareAndSet(False, True)

    def _publish(self) -> None:
        self.published.set(True)
        self.sem.release()

    def complete(self, value: Object) -> None:
        if not self._claim():
            return
        self.value = value
        self._publish()

    def fail(self, error: Throwable) -> None:
        if error is None:
            raise NullPointerException(
                "Promise.fail requires a non-null Throwable"
            )
        if not self._claim():
            return
        self.error = error
        self._publish()

    def get(self) -> Object:
        self.sem.acquireUninterruptibly()
        self.sem.release()
        if self.error is not None:
            raise self.error
        return self.value

    def is_done(self) -> bool:
        return self.published.get()


class _AnextDefaultTask(Runnable):
    source: Promise
    default: Object
    target: Promise

    def __init__(self, source: Promise, default: Object, target: Promise) -> None:
        self.source = source
        self.default = default
        self.target = target

    def run(self) -> None:
        try:
            value = self.source.get()
        except NoSuchElementException:
            self.target.complete(self.default)
            return
        except Throwable as error:
            self.target.fail(error)
            return
        self.target.complete(value)


def slice_start(length: int, bound: int, step: int, present: int) -> int:
    if present == 0:
        if step < 0:
            return length - 1
        return 0
    return _adjust(length, bound, step)


def slice_stop(length: int, bound: int, step: int, present: int) -> int:
    if present == 0:
        if step < 0:
            return -1
        return length
    return _adjust(length, bound, step)


def _adjust(length: int, bound: int, step: int) -> int:
    if bound < 0:
        bound = bound + length
    if bound < 0:
        if step < 0:
            return -1
        return 0
    if bound >= length:
        if step < 0:
            return length - 1
        return length
    return bound


def chr(code: int) -> str:
    return ""


def str_join(sep: str, parts: list[str]) -> str:
    built = StringBuilder()
    index = 0
    size = len(parts)
    while index < size:
        if index > 0:
            built.append(sep)
        built.append(parts[index])
        index = index + 1
    return built.toString()


def next_or(_source: Iterator[Object], default: Object) -> Object:
    return default


def resolved(value: Object) -> Promise:
    promise = Promise()
    promise.complete(value)
    return promise


def rejected(error: Throwable) -> Promise:
    promise = Promise()
    promise.fail(error)
    return promise


def executor() -> ExecutorService:
    return cast(ExecutorService, None)


def fmt_bool(value: bool) -> str:
    if value:
        return "True"
    return "False"


def fmt_nonneg(value: int) -> int:
    if value < 0:
        raise IllegalArgumentException("format width or precision must be non-negative")
    # Same bound as FORMAT_SIZE_LIMIT in Py2APK/compiler_j/types.py.
    if value > 1000000:
        raise IllegalArgumentException("format width or precision exceeds 1000000")
    return value


def _append_repeat(out: StringBuilder, text: str, count: int) -> None:
    index = 0
    while index < count:
        out.append(text)
        index = index + 1


def _append_hex_escape(out: StringBuilder, code_point: int) -> None:
    hex_digits = Integer.toHexString(code_point)
    if code_point < 256:
        out.append("\\x")
        _append_repeat(out, "0", 2 - len(hex_digits))
        out.append(hex_digits)
        return
    if code_point < 65536:
        out.append("\\u")
        _append_repeat(out, "0", 4 - len(hex_digits))
        out.append(hex_digits)
        return
    out.append("\\U")
    _append_repeat(out, "0", 8 - len(hex_digits))
    out.append(hex_digits)


def fmt_pad(text: str, prefix: str, fill: str, align: str, width: int) -> str:
    if width < 0:
        raise IllegalArgumentException("format width must be non-negative")
    j_prefix = cast(String, prefix)
    j_text = cast(String, text)
    total = j_prefix.codePointCount(0, j_prefix.length()) + j_text.codePointCount(
        0, j_text.length()
    )
    if width <= total:
        if len(prefix) == 0:
            return text
        return prefix + text
    pad = width - total
    out = StringBuilder()
    if align == "<":
        out.append(prefix)
        out.append(text)
        _append_repeat(out, fill, pad)
        return out.toString()
    if align == "=":
        out.append(prefix)
        _append_repeat(out, fill, pad)
        out.append(text)
        return out.toString()
    if align == "^":
        left = pad // 2
        right = pad - left
        _append_repeat(out, fill, left)
        out.append(prefix)
        out.append(text)
        _append_repeat(out, fill, right)
        return out.toString()
    _append_repeat(out, fill, pad)
    out.append(prefix)
    out.append(text)
    return out.toString()


def fmt_str(value: str, fill: str, align: str, width: int, precision: int) -> str:
    text = value
    if precision >= 0:
        j_text = cast(String, text)
        count = j_text.codePointCount(0, j_text.length())
        if count > precision:
            end = j_text.offsetByCodePoints(0, precision)
            text = j_text.substring(0, end)
    return fmt_pad(text, "", fill, align, width)


def _is_printable(code_point: int) -> bool:
    """Python ``str.isprintable`` for one code point, from Java's Unicode tables."""
    if code_point == 32:
        return True
    kind = Character.getType(code_point)
    # Character.getType: 0 Cn, 12 Zs, 13 Zl, 14 Zp, 15 Cc, 16 Cf, 18 Co, 19 Cs.
    if kind == 0 or kind == 18 or kind == 19:
        return False
    return kind < 12 or kind > 16


def fmt_repr_str(value: str, ascii_only: bool) -> str:
    j_val = cast(String, value)
    quote = "'"
    if j_val.indexOf("'") >= 0 and j_val.indexOf('"') < 0:
        quote = '"'
    out = StringBuilder()
    out.append(quote)
    length = j_val.length()
    index = 0
    while index < length:
        cp = j_val.codePointAt(index)
        index = index + Character.charCount(cp)
        if cp == 92:
            out.append("\\\\")
        elif cp == 9:
            out.append("\\t")
        elif cp == 10:
            out.append("\\n")
        elif cp == 13:
            out.append("\\r")
        elif cp == 39 and quote == "'":
            out.append("\\'")
        elif (ascii_only and cp > 126) or not _is_printable(cp):
            _append_hex_escape(out, cp)
        else:
            out.appendCodePoint(cp)
    out.append(quote)
    return out.toString()


def fmt_char(code: int, fill: str, align: str, width: int) -> str:
    if code < 0 or code > 1114111:
        raise IllegalArgumentException("chr() arg not in range(0x110000)")
    ch = StringBuilder()
    ch.appendCodePoint(code)
    return fmt_pad(ch.toString(), "", fill, align, width)


def fmt_pct_char_str(value: str, fill: str, align: str, width: int) -> str:
    j_val = cast(String, value)
    if j_val.codePointCount(0, j_val.length()) != 1:
        raise IllegalArgumentException("%c requires int or char")
    return fmt_pad(value, "", fill, align, width)


def _group_digits(digits: str, sep: str, size: int, min_len: int) -> str:
    j_digits = cast(String, digits)
    length = j_digits.length()
    out = StringBuilder()
    first = length % size
    if first == 0:
        first = size
    index = 0
    if length > 0:
        out.append(j_digits.substring(0, first))
        index = first
    while index < length:
        out.append(sep)
        out.append(j_digits.substring(index, index + size))
        index = index + size
    grouped = out.toString()
    if min_len <= len(grouped):
        return grouped
    result = StringBuilder()
    extra_zeros = 0
    rem = min_len - len(grouped)
    lead_len = first
    while rem > 0:
        if lead_len == size:
            rem = rem - 2
            lead_len = 1
            extra_zeros = extra_zeros + 1
        else:
            rem = rem - 1
            lead_len = lead_len + 1
            extra_zeros = extra_zeros + 1
    _append_repeat(result, "0", extra_zeros)
    result.append(digits)
    return _group_digits(result.toString(), sep, size, 0)


def _int_digits(value: int, kind: str) -> str:
    if value == -2147483648:
        if kind == "b":
            return "10000000000000000000000000000000"
        if kind == "o":
            return "20000000000"
        if kind == "x" or kind == "X":
            return "80000000"
        return "2147483648"
    mag = -value if value < 0 else value
    if kind == "b":
        return Integer.toBinaryString(mag)
    if kind == "o":
        return Integer.toOctalString(mag)
    if kind == "x":
        return Integer.toHexString(mag)
    if kind == "X":
        return cast(String, Integer.toHexString(mag)).toUpperCase(Locale.ROOT)
    return Integer.toString(mag)


def _int_base_prefix(alt: bool, kind: str) -> str:
    if not alt:
        return ""
    if kind == "b":
        return "0b"
    if kind == "o":
        return "0o"
    if kind == "x":
        return "0x"
    if kind == "X":
        return "0X"
    return ""


def fmt_int(
    value: int,
    fill: str,
    align: str,
    sign: str,
    alt: bool,
    zero: bool,
    width: int,
    grouping: str,
    precision: int,
    kind: str,
) -> str:
    prefix_sign = ""
    if value < 0:
        prefix_sign = "-"
    elif sign == "+":
        prefix_sign = "+"
    elif sign == " ":
        prefix_sign = " "
    digits = _int_digits(value, kind)
    if precision > len(digits):
        padded = StringBuilder()
        _append_repeat(padded, "0", precision - len(digits))
        padded.append(digits)
        digits = padded.toString()
    prefix = prefix_sign + _int_base_prefix(alt, kind)
    group_size = 3 if (kind == "d" or kind == "") else 4
    if len(grouping) > 0:
        min_len = 0
        if zero and len(align) == 0 and width > 0:
            min_len = width - len(prefix)
        digits = _group_digits(digits, grouping, group_size, min_len)
    eff_fill = fill
    eff_align = align
    if len(eff_align) == 0:
        if zero and len(grouping) == 0:
            eff_fill = "0"
            eff_align = "="
        else:
            eff_align = ">"
    return fmt_pad(digits, prefix, eff_fill, eff_align, width)


def _strip_g_zeros(text: str) -> str:
    j_text = cast(String, text)
    exp_pos = j_text.indexOf("e")
    if exp_pos < 0:
        exp_pos = j_text.indexOf("E")
    mantissa = text if exp_pos < 0 else j_text.substring(0, exp_pos)
    exponent = "" if exp_pos < 0 else j_text.substring(exp_pos, j_text.length())
    j_man = cast(String, mantissa)
    dot_pos = j_man.indexOf(".")
    if dot_pos < 0:
        return text
    end = j_man.length()
    while end > dot_pos + 1 and j_man.codePointAt(end - 1) == 48:
        end = end - 1
    if end == dot_pos + 1:
        end = dot_pos
    return j_man.substring(0, end) + exponent


def _double_digits(raw: str) -> str:
    """Significant digits of ``Double.toString`` text, without dot or exponent."""
    j_raw = cast(String, raw)
    exp_pos = j_raw.indexOf("E")
    end = j_raw.length() if exp_pos < 0 else exp_pos
    dot = j_raw.indexOf(".")
    joined = j_raw.substring(0, dot) + j_raw.substring(dot + 1, end)
    j_all = cast(String, joined)
    start = 0
    stop = j_all.length()
    while start < stop and j_all.substring(start, start + 1) == "0":
        start = start + 1
    while stop > start and j_all.substring(stop - 1, stop) == "0":
        stop = stop - 1
    if start == stop:
        return "0"
    return j_all.substring(start, stop)


def _double_point(raw: str) -> int:
    """Decimal point position of the significant digits in ``Double.toString`` text."""
    j_raw = cast(String, raw)
    exp_pos = j_raw.indexOf("E")
    if exp_pos >= 0:
        return Integer.parseInt(j_raw.substring(exp_pos + 1, j_raw.length())) + 1
    dot = j_raw.indexOf(".")
    if not j_raw.startsWith("0."):
        return dot
    index = dot + 1
    length = j_raw.length()
    while index < length and j_raw.substring(index, index + 1) == "0":
        index = index + 1
    if index == length:
        return 1
    return dot + 1 - index


def _scientific_text(digits: str, exp10: int) -> str:
    j_digits = cast(String, digits)
    out = StringBuilder()
    out.append(j_digits.substring(0, 1))
    if j_digits.length() > 1:
        out.append(".")
        out.append(j_digits.substring(1, j_digits.length()))
    out.append("e-" if exp10 < 0 else "e+")
    mag = -exp10 if exp10 < 0 else exp10
    if mag < 10:
        out.append("0")
    out.append(Integer.toString(mag))
    return out.toString()


def _python_float_text(digits: str, point: int) -> str:
    """Python ``repr`` layout: fixed for 1e-4 <= x < 1e16, else scientific."""
    exp10 = point - 1
    if exp10 < -4 or exp10 >= 16:
        return _scientific_text(digits, exp10)
    j_digits = cast(String, digits)
    count = j_digits.length()
    out = StringBuilder()
    if point <= 0:
        out.append("0.")
        _append_repeat(out, "0", -point)
        out.append(digits)
        return out.toString()
    if point >= count:
        out.append(digits)
        _append_repeat(out, "0", point - count)
        out.append(".0")
        return out.toString()
    out.append(j_digits.substring(0, point))
    out.append(".")
    out.append(j_digits.substring(point, count))
    return out.toString()


def _format_double_default(mag: double) -> str:
    raw = Double.toString(mag)
    return _python_float_text(_double_digits(raw), _double_point(raw))


def _format_double_repr(mag: double, alt: bool) -> str:
    body = _format_double_default(mag)
    j_body = cast(String, body)
    if not alt or j_body.indexOf(".") >= 0:
        return body
    exp_pos = j_body.indexOf("e")
    if exp_pos < 0:
        return body + "."
    return j_body.substring(0, exp_pos) + "." + j_body.substring(exp_pos, len(body))


def _round_sig(mag: double, digits: int) -> BigDecimal:
    """The exact binary value rounded half to even to ``digits`` significant digits."""
    return BigDecimal(mag).round(MathContext(digits, RoundingMode.HALF_EVEN))


def _decimal_exponent(value: BigDecimal) -> int:
    if value.signum() == 0:
        return 0
    return value.precision() - value.scale() - 1


def _fixed_text(value: BigDecimal, decimals: int, alt: bool) -> str:
    """Exact decimal text, rounded half to even as CPython rounds."""
    text = value.setScale(decimals, RoundingMode.HALF_EVEN).toPlainString()
    if alt and decimals == 0:
        return text + "."
    return text


def _exp_text(value: BigDecimal, decimals: int, alt: bool) -> str:
    """Scientific text of a value already rounded to ``decimals + 1`` digits."""
    raw = value.unscaledValue().toString()
    digits = StringBuilder()
    digits.append(raw)
    _append_repeat(digits, "0", decimals + 1 - len(raw))
    text = _scientific_text(digits.toString(), _decimal_exponent(value))
    if not alt or decimals > 0:
        return text
    j_text = cast(String, text)
    return j_text.substring(0, 1) + "." + j_text.substring(1, j_text.length())


def _format_general(mag: double, precision: int, alt: bool, repr_style: bool) -> str:
    """Python ``g``; ``repr_style`` is the omitted type with a precision."""
    sig = 1 if precision == 0 else precision
    rounded = _round_sig(mag, sig)
    exp10 = _decimal_exponent(rounded)
    limit = sig - 1 if repr_style else sig
    text = ""
    if exp10 < -4 or exp10 >= limit:
        text = _exp_text(rounded, sig - 1, alt)
    else:
        text = _fixed_text(rounded, sig - 1 - exp10, alt)
    if not alt:
        text = _strip_g_zeros(text)
    j_text = cast(String, text)
    if repr_style and j_text.indexOf(".") < 0 and j_text.indexOf("e") < 0:
        return text + ".0"
    return text


def _format_double_finite(
    mag: double, alt: bool, precision: int, kind: str
) -> str:
    if len(kind) == 0:
        if precision < 0:
            return _format_double_repr(mag, alt)
        return _format_general(mag, precision, alt, True)
    eff_prec = 6 if precision < 0 else precision
    text = ""
    if kind == "g" or kind == "G":
        text = _format_general(mag, eff_prec, alt, False)
    elif kind == "e" or kind == "E":
        text = _exp_text(_round_sig(mag, eff_prec + 1), eff_prec, alt)
    else:
        text = _fixed_text(BigDecimal(mag), eff_prec, alt)
    if kind == "%":
        return text + "%"
    if kind == "E" or kind == "G":
        return cast(String, text).toUpperCase(Locale.ROOT)
    return text


def _split_float_int_end(body: str) -> int:
    j_body = cast(String, body)
    length = j_body.length()
    index = 0
    while index < length:
        ch = j_body.substring(index, index + 1)
        if ch == "." or ch == "e" or ch == "E" or ch == "%":
            return index
        index = index + 1
    return length


def fmt_float(
    value: double,
    fill: str,
    align: str,
    sign: str,
    alt: bool,
    zero: bool,
    width: int,
    grouping: str,
    precision: int,
    kind: str,
) -> str:
    upper = kind == "E" or kind == "F" or kind == "G"
    if Double.isNaN(value):
        prefix_sign = "+" if sign == "+" else (" " if sign == " " else "")
        body = "NAN" if upper else "nan"
        if kind == "%":
            body = body + "%"
        eff_fill = fill
        eff_align = align
        if len(eff_align) == 0:
            if zero:
                eff_fill = "0"
                eff_align = "="
            else:
                eff_align = ">"
        return fmt_pad(body, prefix_sign, eff_fill, eff_align, width)
    neg = Double.compare(value, double(0)) < 0
    prefix_sign = "-" if neg else ("+" if sign == "+" else (" " if sign == " " else ""))
    if Double.isInfinite(value):
        body = "INF" if upper else "inf"
        if kind == "%":
            body = body + "%"
        eff_fill = fill
        eff_align = align
        if len(eff_align) == 0:
            if zero:
                eff_fill = "0"
                eff_align = "="
            else:
                eff_align = ">"
        return fmt_pad(body, prefix_sign, eff_fill, eff_align, width)
    mag = abs(value)
    body = _format_double_finite(mag, alt, precision, kind)
    if len(grouping) > 0:
        split_at = _split_float_int_end(body)
        j_body = cast(String, body)
        int_part = j_body.substring(0, split_at)
        rest = j_body.substring(split_at, j_body.length())
        min_len = 0
        if zero and len(align) == 0 and width > 0:
            min_len = width - len(prefix_sign) - len(rest)
        body = _group_digits(int_part, grouping, 3, min_len) + rest
    eff_fill = fill
    eff_align = align
    if len(eff_align) == 0:
        if zero and len(grouping) == 0:
            eff_fill = "0"
            eff_align = "="
        else:
            eff_align = ">"
    return fmt_pad(body, prefix_sign, eff_fill, eff_align, width)


def fmt_float_to_int(value: double) -> int:
    if Double.isNaN(value) or Double.isInfinite(value):
        raise IllegalArgumentException("cannot convert non-finite float to int")
    return int(value)


def fmt_f2d(value: float) -> double:
    """Widen a ``float`` through its shortest decimal text, as Python reads it."""
    return Double.parseDouble(Float.toString(value))


def submit(task: Runnable) -> None:
    executor().execute(task)


def anext_default(source: Promise, value: Object) -> Promise:
    result = Promise()
    submit(_AnextDefaultTask(source, value, result))
    return result


def range(start: int, stop: int, step: int) -> Iterator[int]:
    value = start
    if step > 0:
        while value < stop:
            yield value
            value = value + step
    if step < 0:
        while value > stop:
            yield value
            value = value + step
