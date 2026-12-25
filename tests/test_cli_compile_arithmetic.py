from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from _compile_helpers import (
    _assemble_project,
    _compile_files,
    _compiled_class,
    _run_verified_class,
)
from test_print_call_and_bytes_text import _find_jvm_tools

from Py2APK.compiler_j import JasminCompilerError


def _method(jasmin: str, name: str) -> str:
    return jasmin.split(f".method public {name}", 1)[1].split(".end method", 1)[0]


_CHECKED = '''
def small(name: str, a: int, b: int) -> int:
    if name == "+":
        return a + b
    if name == "-":
        return a - b
    if name == "*":
        return a * b
    if name == "**":
        return a ** b
    if name == "<<":
        return a << b
    return -a


def large(name: str, a: long, b: long) -> long:
    if name == "+":
        return a + b
    if name == "**":
        return a ** b
    if name == "<<":
        return a << int(b)
    return a * b


def try_small(name: str, a: int, b: int) -> None:
    try:
        print(name, small(name, a, b))
    except OverflowError as error:
        print(name, repr(error))


def try_large(name: str, a: long, b: long) -> None:
    try:
        print("long", name, large(name, a, b))
    except OverflowError as error:
        print("long", name, repr(error))


def masked(text: str) -> long:
    value = 7
    for letter in text:
        value = (value * 31 + ord(letter)) & 0x7FFFFFFF
    return value


def main(args: list[str]) -> None:
    top = 2147483647
    for name in ["+", "-", "*", "**", "<<", "neg"]:
        try_small(name, 3, 2)
        try_small(name, -top - 1, 33)
    for name in ["+", "*", "**", "<<"]:
        try_large(name, 3, 2)
        try_large(name, 9223372036854775807, 63)
    print(masked("a longer text"), (top * top + -top) & 0xFFFF, (top << 3) & 255)
    count = top
    try:
        count += 1
    except OverflowError:
        print("count", count)
    area: long = top * top
    print(area)
'''

_CHECKED_OUTPUT = """
+ 5
+ -2147483615
- 1
- OverflowError('integer overflow')
* 6
* OverflowError('integer overflow')
** 9
** OverflowError('long overflow')
<< 12
<< OverflowError('long overflow')
neg -3
neg OverflowError('integer overflow')
long + 5
long + OverflowError('long overflow')
long * 6
long * OverflowError('long overflow')
long ** 9
long ** OverflowError('long overflow')
long << 12
long << OverflowError('long overflow')
1670768862 2 248
count 2147483647
4611686014132420609
"""


class CheckedIntTests(unittest.TestCase):
    def test_an_overflow_raises_only_outside_a_mask(self) -> None:
        tools = _find_jvm_tools()
        if tools is None:
            self.skipTest("needs java and jasmin")
        jasmin, _, java = tools
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            _compile_files(root, {"Host.py": _CHECKED}, checked_int=True)
            classes = _assemble_project(root, jasmin, java)
            ran = _run_verified_class(java, classes, "Host")
        self.assertEqual(ran.stdout.strip(), _CHECKED_OUTPUT.strip())


class ArithmeticLoweringTests(unittest.TestCase):
    def test_lowers_float_add_sub_mul(self) -> None:
        body = _method(
            _compiled_class(
                "\n".join(
                    (
                        "class Host:",
                        "    def add_sub_mul(self) -> None:",
                        "        added = 1.5 + 1.0",
                        "        subtracted = 1.5 - 1.0",
                        "        scaled = 1.5 * 2.0",
                        "",
                    )
                )
            ),
            "add_sub_mul",
        )
        self.assertIn("fadd", body)
        self.assertIn("fsub", body)
        self.assertIn("fmul", body)
        self.assertNotIn("iadd", body)

    def test_lowers_true_division_int_and_float(self) -> None:
        body = _method(
            _compiled_class(
                "\n".join(
                    (
                        "class Host:",
                        "    def true_div(self, count: int, a: float, b: float) -> None:",
                        "        half = count / 2",
                        "        quot = a / b",
                        "",
                    )
                )
            ),
            "true_div",
        )
        self.assertEqual(body.count("i2f"), 2)
        self.assertEqual(body.count("fdiv"), 2)
        self.assertNotIn("idiv", body)

    def test_promotes_int_before_the_float_operand(self) -> None:
        body = _method(
            _compiled_class(
                "\n".join(
                    (
                        "class Host:",
                        "    def promote(self, ratio: float) -> None:",
                        "        mix = 1 + ratio",
                        "",
                    )
                )
            ),
            "promote",
        )
        self.assertLess(body.index("i2f"), body.index("fload"))
        self.assertLess(body.index("fload"), body.index("fadd"))

    def test_lowers_float_floor_div(self) -> None:
        body = _method(
            _compiled_class(
                "\n".join(
                    (
                        "class Host:",
                        "    def floor_div(self, a: float) -> None:",
                        "        whole = a // 2.0",
                        "",
                    )
                )
            ),
            "floor_div",
        )
        self.assertIn("f2d", body)
        self.assertIn("invokestatic py2apk/double_floordiv(DD)D", body)
        self.assertIn("d2f", body)

    def test_float_mod_uses_floor_product(self) -> None:
        # (0.0 - 5.0) is Python -5.0. Unary minus on float stays rejected.
        # (-5.0) % 3.0 is 1.0 in Python and -2.0 under frem.
        body = _method(
            _compiled_class(
                "\n".join(
                    (
                        "class Host:",
                        "    def float_mod(self) -> None:",
                        "        rest = (0.0 - 5.0) % 3.0",
                        "",
                    )
                )
            ),
            "float_mod",
        )
        self.assertIn("invokestatic py2apk/double_mod(DD)D", body)
        self.assertNotIn("frem", body)

    def test_integer_binops_stay_truncating(self) -> None:
        body = _method(
            _compiled_class(
                "\n".join(
                    (
                        "class Host:",
                        "    def int_ops(self) -> None:",
                        "        whole = (-5) // 2",
                        "        rest = (-5) % 2",
                        "        total = 1 + 2",
                        "",
                    )
                )
            ),
            "int_ops",
        )
        self.assertIn("idiv", body)
        self.assertIn("irem", body)
        self.assertIn("iadd", body)
        self.assertNotIn("Math/floor", body)
        self.assertNotIn("fdiv", body)

    def test_literal_power_and_shift_take_the_type_of_the_result(self) -> None:
        pushed = {
            "2 ** 3": "bipush 8",
            "2 ** 31 - 1": "ldc 2147483647",
            "2 ** 31": "ldc2_w 2147483648",
            "1 << 40": "ldc2_w 1099511627776",
            "-(2 ** 63)": "ldc2_w -9223372036854775808",
        }
        lines = [f"        x{at} = {text}" for at, text in enumerate(pushed)]
        source = "\n".join(("class Host:", "    def run(self) -> None:", *lines, ""))
        body = _method(_compiled_class(source), "run").splitlines()
        found = [line.strip() for line in body if "push" in line or "ldc" in line]
        self.assertEqual(found, list(pushed.values()))

    def test_rejects_an_int_above_64_bits(self) -> None:
        for text in (
            "2 ** 63",
            "2 ** 100",
            "2 ** 5000",
            "1 << 63",
            "1 << 5000",
            "9223372036854775808",
            "-9223372036854775809",
            "0xFFFFFFFFFFFFFFFF",
        ):
            source = f"class Host:\n    def run(self) -> None:\n        x = {text}\n"
            with (
                self.subTest(text=text),
                self.assertRaisesRegex(JasminCompilerError, "does not fit in 64 bits"),
            ):
                _ = _compiled_class(source)

    def test_rejects_non_numeric_binop(self) -> None:
        with self.assertRaises(JasminCompilerError) as raised:
            _ = _compiled_class(
                "\n".join(
                    (
                        "class Host:",
                        "    def run(self, label: str) -> None:",
                        "        mixed = label + 1.5",
                        "",
                    )
                )
            )
        self.assertIn("arithmetic needs int or float", str(raised.exception))
        with self.assertRaises(JasminCompilerError) as raised:
            _ = _compiled_class(
                "\n".join(
                    (
                        "class Host:",
                        "    def scale(self, label: str) -> None:",
                        "        half = label / 2",
                        "",
                    )
                )
            )
        self.assertIn("arithmetic needs int or float", str(raised.exception))
