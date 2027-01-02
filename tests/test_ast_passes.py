"""Tests for the two-pass AST lowering framework and its processors."""

from __future__ import annotations

import ast
import os
import re
import subprocess
import sys
import unittest
from pathlib import Path

from _compile_helpers import _compiled_with_stdlib
from test_python_idioms import _run_program

from Py2APK.compiler_j import JasminCompilerError
from Py2APK.compiler_j.passes import (
    Ctx,
    lower,
    processor_names,
    processor_off,
    register_processor,
    run_pass2,
)
from Py2APK.compiler_j.passes.scope import is_bound_locally, is_builtin_shadowed
from Py2APK.compiler_j.types import _ExcArg, _ExitTrue

_IDIOMS = Path(__file__).parent / "idioms"
_TEMPLATES = Path(__file__).resolve().parent.parent / "templates"


def _norm_temps(text: str) -> str:
    """Normalize generated temporary names to deterministic placeholders."""
    seen: dict[str, str] = {}

    def _repl(match: re.Match[str]) -> str:
        raw = match.group(0)
        if raw not in seen:
            seen[raw] = f"$t{len(seen) + 1}"
        return seen[raw]

    return re.sub(r"\$[A-Za-z_][A-Za-z0-9_]*", _repl, text)


def _validate_ast(test: unittest.TestCase, tree: ast.AST) -> None:
    """Check every node has lineno (if applicable), valid ctx, and no sharing."""
    seen: set[int] = set()

    def _check(node: ast.AST, expected_ctx: type[ast.expr_context] | None) -> None:
        if not isinstance(
            node, (ast.expr_context, ast.operator, ast.unaryop, ast.boolop, ast.cmpop)
        ):
            nid = id(node)
            test.assertNotIn(nid, seen, f"Shared AST node: {ast.dump(node)}")
            seen.add(nid)
        if "lineno" in node._attributes:
            test.assertTrue(
                hasattr(node, "lineno") and isinstance(node.lineno, int),
                f"Missing lineno on {ast.dump(node)}",
            )
        if expected_ctx is not None and isinstance(
            node, (ast.Name, ast.Attribute, ast.Subscript, ast.List, ast.Tuple, ast.Starred)
        ):
            test.assertIsInstance(
                node.ctx,
                expected_ctx,
                f"Bad ctx on {ast.dump(node)}: expected {expected_ctx.__name__}",
            )
        store_target = isinstance(
            node,
            (
                ast.AugAssign,
                ast.AnnAssign,
                ast.For,
                ast.AsyncFor,
                ast.NamedExpr,
                ast.comprehension,
            ),
        )
        for field, value in ast.iter_fields(node):
            if field in {"annotation", "returns"}:
                continue
            child_ctx: type[ast.expr_context] | None = None
            if (
                (isinstance(node, ast.Assign) and field == "targets")
                or (store_target and field == "target")
                or (isinstance(node, ast.withitem) and field == "optional_vars")
            ):
                child_ctx = ast.Store
            elif isinstance(node, ast.Delete) and field == "targets":
                child_ctx = ast.Del
            elif isinstance(node, (ast.List, ast.Tuple, ast.Starred)) and field in {
                "elts",
                "value",
            }:
                child_ctx = type(node.ctx)
            elif field != "ctx":
                child_ctx = ast.Load
            if isinstance(value, ast.AST):
                _check(value, child_ctx)
            elif isinstance(value, list):
                for item in value:
                    if isinstance(item, ast.AST):
                        _check(item, child_ctx)

    _check(tree, None)


_REWRITE_CASES: list[tuple[str, str]] = [
    (
        "def f(d: dict[str, int], k: str) -> None:\n    del d[k]\n",
        "def f(d: dict[str, int], k: str) -> None:\n    d.pop(k)",
    ),
    (
        "def f(x: int) -> None:\n    assert x > 0\n",
        "def f(x: int) -> None:\n    if not x > 0:\n        raise AssertionError()",
    ),
    (
        "def f(x: int, m: list[int]) -> None:\n    assert x > 0, m\n",
        "def f(x: int, m: list[int]) -> None:\n    if not x > 0:\n        raise AssertionError(str(m))",
    ),
    (
        "def f(a: int, b: int) -> tuple[int, int]:\n    return divmod(a, b)\n",
        "def f(a: int, b: int) -> tuple[int, int]:\n    return (a // b, a % b)",
    ),
    (
        "def f(xs: list[int]) -> list[int]:\n    return list(filter(None, xs))\n",
        "def f(xs: list[int]) -> list[int]:\n    return [_item for _item in [$t1 for $t1 in xs if $t1]]",
    ),
    (
        "def f(x: int, items: list[int]) -> bool:\n    return 1 < x in items\n",
        "def f(x: int, items: list[int]) -> bool:\n    return 1 < x and x in items",
    ),
    (
        "def f(a: list[int], b: list[int]) -> list[int]:\n    return map(lambda x, y: x + y, a, b)\n",
        "def f(a: list[int], b: list[int]) -> list[int]:\n    return [$t1 + $t2 for $t1, $t2 in zip(a, b)]",
    ),
    (
        "def f(xs: list[int]) -> dict[int, int]:\n    return dict((x, x) for x in xs)\n",
        "def f(xs: list[int]) -> dict[int, int]:\n    return {x: x for x in xs}",
    ),
    (
        "def f(xs: list[int], ys: list[int]) -> None:\n    xs.extend(y for y in ys)\n",
        "def f(xs: list[int], ys: list[int]) -> None:\n    xs.extend([y for y in ys])",
    ),
]

_CONTAINER_CASES: list[tuple[str, str]] = [
    (
        "def f(a: int, b: int) -> float:\n    return pow(a, b)\n",
        "def f(a: int, b: int) -> float:\n    return a ** b",
    ),
    (
        "def f(x: int) -> bool:\n    return x in {} or x not in set()\n",
        "def f(x: int) -> bool:\n    return False or True",
    ),
    (
        "def f(xs: list[int]) -> tuple[int, ...]:\n    return (*xs,)\n",
        "def f(xs: list[int]) -> tuple[int, ...]:\n    return tuple([_item for _item in xs])",
    ),
    (
        "def f() -> int:\n    return len({}) + len(set()) + len(())\n",
        "def f() -> int:\n    return 0 + 0 + 0",
    ),
    (
        "def f(xs: list[int]) -> dict[int, int]:\n    return dict.fromkeys(xs, 0)\n",
        "def f(xs: list[int]) -> dict[int, int]:\n    return {$t1: 0 for $t1 in xs}",
    ),
    (
        "def f(xs: list[int]) -> dict[int, list[int]]:\n    return dict.fromkeys(xs, [])\n",
        "def f(xs: list[int]) -> dict[int, list[int]]:\n"
        "    return {$t1: $t2 for $t2 in [[]] for $t1 in xs}",
    ),
    (
        "def f(d: dict[str, int]) -> None:\n    d.update(b=2)\n",
        "def f(d: dict[str, int]) -> None:\n    d.update({'b': 2})",
    ),
    (
        "def f(s: set[int], a: list[int]) -> set[int]:\n    return s.union(a, s)\n",
        "def f(s: set[int], a: list[int]) -> set[int]:\n    return s.union(a).union(s)",
    ),
    (
        "def f(s: set[int], a: list[int]) -> None:\n    s.difference_update(a, s)\n",
        "def f(s: set[int], a: list[int]) -> None:\n"
        "    s.difference_update({_item for _item in a}.union(s))",
    ),
    (
        "def f(s: set[int]) -> set[int]:\n    return s.union()\n",
        "def f(s: set[int]) -> set[int]:\n    return s.copy()",
    ),
    (
        "def f(xs: list[int]) -> tuple[int, ...]:\n    return tuple(xs) + tuple()\n",
        "def f(xs: list[int]) -> tuple[int, ...]:\n"
        "    return tuple([_item for _item in xs]) + ()",
    ),
    (
        "def f(xs: list[int]) -> int:\n    return min(xs, key=len, default=0)\n",
        "def f(xs: list[int]) -> int:\n"
        "    return min(sorted(xs, key=lambda _item: len(_item), reverse=False)[:1],"
        " default=0)",
    ),
    (
        "def f(xs: list[tuple[str, int]]) -> dict[str, int]:\n    return dict(xs)\n",
        "def f(xs: list[tuple[str, int]]) -> dict[str, int]:\n"
        "    return {$t1: $t2 for $t1, $t2 in xs}",
    ),
]

_UNCHANGED_CASES: list[str] = [
    "def f(a: int, b: int, m: int) -> int:\n    return pow(a, b, m)\n",
    "def pow(a: int, b: int) -> int:\n    return a\ndef f() -> int:\n    return pow(1, 2)\n",
    "def f(x: int, s: set[int]) -> bool:\n    return x in s\n",
    "def f(s: set[int]) -> bool:\n    return len(s) in set()\n",
    "def f(len: Store) -> int:\n    return len({})\n",
    "def f(xs: list[int]) -> tuple[int, ...]:\n    return tuple([x for x in xs])\n",
    "def f(s: set[int], a: set[int]) -> set[int]:\n    return s.union(a)\n",
    "def f(d: dict[str, int], e: dict[str, int]) -> None:\n    d.update(e)\n",
    "def f(d: Store) -> None:\n    d.update(b=2)\n",
    "def f(dict: Store, xs: list[int]) -> None:\n    dict.fromkeys(xs)\n",
    "def f(x: int) -> bool:\n    return 1 < x < 3\n",
    "def f(xs: list[int]) -> list[int]:\n    return map(g, xs)\n",
    "def f(xs: list[int]) -> list[int]:\n    return filter(g, xs)\n",
    "def f(x: int) -> None:\n    del x\n",
    "def f(rows: list[tuple[int, int]]) -> None:\n    for a, b in rows:\n        print(a, b)\n",
    "def f(rows: list[int]) -> None:\n    for i, x in enumerate(rows):\n        print(i, x)\n",
    "async def f(xs: list[int]):\n    yield from xs\n",
    "def f(x: list[int]) -> None:\n    match x:\n        case [a, b]:\n            print(a, b)\n",
]


class AstPassesTests(unittest.TestCase):
    def test_rewrite_table(self) -> None:
        for source, expected in (*_REWRITE_CASES, *_CONTAINER_CASES):
            with self.subTest(source=source):
                tree = lower(ast.parse(source))
                _validate_ast(self, tree)
                self.assertEqual(_norm_temps(ast.unparse(tree)), expected)

    def test_negative_cases_unchanged(self) -> None:
        for source in _UNCHANGED_CASES:
            with self.subTest(source=source):
                before = ast.parse(source)
                after = lower(ast.parse(source))
                _validate_ast(self, after)
                # Strip type annotations added by infer_types? None of these lack them.
                self.assertEqual(ast.dump(before), ast.dump(after))

    def test_idempotence_on_idioms_and_templates(self) -> None:
        from Py2APK.compiler_j.passes.facts import get_function_facts

        files = sorted(_IDIOMS.glob("*.py")) + sorted(_TEMPLATES.rglob("*.py"))
        self.assertGreater(len(files), 50)
        for path in files:
            with self.subTest(path=str(path)):
                src = path.read_text(encoding="utf-8")
                once = lower(ast.parse(src, filename=str(path)), source=path)
                _validate_ast(self, once)
                dump1 = ast.dump(once)
                facts1 = {
                    (node.name, node.lineno): get_function_facts(node)
                    for node in ast.walk(once)
                    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
                }
                twice = run_pass2(once, source=path)
                self.assertEqual(dump1, ast.dump(twice))
                facts2 = {
                    (node.name, node.lineno): get_function_facts(node)
                    for node in ast.walk(twice)
                    if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
                }
                self.assertEqual(facts1, facts2)

    def test_duplicate_registration_raises(self) -> None:
        existing = processor_names()[0]
        with self.assertRaises(ValueError):
            register_processor(
                existing,
                lambda _n, _c: False,
                lambda n, _c: n,
            )

    def test_error_includes_processor_name_and_line(self) -> None:
        ctx = Ctx(source=Path("demo.py"), processor="my_proc")
        node = ast.parse("x = 1\ny = 2\n").body[1]
        with self.assertRaises(JasminCompilerError) as raised:
            ctx.error(node, "bad form")
        msg = str(raised.exception)
        self.assertIn("my_proc", msg)
        self.assertIn("demo.py:2", msg)
        self.assertIn("bad form", msg)

    def test_processor_off_restores_state(self) -> None:
        src = "def f(d: dict[str, int], k: str) -> None:\n    del d[k]\n"
        with processor_off("del_subscript"):
            off_tree = lower(ast.parse(src))
            self.assertIn("del d[k]", ast.unparse(off_tree))
        on_tree = lower(ast.parse(src))
        self.assertIn("d.pop(k)", ast.unparse(on_tree))

    def test_registration_order(self) -> None:
        names = processor_names()
        self.assertLess(names.index("builtin_key"), names.index("made_container"))
        self.assertLess(names.index("made_container"), names.index("reads_all_items"))
        self.assertLess(names.index("async_with"), names.index("closures_nested"))
        self.assertLess(names.index("async_with"), names.index("function_facts"))
        self.assertEqual(names[-1], "function_facts")

    def test_assert_messages_match_cpython(self) -> None:
        source = """\
def check_assert(kind: int) -> str:
    try:
        if kind == 0:
            assert False
        elif kind == 1:
            assert False, "bad"
        elif kind == 2:
            assert False, 42
        elif kind == 3:
            assert False, True
        elif kind == 4:
            assert False, None
        else:
            assert False, [1, 2]
    except AssertionError as exc:
        return str(exc)
    return "ok"

def main(args: list[str]) -> None:
    for i in range(6):
        print(i, check_assert(i))
"""
        out = _run_program(self, source)
        self.assertEqual(
            out,
            "0 \n1 bad\n2 42\n3 True\n4 None\n5 [1, 2]\n",
        )

    def test_divmod_eval_order_in_control_flow(self) -> None:
        source = """\
from collections.abc import Callable

class Log:
    def __init__(self) -> None:
        self.items: str = ""

    def trace(self, v: int) -> int:
        self.items = f"{self.items},{v}" if self.items else str(v)
        return v

def main(args: list[str]) -> None:
    log = Log()
    # Inside while test
    n = 1
    while n > 0 and divmod(log.trace(7), log.trace(3)) == (2, 1):
        n -= 1
    # Inside short-circuit and / or
    _ = False and divmod(log.trace(9), log.trace(2)) == (4, 1)
    _ = True or divmod(log.trace(9), log.trace(2)) == (4, 1)
    # Inside IfExp
    pair = divmod(log.trace(10), log.trace(4)) if n == 0 else divmod(log.trace(99), log.trace(5))
    # Inside list comprehension
    pairs = [divmod(log.trace(x), log.trace(2)) for x in [5, 6]]
    # Inside lambda
    fn: Callable[[int], tuple[int, int]] = lambda a: divmod(log.trace(a), log.trace(3))
    q, r = pair
    fq, fr = fn(8)
    print(q, r, pairs[0][0], pairs[0][1], pairs[1][0], pairs[1][1], fq, fr, log.items)
"""
        out = _run_program(self, source)
        self.assertEqual(
            out,
            "2 2 2 1 3 0 2 2 7,3,10,4,5,2,6,2,8,3\n",
        )

    def test_math_from_import_rejects_unknown_and_specials(self) -> None:
        for name in ("inf", "nan"):
            source = f"from math import {name}\ndef main(args: list[str]) -> None:\n    print({name})\n"
            with self.subTest(name=name):
                _ = _compiled_with_stdlib(source)
        source = "from math import no_such_name\ndef main(args: list[str]) -> None:\n    pass\n"
        with self.assertRaises(JasminCompilerError) as raised:
            _ = _compiled_with_stdlib(source)
        self.assertIn("unsupported import math.no_such_name", str(raised.exception))

    def test_closures_errors_and_hints(self) -> None:
        cases = (
            (
                "decorated_inner",
                "def outer() -> None:\n"
                "    @staticmethod\n"
                "    def inner() -> None:\n"
                "        pass\n",
                "decorators on nested functions are not supported",
            ),
            (
                "local_class",
                "def outer() -> None:\n"
                "    class Local:\n"
                "        x: int = 1\n",
                "local classes inside functions are not supported",
            ),
            (
                "unclear_captured_type",
                "def outer() -> None:\n"
                "    x = []\n"
                "    def inner() -> int:\n"
                "        return len(x)\n"
                "    inner()\n",
                "cannot infer type of captured variable 'x'",
            ),
            (
                "unclear_genexpr_elem",
                "def outer(xs: list[int]) -> None:\n"
                "    g = (unknown_fn(x) for x in xs)\n",
                "from collections.abc import Iterator",
            ),
            (
                "unannotated_global_none",
                "cur = None\n"
                "def f() -> None:\n    global cur\n    cur = 1\n",
                "requires a type annotation",
            ),
            (
                "cross_module_global_untyped",
                "from other import count\n"
                "def f() -> None:\n    global count\n    count = unknown_val\n",
                "cannot infer type of imported mutable global 'count'",
            ),
        )
        for label, source, expected in cases:
            with (
                self.subTest(case=label),
                self.assertRaises(JasminCompilerError) as raised,
            ):
                lower(ast.parse(source))
            self.assertIn(expected, str(raised.exception))


class AsyncWithPassTests(unittest.TestCase):
    def test_async_with_lowers_to_nested_try_and_finally(self) -> None:
        source = (
            "async def f(a: int, b: int) -> None:\n"
            "    async with open_a(a) as x, open_b(b) as y:\n"
            "        print(x, y)\n"
        )
        tree = lower(ast.parse(source))
        _validate_ast(self, tree)
        func = tree.body[0]
        assert isinstance(func, ast.AsyncFunctionDef)
        stmts = func.body
        self.assertEqual(len(stmts), 4)
        outer = stmts[3]
        assert isinstance(outer, ast.Try)
        self.assertIsInstance(outer.body[0], ast.Assign)
        inner = next(item for item in outer.body if isinstance(item, ast.Try))
        assert isinstance(inner, ast.Try)
        self.assertIsInstance(inner.body[0], ast.Assign)
        self.assertEqual(len(outer.handlers), 1)
        name = outer.handlers[0].name
        assert name is not None
        self.assertEqual(name[:1], "$")
        kind = outer.handlers[0].type
        assert isinstance(kind, ast.Name)
        self.assertEqual(kind.id, "BaseException")
        self.assertTrue(outer.finalbody)
        self.assertTrue(inner.finalbody)
        self.assertTrue(any(isinstance(node, _ExitTrue) for node in ast.walk(tree)))
        self.assertTrue(any(isinstance(node, _ExcArg) for node in ast.walk(tree)))
        names = {
            node.id
            for node in ast.walk(tree)
            if isinstance(node, ast.Name) and node.id.startswith("$")
        }
        self.assertTrue({"$mgr1", "$entered2", "$ok3", "$exc4"} <= names)
        dump = ast.dump(tree)
        run_pass2(tree)
        self.assertEqual(dump, ast.dump(tree))

    def test_async_with_negative_and_scope_errors(self) -> None:
        source = "async def f() -> None:\n    async with open_a():\n        pass\n"
        off_tree = lower(ast.parse(source), disabled=("async_with",))
        self.assertTrue(
            any(isinstance(node, ast.AsyncWith) for node in ast.walk(off_tree))
        )
        with (
            self.subTest(case="outside_async"),
            self.assertRaises(JasminCompilerError) as raised,
        ):
            _ = lower(
                ast.parse(
                    "def f() -> None:\n    async with open_a():\n        pass\n"
                )
            )
        self.assertIn(
            "async with is only supported inside async def", str(raised.exception)
        )


class TextFormatsPassTests(unittest.TestCase):
    def test_registration_order_before_closures_and_facts(self) -> None:
        names = processor_names()
        closures_idx = names.index("closures_nested")
        facts_idx = names.index("function_facts")
        for name in (
            "format_builtin",
            "str_format",
            "str_format_map",
            "percent_format",
        ):
            idx = names.index(name)
            self.assertLess(idx, closures_idx)
            self.assertLess(idx, facts_idx)

    def test_lowers_and_is_idempotent(self) -> None:
        cases = (
            "def f(n: int, s: str) -> str:\n    return '{0:04d} {1!r}'.format(n, s)\n",
            "def f(m: dict[str, str]) -> str:\n    return '{name}!'.format_map(m)\n",
            "def f(x: float) -> str:\n    return format(x, '.2f')\n",
            "def f(m: dict[str, int]) -> str:\n    return '%(n)04d!' % m\n",
            "def f(w: int, n: int) -> str:\n    return '%*d' % (w, n)\n",
            "def f(p: int, x: float) -> str:\n    return '%.*f' % (p, x)\n",
        )
        for source in cases:
            with self.subTest(source=source):
                tree = lower(ast.parse(source))
                _validate_ast(self, tree)
                self.assertTrue(
                    any(isinstance(node, ast.JoinedStr) for node in ast.walk(tree))
                )
                dump = ast.dump(tree)
                run_pass2(tree)
                self.assertEqual(dump, ast.dump(tree))

    def test_leaves_shadowed_format_and_non_literal_receivers_unchanged(self) -> None:
        cases = (
            "def format(x: int) -> str:\n    return str(x)\n"
            "def f(x: int) -> str:\n    return format(x)\n",
            "def f(x: str) -> str:\n    return String.format('%s', x)\n",
        )
        for source in cases:
            with self.subTest(source=source):
                before = ast.dump(ast.parse(source))
                after = ast.dump(lower(ast.parse(source)))
                self.assertEqual(before, after)

    def test_rejects_unsupported_text_format_forms(self) -> None:
        rejected = {
            "non_str_format_spec": (
                "def f(x: int) -> str:\n    return format(x, 5)\n",
                "str",
            ),
            "mixed_auto_manual": (
                "def f() -> str:\n    return '{} {0}'.format(1, 2)\n",
                "switch from automatic",
            ),
            "missing_index": (
                "def f() -> str:\n    return '{2}'.format(1)\n",
                "out of range",
            ),
            "missing_name": (
                "def f() -> str:\n    return '{missing}'.format(a=1)\n",
                "missing keyword",
            ),
            "malformed_brace": (
                "def f() -> str:\n    return '{unclosed'.format(1)\n",
                "expected '}'",
            ),
            "mixed_mapping_positional_pct": (
                "def f(m: dict[str, str]) -> str:\n    return '%(k)s %s' % m\n",
                "cannot mix mapping",
            ),
            "mapping_star_width": (
                "def f(m: dict[str, int]) -> str:\n    return '%(k)*d' % m\n",
                "cannot be combined",
            ),
            "tuple_var_wrong_arity_few": (
                "def f(t: tuple[int]) -> str:\n    return '%d %s' % t\n",
                "not enough arguments",
            ),
            "tuple_var_wrong_arity_many": (
                "def f(t: tuple[int, int]) -> str:\n    return '%s' % t\n",
                "not all arguments",
            ),
        }
        for label, (source, needle) in rejected.items():
            with (
                self.subTest(case=label),
                self.assertRaisesRegex(JasminCompilerError, needle),
            ):
                _ = lower(ast.parse(source))

    def test_const_format_templates_idempotence_order_and_rejections(self) -> None:
        from Py2APK.compiler_j.passes import processor_names, run_pass2

        names = processor_names()
        self.assertLess(names.index("const_template"), names.index("format_builtin"))

        src = (
            'FMT = "x={}"\n'
            'SPEC = ">5.2f"\n'
            "def f(n: int, v: float) -> str:\n"
            '    return FMT.format(n) + format(v, SPEC) + f"{v:{SPEC}}"\n'
        )
        once = lower(ast.parse(src))
        twice = run_pass2(ast.parse(ast.unparse(once)))
        self.assertEqual(ast.dump(once), ast.dump(twice))

        global_src = (
            'FMT = "x={}"\n'
            "def f(n: int) -> str:\n"
            "    global FMT\n"
            '    FMT = "y={}"\n'
            "    return FMT.format(n)\n"
        )
        lowered_global = ast.unparse(lower(ast.parse(global_src)))
        self.assertIn("str_format(", lowered_global)

        bad_src = (
            'BAD = "x={"\n'
            "def f(n: int) -> str:\n"
            "    return BAD.format(n)\n"
        )
        with self.assertRaises(JasminCompilerError) as raised:
            _ = lower(ast.parse(bad_src))
        self.assertIn(":3:", str(raised.exception))


class AwaitSuspendPassTests(unittest.TestCase):
    def test_registration_order(self) -> None:
        names = processor_names()
        self.assertIn("await_suspend", names)
        self.assertLess(names.index("chained_assign"), names.index("await_suspend"))
        self.assertLess(names.index("await_suspend"), names.index("closures_nested"))
        self.assertEqual(names[-1], "function_facts")

    def test_lifts_await_in_expressions_and_control_flow(self) -> None:
        src = """\
async def f(a: int, b: int) -> int:
    x = (await g(1)) + (await g(2))
    y = (await g(3)) and (await g(4))
    z = (await g(5)) if a > 0 else (await g(6))
    ok = (await g(1)) < (await g(2)) < (await g(3))
    while (await g(7)) > 0:
        x = x + 1
    else:
        x = x + 2
    vals = [await g(i) for i in range(3) if (await g(i)) > 0]
    return x + y + z + len(vals) + (1 if ok else 0)
"""
        lowered = lower(ast.parse(src))
        _validate_ast(self, lowered)
        fn = lowered.body[0]
        assert isinstance(fn, ast.AsyncFunctionDef)
        # No raw ast.Await should remain in the lowered async def.
        for node in ast.walk(fn):
            self.assertNotEqual(type(node), ast.Await)
        # Idempotent under a second pass.
        twice = run_pass2(lowered)
        self.assertEqual(ast.dump(lowered), ast.dump(twice))


class RegistryAndDeterminismTests(unittest.TestCase):
    def test_select_boxed_vars_deterministic_across_hash_seeds(self) -> None:
        src = (
            "def outer(n: int) -> int:\n"
            "    a: int = 1\n"
            "    b: int = 2\n"
            "    c: str = 'x'\n"
            "    def middle() -> int:\n"
            "        nonlocal a, b, c\n"
            "        d: int = 3\n"
            "        def inner() -> int:\n"
            "            nonlocal a, b, c, d\n"
            "            a = a + d\n"
            "            b = b + n\n"
            "            c = c + 'y'\n"
            "            d = d + 1\n"
            "            return a + b + len(c) + d\n"
            "        return inner()\n"
            "    return middle()\n"
        )
        script = (
            "import ast, sys\n"
            "from Py2APK.compiler_j.passes import lower\n"
            f"print(ast.dump(lower(ast.parse({src!r}))))\n"
        )
        dumps: list[str] = []
        for seed in ("1", "2", "3", "42"):
            env = dict(os.environ)
            env["PYTHONHASHSEED"] = seed
            done = subprocess.run(  # noqa: S603
                [sys.executable, "-c", script],
                env=env,
                check=True,
                capture_output=True,
                text=True,
            )
            dumps.append(done.stdout)
        for dump in dumps[1:]:
            self.assertEqual(dumps[0], dump)

    def test_one_scope_query_knows_every_binding_form(self) -> None:
        module_forms = (
            "def name(): pass",
            "class name: pass",
            "import a as name",
            "import name.b",
            "from a import b as name",
            "name = f",
            "name: int",
            "name, y = f",
            "[y, *name] = f",
            "for name in f: pass",
            "with f as name: pass",
            "if f:\n    name = 1",
            "try: pass\nexcept E as name: pass",
        )
        for source in module_forms:
            ctx = Ctx(None, ast.parse(source))
            with self.subTest(source=source):
                self.assertTrue(is_builtin_shadowed("name", ctx))
                self.assertFalse(is_bound_locally("name", ctx))
                self.assertFalse(is_builtin_shadowed("other", ctx))
        bound = (
            *(form for form in module_forms if form != "name: int"),
            "try: pass\nexcept E:\n    name = 1",
            "name += 1",
            "del name",
            "if (name := x): pass",
            "ys = [(name := y) for y in x]",
            "match x:\n    case 1:\n        name = 2",
            "match x:\n    case [name, *_]: pass",
            "match x:\n    case [*name]: pass",
            "match x:\n    case {**name}: pass",
            "match x:\n    case int() as name: pass",
        )
        unbound = (
            "print(name)",
            "ys = [name for name in x]",
            "def h():\n    name = 1",
            "f = lambda name: name",
            "class C:\n    name = 1",
            "global name\nname = 1",
        )
        for expected, forms in ((True, bound), (False, unbound)):
            for body in forms:
                text = "def g(x):\n" + "\n".join(
                    f"    {line}" for line in body.splitlines()
                )
                tree = ast.parse(text)
                func = tree.body[0]
                assert isinstance(func, ast.FunctionDef)
                by_stack = Ctx(None, tree, func_stack=[func])
                by_parents = Ctx(None, tree, parents=[(tree, "body"), (func, "body")])
                with self.subTest(body=body):
                    self.assertIs(is_bound_locally("name", by_stack), expected)
                    self.assertIs(is_bound_locally("name", by_parents), expected)

    def test_scope_query_sees_only_the_enclosing_comprehension(self) -> None:
        source = (
            'T: str = "%d"\n'
            "def g(ts: list[str], n: int) -> str:\n"
            "    ys = [T for T in ts]\n"
            "    return T % n\n"
        )
        text = ast.unparse(lower(ast.parse(source)))
        self.assertIn("[T for T in ts]", text)
        self.assertNotIn("T % n", text)
        self.assertNotIn("**", self._lowered("    ys = [pow(2, 3) for pow in fs]"))
        self.assertIn(
            "2 ** 3", self._lowered("    ys = [pow for pow in fs]\n    y = pow(2, 3)")
        )

    def _lowered(self, body: str) -> str:
        return ast.unparse(lower(ast.parse(f"def g(fs: list[int]) -> None:\n{body}\n")))

    def test_renamed_print_gets_every_item(self) -> None:
        call = "print(*xs)"
        define = f"def g(xs: list[str]) -> None:\n    {call}\n"
        local = (
            "def g(xs: list[str]) -> None:\n"
            f"    from m import show as print\n    {call}\n"
        )
        for source in (f"from m import show as print\n{define}", f"print = show\n{define}", local):
            with self.subTest(source=source):
                self.assertIn(call, ast.unparse(lower(ast.parse(source))))
        self.assertNotIn(call, ast.unparse(lower(ast.parse(define))))

    def test_math_constant_with_local_import_and_parameter(self) -> None:
        self.assertIn("3.14159", self._lowered("    import math\n    y = math.pi"))
        source = "import math\ndef g(math: Box) -> float:\n    return math.pi\n"
        self.assertIn("math.pi", ast.unparse(lower(ast.parse(source))))

    def test_registry_leaf_reexports_and_has_no_sibling_imports(self) -> None:
        from Py2APK.compiler_j import passes
        from Py2APK.compiler_j.passes import registry

        self.assertIs(passes.Ctx, registry.Ctx)
        self.assertIs(passes.register_processor, registry.register_processor)
        reg_path = Path(registry.__file__)
        tree = ast.parse(reg_path.read_text(encoding="utf-8"), filename=str(reg_path))
        for node in ast.walk(tree):
            if isinstance(node, ast.Import):
                for alias in node.names:
                    self.assertFalse(
                        alias.name.startswith("Py2APK.compiler_j.passes"),
                        f"registry.py imports sibling: {alias.name}",
                    )
            elif isinstance(node, ast.ImportFrom):
                self.assertEqual(node.level, 0, "registry.py uses relative import")
                mod = node.module or ""
                self.assertFalse(
                    mod.startswith("Py2APK.compiler_j.passes"),
                    f"registry.py imports from sibling: {mod}",
                )


class Pass2SyntaxChoresTests(unittest.TestCase):
    def test_pass2_syntax_chores_rewrites_shadowing_and_idempotence(self) -> None:
        import copy

        from Py2APK.compiler_j.passes import run_pass2

        src = (
            "import asyncio as aio\n"
            "from asyncio import to_thread as tt, create_task\n"
            "def f(xs: list[int], d: dict[str, int], t: tuple[int, int]) -> str:\n"
            "    sub = xs[slice(None, 3)]\n"
            "    d |= [(str(sub[0]), 1)]\n"
            "    fn = lambda a, b=2: a + b\n"
            "    _ = fn(1) + fn(1, 3)\n"
            "    return '%d %d %.*d' % (t[0], t[1], 3, 5) + ('%d %d' % t)\n"
            "async def g() -> int:\n"
            "    task = create_task(aio.sleep(0))\n"
            "    await task\n"
            "    return await tt(len, [1, 2])\n"
        )
        once = lower(ast.parse(src))
        twice = run_pass2(copy.deepcopy(once))
        self.assertEqual(ast.dump(once), ast.dump(twice))
        text = "\n".join(ast.unparse(s) for s in once.body)
        self.assertIn("xs[:3]", text)
        self.assertIn("asyncio._to_thread", text)
        self.assertIn("fmt_int", text)

        shadow_src = (
            "from asyncio import to_thread\n"
            "def f(xs: list[int]) -> int:\n"
            "    def to_thread(x: int) -> int:\n"
            "        return x\n"
            "    def slice(x: int) -> int:\n"
            "        return x\n"
            "    def map(a: int, b: int, c: int) -> int:\n"
            "        return a + b + c\n"
            "    def filter(a: int | None, b: int) -> int:\n"
            "        return b\n"
            "    return to_thread(1) + xs[slice(0)] + map(1, 2, 3) + filter(None, 4)\n"
        )
        shadowed_text = ast.unparse(lower(ast.parse(shadow_src)))
        self.assertNotIn("asyncio._to_thread", shadowed_text)
        self.assertNotIn("zip(", shadowed_text)
        self.assertIn("_to_thread", shadowed_text)
        self.assertIn("xs[$f_slice", shadowed_text)
        self.assertIn("$f_map", shadowed_text)
        self.assertIn("$f_filter", shadowed_text)

        for bad in (
            "def f(xs: list[int]) -> list[int]:\n    return xs[slice()]\n",
            "def f(xs: list[int]) -> list[int]:\n    return xs[slice(1, 2, 3, 4)]\n",
            "def f(xs: list[int]) -> list[int]:\n    return xs[slice(start=1)]\n",
            "def f(xs: list[int], a: list[int]) -> list[int]:\n    return xs[slice(*a)]\n",
        ):
            with self.subTest(bad=bad):
                out = ast.unparse(lower(ast.parse(bad)))
                self.assertIn("slice(", out)

    def test_class_annotation_chores_rejections(self) -> None:
        from _compile_helpers import _compiled_with_stdlib

        bad_cases = (
            (
                "order_without_eq",
                "from dataclasses import dataclass\n"
                "@dataclass(order=True, eq=False)\n"
                "class Bad:\n"
                "    x: int\n",
            ),
            (
                "non_bool_dc_flag",
                "from dataclasses import dataclass\n"
                "@dataclass(eq=1)\n"
                "class Bad:\n"
                "    x: int\n",
            ),
            (
                "deleter_extra_arg",
                "class Bad:\n"
                "    _x: int\n"
                "    @property\n"
                "    def x(self) -> int:\n"
                "        return self._x\n"
                "    @x.deleter\n"
                "    def x(self, v: int) -> None:\n"
                "        self._x = v\n",
            ),
            (
                "del_plain_field",
                "class Bad:\n"
                "    x: int\n"
                "    def clear(self) -> None:\n"
                "        del self.x\n",
            ),
            (
                "queue_two_args",
                "import asyncio\n"
                "def bad(q: asyncio.Queue[int, str]) -> None:\n"
                "    pass\n",
            ),
        )
        for label, src in bad_cases:
            with self.subTest(case=label), self.assertRaises(JasminCompilerError):
                _ = _compiled_with_stdlib(src)

    def test_cross_module_globals_jvm_parity(self) -> None:
        import subprocess
        import sys
        import tempfile

        from _compile_helpers import _alias_catalog, _find_jvm_tools

        from Py2APK.cli_compile import compile_project

        tools = _find_jvm_tools()
        if tools is None:
            self.skipTest("jasmin or JDK not available")
        jasmin_jar, _javac_bin, java_bin = tools
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp) / "app"
            (root / "src").mkdir(parents=True)
            (root / "AndroidManifest.xml").write_text(
                '<manifest package="app"/>\n', encoding="utf-8"
            )
            _ = _alias_catalog(root / "jars.db")
            (root / "src" / "shared.py").write_text(
                "count: int = 10\n"
                "def bump() -> None:\n"
                "    global count\n"
                "    count += 1\n"
                "def read() -> int:\n"
                "    return count\n",
                encoding="utf-8",
            )
            (root / "src" / "Main.py").write_text(
                "import shared\n"
                "from shared import count\n"
                "def local_rebind() -> None:\n"
                "    global count\n"
                "    count = 99\n"
                "def main(args: list[str]) -> None:\n"
                '    print("init", shared.count, shared.read(), count)\n'
                "    shared.count += 5\n"
                '    print("after_attr", shared.count, shared.read())\n'
                "    shared.bump()\n"
                '    print("after_bump", shared.count, shared.read())\n'
                "    local_rebind()\n"
                '    print("after_rebind", count, shared.count, shared.read())\n',
                encoding="utf-8",
            )
            self.assertEqual(compile_project(root), 0)
            classes = root / "classes"
            classes.mkdir()
            jfiles = sorted(str(p) for p in (root / ".py2apk" / "j").rglob("*.j"))
            subprocess.run(  # noqa: S603
                [java_bin, "-jar", str(jasmin_jar), "-d", str(classes), *jfiles],
                check=True,
            )
            jvm_out = subprocess.run(  # noqa: S603
                [java_bin, "-Xverify:all", "-cp", str(classes), "Main"],
                check=True,
                capture_output=True,
                text=True,
            ).stdout
            cpy_out = subprocess.run(  # noqa: S603
                [
                    sys.executable,
                    "-c",
                    "import sys; sys.path.insert(0, sys.argv[1]); import Main; Main.main([])",
                    str(root / "src"),
                ],
                check=True,
                capture_output=True,
                text=True,
            ).stdout
            self.assertEqual(jvm_out, cpy_out)


if __name__ == "__main__":
    unittest.main()
