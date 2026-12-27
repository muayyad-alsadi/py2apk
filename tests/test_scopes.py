"""The scope module gives the same answer as Python's own ``symtable``."""

from __future__ import annotations

import ast
import symtable
import unittest

from Py2APK.compiler_j.scopes import function_names, has_own_await, has_own_yield

_LOCAL = {
    "assign": "n = 1",
    "tuple": "(n, *m) = xs",
    "for": "for n in xs: pass",
    "with": "with a as n: pass",
    "except": "try: pass\nexcept E as n: pass",
    "import": "import n",
    "dotted import": "import n.sub",
    "import as": "import a as n",
    "from import": "from a import n",
    "match capture": "match a:\n case [n]: pass",
    "match star": "match a:\n case [*n]: pass",
    "match rest": "match a:\n case {**n}: pass",
    "match as": "match a:\n case 1 as n: pass",
    "walrus": "print(n := 1)",
    "walrus in comprehension": "y = [(n := i) for i in xs]",
    "walrus in default": "def h(b=(n := 1)): pass",
    "def": "def n(): pass",
    "class": "class n: pass",
    "del": "del n",
    "augmented": "n += 1",
    "annotated": "n: int",
}
_NOT_LOCAL = {
    "read": "print(n)",
    "global": "global n\nn = 1",
    "nested local": "def h():\n n = 1",
    "lambda parameter": "h = lambda n: n",
    "attribute": "a.n = 1",
}


def _function(body: str) -> tuple[str, ast.FunctionDef]:
    lines = "\n".join(f" {line}" for line in body.split("\n"))
    source = f"def f(xs, a):\n{lines}\n"
    node = ast.parse(source).body[0]
    if not isinstance(node, ast.FunctionDef):
        raise TypeError(source)
    return source, node


def _python_says_local(source: str) -> bool:
    table = next(
        child
        for child in symtable.symtable(source, "f", "exec").get_children()
        if child.get_name() == "f"
    )
    return "n" in table.get_identifiers() and table.lookup("n").is_local()


class ScopesTest(unittest.TestCase):
    def test_every_binding_form_agrees_with_python(self) -> None:
        for expected, forms in ((True, _LOCAL), (False, _NOT_LOCAL)):
            for label, body in forms.items():
                with self.subTest(label):
                    source, node = _function(body)
                    self.assertEqual(_python_says_local(source), expected)
                    self.assertEqual("n" in function_names(node).locals, expected)

    def test_comprehension_target_belongs_to_the_comprehension(self) -> None:
        _, node = _function("y = [n for n in xs]")
        self.assertEqual(function_names(node).locals, {"xs", "a", "y"})

    def test_yield_and_await_of_a_nested_function_do_not_count(self) -> None:
        cases = {
            "x = yield 1": True,
            "for i in xs:\n yield i": True,
            "def h():\n yield 1": False,
            "h = lambda: (yield)": False,
        }
        for body, expected in cases.items():
            with self.subTest(body):
                self.assertEqual(has_own_yield(_function(body)[1].body), expected)
        tree = ast.parse("async def f():\n async def g():\n  await a")
        outer = tree.body[0]
        self.assertFalse(has_own_await(*ast.iter_child_nodes(outer)))


if __name__ == "__main__":
    unittest.main()
