"""Comprehensions, and the loops that run inside an expression."""

from __future__ import annotations

import ast
import math
from collections.abc import Callable, Generator
from contextlib import contextmanager
from typing import Any, ClassVar, cast

from Py2APK.compiler_j.base import _CompilerBase
from Py2APK.compiler_j.generic import _tuple_items
from Py2APK.compiler_j.types import (
    _ARRAY_LIST_OWNER,
    _HASH_SET,
    _HASH_SET_OWNER,
    _LINKED_HASH_MAP,
    _LINKED_HASH_MAP_OWNER,
    _STRING,
    _array_descriptor,
    _internal_name,
    _jvm_descriptor,
    _list_element,
)

_OBJECT = "Ljava/lang/Object;"
_Comprehension = ast.ListComp | ast.SetComp | ast.DictComp


class _InnerFor(ast.For):
    """A loop inside an expression.

    Its targets are new names, as in Python. Other values can be on the
    operand stack, so the loop must not depend on an exception handler.
    """


class _Emit(ast.stmt):
    """A statement that the compiler makes. It runs ``action``."""

    def __init__(self, action: Callable[[], None], origin: ast.AST) -> None:
        super().__init__()
        self.action = action
        ast.copy_location(self, origin)


def _listed(node: ast.expr) -> ast.ListComp:
    """Return ``[item for item in node]``, or the list of a generator expression."""
    if isinstance(node, ast.GeneratorExp):
        return ast.copy_location(ast.ListComp(node.elt, node.generators), node)
    loop = ast.comprehension(ast.Name("_item", ast.Store()), node, [], 0)
    listed = ast.ListComp(ast.Name("_item", ast.Load()), [loop])
    return ast.fix_missing_locations(ast.copy_location(listed, node))


def _is_call_to(node: ast.expr, names: set[str]) -> bool:
    return isinstance(node, ast.Call) and ast.unparse(node.func) in names


def _dataclass_record(node: ast.expr) -> ast.expr:
    """Return ``record`` for ``asdict(record)``, because ``json.dumps`` reads it."""
    if not isinstance(node, ast.Call) or len(node.args) != 1:
        return node
    return node.args[0] if ast.unparse(node.func) == "asdict" else node


def _loaded_dataclass(node: ast.Call) -> ast.Call | None:
    """Return ``Cls.from_json(text)`` for ``Cls(**json.loads(text))``."""
    if node.args or len(node.keywords) != 1 or node.keywords[0].arg is not None:
        return None
    source = node.keywords[0].value
    if not isinstance(source, ast.Call) or not _is_call_to(source, {"json.loads"}):
        return None
    factory = ast.Attribute(node.func, "from_json", ast.Load())
    call = ast.Call(factory, source.args, source.keywords)
    return ast.fix_missing_locations(ast.copy_location(call, node))


_MATH_VALUES = {"math.pi": math.pi, "math.e": math.e, "math.tau": math.tau}
_APPLIED = {"abs", "bool", "chr", "float", "int", "len", "ord", "repr", "str"}


def _builtin_applied(function: ast.expr) -> ast.expr | None:
    """Return ``len(_item)`` for ``len``, and ``_item.lower()`` for ``str.lower``."""
    item = ast.Name("_item", ast.Load())
    if isinstance(function, ast.Name) and function.id in _APPLIED:
        return ast.Call(function, [item], [])
    if not isinstance(function, ast.Attribute):
        return None
    if not isinstance(function.value, ast.Name) or function.value.id != "str":
        return None
    return ast.Call(ast.Attribute(item, function.attr, ast.Load()), [], [])


def _key_function(body: ast.expr, where: ast.expr) -> ast.expr:
    made = ast.Lambda(ast.arguments([], [ast.arg("_item")], None, [], [], None, []), body)
    return ast.fix_missing_locations(ast.copy_location(made, where))


def _made_container(node: ast.Call) -> ast.expr | None:
    """Return the literal or the comprehension for ``list(x)`` and its relatives."""
    name = node.func.id if isinstance(node.func, ast.Name) else ""
    if name == "dict" and len(node.args) <= 1:
        keys: list[ast.expr | None] = [None for _ in node.args]
        for keyword in node.keywords:
            named = keyword.arg is not None
            keys.append(ast.Constant(keyword.arg) if named else None)
        values = [*node.args, *(keyword.value for keyword in node.keywords)]
        return ast.Dict(keys, values)
    if name in {"min", "max"} and [item.arg for item in node.keywords] == ["key"]:
        # ``sorted`` keeps the order of equal items, so the first one wins.
        back = ast.keyword("reverse", ast.Constant(name == "max"))
        ready = ast.Call(
            ast.Name("sorted", ast.Load()), node.args, [*node.keywords, back]
        )
        return ast.Subscript(ready, ast.Constant(0), ast.Load())
    if node.keywords:
        return None
    if name == "list" and not node.args:
        return ast.List([], ast.Load())
    if name == "map" and len(node.args) == 2:
        called = _builtin_applied(node.args[0])
        if called is None:
            return None
        loop = ast.comprehension(ast.Name("_item", ast.Store()), node.args[1], [], 0)
        return ast.ListComp(called, [loop])
    if len(node.args) != 1:
        return None
    if name in {"list", "tuple"}:
        return _listed(node.args[0])
    if name == "set":
        listed = _listed(node.args[0])
        return ast.SetComp(listed.elt, listed.generators)
    if name == "reversed":
        back = ast.Slice(None, None, ast.UnaryOp(ast.USub(), ast.Constant(1)))
        return ast.Subscript(_listed(node.args[0]), back, ast.Load())
    return None


class _Run(ast.Await):
    """``asyncio.run(x)``: an ``await`` that a plain function may use."""


def _replace_builtin_key(node: ast.Call) -> None:
    """Write a function for ``key=len`` and ``key=str.lower``."""
    for keyword in node.keywords:
        called = _builtin_applied(keyword.value) if keyword.arg == "key" else None
        if called is not None:
            keyword.value = _key_function(called, keyword.value)


def _asyncio_task(node: ast.Call) -> ast.expr | None:
    """Return the task that ``asyncio.create_task`` or ``asyncio.run`` starts."""
    if len(node.args) != 1 or node.keywords:
        return None
    # A call to an ``async def`` starts it, so the task is the call.
    if _is_call_to(node, {"asyncio.create_task", "asyncio.ensure_future"}):
        return node.args[0]
    if _is_call_to(node, {"asyncio.run"}):
        return ast.copy_location(_Run(node.args[0]), node)
    return None


def _reads_all_items(func: ast.expr) -> bool:
    if isinstance(func, ast.Name):
        return func.id == "sorted"
    return isinstance(func, ast.Attribute) and func.attr == "join"


class _PythonCalls(ast.NodeTransformer):
    """Rewrite calls that Python builds from simpler calls."""

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.AST:
        for item in node.body:
            for inner in ast.walk(item):
                if isinstance(inner, ast.YieldFrom):
                    # Python has no ``yield from`` here. The generator check says so.
                    return node
        return self.generic_visit(node)

    def visit_List(self, node: ast.List) -> ast.expr:
        """Return ``a + [x] + b`` for ``[*a, x, *b]``."""
        _ = self.generic_visit(node)
        stars = [item for item in node.elts if isinstance(item, ast.Starred)]
        if not stars or not isinstance(node.ctx, ast.Load):
            return node
        parts: list[ast.expr] = []
        plain: list[ast.expr] = []
        for item in [*node.elts, None]:
            if item is not None and not isinstance(item, ast.Starred):
                plain.append(item)
                continue
            if plain:
                parts.append(ast.List(plain, ast.Load()))
                plain = []
            if item is not None:
                parts.append(_listed(item.value))
        joined = parts[0]
        for part in parts[1:]:
            joined = ast.BinOp(joined, ast.Add(), part)
        return ast.fix_missing_locations(ast.copy_location(joined, node))

    def visit_Tuple(self, node: ast.Tuple) -> ast.expr:
        if any(isinstance(item, ast.Starred) for item in node.elts):
            made = ast.copy_location(ast.List(node.elts, node.ctx), node)
            return self.visit_List(made) if isinstance(node.ctx, ast.Load) else node
        return cast("ast.expr", self.generic_visit(node))

    def visit_Expr(self, node: ast.Expr) -> ast.stmt:
        """Return ``for x in items: yield x`` for ``yield from items``."""
        _ = self.generic_visit(node)
        if not isinstance(node.value, ast.YieldFrom):
            return node
        # Each loop has a name of its own, because the item types can differ.
        name = f"_yielded{node.lineno}_{node.col_offset}"
        item = ast.Expr(ast.Yield(ast.Name(name, ast.Load())))
        loop = ast.For(ast.Name(name, ast.Store()), node.value.value, [item], [])
        return ast.fix_missing_locations(ast.copy_location(loop, node))

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        _ = self.generic_visit(node)
        value = _MATH_VALUES.get(ast.unparse(node))
        if value is None or not isinstance(node.ctx, ast.Load):
            return node
        return ast.copy_location(ast.Constant(value), node)

    def visit_Call(self, node: ast.Call) -> ast.expr:
        _ = self.generic_visit(node)
        _replace_builtin_key(node)
        task = _asyncio_task(node)
        if task is not None:
            return task
        made = _made_container(node)
        if made is not None:
            return ast.fix_missing_locations(ast.copy_location(made, node))
        loaded = _loaded_dataclass(node)
        if loaded is not None:
            return loaded
        if not node.args:
            return node
        if _is_call_to(node, {"json.dumps", "dumps"}):
            node.args[0] = _dataclass_record(node.args[0])
        elif _reads_all_items(node.func) and isinstance(node.args[0], ast.GeneratorExp):
            node.args[0] = _listed(node.args[0])
        return node


def rewrite_calls(tree: ast.Module) -> ast.Module:
    """Return ``tree`` with each Python idiom as calls that the compiler knows.

    ``join(x for ...)`` becomes ``join([x for ...])``, ``list(x)`` becomes a
    list comprehension, and the JSON calls of a dataclass become its own.
    """
    _ = _PythonCalls().visit(tree)
    return tree


def enumerate_call(node: ast.expr) -> ast.Call | None:
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "enumerate"
    ):
        return node
    return None


class _ComprehensionsMixin(_CompilerBase):
    STMT_HANDLERS: ClassVar[dict[type[Any], str]] = {_Emit: "_run_action"}
    EXPR_HANDLERS: ClassVar[dict[type[Any], str]] = {
        ast.ListComp: "_comprehension",
        ast.SetComp: "_comprehension",
        ast.DictComp: "_comprehension",
        ast.GeneratorExp: "_generator_expression",
    }
    TYPE_HANDLERS: ClassVar[dict[type[Any], str]] = {
        ast.ListComp: "_type_of_comprehension",
        ast.SetComp: "_type_of_comprehension",
        ast.DictComp: "_type_of_comprehension",
        ast.GeneratorExp: "_generator_expression",
    }

    def _run_action(self, node: _Emit) -> None:
        node.action()

    def _generator_expression(self, node: ast.GeneratorExp) -> str:
        raise self.error(
            node,
            "a generator expression is only supported in join(), sorted(), and list(); "
            "use a list comprehension",
        )

    @contextmanager
    def _inner_scope(self) -> Generator[None, None, None]:
        """Forget the names that the block defines. Their slots stay reserved."""
        saved = (
            self.locals,
            self.list_elements,
            self.promise_elements,
            self.generator_fields,
            self.list_sink,
        )
        self.locals = dict(self.locals)
        self.list_elements = dict(self.list_elements)
        self.promise_elements = dict(self.promise_elements)
        self.generator_fields = None
        self.list_sink = None
        try:
            yield
        finally:
            (
                self.locals,
                self.list_elements,
                self.promise_elements,
                self.generator_fields,
                self.list_sink,
            ) = saved

    def _iterated_type(self, node: ast.expr) -> str:
        """Return the type of one item of ``node``. Does not emit."""
        node = self._iterated_call(node)
        descriptor = self._type_of(node)
        if descriptor == "[B":
            return "I"
        if descriptor in {_OBJECT, "Ljava/lang/String;"}:
            return descriptor
        self._note_iterator(descriptor)
        if self._is_generator_type(descriptor):
            return self.generator_elements[_internal_name(descriptor)]
        element = self._iterable_item(descriptor) or self._sequence_element(descriptor)
        if element is None:
            raise self.error(
                node, "for needs a list, a str, a dict, a set, or a generator"
            )
        return element

    def _preview_target(self, target: ast.expr, iterable: ast.expr) -> None:
        """Declare the names of ``target`` so that a type can be read."""
        call = enumerate_call(iterable)
        if call is not None:
            index, item = self._enumerate_targets(target, call)
            self._declare(index, "I")
            self._preview_target(item, call.args[0])
            return
        self._preview_item(target, self._iterated_type(iterable), iterable)

    def _preview_item(self, target: ast.expr, kind: str, iterable: ast.expr) -> None:
        if isinstance(target, ast.Name):
            self._declare(target, kind)
            return
        if not isinstance(target, ast.Tuple | ast.List):
            raise self.error(target, "for target must be a name or a tuple of names")
        items = _tuple_items(kind)
        starred = any(isinstance(place, ast.Starred) for place in target.elts)
        if items is not None and not starred and len(items) == len(target.elts):
            for place, item in zip(target.elts, items, strict=True):
                self._preview_item(place, item, iterable)
            return
        slot = kind if kind in {_OBJECT, _STRING} else self._sequence_element(kind)
        if slot is None:
            raise self.error(iterable, "for unpack requires an array element")
        for place in target.elts:
            if isinstance(place, ast.Starred):
                self._preview_item(place.value, _array_descriptor(slot), iterable)
                continue
            self._preview_item(place, slot, iterable)

    def _declare(self, name: ast.Name, descriptor: str) -> None:
        self.locals[name.id] = (0, _jvm_descriptor(descriptor))
        self.list_elements.pop(name.id, None)
        element = _list_element(descriptor)
        if element is not None:
            self.list_elements[name.id] = element

    def _item_types(self, node: _Comprehension) -> tuple[str, ...]:
        """Return the type of the item, or of the key and the value."""
        wanted = self.wanted_items.get(id(node))
        if wanted is not None:
            return wanted
        items = (
            (node.key, node.value) if isinstance(node, ast.DictComp) else (node.elt,)
        )
        with self._inner_scope():
            for clause in node.generators:
                if clause.is_async:
                    raise self.error(node, "async comprehensions are unsupported")
                self._preview_target(clause.target, clause.iter)
                for test in clause.ifs:
                    self._declare_named(test)
            types = tuple(self._type_of(item) for item in items)
        for item, found in zip(items, types, strict=True):
            if found in {"null", "lambda", "V"}:
                raise self.error(item, "a comprehension item needs a value type")
        return types

    def _type_of_comprehension(self, node: _Comprehension) -> str:
        return self._comprehension_type(type(node), self._item_types(node))

    def _comprehension(self, node: _Comprehension) -> str:
        result = self._type_of_comprehension(node)
        types = self._item_types(node)
        owner, add = _ARRAY_LIST_OWNER, f"add({_OBJECT})Z"
        items: tuple[ast.expr, ...]
        if isinstance(node, ast.DictComp):
            owner, add = _LINKED_HASH_MAP_OWNER, f"put({_OBJECT}{_OBJECT}){_OBJECT}"
            items = (node.key, node.value)
        else:
            items = (node.elt,)
        if isinstance(node, ast.SetComp):
            owner = _HASH_SET_OWNER
        self._instruction(f"new {owner}")
        self._instruction("dup")
        self._instruction(f"invokespecial {owner}/<init>()V")
        out = self._hold_temp(result)

        def add_item() -> None:
            self._load_local(out)
            for item, expected in zip(items, types, strict=True):
                self._emit_as(item, expected)
                self._box(_jvm_descriptor(expected))
            self._instruction(f"invokevirtual {owner}/{add}")
            self._instruction("pop")

        body: list[ast.stmt] = [_Emit(add_item, node)]
        for clause in reversed(node.generators):
            for test in reversed(clause.ifs):
                body = [ast.copy_location(ast.If(test, body, []), test)]
            loop = _InnerFor(clause.target, clause.iter, body, [])
            body = [ast.copy_location(loop, node)]
        with self._inner_scope():
            self._statement(body[0])
        self._load_local(out)
        return result

    def _emit_contains(self, node: ast.AST, left: ast.expr, right: ast.expr) -> None:
        """Leave 1 when ``left in right`` is true, and 0 when it is not."""
        call = self._dunder_call(right, "__contains__", [left])
        if call is not None:
            _ = self._expression(call)
            return
        test = self._container_test(self._type_of(right))
        held = self._hold_value(left)
        if test is not None:
            _ = self._expression(right)
            self._load_local(held.id)
            self._box(self.locals[held.id][1])
            self._instruction(test)
            return
        found = self._label("found")
        done = self._label("indone")
        item = ast.Name(f"$item{found}", ast.Store())
        equal = ast.Compare(held, [ast.Eq()], [ast.Name(item.id, ast.Load())])
        hit = _Emit(lambda: self._instruction(f"goto {found}"), node)
        check = ast.If(equal, [hit], [])
        loop = _InnerFor(item, right, [check], [])
        for made in (item, equal, equal.comparators[0], check, loop):
            _ = ast.copy_location(made, node)
        with self._inner_scope():
            self._statement(loop)
        self._instruction("iconst_0")
        self._instruction(f"goto {done}")
        self._instruction(f"{found}:", indented=False)
        self._instruction("iconst_1")
        self._instruction(f"{done}:", indented=False)

    def _container_test(self, descriptor: str) -> str | None:
        """Return the Java call that tests ``in``. ``None`` means a loop."""
        if descriptor == "Ljava/lang/String;":
            return (
                "invokevirtual java/lang/String/contains(Ljava/lang/CharSequence;)Z"
            )
        if descriptor == _HASH_SET:
            return f"invokevirtual {_HASH_SET_OWNER}/contains({_OBJECT})Z"
        if descriptor == _LINKED_HASH_MAP:
            return f"invokevirtual {_LINKED_HASH_MAP_OWNER}/containsKey({_OBJECT})Z"
        if _list_element(descriptor) is not None or not descriptor.startswith("L"):
            return None
        if descriptor == _OBJECT:
            return f"invokestatic py2apk/contains({_OBJECT}{_OBJECT})Z"
        owner = _internal_name(descriptor)
        if self._related(owner, "java/util/Map", set()):
            return f"invokeinterface java/util/Map/containsKey({_OBJECT})Z 2"
        if self._related(owner, "java/util/Collection", set()):
            return f"invokeinterface java/util/Collection/contains({_OBJECT})Z 2"
        return None

    def _check_contains(self, node: ast.AST, left: str, right: str) -> None:
        """Raise when ``in`` has no meaning for these types."""
        if right == "Ljava/lang/String;":
            if left != right:
                raise self.error(node, "in on a str needs a str on the left side")
            return
        if self._container_test(right) is not None:
            return
        owner = self._owner_of(right)
        if owner and self._find_method(owner, "__contains__", (left,), static=False):
            return
        if self._sequence_element(right) is None and not self._is_generator_type(right):
            raise self.error(
                node, "in needs a str, a list, a tuple, a set, a dict, or a generator"
            )

    def _hold_value(self, node: ast.expr) -> ast.Name:
        """Evaluate ``node`` one time, and return a name for the result."""
        return self._named_temp(self._expression(node), node)

    def _named_temp(self, descriptor: str, node: ast.AST) -> ast.Name:
        """Keep the value on the stack in a local, and return its name."""
        name = self._hold_temp(descriptor)
        element = _list_element(descriptor)
        if element is not None:
            self.list_elements[name] = element
        return ast.copy_location(ast.Name(name, ast.Load()), node)
