"""Comprehensions, and the loops that run inside an expression."""

from __future__ import annotations

import ast
from collections.abc import Callable, Generator
from contextlib import contextmanager
from typing import Any, ClassVar

from Py2APK.compiler_j.base import _CompilerBase
from Py2APK.compiler_j.types import (
    _ARRAY_LIST_OWNER,
    _HASH_SET,
    _HASH_SET_OWNER,
    _LINKED_HASH_MAP,
    _LINKED_HASH_MAP_OWNER,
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


class _PythonCalls(ast.NodeTransformer):
    """Rewrite calls that Python builds from simpler calls."""

    def visit_Call(self, node: ast.Call) -> ast.expr:
        _ = self.generic_visit(node)
        func = node.func
        if _is_call_to(node, {"list"}) and len(node.args) == 1 and not node.keywords:
            return _listed(node.args[0])
        loaded = _loaded_dataclass(node)
        if loaded is not None:
            return loaded
        if _is_call_to(node, {"json.dumps", "dumps"}) and node.args:
            node.args[0] = _dataclass_record(node.args[0])
            return node
        eager = (isinstance(func, ast.Name) and func.id == "sorted") or (
            isinstance(func, ast.Attribute) and func.attr == "join"
        )
        if eager and node.args and isinstance(node.args[0], ast.GeneratorExp):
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
        descriptor = self._type_of(node)
        if descriptor == "[B":
            raise self.error(node, "for over bytes is unsupported")
        element = self._sequence_element(descriptor)
        if element is None and self._is_generator_type(descriptor):
            element = self.generator_elements[_internal_name(descriptor)]
        if element is None:
            raise self.error(node, "for requires an array, a list, or a generator")
        return element

    def _preview_target(self, target: ast.expr, iterable: ast.expr) -> None:
        """Declare the names of ``target`` so that a type can be read."""
        call = enumerate_call(iterable)
        if call is not None:
            index, item = self._enumerate_targets(target, call)
            self._declare(index, "I")
            self._preview_target(item, call.args[0])
            return
        element = self._iterated_type(iterable)
        names = self._for_target_names(target)
        if isinstance(target, ast.Name):
            self._declare(target, element)
            return
        slot = self._sequence_element(element)
        if slot is None:
            raise self.error(iterable, "for unpack requires an array element")
        for name in names:
            self._declare(name, slot)

    def _declare(self, name: ast.Name, descriptor: str) -> None:
        self.locals[name.id] = (0, _jvm_descriptor(descriptor))
        self.list_elements.pop(name.id, None)
        element = _list_element(descriptor)
        if element is not None:
            self.list_elements[name.id] = element

    def _item_types(self, node: _Comprehension) -> tuple[str, ...]:
        """Return the type of the item, or of the key and the value."""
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
        types = self._item_types(node)
        if isinstance(node, ast.DictComp):
            return _LINKED_HASH_MAP
        if isinstance(node, ast.SetComp):
            return _HASH_SET
        return f"arraylist:{types[0]}"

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
                produced = self._expression(item)
                if produced != expected:
                    raise self.error(
                        item, f"item has type {produced}, expected {expected}"
                    )
                self._box(_jvm_descriptor(produced))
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
        if self._sequence_element(right) is None and not self._is_generator_type(right):
            raise self.error(
                node, "in needs a str, a list, a tuple, a set, a dict, or a generator"
            )

    def _hold_value(self, node: ast.expr) -> ast.Name:
        """Evaluate ``node`` one time, and return a name for the result."""
        descriptor = self._expression(node)
        name = self._hold_temp(descriptor)
        element = _list_element(descriptor)
        if element is not None:
            self.list_elements[name] = element
        return ast.copy_location(ast.Name(name, ast.Load()), node)
