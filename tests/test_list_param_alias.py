"""Unit tests for list[T] parameter aliasing and $grown[T] promotion."""

from __future__ import annotations

import unittest

from _compile_helpers import _compiled_with_stdlib

from Py2APK.compiler_j import JasminCompilerError


class ListParamAliasTests(unittest.TestCase):
    def test_readonly_list_param_keeps_array_descriptor(self) -> None:
        text = _compiled_with_stdlib(
            "def total(xs: list[int]) -> int:\n"
            "    s = 0\n"
            "    for v in xs:\n"
            "        s += v\n"
            "    return s\n"
        )
        self.assertIn(".method public static total([I)I", text)

    def test_mutating_list_param_promotes_to_arraylist(self) -> None:
        text = _compiled_with_stdlib(
            "def push(xs: list[int]) -> None:\n"
            "    xs.append(1)\n"
        )
        self.assertIn(".method public static push(Ljava/util/ArrayList;)V", text)

    def test_main_args_stays_string_array(self) -> None:
        text = _compiled_with_stdlib(
            "def main(args: list[str]) -> None:\n"
            "    print(len(args))\n"
        )
        self.assertIn(".method public static main([Ljava/lang/String;)V", text)

    def test_named_java_array_to_mutating_param_rejected(self) -> None:
        source = (
            "def push(xs: list[str]) -> None:\n"
            "    xs.append('x')\n"
            "def main(args: list[str]) -> None:\n"
            "    push(args)\n"
        )
        with self.assertRaises(JasminCompilerError) as raised:
            _ = _compiled_with_stdlib(source)
        self.assertIn("Java array", str(raised.exception))


if __name__ == "__main__":
    unittest.main()
