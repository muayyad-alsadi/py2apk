"""Comprehensions, and the loops that run inside an expression."""

from __future__ import annotations

import ast
from collections.abc import Callable, Generator
from contextlib import contextmanager
from typing import Any, ClassVar

from Py2APK.compiler_j.base import _CompilerBase
from Py2APK.compiler_j.generic import (
    _has_entries,
    _items_of,
    _map_items,
    _tuple_items,
)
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
    _numeric,
    _unboxed,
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


class _Run(ast.Await):
    """``asyncio.run(x)``: an ``await`` that a plain function may use."""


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

    def _enumerate_call(self, node: ast.expr) -> ast.Call | None:
        if not isinstance(node, ast.Call) or not _is_call_to(node, {"enumerate"}):
            return None
        return None if self._is_shadowed("enumerate") else node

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
            self.suspend_internal,
            self.list_sink,
        )
        self.locals = dict(self.locals)
        self.list_elements = dict(self.list_elements)
        self.promise_elements = dict(self.promise_elements)
        self.generator_fields = None
        self.suspend_internal = None
        self.list_sink = None
        try:
            yield
        finally:
            (
                self.locals,
                self.list_elements,
                self.promise_elements,
                self.generator_fields,
                self.suspend_internal,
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
            owner = _internal_name(descriptor)
            if owner == "java/util/Iterator":
                items = _items_of(descriptor)
                return items[0] if items else "I"
            return self.generator_elements[owner]
        element = self._iterable_item(descriptor) or self._sequence_element(descriptor)
        if element is None:
            raise self.error(
                node, "for needs a list, a str, a dict, a set, or a generator"
            )
        return element

    def _preview_target(self, target: ast.expr, iterable: ast.expr) -> None:
        """Declare the names of ``target`` so that a type can be read."""
        call = self._enumerate_call(iterable)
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
            found_types = [self._type_of(item) for item in items]
        types = tuple(_OBJECT if kind == "null" else kind for kind in found_types)
        for item, found in zip(items, types, strict=True):
            if found in {"lambda", "V"}:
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
            for index, (item, expected) in enumerate(zip(items, types, strict=True)):
                self._emit_as(item, expected)
                self._box(_jvm_descriptor(expected))
                keyed = index == 0 and not isinstance(node, ast.ListComp)
                if keyed and expected == _OBJECT:
                    self._emit_find_key(self._type_of(item))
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
        container = self._type_of(right)
        test = self._container_test(container)
        held = self._hold_value(left)
        if test is not None:
            _ = self._expression(right)
            self._load_local(held.id)
            self._box(self.locals[held.id][1])
            if self._converts_key(self.locals[held.id][1], container):
                if self._is_hashed(container):
                    self._emit_find_key(self.locals[held.id][1])
                else:
                    test = f"invokestatic py2apk/contains({_OBJECT}{_OBJECT})Z"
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

    def _is_hashed(self, descriptor: str) -> bool:
        """Return whether a dict or a set finds its items by their hash."""
        if descriptor == _HASH_SET or self._is_map(descriptor):
            return True
        return self._related(self._owner_of(descriptor), "java/util/Set", set())

    def _converts_key(self, actual: str, container: str) -> bool:
        """Return whether ``container`` can hold the number in another Java type."""
        if container in {_OBJECT, _STRING}:
            return False
        wanted = (
            _map_items(container)[0]
            if self._is_map(container)
            else self._item_of(container)
        )
        if _OBJECT in {actual, wanted}:
            return True
        kinds = (_unboxed(actual), _unboxed(wanted))
        return kinds[0] != kinds[1] and all(map(_numeric, kinds))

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
        if descriptor == _OBJECT or _has_entries(descriptor):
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
