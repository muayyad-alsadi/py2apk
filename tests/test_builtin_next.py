"""Unit tests for next() and iter() lowering and rejections."""

from __future__ import annotations

import unittest

from _compile_helpers import _compiled_with_stdlib

from Py2APK.compiler_j import JasminCompilerError


class BuiltinNextTests(unittest.TestCase):
    def test_next_and_iter_rejections(self) -> None:
        cases = (
            ("next_0_args", "def f() -> None:\n    _ = next()\n", "next()"),
            ("next_3_args", "def f() -> None:\n    _ = next(iter([1]), 1, 2)\n", "next()"),
            ("next_kw", "def f() -> None:\n    _ = next(iter([1]), default=0)\n", "keyword"),
            ("next_non_iter", "def f() -> None:\n    _ = next([1, 2])\n", "iterator"),
            ("next_int", "def f() -> None:\n    _ = next(42)\n", "iterator"),
            ("iter_0_args", "def f() -> None:\n    _ = iter()\n", "iter()"),
            ("iter_3_args", "def f() -> None:\n    _ = iter([1], 2, 3)\n", "iter()"),
            ("iter_kw", "def f() -> None:\n    _ = iter([1], a=1)\n", "keyword"),
            ("iter_non_iterable", "def f() -> None:\n    _ = iter(42)\n", "iterable"),
        )
        for label, source, expected in cases:
            with (
                self.subTest(case=label),
                self.assertRaises(JasminCompilerError) as raised,
            ):
                _ = _compiled_with_stdlib(source)
            self.assertIn(expected, str(raised.exception).lower())


if __name__ == "__main__":
    unittest.main()
