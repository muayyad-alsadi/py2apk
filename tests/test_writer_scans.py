"""Tests for untyped function scans and writer scan state."""

from __future__ import annotations

import ast
import unittest

from _compile_helpers import _compiled_with_stdlib

from Py2APK.compiler_j import JasminCompilerError


def format_function_facts(tree: ast.AST) -> str:
    """Format attached pass-2 function facts for every function in *tree*."""
    lines: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            facts = getattr(node, "_py2apk_function_facts", None)
            lines.append(f"{node.name}: {facts!r}")
    return "\n".join(lines)


class WriterScansRefusedTests(unittest.TestCase):
    """Programs refused by scan checks that baseline snapshots do not cover."""

    def test_lambda_capturing_reassigned_local_is_refused(self) -> None:
        source = (
            "def f() -> list[int]:\n"
            "    x = 1\n"
            "    x = 2\n"
            "    xs = [3, 1, 2]\n"
            "    return sorted(xs, key=lambda y: x + y)\n"
        )
        with self.assertRaises(JasminCompilerError) as ctx:
            _compiled_with_stdlib(source)
        self.assertIn("reassigned", str(ctx.exception).lower())

    def test_lambda_capturing_loop_variable_is_refused(self) -> None:
        source = (
            "def f() -> list[int]:\n"
            "    xs = [3, 1, 2]\n"
            "    out = xs\n"
            "    for i in range(2):\n"
            "        out = sorted(xs, key=lambda y: i + y)\n"
            "    return out\n"
        )
        with self.assertRaises(JasminCompilerError) as ctx:
            _compiled_with_stdlib(source)
        self.assertIn("reassigned", str(ctx.exception).lower())

    def test_lambda_capturing_reassigned_parameter_is_refused(self) -> None:
        source = (
            "def f(x: int) -> list[int]:\n"
            "    x = x + 1\n"
            "    xs = [3, 1, 2]\n"
            "    return sorted(xs, key=lambda y: x + y)\n"
        )
        with self.assertRaises(JasminCompilerError) as ctx:
            _compiled_with_stdlib(source)
        self.assertIn("reassigned", str(ctx.exception).lower())
