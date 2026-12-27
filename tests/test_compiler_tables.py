"""The shared compiler tables: list changes and result types."""

from __future__ import annotations

import ast
import unittest

from Py2APK.compiler_j.list_changes import added_items, changed_names
from Py2APK.compiler_j.local_lists import collect_local_lists, tuple_locals
from Py2APK.compiler_j.methods import _METHODS_OF, BUILTIN_RESULTS, method_result
from Py2APK.compiler_j.types import _PARSE_METHODS

_LETTERS = {"c", "d", "entries", "k", "keys", "pair", "pop", "u", "v", "values", "x", "?"}


def _changed(source: str, *, items: bool = False) -> set[str]:
    nodes = ast.walk(ast.parse(source))
    return set().union(*(changed_names(node, items=items) for node in nodes))


class ListChangeTests(unittest.TestCase):
    def test_a_change_of_size_or_order(self) -> None:
        for source in (
            "xs.append(1)",
            "xs.sort()",
            "xs += ys",
            "del xs[0]",
            "del xs[:]",
            "xs[1:2] = ys",
        ):
            with self.subTest(source):
                self.assertEqual(_changed(source), {"xs"})

    def test_a_read_changes_nothing(self) -> None:
        for source in ("xs.count(1)", "ys = xs[1:]", "xs = ys", "del xs", "xs[0]"):
            with self.subTest(source):
                self.assertEqual(_changed(source, items=True), set())

    def test_a_new_item_counts_only_on_request(self) -> None:
        for source in ("xs[0] = 1", "xs[0] += 1"):
            with self.subTest(source):
                self.assertEqual(_changed(source), set())
                self.assertEqual(_changed(source, items=True), {"xs"})

    def test_what_fills_a_list(self) -> None:
        for source, spreads in (
            ("xs.append(v)", False),
            ("xs.insert(0, v)", False),
            ("xs.extend(v)", True),
            ("xs += v", True),
        ):
            with self.subTest(source):
                node = ast.parse(source).body[0]
                added = added_items(node.value if isinstance(node, ast.Expr) else node)
                assert added is not None
                self.assertEqual(ast.unparse(added.value), "v")
                self.assertEqual(added.spreads, spreads)


class LocalListTests(unittest.TestCase):
    def _growing(self, source: str, *, takes_array: bool) -> set[str]:
        lists = collect_local_lists(ast.parse(source).body)
        return lists.growing(lambda _call, _name, _roots: takes_array)

    def test_a_change_makes_all_aliases_grow(self) -> None:
        source = "xs = [1]\nif a:\n    ys = xs\nys.append(2)\nzs = [3]"
        self.assertEqual(self._growing(source, takes_array=True), {"xs", "ys"})

    def test_only_a_call_asks_the_writer(self) -> None:
        source = "xs = [1]\nf(xs)\nys = [2]"
        self.assertEqual(self._growing(source, takes_array=True), set())
        self.assertEqual(self._growing(source, takes_array=False), {"xs"})

    def test_a_field_and_a_lambda_make_a_list_grow(self) -> None:
        source = "xs = [1]\nself.xs = xs\nys = [2]\nf = lambda: ys\nzs = [3]"
        self.assertEqual(self._growing(source, takes_array=True), {"xs", "ys"})

    def test_tuples_from_annotations_and_values(self) -> None:
        source = (
            "def pair() -> tuple[int, int]: ...\n"
            "def f(a: tuple[int, ...], b: int, *rest: int):\n"
            "    c = pair()\n"
            "    d, e = c, [1]\n"
            "    g = d + (1,)\n"
        )
        tree = ast.parse(source)
        node = tree.body[1]
        assert isinstance(node, ast.FunctionDef)
        found = tuple_locals(node, node.body, tree)
        self.assertEqual(found, {"a", "rest", "c", "d", "g"})


class ResultTableTests(unittest.TestCase):
    def test_a_type_is_the_type_that_java_returns(self) -> None:
        for kind, methods in _METHODS_OF.items():
            for key, method in methods.items():
                if method.result in _LETTERS:
                    continue
                with self.subTest(kind=kind, method=key):
                    returned = method.call.rpartition(")")[2].split()[0]
                    self.assertTrue(
                        returned == method.result
                        or (returned[0] == method.result[0] == "[")
                    )

    def test_parse_methods_agree_with_the_builtins(self) -> None:
        for name in ("int", "float"):
            self.assertEqual(_PARSE_METHODS[name][2], BUILTIN_RESULTS[name])

    def test_an_unknown_method_has_no_result(self) -> None:
        self.assertEqual(method_result("str", "nothing", 0), "")
        self.assertEqual(method_result("tuple", "append", 1), "")
        self.assertEqual(method_result("int", "count", 1), "")
