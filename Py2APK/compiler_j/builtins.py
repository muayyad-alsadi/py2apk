"""Python builtins, ``isinstance``, ``match``, ``assert``, and ``str()`` text."""

from __future__ import annotations

import ast
from collections.abc import Callable, Generator
from contextlib import contextmanager
from typing import Any, ClassVar, cast

from Py2APK.compiler_j.base import _CompilerBase
from Py2APK.compiler_j.comprehensions import _Emit, _InnerFor, _listed
from Py2APK.compiler_j.generic import _OBJECT, _tuple_type, _Typed
from Py2APK.compiler_j.types import (
    _BOX_METHODS,
    _STRING,
    _UNBOXED,
    BUILTIN_CLASSES,
    _descriptor,
    _internal_name,
    _TextOf,
)

_FLOAT_CLASS = "float"
"""A Python float is a ``Float`` or a ``Double``."""
_INSTANCE_CLASSES = {
    "str": "java/lang/String",
    "int": "java/lang/Integer",
    "float": _FLOAT_CLASS,
    "bool": "java/lang/Boolean",
    "list": "java/util/List",
    "dict": "java/util/Map",
    "set": "java/util/Set",
}
_ASSERTION = "java/lang/AssertionError"


def _call_name(name: str, *arguments: ast.expr) -> ast.Call:
    return ast.Call(ast.Name(name, ast.Load()), list(arguments), [])


def _placed(made: ast.AST, origin: ast.AST) -> Any:
    """Give each new node of ``made`` the place of ``origin``."""
    return ast.fix_missing_locations(ast.copy_location(made, origin))


class _Renamed(ast.NodeTransformer):
    """Replace names with the expressions that a pattern binds."""

    def __init__(self, bound: dict[str, ast.expr]) -> None:
        self.bound = bound

    def visit_Name(self, node: ast.Name) -> ast.expr:
        return self.bound.get(node.id, node)


class _BuiltinsMixin(_CompilerBase):
    STMT_HANDLERS: ClassVar[dict[type[Any], str]] = {
        ast.Assert: "_assert_statement",
        ast.Match: "_match_statement",
        ast.Delete: "_delete_statement",
    }
    EXPR_HANDLERS: ClassVar[dict[type[Any], str]] = {_TextOf: "_text_value"}
    TYPE_HANDLERS: ClassVar[dict[type[Any], str]] = {_TextOf: "_type_of_text"}

    _BUILTINS: ClassVar[dict[str, str]] = {
        "sum": "_sum_call",
        "any": "_any_call",
        "all": "_all_call",
        "min": "_extreme_call",
        "max": "_extreme_call",
        "round": "_round_call",
        "ord": "_ord_call",
        "bool": "_bool_call",
        "str": "_str_call",
        "repr": "_repr_call",
        "zip": "_zip_call",
        "isinstance": "_isinstance_call",
        "divmod": "_divmod_call",
    }

    def _is_shadowed(self, name: str) -> bool:
        """Return whether the program gives ``name`` a meaning of its own."""
        module = self.class_internal.rpartition("/")[0]
        typed = self.project.get(module)
        return (
            name in self.locals
            or name in self.imports
            or name in self.methods
            or name in self.imported_functions
            or (typed is not None and name in typed.methods)
        )

    def _python_builtin(self, node: ast.Call, *, emit: bool) -> str | None:
        name = node.func.id if isinstance(node.func, ast.Name) else ""
        method = self._BUILTINS.get(name)
        if method is None or self._is_shadowed(name):
            return None
        lower: Callable[[ast.Call, bool], str | None] = getattr(self, method)
        return lower(node, emit)

    def _one_argument(self, node: ast.Call, name: str) -> ast.expr:
        if len(node.args) != 1 or node.keywords:
            raise self.error(node, f"{name}() accepts one argument")
        return node.args[0]

    # Text

    def _type_of_text(self, _node: _TextOf) -> str:
        return _STRING

    def _needs_text(self, descriptor: str) -> bool:
        """Return whether the Java text of a value is not the Python text."""
        if descriptor in {"Z", "null", _OBJECT} or descriptor in _UNBOXED:
            return True
        if self._sequence_element(descriptor) is not None:
            return True
        if not descriptor.startswith("L"):
            return False
        owner = _internal_name(descriptor)
        return any(
            self._related(owner, base, set())
            for base in ("java/lang/Throwable", "java/util/Collection", "java/util/Map")
        )

    def _text_value(self, node: _TextOf) -> str:
        """Leave ``str(value)`` or ``repr(value)`` on the stack."""
        descriptor = self._expression(node.value)
        if descriptor == "V":
            raise self.error(node, "this call has no value")
        if descriptor == _STRING:
            if node.quoted:
                self._emit_int(0)
                self._instruction(
                    "invokestatic py2apk/fmt_repr_str(Ljava/lang/String;Z)Ljava/lang/String;"
                )
            elif not isinstance(node.value, ast.Constant | ast.JoinedStr | _TextOf):
                self._replace_null('ldc "None"')
            return _STRING
        if descriptor == "[B":
            self._instruction("invokestatic py2apk/bytes_text([B)Ljava/lang/String;")
            return _STRING
        if descriptor in {"I", "J", "F", "D", "C"}:
            self._instruction(
                f"invokestatic java/lang/String/valueOf({descriptor}){_STRING}"
            )
            return _STRING
        if descriptor in {"B", "S"}:
            self._instruction(f"invokestatic java/lang/String/valueOf(I){_STRING}")
            return _STRING
        if descriptor == "Z":
            self._instruction(f"invokestatic py2apk/fmt_bool(Z){_STRING}")
            return _STRING
        name = "represent" if node.quoted else "text"
        self._instruction(f"invokestatic py2apk/{name}({_OBJECT}){_STRING}")
        return _STRING

    def _str_call(self, node: ast.Call, emit: bool) -> str:
        if not node.args:
            return self._result(_placed(ast.Constant(""), node), emit)
        return self._result(_TextOf(self._one_argument(node, "str")), emit)

    def _repr_call(self, node: ast.Call, emit: bool) -> str:
        made = _TextOf(self._one_argument(node, "repr"), quoted=True)
        return self._result(made, emit)

    def _result(self, node: ast.expr, emit: bool) -> str:
        return self._expression(node) if emit else self._type_of(node)

    # Numbers

    def _ord_call(self, node: ast.Call, emit: bool) -> str:
        value = self._one_argument(node, "ord")
        if self._type_of(value) != _STRING:
            raise self.error(node, "ord() needs a str of one character")
        if emit:
            _ = self._expression(value)
            self._instruction("invokestatic py2apk/str_ord(Ljava/lang/String;)I")
        return "I"

    def _bool_call(self, node: ast.Call, emit: bool) -> str:
        value = self._one_argument(node, "bool")
        return self._condition_as_bool(value) if emit else self._condition_type(value)

    def _round_call(self, node: ast.Call, emit: bool) -> str:
        if not 1 <= len(node.args) <= 2 or node.keywords:
            raise self.error(node, "round() accepts a number and the digits")
        kind = self._number_type(node.args[0]).replace(_OBJECT, "D")
        if kind in {"I", "J"} and len(node.args) == 1:
            return self._number(node.args[0]) if emit else kind
        if kind not in {"I", "J", "F", "D"}:
            raise self.error(node, "round() needs a number")
        digits = len(node.args) == 2
        result = ("D" if kind == "D" else "F") if digits else "I"
        if not emit:
            return result
        self._emit_double(node.args[0])
        if not digits:
            self._instruction("invokestatic py2apk/round_whole(D)I")
            return result
        self._emit_as(node.args[1], "I")
        self._instruction("invokestatic py2apk/round_digits(DI)D")
        if result == "F":
            self._instruction("d2f")
        return result

    def _emit_double(self, node: ast.expr) -> None:
        """Push a number as ``double``, with the digits that Python shows."""
        kind = self._number(node)
        if kind == _OBJECT:
            self._instruction(f"invokestatic py2apk/wide({_OBJECT})D")
            return
        if kind == "F":
            self._instruction("invokestatic py2apk/fmt_f2d(F)D")
            return
        _ = self._widen(kind, "D")

    def _divmod_call(self, node: ast.Call, emit: bool) -> str:
        if len(node.args) != 2 or node.keywords:
            raise self.error(node, "divmod() accepts two numbers")
        if not emit:
            left, right = node.args
        else:
            left, right = (self._hold_value(item) for item in node.args)
        pair = ast.Tuple(
            [
                ast.BinOp(left, ast.FloorDiv(), right),
                ast.BinOp(left, ast.Mod(), right),
            ],
            ast.Load(),
        )
        return self._result(_placed(pair, node), emit)

    # Loops

    def _each_value(
        self, node: ast.AST, source: ast.expr, body: Callable[[ast.expr], list[ast.stmt]]
    ) -> None:
        """Run the statements of ``body`` for each value of ``source``."""
        statements: list[ast.stmt]
        if isinstance(source, ast.GeneratorExp):
            statements = body(source.elt)
            generators = source.generators
        else:
            self.temp_serial += 1
            item = f"$each{self.temp_serial}"
            statements = body(ast.Name(item, ast.Load()))
            generators = [ast.comprehension(ast.Name(item, ast.Store()), source, [], 0)]
        for clause in reversed(generators):
            for test in reversed(clause.ifs):
                statements = [ast.If(test, statements, [])]
            statements = [_InnerFor(clause.target, clause.iter, statements, [])]
        for made in statements:
            _ = _placed(made, node)
        with self._inner_scope():
            for made in statements:
                self._statement(made)

    def _value_type(self, source: ast.expr) -> str:
        """Return the type of each value of ``source``."""
        if isinstance(source, ast.GeneratorExp):
            return self._item_of(self._type_of(_listed(source)))
        return self._iterated_type(source)

    def _sum_call(self, node: ast.Call, emit: bool) -> str:
        if not 1 <= len(node.args) <= 2 or node.keywords:
            raise self.error(node, "sum() accepts the values and a start")
        start = node.args[1] if len(node.args) == 2 else ast.Constant(0)
        kind = self._value_type(node.args[0])
        kind = {"Z": "I", "B": "I"}.get(kind, kind)
        result = self._common_type(node, kind, self._type_of(start))
        if result not in {"I", "J", "F", "D", _OBJECT}:
            raise self.error(node, "sum() needs numbers")
        if not emit:
            return result
        self._emit_as(start, result)
        total = self._hold_temp(result)

        def add(value: ast.expr) -> list[ast.stmt]:
            target = ast.Name(total, ast.Store())
            return [ast.AugAssign(target, ast.Add(), value)]

        self._each_value(node, node.args[0], add)
        self._load_local(total)
        return result

    def _any_call(self, node: ast.Call, emit: bool) -> str:
        return self._search_call(node, emit, "any")

    def _all_call(self, node: ast.Call, emit: bool) -> str:
        return self._search_call(node, emit, "all")

    def _jump_node(self, label: str, node: ast.AST) -> ast.stmt:
        return _Emit(lambda: self._instruction(f"goto {label}"), node)

    def _search_call(self, node: ast.Call, emit: bool, name: str) -> str:
        source = self._one_argument(node, name)
        if not emit:
            _ = self._value_type(source)
            return "Z"
        found = self._label("found")
        done = self._label("searched")

        def check(value: ast.expr) -> list[ast.stmt]:
            test = value if name == "any" else ast.UnaryOp(ast.Not(), value)
            return [ast.If(test, [self._jump_node(found, node)], [])]

        self._each_value(node, source, check)
        self._emit_int(0 if name == "any" else 1)
        self._instruction(f"goto {done}")
        self._instruction(f"{found}:", indented=False)
        self._emit_int(1 if name == "any" else 0)
        self._instruction(f"{done}:", indented=False)
        return "Z"

    def _extreme_call(self, node: ast.Call, emit: bool) -> str | None:
        """Lower ``min`` and ``max``. Two numbers use the Java method."""
        name = cast("ast.Name", node.func).id
        if node.keywords:
            raise self.error(node, f"{name}() accepts only values")
        if len(node.args) == 2:
            kinds = [self._number_type(item) for item in node.args]
            if all(kind in _BOX_METHODS for kind in kinds):
                return None
        source = node.args[0]
        if len(node.args) > 1:
            source = _placed(ast.List(list(node.args), ast.Load()), node)
        values = _listed(source)
        result = self._item_of(self._type_of(values))
        if not emit:
            return result
        held = self._hold_value(values)
        _ = self._expression(held)
        self._instruction("iconst_0")
        self._instruction(
            f"invokestatic py2apk/list_first(Ljava/util/ArrayList;I){_OBJECT}"
        )
        self._restore(result)
        best = self._hold_temp(result)
        order = ast.Lt() if name == "min" else ast.Gt()

        def keep(value: ast.expr) -> list[ast.stmt]:
            test = ast.Compare(value, [order], [ast.Name(best, ast.Load())])
            return [ast.If(test, [ast.Assign([ast.Name(best, ast.Store())], value)], [])]

        self._each_value(node, held, keep)
        self._load_local(best)
        return result

    def _zip_call(self, node: ast.Call, emit: bool) -> str:
        if len(node.args) < 2 or node.keywords:
            raise self.error(node, "zip() needs two or more sequences")
        kinds = tuple(self._iterated_type(item) for item in node.args)
        pair = _tuple_type(kinds)
        result = _Typed(f"arraylist:{pair}", (pair,))
        if not emit:
            return result
        held = [self._hold_value(_listed(item)) for item in node.args]
        size: ast.expr = _call_name("len", held[0])
        for item in held[1:]:
            size = _call_name("min", size, _call_name("len", item))
        index = ast.Name("$at", ast.Load())
        items: list[ast.expr] = [
            ast.Subscript(item, index, ast.Load()) for item in held
        ]
        loop = ast.comprehension(
            ast.Name("$at", ast.Store()), _call_name("range", size), [], 0
        )
        listed = ast.ListComp(ast.Tuple(items, ast.Load()), [loop])
        return self._expression(_placed(listed, node))

    # isinstance

    def _instance_classes(self, node: ast.expr) -> list[str]:
        if isinstance(node, ast.Tuple):
            return [name for item in node.elts for name in self._instance_classes(item)]
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
            return self._instance_classes(node.left) + self._instance_classes(node.right)
        if isinstance(node, ast.Name) and not self._is_shadowed(node.id):
            known = _INSTANCE_CLASSES.get(node.id) or BUILTIN_CLASSES.get(node.id)
            if known is not None:
                return [known]
        return [self._resolve_type_name(node)]

    def _isinstance_call(self, node: ast.Call, emit: bool) -> str:
        if len(node.args) != 2 or node.keywords:
            raise self.error(node, "isinstance() accepts a value and a class")
        classes = self._instance_classes(node.args[1])
        if not emit:
            return "Z"
        if _FLOAT_CLASS in classes:
            classes.remove(_FLOAT_CLASS)
            classes += ["java/lang/Double", "java/lang/Float"]
        kind = self._expression(node.args[0])
        self._box(kind)
        held = self._hold_temp(_OBJECT)
        done = self._label("instance")
        for internal in classes:
            self._load_local(held)
            self._instruction(f"instanceof {internal}")
            if internal != classes[-1]:
                self._instruction("dup")
                self._instruction(f"ifne {done}")
                self._instruction("pop")
        self._instruction(f"{done}:", indented=False)
        return "Z"

    def _checked_class(self, test: ast.expr) -> tuple[str, str] | None:
        """Return the name and the type that ``isinstance(name, T)`` proves."""
        if (
            not isinstance(test, ast.Call)
            or not isinstance(test.func, ast.Name)
            or test.func.id != "isinstance"
            or len(test.args) != 2
            or not isinstance(test.args[0], ast.Name)
        ):
            return None
        name = test.args[0].id
        classes = self._instance_classes(test.args[1])
        local = self.locals.get(name)
        if local is None or len(classes) != 1:
            return None
        wanted = "D" if classes[0] == _FLOAT_CLASS else _descriptor(classes[0])
        listed = name in self.list_elements or not local[1].startswith("L")
        return None if listed or local[1] == wanted else (name, wanted)

    @contextmanager
    def _narrowed(
        self, test: ast.expr, users: list[ast.AST], *, emit: bool
    ) -> Generator[None, None, None]:
        """Give a name the type that ``isinstance`` proved, inside the block."""
        tests = test.values if isinstance(test, ast.BoolOp) else [test]
        if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.Or):
            tests = []
        stored = {
            item.id
            for user in users
            for item in ast.walk(user)
            if isinstance(item, ast.Name) and isinstance(item.ctx, ast.Store)
        }
        saved: dict[str, tuple[int, str]] = {}
        for item in tests:
            found = self._checked_class(item)
            if found is None or found[0] in stored or self.generator_fields is not None:
                continue
            name, wanted = found
            saved.setdefault(name, self.locals[name])
            if emit:
                self._load_local(name)
                if wanted == "D":
                    self._instruction("checkcast java/lang/Number")
                    self._instruction("invokevirtual java/lang/Number/doubleValue()D")
                else:
                    self._instruction(f"checkcast {_internal_name(wanted)}")
                held = self._hold_temp(wanted)
                self.locals[name] = self.locals[held]
            else:
                self.locals[name] = (self.locals[name][0], wanted)
        try:
            yield
        finally:
            self.locals.update(saved)

    # Statements

    def _assert_statement(self, node: ast.Assert) -> None:
        failed = self._label("assert")
        passed = self._label("asserted")
        self._condition_jump_false(node.test, failed)
        self._instruction(f"goto {passed}")
        self._instruction(f"{failed}:", indented=False)
        self._instruction(f"new {_ASSERTION}")
        self._instruction("dup")
        if node.msg is None:
            self._instruction(f"invokespecial {_ASSERTION}/<init>()V")
        else:
            _ = self._text_value(_TextOf(node.msg))
            self._instruction(f"invokespecial {_ASSERTION}/<init>({_OBJECT})V")
        self._instruction("athrow")
        self._instruction(f"{passed}:", indented=False)

    def _match_statement(self, node: ast.Match) -> None:
        """Lower ``match`` to a chain of ``if`` statements."""
        subject: ast.expr = node.subject
        if not isinstance(subject, ast.Name):
            subject = self._hold_value(subject)
        chain: list[ast.stmt] = []
        for case in reversed(node.cases):
            bound: dict[str, ast.expr] = {}
            test = self._pattern_test(case.pattern, subject, bound)
            names: list[ast.stmt] = [
                ast.Assign([ast.Name(name, ast.Store())], value)
                for name, value in bound.items()
            ]
            body = names + case.body
            if case.guard is not None:
                guard = _Renamed(bound).visit(case.guard)
                test = guard if test is None else ast.BoolOp(ast.And(), [test, guard])
            if test is None:
                chain = body
                continue
            chain = [_placed(ast.If(test, body, chain), case.pattern)]
        for statement in chain:
            self._statement(_placed(statement, node))

    def _pattern_test(
        self, pattern: ast.pattern, subject: ast.expr, bound: dict[str, ast.expr]
    ) -> ast.expr | None:
        """Return the test for ``pattern``. ``None`` means it always matches."""
        if isinstance(pattern, ast.MatchValue):
            return ast.Compare(subject, [ast.Eq()], [pattern.value])
        if isinstance(pattern, ast.MatchSingleton):
            return ast.Compare(subject, [ast.Is()], [ast.Constant(pattern.value)])
        if isinstance(pattern, ast.MatchOr):
            tests = [self._pattern_test(item, subject, {}) for item in pattern.patterns]
            found = [test for test in tests if test is not None]
            if len(found) != len(tests):
                return None
            return ast.BoolOp(ast.Or(), found)
        if isinstance(pattern, ast.MatchAs):
            test = None
            if pattern.pattern is not None:
                test = self._pattern_test(pattern.pattern, subject, bound)
            if pattern.name is not None:
                bound[pattern.name] = subject
            return test
        if isinstance(pattern, ast.MatchClass) and not pattern.patterns:
            return self._class_pattern(pattern, subject, bound)
        raise self.error(
            pattern, "match accepts literals, names, |, and Class(field=...)"
        )

    def _class_pattern(
        self, pattern: ast.MatchClass, subject: ast.expr, bound: dict[str, ast.expr]
    ) -> ast.expr:
        tests: list[ast.expr] = [_call_name("isinstance", subject, pattern.cls)]
        for name, inner in zip(pattern.kwd_attrs, pattern.kwd_patterns, strict=True):
            value = ast.Attribute(subject, name, ast.Load())
            test = self._pattern_test(inner, value, bound)
            if test is not None:
                tests.append(test)
        return tests[0] if len(tests) == 1 else ast.BoolOp(ast.And(), tests)
