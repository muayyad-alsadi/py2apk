"""Tests for untyped function scans and writer scan state."""

from __future__ import annotations

import ast
import unittest

from _compile_helpers import _compiled_with_stdlib

from Py2APK.compiler_j import JasminCompilerError
from Py2APK.compiler_j.passes import lower, processor_off, run_pass2
from Py2APK.compiler_j.passes.facts import FunctionFacts, get_function_facts


def format_function_facts(tree: ast.AST) -> str:
    """Format attached pass-2 function facts for every function in *tree*."""
    lines: list[str] = []
    for node in ast.walk(tree):
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
            facts = get_function_facts(node)
            lines.append(f"{node.name}: {facts!r}")
    return "\n".join(lines)


class WriterScansRefusedTests(unittest.TestCase):
    """Programs refused by scan checks that baseline snapshots do not cover."""

    def test_lambda_capturing_reassigned_local_is_boxed(self) -> None:
        source = (
            "def f() -> int:\n"
            "    x = 1\n"
            "    x = 2\n"
            "    g = lambda: x\n"
            "    return g()\n"
        )
        self.assertTrue(_compiled_with_stdlib(source))
        with (
            processor_off("closures_nested"),
            self.assertRaises(JasminCompilerError) as ctx,
        ):
            _compiled_with_stdlib(source)
        self.assertIn("reassigned", str(ctx.exception).lower())

    def test_lambda_capturing_loop_variable_is_boxed(self) -> None:
        source = (
            "def f() -> int:\n"
            "    g = lambda: 0\n"
            "    for i in range(2):\n"
            "        g = lambda: i\n"
            "    return g()\n"
        )
        self.assertTrue(_compiled_with_stdlib(source))
        with (
            processor_off("closures_nested"),
            self.assertRaises(JasminCompilerError) as ctx,
        ):
            _compiled_with_stdlib(source)
        self.assertIn("reassigned", str(ctx.exception).lower())

    def test_lambda_capturing_reassigned_parameter_is_boxed(self) -> None:
        source = (
            "def f(x: int) -> int:\n"
            "    x = x + 1\n"
            "    g = lambda: x\n"
            "    return g()\n"
        )
        self.assertTrue(_compiled_with_stdlib(source))
        with (
            processor_off("closures_nested"),
            self.assertRaises(JasminCompilerError) as ctx,
        ):
            _compiled_with_stdlib(source)
        self.assertIn("reassigned", str(ctx.exception).lower())


class FunctionFactsTests(unittest.TestCase):
    """Direct tests for pass-2 function_facts attachment and isolation."""

    def test_function_facts_attached_and_idempotent(self) -> None:
        source = (
            "def f(a: int) -> int:\n"
            "    x = 1\n"
            "    x = 2\n"
            "    y = 3\n"
            "    return x + y + a\n"
            "async def g() -> int:\n"
            "    return 1\n"
        )
        tree = lower(ast.parse(source))
        funcs = {
            n.name: n
            for n in ast.walk(tree)
            if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)
        }
        f_facts = get_function_facts(funcs["f"])
        g_facts = get_function_facts(funcs["g"])
        self.assertEqual(f_facts.non_final, frozenset({"x"}))
        self.assertFalse(f_facts.is_async)
        self.assertEqual(g_facts, FunctionFacts(non_final=frozenset(), is_async=True))
        self.assertIn("f:", format_function_facts(tree))

        run_pass2(tree)
        self.assertEqual(get_function_facts(funcs["f"]), f_facts)
        self.assertEqual(get_function_facts(funcs["g"]), g_facts)

    def test_list_facts_and_field_list_mark(self) -> None:
        from Py2APK.compiler_j.passes.facts import is_field_list

        source = (
            "class Box:\n"
            "    def __init__(self) -> None:\n"
            "        self.items = [1, 2]\n"
            "        xs = [1]\n"
            "        xs.append(2)\n"
        )
        tree = lower(ast.parse(source))
        lists = [n for n in ast.walk(tree) if isinstance(n, ast.List)]
        self.assertTrue(any(is_field_list(n) for n in lists))
        init_fn = next(
            n
            for n in ast.walk(tree)
            if isinstance(n, ast.FunctionDef) and n.name == "__init__"
        )
        facts = get_function_facts(init_fn)
        self.assertIn("xs", facts.list_mutated)
        self.assertIn("xs", dict(facts.list_origins))

    def test_unclear_names_fact_and_hints(self) -> None:
        source = (
            "def f() -> int:\n"
            "    items = []\n"
            "    items.append(1)\n"
            "    x = None\n"
            "    x = 0\n"
            "    return len(items) + (0 if x is None else x)\n"
        )
        tree = lower(ast.parse(source))
        fn = tree.body[0]
        assert isinstance(fn, ast.FunctionDef)
        facts = get_function_facts(fn)
        self.assertIn("items", facts.unclear_names)
        self.assertIn("x", facts.unclear_names)

    def test_async_local_hints_do_not_leak(self) -> None:
        source = (
            "async def make_text() -> str:\n"
            "    val = None\n"
            "    val = 'ok'\n"
            "    return val\n"
            "def use_int() -> int:\n"
            "    val = 42\n"
            "    return val\n"
        )
        jasmin = _compiled_with_stdlib(source, promise=True)
        self.assertIn(".method public static use_int()I", jasmin)

    def test_processor_off_function_facts_raises_internal_error(self) -> None:
        source = "def f() -> int:\n    return 1\n"
        with processor_off("function_facts"):
            tree = lower(ast.parse(source))
            fn = tree.body[0]
            assert isinstance(fn, ast.FunctionDef)
            with self.assertRaises(RuntimeError) as ctx:
                get_function_facts(fn)
            self.assertIn("function_facts", str(ctx.exception))
            with self.assertRaises(RuntimeError) as compile_ctx:
                _compiled_with_stdlib(source)
            self.assertIn("function_facts", str(compile_ctx.exception))

    def test_per_function_non_final_isolation(self) -> None:
        source = (
            "from collections.abc import Callable\n"
            "def apply(fn: Callable[[int], int], v: int) -> int:\n"
            "    return fn(v)\n"
            "def first() -> int:\n"
            "    x = 1\n"
            "    x = 2\n"
            "    return x\n"
            "def second() -> int:\n"
            "    x = 10\n"
            "    return apply(lambda y: x + y, 5)\n"
        )
        jasmin = _compiled_with_stdlib(source)
        self.assertIn(".method public static second", jasmin)
