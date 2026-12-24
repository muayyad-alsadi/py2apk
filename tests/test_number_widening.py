"""Implicit number widening, overload choice, and the errors for a bad call."""

from __future__ import annotations

import unittest
from collections.abc import Sequence
from itertools import product

from _compile_helpers import _compile_outputs, _compiled_class, _run_jvm_case
from test_cli_compile_calls import _compile_java

from Py2APK.compiler_j import JasminCompilerError

_TYPES = {"I": "int", "J": "long", "F": "float", "D": "double"}
_RANK = "IJFD"
# The errors for a number that does not fit. Any other error is a bad test.
_REJECTED = (
    "expected|expects|does not match|cannot change local|Callable returns"
    r"|unknown method signature Host/Box\.put\((long|float|double)\); it accepts"
)

_HEADER = """\
from __future__ import annotations
from collections.abc import Callable, Iterator

class Box:
    size: {wanted}

    def __init__(self, size: {wanted}) -> None:
        self.size = size

    def put(self, size: {wanted}) -> None:
        self.size = size

"""

# Each place gives a value of one type to a destination of another type.
# A local with no annotation takes the widest type of its values.
_PLACES = {
    "constructor": ("None", "box = Box(value)"),
    "method": ("None", "Box(held).put(value)"),
    "keyword": ("None", "Box(held).put(size=value)"),
    "annotated local": ("None", "local: {wanted} = value"),
    "second assignment": ("None", "local = held\n    local = value"),
    "unpack": ("None", "a = held\n    b = held\n    a, b = value, value"),
    "return": ("{wanted}", "return value"),
    "yield": ("Iterator[{wanted}]", "yield value"),
    "list item": ("None", "items = [held]\n    items[0] = value"),
    "append": ("None", "items = [held]\n    items.append(value)"),
    "lambda result": ("None", "make: Callable[[], {wanted}] = lambda: value"),
    "conditional": ("None", "local: {wanted} = value if flag else held"),
}


def _compiled_place(source: str) -> dict[str, str]:
    return _compile_outputs(source, "Host", collections=True, promise=True)


def _place_source(place: str, actual: str, wanted: str) -> str:
    result, body = _PLACES[place]
    text = (
        f"{_HEADER}def run(value: {{actual}}, held: {{wanted}}, flag: bool)"
        f" -> {result}:\n    {body}\n"
    )
    return text.format(actual=_TYPES[actual], wanted=_TYPES[wanted])


_MAIN = """\
from __future__ import annotations
import math
from collections.abc import Callable, Iterator


class Box:
    size: float

    def __init__(self, size: float) -> None:
        self.size = size

    def put(self, size: float) -> None:
        self.size = size


def to_float(count: long) -> float:
    return count


def to_double(size: float) -> double:
    return size


def same(size: double) -> double:
    return size


def steps(count: int) -> Iterator[double]:
    yield count
    yield 24.7136


def main(args: list[str]) -> None:
    count = 3
    big: long = 3000000000
    print(big)
    print(to_float(count))
    print(to_double(1.5))
    print(same(24.7136), same(0.0000001), same(count))
    print(double(24.7136))
    box = Box(count)
    print(box.size)
    box.put(big)
    print(box.size)
    total = 0.5
    total = count
    print(total)
    left = 0.5
    right = 0.5
    left, right = count, 2
    print(left, right)
    for step in steps(count):
        print(step)
    sizes = [0.5]
    sizes.append(count)
    sizes[0] = 7
    for size in sizes:
        print(size)
    make: Callable[[], double] = lambda: count
    print(make())
    exact: double = 24.7136 if count == 3 else 0
    print(exact)
    print(0.5 if count == 4 else count)
    print(max(count, 2.5), min(big, count), abs(big))
    print(math.fabs(big))
    print(0.0000001)
"""

_MAIN_OUTPUT = [
    "3000000000",
    "3.0",
    "1.5",
    "24.7136 1e-07 3.0",
    "24.7136",
    "3.0",
    "3000000000.0",
    "3.0",
    "3.0 2.0",
    "3.0",
    "24.7136",
    "7.0",
    "3.0",
    "3.0",
    "24.7136",
    "3.0",
    "3.0 3 3000000000",
    "3000000000.0",
    "1e-07",
]

_OBJECT = "Ljava/lang/Object;"


def _setter(owner: str, parameters: str, static: int = 0) -> tuple[object, ...]:
    opcode = "invokestatic" if static else "invokevirtual"
    return (owner, "set", parameters, "V", static, opcode, "")


def _java_call(
    call: str,
    methods: Sequence[tuple[object, ...]],
    base: str = "",
    own: str = "",
) -> str:
    source = (
        "from demo import Base, Builder\n"
        f"class Host{base}:\n{own}"
        "    def run(self, b: Builder, i: int, l: long, f: float, d: double)"
        f" -> None:\n        {call}\n"
    )
    return _compile_java(source, list(methods))


class WideningTests(unittest.TestCase):
    def test_every_place_widens_like_java_and_never_narrows(self) -> None:
        for place, actual, wanted in product(_PLACES, _RANK, _RANK):
            source = _place_source(place, actual, wanted)
            with self.subTest(place=place, actual=actual, wanted=wanted):
                grows = place in {"second assignment", "unpack"}
                if grows or _RANK.index(actual) <= _RANK.index(wanted):
                    self.assertIn("Host.j", _compiled_place(source))
                    continue
                with self.assertRaisesRegex(JasminCompilerError, _REJECTED):
                    _ = _compiled_place(source)

    def test_bool_does_not_widen(self) -> None:
        with self.assertRaises(JasminCompilerError):
            _ = _compiled_class("def run(flag: bool) -> float:\n    return flag\n")

    def test_widened_values_on_the_jvm(self) -> None:
        _run_jvm_case(self, _MAIN, _MAIN_OUTPUT)


class OverloadTests(unittest.TestCase):
    def test_chooses_the_overload_java_chooses(self) -> None:
        numbers = [_setter("demo/Builder", item) for item in ("D", "F", "J", _OBJECT)]
        cases = (
            ("b.set(i)", numbers, "(J)V"),
            ("b.set(l)", numbers, "(J)V"),
            ("b.set(f)", numbers, "(F)V"),
            ("b.set(i)", [numbers[0], numbers[3]], "(D)V"),
            ("b.set(d)", [numbers[1], numbers[3]], f"({_OBJECT})V"),
            (
                "b.set(i, f)",
                [_setter("demo/Builder", "DD"), _setter("demo/Builder", "FF")],
                "(FF)V",
            ),
        )
        for call, methods, expected in cases:
            with self.subTest(call=call, expected=expected):
                text = _java_call(call, methods)
                self.assertIn(f"invokevirtual demo/Builder/set{expected}", text)

    def test_exact_method_of_a_base_class_beats_widening(self) -> None:
        text = _java_call(
            "self.set(i)",
            [_setter("demo/Base", "I")],
            base="(Base)",
            own="    def set(self, size: float) -> None:\n        pass\n",
        )
        self.assertIn("invokevirtual demo/Base/set(I)V", text)
        self.assertNotIn("i2f", text)

    def test_ambiguous_call_is_an_error(self) -> None:
        methods = [_setter("demo/Builder", "JF"), _setter("demo/Builder", "FJ")]
        with self.assertRaises(JasminCompilerError):
            _ = _java_call("b.set(i, i)", methods)


class LongArithmeticTests(unittest.TestCase):
    def test_a_long_place_computes_int_arithmetic_in_64_bits(self) -> None:
        source = (
            "def run(n: int) -> long:\n"
            "    whole = n * n\n"
            "    held: long = {text}\n"
            "    return held\n"
        )
        cases = (
            ("n * n + n", ("lmul", "ladd"), ("imul", "iadd")),
            ("-(n - 1)", ("lsub", "lneg"), ("isub", "ineg")),
            ("~(n << 3)", ("lshl", "lxor"), ("ishl", "ixor")),
            ("n ** 3", ("int_pow",), ("l2i",)),
        )
        for text, wide, narrow in cases:
            with self.subTest(text=text):
                body = _compiled_place(source.format(text=text))["Host.j"]
                self.assertIn("imul", body.split("istore", 1)[0])
                body = body.split("istore", 1)[1]
                for opcode in wide:
                    self.assertIn(opcode, body)
                for opcode in narrow:
                    self.assertNotIn(opcode, body)


class NoMatchMessageTests(unittest.TestCase):
    def test_names_the_argument_types_and_what_is_accepted(self) -> None:
        init = ("demo/Builder", "<init>", "FF", "V", 0, "invokespecial", "")
        static = [_setter("demo/Builder", "F", 1)]
        cases = (
            (
                "q = Builder(d, f)",
                [init],
                "unknown constructor demo/Builder(double, float);"
                " it accepts (float, float)",
            ),
            (
                "b.set(d)",
                [_setter("demo/Builder", "F"), _setter("demo/Builder", "FI")],
                "unknown method signature demo/Builder.set(double);"
                " it accepts (float) or (float, int)",
            ),
            (
                "Builder.set(d)",
                static,
                "unknown method signature demo/Builder.set(double);"
                " it accepts (float)",
            ),
        )
        for call, methods, expected in cases:
            with self.subTest(call=call):
                with self.assertRaises(JasminCompilerError) as raised:
                    _ = _java_call(call, methods)
                self.assertIn(expected, str(raised.exception))


if __name__ == "__main__":
    unittest.main()
