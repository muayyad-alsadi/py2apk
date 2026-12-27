"""Async def and await lowering with Promise metadata."""

from __future__ import annotations

import ast
import json
from collections.abc import Callable, Iterator, Sequence
from functools import cached_property
from typing import TYPE_CHECKING, Any, ClassVar

from Py2APK.compiler_j.base import _BodyScanState, _CompilerBase
from Py2APK.compiler_j.comprehensions import _is_call_to, _listed, _Run
from Py2APK.compiler_j.generators import _has_yield
from Py2APK.compiler_j.generic import (
    _is_tuple,
    _items_of,
    _mixed_list,
    _tuple_items,
)
from Py2APK.compiler_j.passes.call_forms import (
    all_parameters,
    regular_parameters,
)
from Py2APK.compiler_j.types import (
    _ARRAY_LIST,
    _ASYNC_ITERABLE_DESCRIPTOR,
    _ASYNC_ITERATOR_DESCRIPTOR,
    _BOX_METHODS,
    _PY2APK_ASYNC_ITERABLE,
    _PY2APK_ASYNC_ITERATOR,
    _PY2APK_PROMISE,
    JasminCompilerError,
    LocalType,
    _async_interface_ref,
    _boxes,
    _descriptor,
    _internal_name,
    _is_promise_ref,
    _jvm_descriptor,
    _promise_type,
    _return_opcode,
    _Suspend,
    _Typed,
)

_PROMISE_DESCRIPTOR = _descriptor(_PY2APK_PROMISE)
_OBJECT_DESCRIPTOR = "Ljava/lang/Object;"
_AWAIT_UNKNOWN = "await:unknown"

_OWN_TASK_CALLS = frozenset({"caller_task", "current_task"})
"""A body that calls one of these needs a task object of its own."""


def _waited(node: ast.expr) -> ast.Await:
    return ast.copy_location(_Suspend(node), node)


def _tuple_of(items: list[ast.expr], node: ast.AST) -> ast.Tuple:
    return ast.copy_location(ast.Tuple(list(items), ast.Load()), node)


def _calls_plain(node: ast.expr, plain: frozenset[str]) -> bool:
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id in plain
    )


def _node_suspends(node: ast.AST, plain: frozenset[str]) -> bool:
    if (
        isinstance(node, ast.Await)
        and not isinstance(node, _Run)
        and not _calls_plain(node.value, plain)
    ):
        return True
    if isinstance(node, ast.AsyncFor):
        return True
    if isinstance(
        node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)
    ):
        return False
    return any(_node_suspends(child, plain) for child in ast.iter_child_nodes(node))


def _stmts_suspend(
    stmts: list[ast.stmt], plain: frozenset[str] = frozenset()
) -> bool:
    """Return whether an ``await`` can pause. A call of a ``plain`` name cannot."""
    return any(_node_suspends(stmt, plain) for stmt in stmts)


def _bound_names(node: ast.AsyncFunctionDef) -> frozenset[str]:
    """Return each name that the function binds, so it hides a module name."""
    names: set[str] = set()
    for child in ast.walk(node):
        if isinstance(child, ast.arg):
            names.add(child.arg)
        elif isinstance(child, ast.Name) and not isinstance(child.ctx, ast.Load):
            names.add(child.id)
        elif isinstance(child, ast.ExceptHandler) and child.name is not None:
            names.add(child.name)
    return frozenset(names)


class _AsyncIteratorMixin(_CompilerBase):
    if TYPE_CHECKING:

        def _unify_default_type(
            self, item_desc: str, default_desc: str, node: ast.AST
        ) -> str: ...

    def _init_async_state(self, project: dict[str, LocalType]) -> None:
        self.promises: dict[str, str] = {}
        self.async_defs: set[str] = set()
        self.in_async: bool = False
        self.promise_elements: dict[str, str] = {}
        self.async_elements: dict[str, str] = {}
        self.async_serial: int = 0
        self.async_generator_names: dict[str, str] = {}
        self.async_generator_defs: dict[str, str] = {}
        self.discard_expression: bool = False
        self.async_generator_elements: dict[str, str] = {}
        self.async_iter_returns: dict[str, str] = {}
        for local in project.values():
            self.async_generator_elements.update(local.async_generators)

    def _async_owner_tables(
        self, owner: str
    ) -> tuple[dict[str, Any], dict[str, str], dict[str, str]] | None:
        if owner == self.class_internal:
            return self.methods, self.promises, self.async_iter_returns
        typed = self.project.get(owner)
        if typed is None:
            return None
        return typed.methods, typed.promises, typed.async_iter_returns

    def _async_iterator_element(self, owner: str) -> str | None:
        generator = self.async_generator_elements.get(owner)
        if generator is not None:
            return generator
        tables = self._async_owner_tables(owner)
        if tables is None:
            return None
        methods, promises, _iter_returns = tables
        next_method = methods.get("__anext__")
        if next_method is None or next_method.parameters:
            return None
        if next_method.result != _descriptor(_PY2APK_PROMISE):
            return None
        return promises.get("__anext__")

    def _async_protocol(self, owner: str) -> tuple[str, str] | None:
        generator = self.async_generator_elements.get(owner)
        if generator is not None:
            return generator, _ASYNC_ITERATOR_DESCRIPTOR
        tables = self._async_owner_tables(owner)
        if tables is None:
            return None
        methods, _promises, iter_returns = tables
        iterator_element = self._async_iterator_element(owner)
        iter_method = methods.get("__aiter__")
        if iter_method is None:
            if iterator_element is None:
                return None
            return iterator_element, _ASYNC_ITERATOR_DESCRIPTOR
        if iter_method.parameters:
            return None
        return self._aiter_protocol(
            owner, iter_method.result, iterator_element, iter_returns
        )

    def _aiter_protocol(
        self,
        owner: str,
        result: str,
        iterator_element: str | None,
        iter_returns: dict[str, str],
    ) -> tuple[str, str] | None:
        if result == _ASYNC_ITERATOR_DESCRIPTOR:
            element = iterator_element or iter_returns.get("__aiter__")
            if element is None:
                return None
            return element, result
        if not (result.startswith("L") and result.endswith(";")):
            return None
        target = _internal_name(result)
        if target == owner:
            return (iterator_element, result) if iterator_element else None
        element = self._async_iterator_element(target)
        if element is None:
            return None
        return element, result

    def _async_related(self, actual: str, wanted: str) -> bool:
        if wanted == _PY2APK_ASYNC_ITERATOR:
            return self._async_iterator_element(actual) is not None
        if wanted == _PY2APK_ASYNC_ITERABLE:
            return self._async_protocol(actual) is not None
        return False

    def _named_async_annotation(self, node: ast.Subscript) -> str | None:
        if _is_promise_ref(node.value, self.imports):
            if isinstance(node.slice, ast.Tuple):
                raise self.error(node, "Promise accepts one type argument")
            return _promise_type(self._annotation(node.slice))
        interface = _async_interface_ref(node.value, self.imports)
        if interface is not None:
            if isinstance(node.slice, ast.Tuple):
                raise self.error(
                    node, "async iterator annotations accept one type argument"
                )
            _ = self._annotation(node.slice)
            return _descriptor(interface)
        return None

    def _raw_async_annotation(self, node: ast.expr) -> bool:
        return _async_interface_ref(node, self.imports) is not None

    def _annotation_element(
        self,
        annotation: ast.expr | None,
        matches: Callable[[ast.expr], bool],
        message: str,
    ) -> str | None:
        if annotation is None:
            return None
        if isinstance(annotation, ast.Constant) and isinstance(annotation.value, str):
            try:
                parsed = ast.parse(annotation.value, mode="eval").body
            except SyntaxError as exc:
                raise self.error(
                    annotation, f"invalid string annotation {annotation.value!r}"
                ) from exc
            if not isinstance(parsed, ast.expr):
                raise self.error(
                    annotation, f"invalid string annotation {annotation.value!r}"
                )
            return self._annotation_element(parsed, matches, message)
        if not isinstance(annotation, ast.Subscript):
            return None
        if not matches(annotation.value):
            return None
        if isinstance(annotation.slice, ast.Tuple):
            raise self.error(annotation, message)
        return self._annotation(annotation.slice)

    def _async_annotation_element(
        self, annotation: ast.expr | None
    ) -> str | None:
        return self._annotation_element(
            annotation,
            lambda value: _async_interface_ref(value, self.imports) is not None,
            "async iterator annotations accept one type argument",
        )

    def _promise_annotation_element(self, annotation: ast.expr | None) -> str | None:
        return self._annotation_element(
            annotation,
            lambda value: _is_promise_ref(value, self.imports),
            "Promise accepts one type argument",
        )

    def _record_async_store(
        self,
        target: ast.expr,
        value: ast.expr,
        descriptor: str,
        annotation: ast.expr | None,
    ) -> None:
        if not isinstance(target, ast.Name):
            return
        stored = _jvm_descriptor(descriptor)
        if stored not in {_ASYNC_ITERATOR_DESCRIPTOR, _ASYNC_ITERABLE_DESCRIPTOR}:
            self.async_elements.pop(target.id, None)
            return
        element = (
            self._async_annotation_element(annotation)
            if annotation is not None
            else None
        )
        if element is None and isinstance(value, ast.Name):
            element = self.async_elements.get(value.id)
        if element is None:
            self.async_elements.pop(target.id, None)
            return
        self._set_mapped_element(
            self.async_elements, target, element, "async iterator element type"
        )

    def _promise_element(self, node: ast.expr) -> str | None:
        if isinstance(node, ast.Name) and node.id in self.promise_elements:
            return self.promise_elements[node.id]
        if not isinstance(node, ast.Call):
            items = _items_of(self._type_of(node))
            return items[0] if items else None
        if self._is_anext_call(node):
            _descriptor, element = self._resolve_anext_call(node)
            return element
        return self._call_promise_element(node)

    def _call_promise_element(self, node: ast.Call) -> str | None:
        if (
            isinstance(node.func, ast.Attribute)
            and node.func.attr == "__await__"
            and not node.args
            and not node.keywords
            and self._type_of(node.func.value) == _PROMISE_DESCRIPTOR
        ):
            return self._promise_element(node.func.value)
        py2apk_name = self._py2apk_call_name(node)
        if py2apk_name == "resolved":
            argument = self._single_call_argument(node)
            if argument is None:
                return None
            arg_type = self._type_of(argument)
            return "V" if arg_type == "null" else arg_type
        if py2apk_name == "rejected":
            return None
        binding = self._call_owner_name(node)
        if binding is None:
            return None
        owner, name = binding
        if owner == "asyncio" and name in {"shield", "wait_for"} and node.args:
            return self._awaitable_element(node.args[0])
        if owner == "asyncio/TaskGroup" and name == "create_task" and node.args:
            return self._awaitable_element(node.args[0])
        if owner == "asyncio" and name == "sleep":
            res_arg = node.args[1] if len(node.args) >= 2 else None
            if res_arg is None:
                for kw in node.keywords:
                    if kw.arg == "result":
                        res_arg = kw.value
                        break
            if res_arg is not None:
                res_type = self._type_of(res_arg)
                return "V" if res_type == "null" else res_type
        if (
            owner == "asyncio"
            and name == "_to_thread"
            and len(node.args) == 1
            and isinstance(node.args[0], ast.Lambda)
        ):
            body_type = self._type_of(node.args[0].body)
            return "V" if body_type == "null" else body_type
        return self._promises_for_owner(owner, name)

    def _awaitable_element(self, expr: ast.expr) -> str | None:
        element = self._promise_element(expr)
        if element is not None:
            return element
        actual = self._type_of(expr)
        if actual.startswith("L") and actual.endswith(";"):
            return self._promises_for_owner(_internal_name(actual), "__await__")
        return None

    @staticmethod
    def _single_call_argument(node: ast.Call) -> ast.expr | None:
        if len(node.args) == 1 and not node.keywords:
            return node.args[0]
        if (
            not node.args
            and len(node.keywords) == 1
            and node.keywords[0].arg == "value"
        ):
            return node.keywords[0].value
        return None

    def _owner_chain(self, owner: str) -> Iterator[str]:
        seen: set[str] = set()
        current: str | None = owner
        while current and current not in seen:
            seen.add(current)
            yield current
            if current == self.class_internal:
                current = (
                    self.super_internal
                    if self.super_internal != "java/lang/Object"
                    else None
                )
                continue
            typed = self.project.get(current)
            current = typed.base if typed is not None else None

    def _promises_for_owner(self, owner: str, name: str) -> str | None:
        if owner in self.async_generator_elements:
            if name == "aclose":
                return "V"
            if name == "__anext__":
                return self.async_generator_elements[owner]
        for current in self._owner_chain(owner):
            table = (
                self.promises
                if current == self.class_internal
                else (
                    self.project[current].promises
                    if current in self.project
                    else None
                )
            )
            if table is not None and name in table:
                return table[name]
        return None

    def _is_async_def(self, owner: str, name: str) -> bool:
        for current in self._owner_chain(owner):
            if current == self.class_internal:
                if name in self.async_defs or name in self.methods:
                    return name in self.async_defs
                continue
            typed = self.project.get(current)
            if typed is None:
                return False
            if name in typed.async_defs or name in typed.methods:
                return name in typed.async_defs
        return False

    def _call_owner_name(self, node: ast.Call) -> tuple[str, str] | None:
        func = node.func
        if isinstance(func, ast.Name):
            return self._named_call_owner(func)
        if not isinstance(func, ast.Attribute):
            return None
        return self._attribute_call_owner(func)

    def _named_call_owner(self, func: ast.Name) -> tuple[str, str] | None:
        if func.id in self.locals:
            return None
        imported = self.imported_functions.get(func.id)
        if imported is not None:
            return imported
        if func.id in self.promises:
            return self.class_internal, func.id
        parent = self._owning_module()
        if parent is None:
            return None
        parent_type = self.project.get(parent)
        if parent_type is not None and func.id in parent_type.promises:
            return parent, func.id
        return None

    def _owning_module(self) -> str | None:
        if "/" not in self.class_internal:
            return None
        return self.class_internal.rsplit("/", 1)[0]

    def _attribute_call_owner(self, func: ast.Attribute) -> tuple[str, str] | None:
        value = func.value
        if self._is_super_call(value):
            return self.super_internal, func.attr
        if isinstance(value, ast.Name) and value.id == "self" and value.id in self.locals:
            return self.class_internal, func.attr
        if self._is_type_reference(value):
            try:
                owner = self._resolve_type_name(value)
            except JasminCompilerError:
                return None
            return owner, func.attr
        try:
            receiver = self._type_of(value)
        except JasminCompilerError:
            return None
        if not receiver.startswith("L"):
            return None
        return _internal_name(receiver), func.attr

    def _py2apk_call_name(self, node: ast.Call) -> str | None:
        func = node.func
        if isinstance(func, ast.Name):
            if func.id in self.locals:
                return None
            imported = self.imported_functions.get(func.id)
            if imported is not None and imported[0] == "py2apk":
                return imported[1]
            return None
        if isinstance(func, ast.Attribute):
            if isinstance(func.value, ast.Name) and func.value.id in self.locals:
                return None
            try:
                owner = self._resolve_type_name(func.value)
            except JasminCompilerError:
                return None
            if owner == "py2apk":
                return func.attr
        return None

    def _is_rejected_expression(self, node: ast.expr) -> bool:
        return isinstance(node, ast.Call) and self._py2apk_call_name(node) == "rejected"

    def _is_anext_call(self, node: ast.Call) -> bool:
        return (
            isinstance(node.func, ast.Name)
            and node.func.id == "anext"
            and node.func.id not in self.locals
        )

    def _resolve_anext_call(self, node: ast.Call) -> tuple[str, str]:
        if node.keywords:
            raise self.error(node, "anext() does not accept keyword arguments")
        if len(node.args) not in {1, 2}:
            raise self.error(node, "anext() takes one or two arguments")
        return self._resolve_async_iterator(node.args[0])

    def _resolve_async_iterator(self, node: ast.expr) -> tuple[str, str]:
        descriptor = self._type_of(node)
        if descriptor == _ASYNC_ITERATOR_DESCRIPTOR:
            element = None
            if isinstance(node, ast.Name):
                element = self.async_elements.get(node.id)
            if element is None:
                raise self.error(
                    node, "async iterator annotation requires a known element type"
                )
            return descriptor, element
        if descriptor == _ASYNC_ITERABLE_DESCRIPTOR:
            raise self.error(node, "anext() requires an async iterator")
        if descriptor.startswith("L") and descriptor.endswith(";"):
            element = self._async_iterator_element(_internal_name(descriptor))
            if element is not None:
                return descriptor, element
        raise self.error(node, "expected an async iterator or async iterable")

    def _resolve_async_iterable(
        self, node: ast.expr
    ) -> tuple[str, str, bool]:
        descriptor = self._type_of(node)
        if descriptor in {
            _ASYNC_ITERATOR_DESCRIPTOR,
            _ASYNC_ITERABLE_DESCRIPTOR,
        }:
            element = None
            if isinstance(node, ast.Name):
                element = self.async_elements.get(node.id)
            if element is None:
                raise self.error(
                    node, "async iterator annotation requires a known element type"
                )
            return descriptor, element, descriptor == _ASYNC_ITERABLE_DESCRIPTOR
        if descriptor.startswith("L") and descriptor.endswith(";"):
            owner = _internal_name(descriptor)
            generator = self.async_generator_elements.get(owner)
            if generator is not None:
                return descriptor, generator, False
            info = self._async_protocol(owner)
            if info is not None:
                return descriptor, info[0], True
        raise self.error(node, "expected an async iterator or async iterable")

    def _emit_anext_call(self, node: ast.Call) -> str:
        _descriptor, element = self._resolve_anext_call(node)
        produced = self._expression(node.args[0])
        if produced != _ASYNC_ITERATOR_DESCRIPTOR:
            self._instruction("checkcast py2apk/AsyncIterator")
        self._instruction(
            "invokeinterface py2apk/AsyncIterator/__anext__()Lpy2apk/Promise; 1"
        )
        if len(node.args) == 2:
            self._emit_anext_default(node.args[1], element)
            self._instruction(
                "invokestatic py2apk/anext_default"
                "(Lpy2apk/Promise;Ljava/lang/Object;)Lpy2apk/Promise;"
            )
        return _PROMISE_DESCRIPTOR

    def _emit_anext_default(self, node: ast.expr, element: str) -> None:
        if element == "V":
            actual = self._expression(node)
            if _boxes(actual):
                self._box(actual)
            return
        actual = self._expression_as(node, element)
        if element == _OBJECT_DESCRIPTOR:
            if _boxes(actual):
                self._box(actual)
            return
        unified = self._unify_default_type(element, actual, node)
        if _boxes(actual):
            if unified in _BOX_METHODS and actual != unified:
                self._widen(actual, unified)
                self._box(unified)
            else:
                self._box(actual)

    def _type_anext_call(self, node: ast.Call) -> str:
        _ = self._resolve_anext_call(node)
        return _PROMISE_DESCRIPTOR

    def _async_for_statement(self, node: ast.AsyncFor) -> None:
        if not self.in_async:
            raise self.error(node, "async for is only supported inside async def")
        names = self._for_target_names(node.target)
        _descriptor, element, needs_aiter = self._resolve_async_iterable(node.iter)
        produced = self._expression(node.iter)
        direct_owner = (
            _internal_name(produced)
            if not needs_aiter
            and produced.startswith("L")
            and produced.endswith(";")
            and _internal_name(produced) in self.async_generator_elements
            else None
        )
        if direct_owner is not None:
            iterator = self._cursor_name("ait")
            self._keep(iterator, produced, node)

            def _emit_direct_anext() -> None:
                self._instruction(
                    f"invokevirtual {direct_owner}/$anext_enter()Lpy2apk/Promise;"
                )
                if self._can_suspend():
                    self._emit_suspend_on_stack_promise()
                else:
                    self._instruction(
                        "invokevirtual py2apk/Promise/get()Ljava/lang/Object;"
                    )

            self._emit_for_caught(
                node,
                names,
                element,
                iterator,
                (),
                "java/util/NoSuchElementException",
                emit_next=_emit_direct_anext,
            )
            return
        if needs_aiter:
            self._instruction(
                "invokeinterface py2apk/AsyncIterable/__aiter__"
                "()Lpy2apk/AsyncIterator; 1"
            )
        elif produced != _ASYNC_ITERATOR_DESCRIPTOR:
            self._instruction("checkcast py2apk/AsyncIterator")
        iterator = self._cursor_name("ait")
        self._keep(iterator, _ASYNC_ITERATOR_DESCRIPTOR, node)

        def _emit_iface_anext() -> None:
            self._instruction(
                "invokeinterface py2apk/AsyncIterator/__anext__()Lpy2apk/Promise; 1"
            )
            if self._can_suspend():
                self._emit_suspend_on_stack_promise()
            else:
                self._instruction(
                    "invokevirtual py2apk/Promise/get()Ljava/lang/Object;"
                )

        self._emit_for_caught(
            node,
            names,
            element,
            iterator,
            (),
            "java/util/NoSuchElementException",
            emit_next=_emit_iface_anext,
        )


class _AsyncMixin(_AsyncIteratorMixin):
    STMT_HANDLERS: ClassVar[dict[type[Any], str]] = {
        ast.AsyncFor: "_async_for_statement",
    }
    EXPR_HANDLERS: ClassVar[dict[type[Any], str]] = {
        ast.Await: "_await_handler",
        _Run: "_await_handler",
        _Suspend: "_await_handler",
    }
    TYPE_HANDLERS: ClassVar[dict[type[Any], str]] = {
        ast.Await: "_await_result_type",
        _Run: "_await_result_type",
        _Suspend: "_await_result_type",
    }

    def _await_handler(self, node: ast.Await) -> str:
        return self._await_expression(node, None)

    def _expected(self, node: ast.expr, wanted: str, *, emit: bool) -> str:
        if isinstance(node, ast.Await):
            if emit:
                return self._await_expression(node, wanted)
            return self._awaited_type(node, wanted)
        if emit:
            return self._expression(node)
        return self._type_of(node)

    def _expression_expected(self, node: ast.expr, wanted: str) -> str:
        return self._expected(node, wanted, emit=True)

    def _type_expected(self, node: ast.expr, wanted: str) -> str:
        return self._expected(node, wanted, emit=False)

    def _argument_type(self, node: ast.expr) -> str:
        if isinstance(node, ast.Await):
            actual = self._type_of(node.value)
            if self._is_future_type(actual):
                return _AWAIT_UNKNOWN
            if actual == _PROMISE_DESCRIPTOR and self._is_rejected_expression(node.value):
                return _AWAIT_UNKNOWN
            return self._awaited_type(node, None)
        return self._type_of(node)

    def _argument_compatible(self, actual: str, wanted: str) -> bool:
        if actual == _AWAIT_UNKNOWN:
            return True
        return super()._argument_compatible(actual, wanted)

    def _await_result_type(self, node: ast.Await) -> str:
        return self._awaited_type(node, None)

    def _awaited_type(self, node: ast.Await, expected: str | None) -> str:
        return self._await_result(node, expected, emit=False)

    def _awaitable_promise(self, expr: ast.expr) -> ast.expr | None:
        """Turn an object with ``__await__`` into a ``Promise`` call, or None."""
        actual = self._type_of(expr)
        if not (actual.startswith("L") and actual.endswith(";")):
            return None
        internal = _internal_name(actual)
        for current in self._owner_chain(internal):
            methods = (
                self.methods
                if current == self.class_internal
                else (
                    self.project[current].methods
                    if current in self.project
                    else None
                )
            )
            if methods is None or "__await__" not in methods:
                continue
            sig = methods["__await__"]
            if (
                sig.opcode == "invokevirtual"
                and not sig.parameters
                and sig.result == _PROMISE_DESCRIPTOR
            ):
                attr = ast.copy_location(
                    ast.Attribute(value=expr, attr="__await__", ctx=ast.Load()),
                    expr,
                )
                return ast.copy_location(ast.Call(func=attr, args=[], keywords=[]), expr)
            return None
        return None

    def _await_promise_or_type(
        self, node: ast.Await, expr: ast.expr, expected: str | None, *, emit: bool
    ) -> str:
        if emit:
            return self._await_promise(node, expr, expected)
        return self._promise_awaited_type(node, expr, expected)

    def _await_result(
        self, node: ast.Await, expected: str | None, *, emit: bool
    ) -> str:
        if emit and not (self.in_async or isinstance(node, _Run)):
            raise self.error(node, "await is only supported inside async def")
        if emit and isinstance(node, _Run):
            self._instruction("invokestatic py2apk/check_run_thread()V")
        expr = node.value
        if isinstance(expr, ast.Call) and _is_call_to(expr, {"asyncio.gather"}):
            return self._await_all(expr, emit=emit)
        actual = self._type_of(expr)
        if actual == _PROMISE_DESCRIPTOR:
            return self._await_promise_or_type(node, expr, expected, emit=emit)
        if self._is_future_type(actual):
            return (
                self._await_future(node, expr, expected)
                if emit
                else self._future_awaited_type(node, expected)
            )
        awaited = self._awaitable_promise(expr)
        if awaited is not None:
            return self._await_promise_or_type(node, awaited, expected, emit=emit)
        raise self.error(node, "await requires a Promise or Future")

    def _await_all(self, node: ast.Call, *, emit: bool) -> str:
        """Lower ``await asyncio.gather(...)``. Each call starts before the wait."""
        if node.keywords:
            raise self.error(node, "gather() accepts only awaitables")
        if len(node.args) == 1 and isinstance(node.args[0], ast.Starred):
            return self._await_each(node, node.args[0].value, emit=emit)
        results = [_waited(item) for item in node.args]
        kinds = {self._type_of(item) for item in results}
        if kinds == {"V"}:
            if emit:
                held = [self._hold_value(item) for item in node.args]
                if self._can_suspend() and len(held) > 1:
                    self._emit_cancel_guard(
                        held,
                        lambda: [self._expression(_waited(item)) for item in held],
                    )
                else:
                    for item in held:
                        _ = self._expression(_waited(item))
            return "V"
        evaluated: list[ast.expr]
        if emit:
            held = [self._hold_value(item) for item in node.args]
            if self._can_suspend():
                if len(held) > 1:
                    collected: list[ast.expr] = []
                    self._emit_cancel_guard(
                        held,
                        lambda: collected.extend(
                            self._hold_value(_waited(item)) for item in held
                        ),
                    )
                    evaluated = collected
                else:
                    evaluated = [self._hold_value(_waited(item)) for item in held]
            else:
                evaluated = [_waited(item) for item in held]
        else:
            evaluated = list(results)
        if len(kinds) == 1:
            listed = ast.copy_location(ast.List(evaluated, ast.Load()), node)
            return self._expression(listed) if emit else self._type_of(listed)
        several = _tuple_of(evaluated, node)
        kind = self._expression(several) if emit else self._type_of(several)
        return _mixed_list(_tuple_items(kind) or ())

    def _emit_cancel_guard(
        self,
        items: Sequence[ast.expr],
        body: Callable[[], object],
        *,
        is_list: bool = False,
    ) -> None:
        try_start = self._label("gath_try")
        try_end = self._label("gath_end")
        catch_lbl = self._label("gath_cancel")
        done_lbl = self._label("gath_done")
        err_slot = self.next_local
        self.next_local += 1
        self._instruction(
            f".catch py2apk/CancelledError from {try_start} to {try_end} using {catch_lbl}",
            indented=False,
        )
        self._instruction(f"{try_start}:", indented=False)
        body()
        self._instruction(f"{try_end}:", indented=False)
        self._instruction(f"goto {done_lbl}")
        self._instruction(f"{catch_lbl}:", indented=False)
        self._instruction(f"astore {err_slot}")
        for item in items:
            if isinstance(item, ast.Name):
                self._load_local(item.id)
                if is_list:
                    self._instruction(
                        "invokestatic py2apk/cancel_all(Ljava/util/ArrayList;)V"
                    )
                else:
                    self._instruction(
                        "invokestatic py2apk/cancel_if_promise(Ljava/lang/Object;)V"
                    )
        self._instruction(f"aload {err_slot}")
        self._instruction("athrow")
        self._instruction(f"{done_lbl}:", indented=False)

    def _await_each(self, node: ast.Call, source: ast.expr, *, emit: bool) -> str:
        started = _listed(source)
        element_type = self._sequence_element(self._type_of(started)) or ""
        items = _items_of(element_type)
        if not items and element_type.startswith("L") and element_type.endswith(";"):
            awaited_elem = self._promises_for_owner(
                _internal_name(element_type), "__await__"
            )
            if awaited_elem is not None:
                items = (awaited_elem,)
        if items == ("V",):
            if emit:
                held_list = self._hold_value(started)
                if self._can_suspend():
                    item_name = self._cursor_name("gitem")
                    loop = ast.fix_missing_locations(
                        ast.copy_location(
                            ast.For(
                                ast.Name(item_name, ast.Store()),
                                held_list,
                                [ast.Expr(_waited(ast.Name(item_name, ast.Load())))],
                                [],
                            ),
                            node,
                        )
                    )
                    self._emit_cancel_guard(
                        [held_list],
                        lambda: self._statement(loop),
                        is_list=True,
                    )
                else:
                    self._each_value(
                        node,
                        held_list,
                        lambda value: [
                            ast.copy_location(ast.Expr(_waited(value)), node)
                        ],
                    )
            return "V"
        if not emit:
            listed = _listed(started)
            listed.elt = _waited(listed.elt)
            return self._type_of(listed)
        source = self._hold_value(started)
        if not self._can_suspend():
            listed = _listed(source)
            listed.elt = _waited(listed.elt)
            return self._expression(listed)
        item_type = items[0] if items else _OBJECT_DESCRIPTOR
        out_name = self._cursor_name("gath")
        self._instruction("new java/util/ArrayList")
        self._instruction("dup")
        self._instruction("invokespecial java/util/ArrayList/<init>()V")
        out_desc = _Typed(_ARRAY_LIST, (item_type,))
        self._keep(out_name, out_desc, node)

        item_name = self._cursor_name("gitem")
        tmp_name = self._cursor_name("gval")
        loop = ast.fix_missing_locations(
            ast.copy_location(
                ast.For(
                    ast.Name(item_name, ast.Store()),
                    source,
                    [
                        ast.Assign(
                            [ast.Name(tmp_name, ast.Store())],
                            _waited(ast.Name(item_name, ast.Load())),
                        ),
                        ast.Expr(
                            ast.Call(
                                ast.Attribute(
                                    ast.Name(out_name, ast.Load()),
                                    "append",
                                    ast.Load(),
                                ),
                                [ast.Name(tmp_name, ast.Load())],
                                [],
                            )
                        ),
                    ],
                    [],
                ),
                node,
            )
        )
        self._emit_cancel_guard(
            [source],
            lambda: self._statement(loop),
            is_list=True,
        )
        self._load_local(out_name)
        return out_desc

    def _promise_awaited_type(
        self, node: ast.Await, expr: ast.expr, expected: str | None
    ) -> str:
        element = self._promise_element(expr)
        if element is not None:
            return element
        if self._is_rejected_expression(expr):
            if expected is not None:
                return expected
            return _OBJECT_DESCRIPTOR
        raise self.error(node, "await requires a Promise with known element type")

    def _future_awaited_type(self, node: ast.Await, expected: str | None) -> str:
        if expected is not None:
            if expected == "V":
                raise self.error(node, "Future await cannot be used as a void value")
            return expected
        return _OBJECT_DESCRIPTOR

    def _await_expression(self, node: ast.Await, expected: str | None) -> str:
        return self._await_result(node, expected, emit=True)

    @cached_property
    def _plain_async(self) -> frozenset[str]:
        """The module functions that ``await`` can call without a task object.

        Such an ``async def`` never pauses: it has no ``await``, or it awaits
        only direct calls of other names in this set. A cycle stays out.
        """
        functions = [
            item
            for item in self.tree.body
            if isinstance(item, ast.AsyncFunctionDef)
            and not _has_yield(item)
            and item.name not in self.imported_functions
            and not self._wants_own_task(item)
        ]
        plain: frozenset[str] = frozenset()
        while True:
            found = frozenset(
                item.name
                for item in functions
                if not _stmts_suspend(item.body, plain - _bound_names(item))
            )
            if found == plain:
                return plain
            plain = found

    def _wants_own_task(self, node: ast.AsyncFunctionDef) -> bool:
        for child in ast.walk(node):
            if isinstance(child, ast.Attribute) and child.attr in _OWN_TASK_CALLS:
                return True
            if not isinstance(child, ast.Name):
                continue
            imported = self.imported_functions.get(child.id)
            name = child.id if imported is None else imported[1]
            if name in _OWN_TASK_CALLS:
                return True
        return False

    def _is_plain_async(self, owner: str, name: str) -> bool:
        return owner == self.module_internal and name in self._plain_async

    def _emit_suspend_on_stack_promise(self) -> None:
        """Wait for the promise on the stack, and leave its value there.

        A coroutine is its own task. An async generator is not a promise, so
        its task is ``$promise``, the promise of the running ``__anext__`` or
        ``aclose``. That task gets the cancel and gives it to ``$wait``.
        """
        internal = self.generator_internal or self.suspend_internal
        if internal is None:
            raise JasminCompilerError("suspend without a state-machine class")
        is_gen = self.generator_internal is not None

        def load_task() -> None:
            self._instruction("aload_0")
            if is_gen:
                self._instruction(f"getfield {internal}/$promise Lpy2apk/Promise;")

        resume = self._label("suspres")
        self.resume_labels.append(resume)
        state = len(self.resume_labels)
        self._instruction("aload_0")
        self._instruction("swap")
        self._instruction(f"putfield {internal}/$wait Lpy2apk/Promise;")
        self._instruction("aload_0")
        self._instruction(f"getfield {internal}/$wait Lpy2apk/Promise;")
        self._instruction("invokevirtual py2apk/Promise/is_done()Z")
        self._instruction(f"ifne {resume}")
        self.generator_spill_marks.append(len(self.instructions))
        self._instruction("aload_0")
        self._emit_int(state)
        self._instruction(f"putfield {internal}/$state I")
        load_task()
        self._instruction("aload_0")
        self._instruction(f"getfield {internal}/$wait Lpy2apk/Promise;")
        self._instruction(
            "invokevirtual py2apk/Promise/set_waiting(Lpy2apk/Promise;)V"
        )
        self._instruction("aload_0")
        self._instruction(f"getfield {internal}/$wait Lpy2apk/Promise;")
        load_task()
        self._instruction("invokevirtual py2apk/Promise/then(Ljava/lang/Runnable;)Z")
        self._instruction(f"ifeq {resume}")
        if is_gen:
            self._instruction("getstatic py2apk$Suspend/TOKEN Ljava/lang/Object;")
            self._instruction("areturn")
        else:
            self._instruction("return")
        self._instruction(f"{resume}:", indented=False)
        load_task()
        self._instruction("aload_0")
        self._instruction(f"getfield {internal}/$wait Lpy2apk/Promise;")
        self._instruction(
            "invokevirtual py2apk/Promise/resume_wait(Lpy2apk/Promise;)Ljava/lang/Object;"
        )
        self._instruction("aload_0")
        self._instruction("aconst_null")
        self._instruction(f"putfield {internal}/$wait Lpy2apk/Promise;")

    def _await_promise(
        self, node: ast.Await, expr: ast.expr, expected: str | None
    ) -> str:
        element = self._promise_element(expr)
        if element is not None:
            called: str | None = None
            if not isinstance(node, _Run) and isinstance(expr, ast.Call):
                called = self._emit_direct_async_call(expr, element)
            if called == "result":
                return element
            if called is None:
                _ = self._expression(expr)
            if not isinstance(node, _Run) and self._can_suspend():
                self._emit_suspend_on_stack_promise()
            else:
                self._instruction(
                    "invokevirtual py2apk/Promise/get()Ljava/lang/Object;"
                )
            return self._restore_awaited_type(element, node)
        if self._is_rejected_expression(expr):
            return self._await_rejected(node, expr, expected)
        raise self.error(node, "await requires a Promise with known element type")

    def _await_rejected(
        self, node: ast.Await, expr: ast.expr, expected: str | None
    ) -> str:
        _ = self._expression(expr)
        if not isinstance(node, _Run) and self._can_suspend():
            self._emit_suspend_on_stack_promise()
        else:
            self._instruction("invokevirtual py2apk/Promise/get()Ljava/lang/Object;")
        if expected is not None:
            if expected == "V":
                self._instruction("pop")
                return "V"
            return self._coerce_from_object(expected, node)
        if self.discard_expression:
            return _OBJECT_DESCRIPTOR
        raise self.error(
            node,
            "await of rejected(...) needs an annotation, cast, or statement discard",
        )

    def _await_future(
        self, node: ast.Await, expr: ast.expr, expected: str | None
    ) -> str:
        if expected == "V":
            raise self.error(node, "Future await cannot be used as a void value")
        _ = self._expression(expr)
        done_label = self._label("future_done")
        self._instruction("dup")
        self._instruction("invokeinterface java/util/concurrent/Future/isDone()Z 1")
        self._instruction(f"ifne {done_label}")
        self._instruction("invokestatic py2apk/check_not_ui_thread()V")
        self._instruction(f"{done_label}:")
        self._instruction(
            "invokeinterface java/util/concurrent/Future/get()Ljava/lang/Object; 1"
        )
        if expected is None:
            return _OBJECT_DESCRIPTOR
        return self._coerce_from_object(expected, node)

    def _restore_awaited_type(self, element: str, node: ast.AST) -> str:
        if element == "V":
            self._instruction("pop")
            return "V"
        return self._coerce_from_object(element, node)

    def _coerce_from_object(self, wanted: str, node: ast.AST) -> str:
        if wanted == "V":
            self._instruction("pop")
            return "V"
        if wanted == _OBJECT_DESCRIPTOR:
            return wanted
        try:
            return self._restore_yield_type(wanted)
        except JasminCompilerError as exc:
            raise self.error(node, f"cannot restore awaited type {wanted}") from exc

    def _is_future_type(self, actual: str) -> bool:
        if not (actual.startswith("L") and actual.endswith(";")):
            return False
        internal = _internal_name(actual)
        if internal == "java/util/concurrent/Future":
            return True
        return self._related(internal, "java/util/concurrent/Future", set())

    def _note_parameter_annotations(self, arguments: list[ast.arg]) -> None:
        for argument in arguments:
            if argument.annotation is None:
                continue
            element = self._promise_annotation_element(argument.annotation)
            if element is not None:
                self.promise_elements[argument.arg] = element
                continue
            async_element = self._async_annotation_element(argument.annotation)
            if async_element is not None:
                self.async_elements[argument.arg] = async_element

    def _record_promise_store(
        self,
        target: ast.expr,
        value: ast.expr,
        descriptor: str,
        annotation: ast.expr | None,
    ) -> None:
        if not isinstance(target, ast.Name):
            return
        if _jvm_descriptor(descriptor) != _PROMISE_DESCRIPTOR:
            self.promise_elements.pop(target.id, None)
            return
        if annotation is not None:
            element = self._promise_annotation_element(annotation)
            if element is None:
                self.promise_elements.pop(target.id, None)
                return
            value_element = self._promise_element(value)
            if value_element is not None and value_element != element:
                raise self.error(
                    value,
                    f"promise element type {value_element} does not match {element}",
                )
            self._set_mapped_element(
                self.promise_elements, target, element, "promise element type"
            )
            return
        element = self._promise_element(value)
        if element is None:
            self.promise_elements.pop(target.id, None)
            return
        self._set_mapped_element(
            self.promise_elements, target, element, "promise element type"
        )

    def _async_capture_defs(
        self,
        node: ast.AsyncFunctionDef,
        signature: Any,
        is_static: bool,
    ) -> list[tuple[str, str, str]]:
        capture_defs: list[tuple[str, str, str]] = []
        if not is_static:
            capture_defs.append(("$self", "self", _descriptor(self.class_internal)))
        arguments = all_parameters(node.args, has_self=not is_static)
        for argument, descriptor in zip(arguments, signature.parameters, strict=True):
            capture_defs.append((argument.arg, argument.arg, descriptor))
        return capture_defs

    def _compile_async_method(self, node: ast.AsyncFunctionDef) -> None:
        signature = self.methods[node.name]
        element = self.promises.get(node.name)
        if element is None:
            raise self.error(node, "async def is missing return metadata")
        is_static = signature.opcode == "invokestatic"
        capture_defs = self._async_capture_defs(node, signature, is_static)
        self.async_serial += 1
        serial = self.async_serial
        task_internal = f"{self.class_internal}$async${serial}"
        simple = self.class_internal.rsplit("/", 1)[-1]
        ctor_params = "".join(
            _jvm_descriptor(descriptor)
            for _field_name, _local_name, descriptor in capture_defs
        )
        plain = self._is_plain_async(self.class_internal, node.name)
        has_suspend = not plain and _stmts_suspend(node.body)
        saved = (
            self.instructions,
            self.locals,
            self.next_local,
            self.preview_locals,
            self.lambda_body,
            self.list_elements,
            self.promise_elements,
            self.async_elements,
            self.loops,
            self.handlers,
            self.regions,
            self._stmt_depth,
            self.method_result,
            self.in_async,
            self.discard_expression,
            self._body_scan,
            self.generator_internal,
            self.generator_element,
            self.suspend_internal,
            self.generator_fields,
            self.generator_spill_marks,
            self.generator_exhausted,
            self.resume_labels,
            self.yield_cursor,
        )
        try:
            wrapper, wrapper_limit = self._emit_async_wrapper(
                node, signature, capture_defs, task_internal, ctor_params, is_static
            )
            enter, enter_limit = self._emit_async_enter(
                node,
                signature,
                capture_defs,
                task_internal,
                ctor_params,
                is_static,
            )
            body, body_limit, extra_fields = self._compile_async_body(
                node,
                element,
                capture_defs,
                task_internal,
                is_static=is_static,
                has_suspend=has_suspend,
                plain=plain,
            )
        finally:
            (
                self.instructions,
                self.locals,
                self.next_local,
                self.preview_locals,
                self.lambda_body,
                self.list_elements,
                self.promise_elements,
                self.async_elements,
                self.loops,
                self.handlers,
                self.regions,
                self._stmt_depth,
                self.method_result,
                self.in_async,
                self.discard_expression,
                self._body_scan,
                self.generator_internal,
                self.generator_element,
                self.suspend_internal,
                self.generator_fields,
                self.generator_spill_marks,
                self.generator_exhausted,
                self.resume_labels,
                self.yield_cursor,
            ) = saved
        access = "public static" if is_static else "public"
        self._append_async_method(
            f"{access} {node.name}{signature.descriptor}", wrapper, wrapper_limit
        )
        params = "".join(_jvm_descriptor(p) for p in signature.parameters)
        self._append_async_method(
            f"{access} {node.name}$enter({params})Lpy2apk/Promise;",
            enter,
            enter_limit,
        )
        if plain:
            name = f"{node.name}$plain({params}){_jvm_descriptor(element)}"
            self._append_async_method(f"{access} {name}", body, body_limit)
            body = self._plain_body_lines(name, element, capture_defs, task_internal)
            body_limit = 1
        text = self._async_task_class(
            task_internal,
            element,
            capture_defs,
            extra_fields,
            ctor_params,
            body,
            body_limit,
            has_suspend=has_suspend,
        )
        filename = f"{simple}$async${serial}.j"
        if any(name == filename for name, _text in self.extra_classes):
            filename = self.class_internal.replace("/", "$") + f"$async${serial}.j"
        self.extra_classes.append((filename, text))

    def _plain_body_lines(
        self,
        name: str,
        element: str,
        capture_defs: list[tuple[str, str, str]],
        task_internal: str,
    ) -> list[str]:
        """Return the task body that calls the ``$plain`` method ``name``."""
        lines: list[str] = []
        for field_name, _local_name, descriptor in capture_defs:
            lines.append("    aload_0")
            lines.append(
                f"    getfield {task_internal}/{field_name} {_jvm_descriptor(descriptor)}"
            )
        lines.append(f"    invokestatic {self.class_internal}/{name}")
        lines.append(f"    {'return' if element == 'V' else _return_opcode(element)}")
        return lines

    def _emit_async_wrapper(
        self,
        node: ast.AsyncFunctionDef,
        signature: Any,
        capture_defs: list[tuple[str, str, str]],
        task_internal: str,
        ctor_params: str,
        is_static: bool,
    ) -> tuple[list[str], int]:
        self._bind_parameters(node, signature, static=is_static)
        self.method_result = signature.result
        self._instruction(f"new {task_internal}")
        self._instruction("dup")
        for _field_name, local_name, _capture_descriptor in capture_defs:
            self._load_local(local_name)
        self._instruction(f"invokespecial {task_internal}/<init>({ctor_params})V")
        self._instruction("dup")
        self._instruction("invokevirtual py2apk/Promise/schedule_self()V")
        self._instruction("areturn")
        return list(self.instructions), self.next_local

    def _emit_async_enter(
        self,
        node: ast.AsyncFunctionDef,
        signature: Any,
        capture_defs: list[tuple[str, str, str]],
        task_internal: str,
        ctor_params: str,
        is_static: bool,
    ) -> tuple[list[str], int]:
        self._bind_parameters(node, signature, static=is_static)
        self.method_result = _PROMISE_DESCRIPTOR
        task_slot = self.next_local
        self.next_local += 1
        prev_slot = self.next_local
        self.next_local += 1
        err_slot = self.next_local
        self.next_local += 1
        try_lbl = self._label("enter_try")
        end_lbl = self._label("enter_end")
        catch_lbl = self._label("enter_catch")
        self._instruction(
            f".catch java/lang/Throwable from {try_lbl} to {end_lbl} using {catch_lbl}",
            indented=False,
        )
        self._instruction(f"new {task_internal}")
        self._instruction("dup")
        for _field_name, local_name, _capture_descriptor in capture_defs:
            self._load_local(local_name)
        self._instruction(f"invokespecial {task_internal}/<init>({ctor_params})V")
        self._instruction(f"astore {task_slot}")
        self._instruction(f"aload {task_slot}")
        self._instruction("invokevirtual py2apk/Promise/start_inline()V")
        self._instruction(f"aload {task_slot}")
        self._instruction(
            "invokestatic py2apk/enter_inline(Lpy2apk/Promise;)Lpy2apk/Promise;"
        )
        self._instruction(f"astore {prev_slot}")
        self._instruction(f"{try_lbl}:", indented=False)
        self._instruction(f"aload {task_slot}")
        self._instruction(f"invokevirtual {task_internal}/$step()V")
        self._instruction(f"{end_lbl}:", indented=False)
        self._instruction(f"aload {prev_slot}")
        self._instruction(
            "invokestatic py2apk/swap_current_task(Lpy2apk/Promise;)Lpy2apk/Promise;"
        )
        self._instruction("pop")
        self._instruction(f"aload {task_slot}")
        self._instruction("areturn")
        self._instruction(f"{catch_lbl}:", indented=False)
        self._instruction(f"astore {err_slot}")
        self._instruction(f"aload {prev_slot}")
        self._instruction(
            "invokestatic py2apk/swap_current_task(Lpy2apk/Promise;)Lpy2apk/Promise;"
        )
        self._instruction("pop")
        self._instruction(f"aload {err_slot}")
        self._instruction("athrow")
        return list(self.instructions), self.next_local

    def _append_async_method(
        self, header: str, body: list[str], limit: int
    ) -> None:
        self.lines.append(f".method {header}")
        self.lines.append("    .limit stack 32")
        self.lines.append(f"    .limit locals {max(limit, 1)}")
        self.lines.extend(body)
        self.lines.append(".end method")
        self.lines.append("")

    def _emit_async_override_enter(
        self,
        node: ast.FunctionDef,
        signature: Any,
    ) -> None:
        params = "".join(_jvm_descriptor(p) for p in signature.parameters)
        saved = (self.instructions, self.next_local)
        self.instructions = []
        self._instruction("aload_0")
        slot = 1
        for descriptor in signature.parameters:
            self._instruction(f"{self._load_opcode(descriptor)} {slot}")
            slot += 2 if descriptor in {"D", "J"} else 1
        self._instruction(
            f"invokevirtual {self.class_internal}/{node.name}{signature.descriptor}"
        )
        self._instruction("areturn")
        body = list(self.instructions)
        self.instructions, self.next_local = saved
        self.lines.append(
            f".method public {node.name}$enter({params})Lpy2apk/Promise;"
        )
        self.lines.append("    .limit stack 32")
        self.lines.append(f"    .limit locals {max(slot, 1)}")
        self.lines.extend(body)
        self.lines.append(".end method")
        self.lines.append("")

    def _emit_box_async_result(self, element: str) -> None:
        if element == "V":
            self._instruction("aconst_null")
            return
        if element in _BOX_METHODS:
            self._box(element)
            return
        if _is_tuple(element):
            self._instruction(
                "invokestatic py2apk/tuple_of(Ljava/lang/Object;)Lpy2apk/Tuple;"
            )

    def _emit_suspend_return(self, node: ast.Return) -> None:
        internal = self.suspend_internal
        if internal is None:
            raise self.error(node, "suspend return without a state-machine class")
        if node.value is None and self.method_result != "V":
            raise self.error(node, "this return needs a value")
        if node.value is None or (
            self.method_result == "V"
            and isinstance(node.value, ast.Constant)
            and node.value.value is None
        ):
            with self._leaving(0):
                self._instruction("aload_0")
                self._emit_int(-1)
                self._instruction(f"putfield {internal}/$state I")
                self._instruction("aload_0")
                self._instruction("aconst_null")
                self._instruction(
                    "invokevirtual py2apk/Promise/complete(Ljava/lang/Object;)V"
                )
                self._instruction("return")
            return
        if isinstance(node.value, ast.Lambda) and self.method_result.startswith(
            "L"
        ):
            _ = self._emit_function_lambda(node.value, self.method_result)
        else:
            actual = self._expression_as(node.value, self.method_result)
            if actual == "null" and self.method_result in _BOX_METHODS:
                raise self.error(
                    node, "the result type has no None; write T | None"
                )
            if actual != self.method_result and not self._compatible(
                actual, self.method_result
            ):
                raise self.error(
                    node,
                    f"return type {actual} does not match {self.method_result}",
                )
        if any(region.cleanup is not None for region in self.regions):
            held = self._hold_temp(self.method_result)
            with self._leaving(0):
                self._load_local(held)
                self._emit_box_async_result(self.method_result)
                self._instruction("aload_0")
                self._emit_int(-1)
                self._instruction(f"putfield {internal}/$state I")
                self._instruction("aload_0")
                self._instruction("swap")
                self._instruction(
                    "invokevirtual py2apk/Promise/complete(Ljava/lang/Object;)V"
                )
                self._instruction("return")
            return
        self._emit_box_async_result(self.method_result)
        self._instruction("aload_0")
        self._emit_int(-1)
        self._instruction(f"putfield {internal}/$state I")
        self._instruction("aload_0")
        self._instruction("swap")
        self._instruction(
            "invokevirtual py2apk/Promise/complete(Ljava/lang/Object;)V"
        )
        self._instruction("return")

    def _compile_async_body(
        self,
        node: ast.AsyncFunctionDef,
        element: str,
        capture_defs: list[tuple[str, str, str]],
        task_internal: str,
        *,
        is_static: bool,
        has_suspend: bool,
        plain: bool,
    ) -> tuple[list[str], int, list[tuple[str, str]]]:
        """Compile the body for the task class, or for ``$plain`` if ``plain``.

        ``$plain`` is static, so its parameters start at slot 0.
        """
        self.instructions = []
        self.locals = {}
        self.next_local = 1
        self.preview_locals = {}
        self.list_elements = {}
        self.promise_elements = {}
        self.async_elements = {}
        self.loops = []
        self.handlers = []
        self.regions = []
        self._born_inits = []
        self._born_slots = set()
        self._stmt_depth = 0
        self.method_result = element
        self.in_async = True
        self.discard_expression = False
        self._body_scan = _BodyScanState()
        self.generator_internal = None
        self.generator_element = None
        self.suspend_internal = task_internal if has_suspend else None
        self.generator_fields = {} if has_suspend else None
        self.generator_spill_marks = []
        self.generator_exhausted = None
        self.resume_labels = []
        self.yield_cursor = 0
        slot = 0 if plain else 1
        for field_name, local_name, descriptor in capture_defs:
            self.locals[local_name] = (slot, descriptor)
            self.preview_locals[local_name] = descriptor
            if self.generator_fields is not None:
                self.generator_fields[slot] = (field_name, descriptor)
            slot += 2 if descriptor in {"D", "J"} else 1
        self.next_local = slot
        self.lambda_body = "self" in self.locals
        regular, _, _ = regular_parameters(node.args, has_self=not is_static)
        self._note_parameter_annotations(regular)
        self._classify_lists(node)
        if not has_suspend:
            for field_name, local_name, descriptor in () if plain else capture_defs:
                self._instruction("aload_0")
                self._instruction(
                    f"getfield {task_internal}/{field_name} {_jvm_descriptor(descriptor)}"
                )
                self._instruction(
                    f"{self._store_opcode(descriptor)} {self.locals[local_name][0]}"
                )
            self._statements(node.body)
            if element == "V":
                self._instruction("return")
            else:
                self._emit_default(element)
                self._instruction(_return_opcode(element))
            if self._born_inits:
                self.instructions[:0] = self._born_inits
            return list(self.instructions), self.next_local, []
        start_label = self._label("asyncstart")
        body_start = self._label("asyncbody")
        body_end = self._label("asyncbodyend")
        fail_label = self._label("asyncfail")
        done_label = self._label("asyncdone")
        load_mark = len(self.instructions)
        self._instruction(f"{body_start}:", indented=False)
        self._statements(node.body)
        if element == "V":
            self._instruction("aload_0")
            self._emit_int(-1)
            self._instruction(f"putfield {task_internal}/$state I")
            self._instruction("aload_0")
            self._instruction("aconst_null")
            self._instruction(
                "invokevirtual py2apk/Promise/complete(Ljava/lang/Object;)V"
            )
        else:
            self._emit_default(element)
            self._emit_box_async_result(element)
            self._instruction("aload_0")
            self._emit_int(-1)
            self._instruction(f"putfield {task_internal}/$state I")
            self._instruction("aload_0")
            self._instruction("swap")
            self._instruction(
                "invokevirtual py2apk/Promise/complete(Ljava/lang/Object;)V"
            )
        self._instruction("return")
        self._instruction(f"{body_end}:", indented=False)
        self._instruction(f"{fail_label}:", indented=False)
        self._instruction("aload_0")
        self._emit_int(-1)
        self._instruction(f"putfield {task_internal}/$state I")
        self._instruction("aload_0")
        self._instruction("swap")
        self._instruction(
            "invokevirtual py2apk/Promise/fail(Ljava/lang/Throwable;)V"
        )
        self._instruction("return")
        self._instruction(f"{done_label}:", indented=False)
        self._instruction("return")
        self._instruction(
            f".catch java/lang/Throwable from {body_start} to {body_end} using {fail_label}",
            indented=False,
        )
        spill_lines = self._spill_generator_fields()
        for mark in reversed(self.generator_spill_marks):
            self.instructions[mark:mark] = spill_lines
        prefix = self._reload_generator_fields() + self._state_dispatch_lines(
            task_internal, start_label, done_label
        )
        self.instructions[load_mark:load_mark] = prefix
        captured_names = {f for f, _l, _d in capture_defs}
        extra_fields = (
            [
                (fname, fdesc)
                for _slot, (fname, fdesc) in sorted(self.generator_fields.items())
                if fname not in captured_names
            ]
            if self.generator_fields is not None
            else []
        )
        return list(self.instructions), self.next_local, extra_fields

    def _async_task_class(
        self,
        task_internal: str,
        element: str,
        capture_defs: list[tuple[str, str, str]],
        extra_fields: list[tuple[str, str]],
        ctor_params: str,
        body: list[str],
        body_limit: int,
        *,
        has_suspend: bool,
    ) -> str:
        lines = [
            f".source {self.source.name}",
            f".class public {task_internal}",
            ".super py2apk/Promise",
            "",
        ]
        if has_suspend:
            lines.extend(
                (
                    '.field private "$state" I',
                    '.field private "$wait" Lpy2apk/Promise;',
                )
            )
        for field_name, _local_name, descriptor in capture_defs:
            lines.append(
                f".field private {json.dumps(field_name)} {_jvm_descriptor(descriptor)}"
            )
        for field_name, descriptor in extra_fields:
            lines.append(
                f".field private {json.dumps(field_name)} {_jvm_descriptor(descriptor)}"
            )
        lines.append("")
        lines.extend(
            self._async_task_constructor(
                task_internal, capture_defs, ctor_params, has_suspend=has_suspend
            )
        )
        if has_suspend:
            lines.extend(
                (
                    ".method public $step()V",
                    "    .limit stack 32",
                    f"    .limit locals {max(body_limit, 1)}",
                )
            )
            lines.extend(body)
            lines.extend((".end method", ""))
            lines.extend(self._async_task_suspend_run(task_internal))
        else:
            direct_result = _jvm_descriptor(element)
            lines.extend(
                (
                    f".method public $body(){direct_result}",
                    "    .limit stack 32",
                    f"    .limit locals {max(body_limit, 1)}",
                )
            )
            lines.extend(body)
            lines.extend((".end method", ""))
            lines.extend(self._async_task_direct_step(task_internal, element))
            lines.extend(self._async_task_suspend_run(task_internal))
        return "\n".join(lines) + "\n"

    def _async_task_constructor(
        self,
        task_internal: str,
        capture_defs: list[tuple[str, str, str]],
        ctor_params: str,
        *,
        has_suspend: bool,
    ) -> list[str]:
        lines = [
            f".method public <init>({ctor_params})V",
            "    .limit stack 32",
        ]
        ctor_locals = 1
        for _field_name, _local_name, descriptor in capture_defs:
            ctor_locals += 2 if descriptor in {"D", "J"} else 1
        lines.append(f"    .limit locals {max(ctor_locals, 1)}")
        lines.append("    aload_0")
        lines.append("    invokespecial py2apk/Promise/<init>()V")
        if has_suspend:
            lines.append("    aload_0")
            lines.append("    invokevirtual py2apk/Promise/mark_coroutine()V")
        ctor_slot = 1
        for field_name, _local_name, descriptor in capture_defs:
            lines.append("    aload_0")
            lines.append(f"    {self._load_opcode(descriptor)} {ctor_slot}")
            lines.append(
                f"    putfield {task_internal}/{field_name} {_jvm_descriptor(descriptor)}"
            )
            ctor_slot += 2 if descriptor in {"D", "J"} else 1
        lines.extend(("    return", ".end method", ""))
        return lines

    def _async_task_direct_step(self, task_internal: str, element: str) -> list[str]:
        start = self._label("async_start")
        end = self._label("async_end")
        fail = self._label("async_fail")
        lines = [
            ".method public $step()V",
            "    .limit stack 32",
            "    .limit locals 2",
            f".catch java/lang/Throwable from {start} to {end} using {fail}",
            f"{start}:",
            "    aload_0",
            "    aload_0",
            f"    invokevirtual {task_internal}/$body(){_jvm_descriptor(element)}",
        ]
        if element == "V":
            lines.append("    aconst_null")
        elif element in _BOX_METHODS:
            owner, name = _BOX_METHODS[element]
            lines.append(f"    invokestatic {owner}/{name}({element})L{owner};")
        elif _is_tuple(element):
            lines.append(
                "    invokestatic py2apk/tuple_of(Ljava/lang/Object;)Lpy2apk/Tuple;"
            )
        lines.extend(
            (
                "    invokevirtual py2apk/Promise/complete(Ljava/lang/Object;)V",
                f"{end}:",
                "    return",
                f"{fail}:",
                "    astore_1",
                "    aload_0",
                "    aload_1",
                "    invokevirtual py2apk/Promise/fail(Ljava/lang/Throwable;)V",
                "    return",
                ".end method",
                "",
            )
        )
        return lines

    def _async_task_suspend_run(
        self, task_internal: str, current: Sequence[str] = ("    aload_0",)
    ) -> list[str]:
        """Return ``run()``. ``current`` loads the task that the step runs as."""
        skip = self._label("async_skip")
        try_lbl = self._label("async_run_try")
        end_lbl = self._label("async_run_end")
        catch_lbl = self._label("async_run_catch")
        return [
            ".method public run()V",
            "    .limit stack 4",
            "    .limit locals 3",
            f".catch java/lang/Throwable from {try_lbl} to {end_lbl} using {catch_lbl}",
            "    aload_0",
            "    invokevirtual py2apk/Promise/claim_step()Z",
            f"    ifeq {skip}",
            *current,
            "    invokestatic py2apk/swap_current_task(Lpy2apk/Promise;)Lpy2apk/Promise;",
            "    astore_1",
            f"{try_lbl}:",
            "    aload_0",
            f"    invokevirtual {task_internal}/$step()V",
            f"{end_lbl}:",
            "    aload_1",
            "    invokestatic py2apk/swap_current_task(Lpy2apk/Promise;)Lpy2apk/Promise;",
            "    pop",
            "    return",
            f"{catch_lbl}:",
            "    astore_2",
            "    aload_1",
            "    invokestatic py2apk/swap_current_task(Lpy2apk/Promise;)Lpy2apk/Promise;",
            "    pop",
            "    aload_2",
            "    athrow",
            f"{skip}:",
            "    return",
            ".end method",
            "",
        ]
