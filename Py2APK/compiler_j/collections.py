"""List, tuple, dict, set, and subscript lowering."""

from __future__ import annotations  # noqa: I001

import ast
from collections.abc import Callable
from functools import partial
from typing import Any, ClassVar

from Py2APK.compiler_j.base import _CompilerBase
from Py2APK.compiler_j.compare import _has_order
from Py2APK.compiler_j.comprehensions import _listed
from Py2APK.compiler_j.generic import (
    _OBJECT,
    _fixed_tuple,
    _has_entries,
    _is_empty_container,
    _items_of,
    _grown_list,
    _map_items,
    _map_type,
    _set_type,
    _stored,
    _tuple_items,
    _tuple_of,
    _tuple_type,
)
from Py2APK.compiler_j.local_lists import LocalLists, is_field_list, tuple_locals
from Py2APK.compiler_j.passes.facts import FunctionFacts, get_function_facts
from Py2APK.compiler_j.types import (
    _ARRAY_LIST,
    _ARRAY_LIST_OWNER,
    _ARRAY_STORE,
    _HASH_SET,
    _HASH_SET_OWNER,
    _LINKED_HASH_MAP,
    _LINKED_HASH_MAP_OWNER,
    _NEWARRAY,
    _OBJECT_ARRAY,
    _STRING,
    JasminCompilerError,
    _array_descriptor,
    _function_type,
    _internal_name,
    _is_none,
    _jvm_descriptor,
    _list_element,
    _literal_int,
    _MethodSignature,
    _parse_function_type,
)

_READONLY_LIST_BUILTINS = frozenset(
    {
        "all",
        "any",
        "bool",
        "bytearray",
        "bytes",
        "divmod",
        "enumerate",
        "filter",
        "hash",
        "id",
        "isinstance",
        "iter",
        "len",
        "list",
        "map",
        "max",
        "min",
        "next",
        "print",
        "range",
        "repr",
        "reversed",
        "set",
        "sorted",
        "str",
        "sum",
        "tuple",
        "type",
        "zip",
    }
)




_JAVA_ITEMS = (_HASH_SET, "Ljava/util/Set;", "Ljava/util/Collection;")
"""The types of a set, ``d.keys()``, and ``d.values()``."""
_BOXED_INT = "Ljava/lang/Integer;"
_SLICE = "Lpy2apk/Slice;"
_SLICE_OWNER = "py2apk/Slice"
_SLICE_BOUND_TYPES = frozenset({"I", _BOXED_INT})


def _is_sliceable_sequence(descriptor: str) -> bool:
    return (
        descriptor == _STRING
        or descriptor.startswith("[")
        or _list_element(descriptor) is not None
    )


def _slice_name_set(
    node: ast.FunctionDef | ast.AsyncFunctionDef, body: list[ast.stmt]
) -> set[str]:
    names: set[str] = set()
    for arg in (*node.args.posonlyargs, *node.args.args, *node.args.kwonlyargs):
        if isinstance(arg.annotation, ast.Name) and arg.annotation.id == "slice":
            names.add(arg.arg)
    for stmt in ast.walk(ast.Module(body=body, type_ignores=[])):
        if (
            isinstance(stmt, ast.AnnAssign)
            and isinstance(stmt.target, ast.Name)
            and isinstance(stmt.annotation, ast.Name)
            and stmt.annotation.id == "slice"
        ):
            names.add(stmt.target.id)
        elif (
            isinstance(stmt, ast.Assign)
            and isinstance(stmt.value, ast.Call)
            and isinstance(stmt.value.func, ast.Name)
            and stmt.value.func.id == "slice"
        ):
            names.update(t.id for t in stmt.targets if isinstance(t, ast.Name))
    return names


def _runtime_slice_targets(
    node: ast.FunctionDef | ast.AsyncFunctionDef, body: list[ast.stmt]
) -> set[str]:
    slice_names = _slice_name_set(node, body)
    if not slice_names:
        return set()
    found: set[str] = set()
    for stmt in ast.walk(ast.Module(body=body, type_ignores=[])):
        if not isinstance(stmt, ast.Assign):
            continue
        for target in stmt.targets:
            if (
                isinstance(target, ast.Subscript)
                and isinstance(target.value, ast.Name)
                and isinstance(target.slice, ast.Name)
                and target.slice.id in slice_names
            ):
                found.add(target.value.id)
    return found


def _sortable_collection_element(descriptor: str) -> str | None:
    items = _items_of(descriptor)
    if not items:
        return None
    if len(items) == 1 and descriptor in _JAVA_ITEMS:
        return items[0]
    if descriptor in {_LINKED_HASH_MAP, "Ljava/util/Map;"}:
        return _map_items(descriptor)[0]
    return None


def _optional_step(bounds: ast.Slice) -> ast.expr | None:
    if bounds.step is None or _is_none(bounds.step):
        return None
    return bounds.step


def _slice_step_is_one(bounds: ast.Slice) -> bool:
    step = _optional_step(bounds)
    if step is None:
        return True
    return _literal_int(step) == 1


class _CollectionsMixin(_CompilerBase):
    EXPR_HANDLERS: ClassVar[dict[type[Any], str]] = {
        ast.Subscript: "_subscript_load",
        ast.Slice: "_slice_literal",
        ast.List: "_list_literal",
        ast.Tuple: "_tuple_literal",
        ast.Dict: "_dict_literal",
        ast.Set: "_set_literal",
    }
    TYPE_HANDLERS: ClassVar[dict[type[Any], str]] = {
        ast.Subscript: "_type_of_subscript",
        ast.Slice: "_type_of_slice",
        ast.List: "_type_of_list",
        ast.Tuple: "_type_of_tuple",
        ast.Dict: "_type_of_dict",
        ast.Set: "_type_of_set",
    }

    def _type_of_list(self, node: ast.List) -> str:
        return _array_descriptor(self._element_type(node))

    def _type_of_tuple(self, node: ast.Tuple) -> str:
        return _tuple_type(self._tuple_types(node))

    def _tuple_types(self, node: ast.Tuple) -> tuple[str, ...]:
        """Return the type of each item. A tuple can mix the types."""
        wanted = self.wanted_items.get(id(node))
        if wanted is not None:
            return wanted * len(node.elts)
        kinds: list[str] = []
        for item in node.elts:
            if isinstance(item, ast.Starred):
                raise self.error(item, "tuple unpacking is unsupported")
            kind = self._type_of(item)
            if kind in {"lambda", "V"}:
                raise self.error(item, "a tuple element needs a value type")
            kinds.append(_OBJECT if kind == "null" else _jvm_descriptor(kind))
        return tuple(kinds)

    def _type_of_dict(self, node: ast.Dict) -> str:
        return _map_type(*self._dict_types(node))

    def _type_of_set(self, node: ast.Set) -> str:
        return _set_type(self._element_type(node))

    def _type_of_slice(self, node: ast.Slice) -> str:
        _ = node
        return _SLICE

    def _emit_slice_field_arg(self, bound: ast.expr | None) -> None:
        if bound is None or _is_none(bound):
            self._instruction("aconst_null")
            return
        actual = self._expression(bound)
        if actual == "null" or actual == _BOXED_INT:
            return
        if actual in {"I", "Z"}:
            self._instruction("invokestatic java/lang/Integer/valueOf(I)Ljava/lang/Integer;")
            return
        raise self.error(bound, "slice bound must be int or None")

    def _slice_literal(self, node: ast.Slice) -> str:
        self._instruction(f"new {_SLICE_OWNER}")
        self._instruction("dup")
        self._emit_slice_field_arg(node.lower)
        self._emit_slice_field_arg(node.upper)
        self._emit_slice_field_arg(node.step)
        self._instruction(
            f"invokespecial {_SLICE_OWNER}/<init>({_BOXED_INT}{_BOXED_INT}{_BOXED_INT})V"
        )
        return _SLICE

    def _is_runtime_slice(self, node: ast.expr) -> bool:
        return not isinstance(node, ast.Slice) and self._type_of(node) == _SLICE

    def _slice_subscript_load(self, node: ast.Subscript) -> str | None:
        if isinstance(node.slice, ast.Slice):
            if not _is_sliceable_sequence(self._type_of(node.value)):
                call = self._dunder_call(node.value, "__getitem__", [node.slice])
                if call is not None:
                    return self._expression(call)
            return self._subscript_slice_load(node)
        if self._is_runtime_slice(node.slice) and _is_sliceable_sequence(
            self._type_of(node.value)
        ):
            return self._subscript_slice_load(node)
        return None

    def _subscript_load(self, node: ast.Subscript) -> str:
        sliced = self._slice_subscript_load(node)
        if sliced is not None:
            return sliced
        special = self._special_item(node)
        if special is not None:
            return special
        sequence = self._expression(node.value)
        index = self._number(node.slice)
        if index != "I":
            raise self.error(node.slice, "a subscript index must be int")
        if sequence == _STRING or self._sequence_element(sequence) is not None:
            self._wrap_index(node.slice, sequence)
        if sequence == _STRING:
            self._emit_character()
            return _STRING
        if sequence == "[B":
            self._instruction("baload")
            self._emit_int(255)
            self._instruction("iand")
            return "I"
        element = self._sequence_element(sequence)
        if element is None:
            raise self.error(node, "subscript needs an array, a list, or a string")
        if sequence.startswith("["):
            self._load_item(element)
            return element
        self._instruction(f"invokevirtual {_ARRAY_LIST_OWNER}/get(I)Ljava/lang/Object;")
        return self._restore_yield_type(element)

    def _reject_grown_subscript_store(
        self, target: ast.Subscript, value: ast.expr
    ) -> None:
        """Refuse storing a grown ArrayList local into a fixed-array slot."""
        if not isinstance(value, ast.Name):
            return
        val_type = self._type_of(value)
        elem = _list_element(val_type)
        if elem is None:
            return
        container = self._type_of(target.value)
        expected: str | None = None
        if self._is_map(container):
            _, expected = _map_items(container)
        else:
            expected = self._sequence_element(container)
        if expected == _array_descriptor(elem):
            raise self.error(
                target,
                "cannot store a growing list in a subscript item; "
                "inner lists are stored as fixed arrays and would copy instead of aliasing",
            )

    def _slice_subscript_store(self, target: ast.Subscript, value: ast.expr) -> bool:
        is_lit = isinstance(target.slice, ast.Slice)
        if not is_lit and not self._is_runtime_slice(target.slice):
            return False
        if not _is_sliceable_sequence(
            self._type_of(target.value)
        ) and self._dict_store(target, value):
            return True
        if isinstance(target.slice, ast.Slice):
            self._slice_store(target, target.slice, value)
        else:
            self._runtime_slice_store(target, value)
        return True

    def _subscript_store(self, target: ast.Subscript, value: ast.expr) -> None:
        if self._slice_subscript_store(target, value):
            return
        self._reject_grown_subscript_store(target, value)
        if self._dict_store(target, value):
            return
        sequence = self._type_of(target.value)
        if sequence == "[B":
            raise self.error(target, "bytes does not support item assignment")
        if _tuple_items(sequence) is not None:
            raise self.error(target, "a tuple does not support item assignment")
        element = self._sequence_element(sequence)
        if element is None:
            raise self.error(target, "subscript assignment needs an array or a list")
        produced = self._expression_as(value, element)
        if produced != element and not self._compatible(produced, element):
            raise self.error(value, f"element type {produced} does not match {element}")
        held = self._hold_temp(produced)
        _ = self._expression(target.value)
        index = self._number(target.slice)
        if index != "I":
            raise self.error(target.slice, "a subscript index must be int")
        self._wrap_index(target.slice, sequence)
        self._load_local(held)
        if sequence.startswith("["):
            self._store_item(element)
            return
        self._box(element)
        self._instruction(
            f"invokevirtual {_ARRAY_LIST_OWNER}/set(ILjava/lang/Object;)Ljava/lang/Object;"
        )
        self._instruction("pop")

    def _validate_slice_list_target(self, target: ast.Subscript) -> str:
        sequence = self._type_of(target.value)
        if sequence == "[B":
            raise self.error(target, "a slice is only supported as a for iterable")
        if _tuple_items(sequence) is not None:
            raise self.error(target, "a tuple does not support item assignment")
        if sequence.startswith("["):
            raise self.error(target, "this list is an array and cannot be changed")
        element = _list_element(sequence)
        if element is None:
            raise self.error(target, "slice assignment needs a list")
        return element

    def _validate_slice_target(
        self, target: ast.Subscript, bounds: ast.Slice
    ) -> str:
        element = self._validate_slice_list_target(target)
        self._validate_slice_bound(bounds.lower)
        self._validate_slice_bound(bounds.upper)
        self._validate_slice_bound(bounds.step)
        return element

    def _validate_slice_bound(self, bound: ast.expr | None) -> None:
        if bound is None or _is_none(bound):
            return
        if self._type_of(bound) not in _SLICE_BOUND_TYPES:
            raise self.error(bound, "slice bound must be int")

    def _emit_optional_int_branch(
        self,
        label: str,
        non_null_tail: tuple[str, ...],
        null_body: tuple[str, ...],
    ) -> None:
        is_null = self._label(f"{label}null")
        done = self._label(f"{label}done")
        for op in (
            "dup",
            f"ifnull {is_null}",
            "invokevirtual java/lang/Integer/intValue()I",
            *non_null_tail,
            f"goto {done}",
        ):
            self._instruction(op)
        self._instruction(f"{is_null}:", indented=False)
        for op in ("pop", *null_body):
            self._instruction(op)
        self._instruction(f"{done}:", indented=False)

    def _emit_slice_bound_pair(self, bound: ast.expr | None) -> None:
        if bound is None or _is_none(bound):
            self._instruction("iconst_0")
            self._instruction("iconst_0")
            return
        if self._expression(bound) != _BOXED_INT:
            self._instruction("iconst_1")
            return
        self._emit_optional_int_branch("slice", ("iconst_1",), ("iconst_0", "iconst_0"))

    def _emit_slice_step_value(self, step: ast.expr) -> None:
        if self._expression(step) != _BOXED_INT:
            return
        self._emit_optional_int_branch("step", (), ("iconst_1",))

    def _emit_slice_bounds(self, bounds: ast.Slice) -> None:
        self._emit_slice_bound_pair(bounds.lower)
        self._emit_slice_bound_pair(bounds.upper)

    def _validate_slice_rhs(self, value: ast.expr, element: str) -> None:
        if _is_empty_container(value):
            return
        rhs_type = self._type_of(value)
        rhs_element = self._sequence_element(rhs_type)
        if rhs_element is None or rhs_type in {"[B", _STRING}:
            raise self.error(value, "slice assignment needs a list")
        if rhs_element != element and not self._compatible(rhs_element, element):
            raise self.error(
                value, f"element type {rhs_element} does not match {element}"
            )

    def _emit_runtime_slice_args(self, slice_expr: ast.expr) -> None:
        """Push start, has_start, stop, has_stop, step from a runtime Slice."""
        _ = self._expression(slice_expr)
        held = self._hold_temp(_SLICE)
        for field in ("start", "stop"):
            self._load_local(held)
            self._instruction(f"getfield {_SLICE_OWNER}/{field} {_BOXED_INT}")
            self._emit_optional_int_branch(
                "slice", ("iconst_1",), ("iconst_0", "iconst_0")
            )
        self._load_local(held)
        self._instruction(f"getfield {_SLICE_OWNER}/step {_BOXED_INT}")
        self._emit_optional_int_branch("step", (), ("iconst_1",))

    def _runtime_slice_store(self, target: ast.Subscript, value: ast.expr) -> None:
        element = self._validate_slice_list_target(target)
        self._validate_slice_rhs(value, element)
        rhs_slot = self.next_local
        self.next_local += 1
        if _is_empty_container(value) or _list_element(self._type_of(value)) is not None:
            self._emit_as(value, _grown_list(element))
        else:
            _ = self._expression(_listed(value))
        self._instruction(f"astore {rhs_slot}")
        _ = self._expression(target.value)
        self._emit_runtime_slice_args(target.slice)
        self._instruction(f"aload {rhs_slot}")
        self._instruction(
            "invokestatic py2apk/list_slice_assign_step"
            "(Ljava/util/ArrayList;IIIIILjava/util/Collection;)V"
        )

    def _slice_store(
        self, target: ast.Subscript, bounds: ast.Slice, value: ast.expr
    ) -> None:
        element = self._validate_slice_target(target, bounds)
        self._validate_slice_rhs(value, element)
        step = _optional_step(bounds)
        if step is None and _is_empty_container(value):
            _ = self._expression(target.value)
            self._emit_slice_bounds(bounds)
            self._emit_as(value, _grown_list(element))
            self._instruction(
                "invokestatic py2apk/list_slice_assign"
                "(Ljava/util/ArrayList;IIIILjava/util/Collection;)V"
            )
            return
        rhs_slot = self.next_local
        self.next_local += 1
        if _is_empty_container(value) or _list_element(self._type_of(value)) is not None:
            self._emit_as(value, _grown_list(element))
        else:
            _ = self._expression(_listed(value))
        self._instruction(f"astore {rhs_slot}")
        _ = self._expression(target.value)
        self._emit_slice_bounds(bounds)
        if step is not None:
            self._emit_slice_step_value(step)
            self._instruction(f"aload {rhs_slot}")
            self._instruction(
                "invokestatic py2apk/list_slice_assign_step"
                "(Ljava/util/ArrayList;IIIIILjava/util/Collection;)V"
            )
            return
        self._instruction(f"aload {rhs_slot}")
        self._instruction(
            "invokestatic py2apk/list_slice_assign"
            "(Ljava/util/ArrayList;IIIILjava/util/Collection;)V"
        )

    def _slice_delete(self, target: ast.Subscript, bounds: ast.Slice) -> None:
        if not _is_sliceable_sequence(self._type_of(target.value)):
            call = self._dunder_call(target.value, "__delitem__", [bounds])
            if call is not None:
                self._statement(ast.copy_location(ast.Expr(call), target))
                return
        _ = self._validate_slice_target(target, bounds)
        _ = self._expression(target.value)
        self._emit_slice_bounds(bounds)
        step = _optional_step(bounds)
        if step is None:
            self._instruction("iconst_1")
        else:
            self._emit_slice_step_value(step)
        self._instruction(
            "invokestatic py2apk/list_slice_delete_step(Ljava/util/ArrayList;IIIII)V"
        )

    def _type_of_subscript(self, node: ast.Subscript) -> str:
        if isinstance(node.slice, ast.Slice):
            if not _is_sliceable_sequence(self._type_of(node.value)):
                call = self._dunder_call(node.value, "__getitem__", [node.slice])
                if call is not None:
                    return self._type_of(call)
            return self._type_of_subscript_slice(node)
        if self._is_runtime_slice(node.slice) and _is_sliceable_sequence(
            self._type_of(node.value)
        ):
            return self._type_of_subscript_slice(node)
        special = self._special_item_type(node)
        if special is not None:
            return special
        sequence = self._type_of(node.value)
        if sequence == _STRING:
            return _STRING
        if sequence == "[B":
            return "I"
        element = self._sequence_element(sequence)
        if element is None:
            raise self.error(node, "subscript needs an array, a list, or a string")
        return element

    def _type_of_subscript_slice(self, node: ast.Subscript) -> str:
        sequence = self._type_of(node.value)
        listed = _list_element(sequence)
        if listed is not None:
            return _grown_list(listed)
        if sequence == _STRING:
            return sequence
        if sequence.startswith("["):
            if _tuple_items(sequence) is not None:
                return self._type_of_tuple_slice(node.slice, sequence)
            element = sequence[1:]
            if element in _NEWARRAY or element.startswith(("L", "[")):
                return sequence
        raise self.error(node, "subscript needs an array, a list, or a string")

    def _type_of_tuple_slice(self, bounds: ast.expr, sequence: str) -> str:
        """Return the type of a slice of a tuple with items of different types."""
        if not isinstance(bounds, ast.Slice):
            return _tuple_of(_OBJECT)
        parts = (bounds.lower, bounds.upper, bounds.step)
        found = [
            None if part is None or _is_none(part) else _literal_int(part)
            for part in parts
        ]
        if any(
            number is None and part is not None and not _is_none(part)
            for part, number in zip(parts, found, strict=True)
        ):
            return _tuple_of(_OBJECT)
        items = _tuple_items(sequence) or ()
        return _fixed_tuple(items[slice(*found)])

    def _subscript_slice_load(self, node: ast.Subscript) -> str:
        bounds = node.slice
        descriptor = self._type_of_subscript_slice(node)
        produced = self._expression(node.value)
        if _list_element(produced) is not None:
            produced = descriptor
        if produced != descriptor:
            raise self.error(node, "subscript needs an array, a list, or a string")
        sequence, _length, step, start, stop = self._bind_slice_locals(
            node, produced, bounds
        )
        if descriptor == _STRING:
            if isinstance(bounds, ast.Slice):
                return self._emit_string_slice(node, bounds, sequence, start, stop, step)
            self._emit_string_gather(node, sequence, start, stop, step)
            return _STRING
        if descriptor.startswith("["):
            if isinstance(bounds, ast.Slice):
                return self._emit_array_slice(
                    node, bounds, descriptor, sequence, start, stop, step
                )
            self._emit_array_gather(node, descriptor, sequence, start, stop, step)
            return descriptor
        return self._emit_list_slice(node, descriptor, sequence, start, stop, step)

    def _emit_string_slice(
        self,
        node: ast.Subscript,
        bounds: ast.Slice,
        sequence: str,
        start: str,
        stop: str,
        step: str,
    ) -> str:
        if _slice_step_is_one(bounds):
            self._emit_substring(node, sequence, start, stop)
            return _STRING
        self._emit_string_gather(node, sequence, start, stop, step)
        return _STRING

    def _emit_substring(
        self, node: ast.Subscript, sequence: str, start: str, stop: str
    ) -> None:
        empty = self._label("sliceempty")
        done = self._label("slicestr")
        self._load_local(start)
        self._load_local(stop)
        self._instruction(f"if_icmpgt {empty}")
        self._load_local(sequence)
        self._load_local(start)
        self._load_local(stop)
        signature = self._require_method(
            "java/lang/String", "substring", ("I", "I"), static=False, node=node
        )
        self._invoke(signature, "substring")
        self._instruction(f"goto {done}")
        self._instruction(f"{empty}:", indented=False)
        self._instruction('ldc ""')
        self._instruction(f"{done}:", indented=False)

    def _emit_string_gather(
        self,
        node: ast.Subscript,
        sequence: str,
        start: str,
        stop: str,
        step: str,
    ) -> None:
        self._emit_slice_count(start, stop, step)
        self._instruction("newarray char")
        chars = self._hold_temp("[C")
        self._walk_slice(
            node,
            start,
            stop,
            step,
            partial(self._emit_char_unit, sequence, chars),
        )
        self._instruction("new java/lang/String")
        self._instruction("dup")
        self._load_local(chars)
        self._instruction("invokespecial java/lang/String/<init>([C)V")

    def _emit_char_unit(
        self, sequence: str, chars: str, source: str, dest: str
    ) -> None:
        self._load_local(sequence)
        self._load_local(source)
        self._instruction("invokevirtual java/lang/String/charAt(I)C")
        self._instruction("i2c")
        held = self._hold_temp("I")
        self._load_local(chars)
        self._load_local(dest)
        self._load_local(held)
        self._instruction("castore")

    def _emit_array_slice(
        self,
        node: ast.Subscript,
        bounds: ast.Slice,
        descriptor: str,
        sequence: str,
        start: str,
        stop: str,
        step: str,
    ) -> str:
        if _slice_step_is_one(bounds):
            self._emit_array_copy(node, descriptor, sequence, start, stop)
            return descriptor
        self._emit_array_gather(node, descriptor, sequence, start, stop, step)
        return descriptor

    def _emit_array_copy(
        self,
        node: ast.Subscript,
        descriptor: str,
        sequence: str,
        start: str,
        stop: str,
    ) -> None:
        empty = self._label("sliceempty")
        done = self._label("slicecopy")
        self._load_local(start)
        self._load_local(stop)
        self._instruction(f"if_icmpgt {empty}")
        self._load_local(sequence)
        self._load_local(start)
        self._load_local(stop)
        self._emit_copy_of_range(node, descriptor)
        self._instruction(f"goto {done}")
        self._instruction(f"{empty}:", indented=False)
        self._emit_int(0)
        self._emit_blank_array(descriptor[1:])
        self._instruction(f"{done}:", indented=False)

    def _emit_copy_of_range(self, node: ast.Subscript, descriptor: str) -> None:
        element = descriptor[1:]
        if element in _NEWARRAY:
            signature = self._require_method(
                "java/util/Arrays",
                "copyOfRange",
                (descriptor, "I", "I"),
                static=True,
                node=node,
            )
            self._invoke(signature, "copyOfRange")
            return
        signature = self._require_method(
            "java/util/Arrays",
            "copyOfRange",
            (_OBJECT_ARRAY, "I", "I"),
            static=True,
            node=node,
        )
        self._invoke(signature, "copyOfRange")
        self._instruction(f"checkcast {descriptor}")

    def _emit_array_gather(
        self,
        node: ast.Subscript,
        descriptor: str,
        sequence: str,
        start: str,
        stop: str,
        step: str,
    ) -> None:
        element = descriptor[1:]
        self._emit_slice_count(start, stop, step)
        self._emit_blank_array(element)
        result = self._hold_temp(descriptor)
        self._walk_slice(
            node,
            start,
            stop,
            step,
            partial(self._emit_array_unit, sequence, descriptor, element, result),
        )
        self._load_local(result)

    def _emit_array_unit(
        self,
        sequence: str,
        descriptor: str,
        element: str,
        result: str,
        source: str,
        dest: str,
    ) -> None:
        self._emit_element(sequence, descriptor, source, element)
        held = self._hold_temp(element)
        self._load_local(result)
        self._load_local(dest)
        self._load_local(held)
        self._instruction(_ARRAY_STORE.get(element, "aastore"))

    def _emit_list_slice(
        self,
        node: ast.Subscript,
        descriptor: str,
        sequence: str,
        start: str,
        stop: str,
        step: str,
    ) -> str:
        element = self._sequence_element(descriptor) or _OBJECT
        init = self._require_method(
            _ARRAY_LIST_OWNER, "<init>", (), static=False, node=node
        )
        self._instruction(f"new {_ARRAY_LIST_OWNER}")
        self._instruction("dup")
        self._instruction(f"invokespecial {_ARRAY_LIST_OWNER}/<init>{init.descriptor}")
        result = self._hold_temp(descriptor)
        add = self._require_method(
            _ARRAY_LIST_OWNER,
            "add",
            ("Ljava/lang/Object;",),
            static=False,
            node=node,
        )
        self._walk_slice(
            node,
            start,
            stop,
            step,
            partial(self._emit_list_unit, sequence, descriptor, element, result, add),
        )
        self._load_local(result)
        return descriptor

    def _emit_list_unit(
        self,
        sequence: str,
        descriptor: str,
        element: str,
        result: str,
        add: _MethodSignature,
        source: str,
        _dest: str,
    ) -> None:
        self._load_local(result)
        self._emit_element(sequence, descriptor, source, element)
        self._box(element)
        self._invoke(add, "add")
        self._instruction("pop")

    def _emit_blank_array(self, element: str) -> None:
        kind = _NEWARRAY.get(element)
        if kind is not None:
            self._instruction(f"newarray {kind}")
            return
        element = _stored(element)
        internal = (
            element[1:-1]
            if element.startswith("L") and element.endswith(";")
            else element
        )
        self._instruction(f"anewarray {internal}")

    def _emit_slice_count(self, start: str, stop: str, step: str) -> None:
        """Push the number of elements a gather slice stores."""
        negative = self._label("sliceneg")
        zero = self._label("slicezero")
        done = self._label("slicelen")
        self._load_local(step)
        self._instruction(f"ifle {negative}")
        self._load_local(start)
        self._load_local(stop)
        self._instruction(f"if_icmpge {zero}")
        self._emit_forward_count(start, stop, step)
        self._instruction(f"goto {done}")
        self._instruction(f"{negative}:", indented=False)
        self._load_local(start)
        self._load_local(stop)
        self._instruction(f"if_icmple {zero}")
        self._emit_backward_count(start, stop, step)
        self._instruction(f"goto {done}")
        self._instruction(f"{zero}:", indented=False)
        self._emit_int(0)
        self._instruction(f"{done}:", indented=False)

    def _emit_forward_count(self, start: str, stop: str, step: str) -> None:
        self._load_local(stop)
        self._load_local(start)
        self._instruction("isub")
        self._emit_int(1)
        self._instruction("isub")
        self._load_local(step)
        self._instruction("idiv")
        self._emit_int(1)
        self._instruction("iadd")

    def _emit_backward_count(self, start: str, stop: str, step: str) -> None:
        self._load_local(start)
        self._load_local(stop)
        self._instruction("isub")
        self._emit_int(1)
        self._instruction("isub")
        self._load_local(step)
        self._instruction("ineg")
        self._instruction("idiv")
        self._emit_int(1)
        self._instruction("iadd")

    def _walk_slice(
        self,
        origin: ast.AST,
        start: str,
        stop: str,
        step: str,
        emit_body: Callable[[str, str], None],
    ) -> None:
        source = self._cursor_name("idx")
        dest = self._cursor_name("dst")
        test_label = self._label("slice")
        down_label = self._label("slicedown")
        body_label = self._label("slicebody")
        end_label = self._label("sliceend")
        self._load_local(start)
        self._keep(source, "I", origin)
        self._emit_int(0)
        self._keep(dest, "I", origin)
        self._instruction(f"{test_label}:", indented=False)
        self._load_local(step)
        self._instruction(f"ifle {down_label}")
        self._load_local(source)
        self._load_local(stop)
        self._instruction(f"if_icmpge {end_label}")
        self._instruction(f"goto {body_label}")
        self._instruction(f"{down_label}:", indented=False)
        self._load_local(source)
        self._load_local(stop)
        self._instruction(f"if_icmple {end_label}")
        self._instruction(f"{body_label}:", indented=False)
        emit_body(source, dest)
        self._load_local(source)
        self._load_local(step)
        self._instruction("iadd")
        self._keep(source, "I", origin)
        self._load_local(dest)
        self._emit_int(1)
        self._instruction("iadd")
        self._keep(dest, "I", origin)
        self._instruction(f"goto {test_label}")
        self._instruction(f"{end_label}:", indented=False)

    def _tuple_literal(self, node: ast.Tuple) -> str:
        kinds = self._tuple_types(node)
        if len(set(kinds)) == 1:
            _ = self._java_array(node, kinds[0])
            return _tuple_of(kinds[0])
        return self._emit_tuple(node, kinds)

    def _list_literal(self, node: ast.List) -> str:
        element = self._element_type(node)
        sink = self.list_sink
        self.list_sink = None
        try:
            if is_field_list(node) or (
                sink is not None and sink in self.mutable_lists
            ):
                return self._array_list(node, element)
            return self._java_array(node, element)
        finally:
            self.list_sink = sink

    def _element_type(self, node: ast.List | ast.Tuple | ast.Set) -> str:
        if isinstance(node, ast.List):
            kind = "list"
        elif isinstance(node, ast.Tuple):
            kind = "tuple"
        else:
            kind = "set"
        wanted = self.wanted_items.get(id(node))
        if wanted is not None:
            return wanted[0]
        if not node.elts:
            raise self.error(
                node,
                f"an empty {kind} has no element type; write its type, "
                f"as in `items: {kind}[str] = ...`",
            )
        element: str | None = None
        for item in node.elts:
            if isinstance(item, ast.Starred):
                raise self.error(item, f"{kind} unpacking is unsupported")
            if _is_empty_container(item):
                continue
            current = self._type_of(item)
            if current in {"lambda", "V"}:
                raise self.error(item, f"a {kind} element needs a value type")
            element = self._joined_type(node, element, current, kind)
        # All items are empty containers, or ``None``.
        return _OBJECT if element in {None, "null"} else element

    def _joined_type(
        self, node: ast.AST, known: str | None, current: str, kind: str
    ) -> str:
        """Return the one type of two items, such as float for an int and a float."""
        current = _jvm_descriptor(current)
        if known is None:
            return current
        try:
            return self._common_type(node, known, current)
        except JasminCompilerError:
            if kind == "dict key":
                raise self.error(node, "a dict needs one key type") from None
            return _OBJECT

    def _java_array(self, node: ast.List | ast.Tuple, element: str) -> str:
        count = ast.Constant(value=len(node.elts))
        ast.copy_location(count, node)
        _ = self._constant(count)
        self._emit_blank_array(element)
        for index, item in enumerate(node.elts):
            self._instruction("dup")
            position = ast.Constant(value=index)
            ast.copy_location(position, node)
            _ = self._constant(position)
            self._emit_as(item, element)
            self._store_item(element)
        return _array_descriptor(element)

    def _array_list(self, node: ast.List, element: str) -> str:
        self._fill_collection(node, _ARRAY_LIST_OWNER, element, node.elts)
        return _grown_list(element)

    def _fill_collection(
        self,
        node: ast.AST,
        owner: str,
        element: str,
        items: list[ast.expr],
    ) -> None:
        init = self._require_method(owner, "<init>", (), static=False, node=node)
        self._instruction(f"new {owner}")
        self._instruction("dup")
        self._instruction(f"invokespecial {owner}/<init>{init.descriptor}")
        add = self._require_method(
            owner, "add", ("Ljava/lang/Object;",), static=False, node=node
        )
        for item in items:
            self._instruction("dup")
            self._emit_as(item, element)
            self._box(element)
            if owner == _HASH_SET_OWNER and element == _OBJECT:
                self._emit_find_key(self._type_of(item))
            self._invoke(add, "add")
            self._instruction("pop")

    def _dict_types(self, node: ast.Dict) -> tuple[str, str]:
        """Return the key type and the value type. Mixed values are ``object``."""
        wanted = self.wanted_items.get(id(node))
        if wanted is not None:
            return wanted[0], wanted[1]
        if not node.keys:
            raise self.error(
                node,
                "an empty dict has no key or value type; write its type, "
                "as in `items: dict[str, int] = {}`",
            )
        key_type: str | None = None
        value_type: str | None = None
        for key, value in zip(node.keys, node.values, strict=True):
            current_key, current_value = self._entry_types(key, value)
            if current_key in {"V", "lambda"} or current_value in {"V", "lambda"}:
                raise self.error(node, "a dict key and value need value types")
            key_type = self._joined_type(node, key_type, current_key, "dict key")
            if not _is_empty_container(value):
                value_type = self._joined_type(node, value_type, current_value, "dict")
        if key_type is None:
            raise self.error(node, "a dict has no key type")
        return (
            _OBJECT if key_type == "null" else key_type,
            _OBJECT if value_type in {None, "null"} else value_type,
        )

    def _entry_types(self, key: ast.expr | None, value: ast.expr) -> tuple[str, str]:
        """Return the types of one entry, or of all entries of ``**value``."""
        kind = _OBJECT if _is_empty_container(value) else self._type_of(value)
        if key is not None:
            return self._type_of(key), kind
        if kind != _LINKED_HASH_MAP:
            raise self.error(value, "** in a dict needs a dict")
        return _map_items(kind)

    def _dict_literal(self, node: ast.Dict) -> str:
        key_type, value_type = self._dict_types(node)
        init = self._require_method(
            _LINKED_HASH_MAP_OWNER, "<init>", (), static=False, node=node
        )
        self._instruction(f"new {_LINKED_HASH_MAP_OWNER}")
        self._instruction("dup")
        self._instruction(
            f"invokespecial {_LINKED_HASH_MAP_OWNER}/<init>{init.descriptor}"
        )
        put = self._require_method(
            _LINKED_HASH_MAP_OWNER,
            "put",
            ("Ljava/lang/Object;", "Ljava/lang/Object;"),
            static=False,
            node=node,
        )
        for key, value in zip(node.keys, node.values, strict=True):
            self._instruction("dup")
            if key is None:
                _ = self._expression(value)
                if key_type == _OBJECT:
                    self._emit_align(_LINKED_HASH_MAP)
                self._instruction(
                    f"invokevirtual {_LINKED_HASH_MAP_OWNER}/putAll(Ljava/util/Map;)V"
                )
                continue
            self._emit_as(key, key_type)
            self._box(key_type)
            if key_type == _OBJECT:
                self._emit_find_key(self._type_of(key))
            self._emit_as(value, value_type)
            self._box(value_type)
            self._invoke(put, "put")
            self._instruction("pop")
        return _map_type(key_type, value_type)

    def _set_literal(self, node: ast.Set) -> str:
        element = self._element_type(node)
        self._fill_collection(node, _HASH_SET_OWNER, element, node.elts)
        return _set_type(element)

    def _emit_to_array(self, element: str) -> None:
        if element in _NEWARRAY:
            self._emit_number_array(element)
            return
        self._instruction("dup")
        size = self._require_method(_ARRAY_LIST_OWNER, "size", (), static=False)
        self._invoke(size, "size")
        self._emit_blank_array(element)
        signature = self._require_method(
            _ARRAY_LIST_OWNER,
            "toArray",
            (_OBJECT_ARRAY,),
            static=False,
        )
        self._invoke(signature, "toArray")
        self._instruction(f"checkcast {_array_descriptor(element)}")

    def _emit_number_array(self, element: str) -> None:
        """Copy the list on the stack to a new array of numbers or bools."""
        listed = f"arraylist:{element}"
        source = self._hold_temp(listed)
        self._emit_sequence_length(source, listed)
        self._emit_blank_array(element)
        target = self._hold_temp(_array_descriptor(element))

        def copy_at(index: str) -> None:
            self._load_local(target)
            self._load_local(index)
            self._emit_element(source, listed, index, element)
            self._instruction(_ARRAY_STORE[element])

        self._each_index(source, listed, copy_at)
        self._load_local(target)

    def _classify_lists(
        self,
        node: ast.FunctionDef | ast.AsyncFunctionDef,
        statements: list[ast.stmt] | None = None,
    ) -> None:
        facts = get_function_facts(node)
        lists = facts.lists
        body = node.body if statements is None else statements
        grown = lists.growing(partial(self._accepts_list_array, lists))
        grown = grown | _runtime_slice_targets(node, body)
        tuples = tuple_locals(node, body, self.tree)
        self.mutable_lists = {
            name
            for name in grown
            if name not in tuples and lists.root(name) not in tuples
        }
        self._hint_locals(node, statements)
        self._reject_java_arrays_to_mutating_params(body, facts)

    def _constructor_sig_for(self, owner: str) -> _MethodSignature | None:
        target = self.project.get(owner)
        if target is None:
            return None
        return _MethodSignature(
            parameters=target.constructor,
            result="V",
            opcode="invokespecial",
            owner=owner,
            parameter_names=target.constructor_names,
            parameter_defaults=target.constructor_defaults,
            posonly_count=target.constructor_posonly_count,
            kwonly_count=target.constructor_kwonly_count,
            vararg=target.constructor_vararg,
            kwarg=target.constructor_kwarg,
            default_fields=target.constructor_default_fields,
        )

    def _project_method_sig(self, owner: str, attr: str) -> _MethodSignature | None:
        seen: set[str] = set()
        current: str | None = owner
        while current and current not in seen:
            seen.add(current)
            local = self.project.get(current)
            if local is None:
                break
            if attr in local.methods:
                return local.methods[attr]
            if attr in local.reexports:
                return self._constructor_sig_for(local.reexports[attr])
            nested = f"{current}${attr}"
            if nested in self.project:
                return self._constructor_sig_for(nested)
            current = local.base
        return None

    def _resolve_escape_signature(
        self, call: ast.Call, pos_types: tuple[str, ...]
    ) -> _MethodSignature | None:
        sig = self._signature_for_call(call, pos_types)
        if sig is not None:
            return sig
        if isinstance(call.func, ast.Name):
            name = call.func.id
            local_cls = self.project.get(self.class_internal)
            if local_cls is not None and name in local_cls.methods:
                return local_cls.methods[name]
            imported_fn = self.imported_functions.get(name)
            if imported_fn is not None:
                return self._project_method_sig(imported_fn[0], imported_fn[1])
            for candidate in (
                self.imports.get(name),
                f"{self.package}/{name}" if self.package else name,
                f"{self.class_internal}${name}",
            ):
                if candidate is not None and candidate in self.project:
                    return self._constructor_sig_for(candidate)
            return None
        if isinstance(call.func, ast.Attribute):
            recv = call.func.value
            attr = call.func.attr
            if isinstance(recv, ast.Name) and recv.id == "self":
                return self._project_method_sig(self.class_internal, attr)
            if self._is_type_reference(recv):
                return self._project_method_sig(self._resolve_type_name(recv), attr)
            rec_type = self._preview_type(recv)
            if rec_type is not None and rec_type.startswith("L"):
                return self._project_method_sig(_internal_name(rec_type), attr)
        return None

    def _is_readonly_builtin_call(self, call: ast.Call) -> bool:
        if not isinstance(call.func, ast.Name):
            return False
        name = call.func.id
        return name in _READONLY_LIST_BUILTINS and not self._is_shadowed(name)

    def _param_desc_for_arg(
        self,
        signature: _MethodSignature,
        *,
        arg_index: int | None,
        keyword: str | None,
    ) -> str | None:
        if keyword is not None:
            if keyword in signature.parameter_names:
                kidx = signature.parameter_names.index(keyword)
                if kidx < len(signature.parameters):
                    return signature.parameters[kidx]
            return None
        if arg_index is None:
            return None
        if arg_index < signature.regular_count:
            return signature.parameters[arg_index]
        if signature.vararg is not None:
            return signature.vararg[1]
        return None

    def _preview_call_pos_types(
        self,
        lists: LocalLists,
        call: ast.Call,
        arg_name: str,
        mutable: set[str],
    ) -> tuple[tuple[str, ...], bool]:
        pos_types: list[str] = []
        matched = any(
            isinstance(kw.value, ast.Name) and kw.value.id == arg_name
            for kw in call.keywords
        )
        for argument in call.args:
            if isinstance(argument, ast.Starred):
                if (
                    isinstance(argument.value, ast.Name)
                    and argument.value.id == arg_name
                ):
                    matched = True
                continue
            if isinstance(argument, ast.Name) and argument.id == arg_name:
                matched = True
            if isinstance(argument, ast.Name) and argument.id in lists.origins:
                element = self._preview_list_element(lists.literal(argument.id))
                if lists.root(argument.id) in mutable or element is None:
                    pos_types.append(_ARRAY_LIST)
                else:
                    pos_types.append(_array_descriptor(element))
                continue
            preview = self._preview_type(argument)
            pos_types.append(preview if preview is not None else _OBJECT)
        return tuple(pos_types), matched

    def _accepts_list_array(
        self,
        lists: LocalLists,
        call: ast.Call,
        arg_name: str,
        mutable: set[str],
    ) -> bool:
        """Return whether ``call`` takes a Java array for the list ``arg_name``."""
        if self._is_readonly_builtin_call(call):
            return True
        if isinstance(call.func, ast.Name) and call.func.id in self.locals:
            return False
        pos_types, matched = self._preview_call_pos_types(
            lists, call, arg_name, mutable
        )
        if not matched:
            return False
        signature = self._resolve_escape_signature(call, pos_types)
        element = self._preview_list_element(lists.literal(arg_name))
        if signature is None or element is None:
            return False
        wanted_array = _array_descriptor(element)
        return self._all_arg_slots_match(
            call, arg_name, signature, wanted_array, element
        )

    def _all_arg_slots_match(
        self,
        call: ast.Call,
        arg_name: str,
        signature: _MethodSignature,
        wanted_array: str,
        element: str,
    ) -> bool:
        for position, argument in enumerate(call.args):
            if (
                isinstance(argument, ast.Name)
                and argument.id == arg_name
                and self._param_desc_for_arg(
                    signature, arg_index=position, keyword=None
                )
                != wanted_array
            ):
                return False
            if (
                isinstance(argument, ast.Starred)
                and isinstance(argument.value, ast.Name)
                and argument.value.id == arg_name
                and self._param_desc_for_arg(
                    signature, arg_index=position, keyword=None
                )
                != element
            ):
                return False
        return not any(
            isinstance(kw.value, ast.Name)
            and kw.value.id == arg_name
            and (
                kw.arg is None
                or self._param_desc_for_arg(
                    signature, arg_index=None, keyword=kw.arg
                )
                != wanted_array
            )
            for kw in call.keywords
        )

    def _reject_array_parameters(self, facts: FunctionFacts) -> None:
        """Reject a parameter that is a Java array in a call that changes it."""
        for pcall in facts.param_passes:
            if pcall.starred:
                continue
            local_entry = self.locals.get(pcall.param)
            if local_entry is None or pcall.param in self.list_elements:
                continue
            desc = local_entry[1]
            if (
                not desc.startswith("[")
                or desc == "[B"
                or _tuple_items(desc) is not None
            ):
                continue
            if self._call_expects_grown_list(
                pcall.call, arg_index=pcall.arg_index, keyword=pcall.keyword
            ):
                raise self.error(
                    pcall.call,
                    f"cannot pass Java array {pcall.param!r} to mutating list "
                    f"parameter; pass list({pcall.param}) instead",
                )

    def _reject_java_arrays_to_mutating_params(
        self,
        body: list[ast.stmt],
        facts: FunctionFacts,
    ) -> None:
        """Reject named real Java arrays passed to promoted ``$grown[T]`` params."""
        self._reject_array_parameters(facts)
        assigned_rhs: dict[str, ast.expr] = {}
        for stmt in ast.walk(ast.Module(body=body, type_ignores=[])):
            if isinstance(stmt, ast.Assign):
                for target in stmt.targets:
                    if isinstance(target, ast.Name):
                        assigned_rhs[target.id] = stmt.value
            elif (
                isinstance(stmt, ast.AnnAssign)
                and stmt.value is not None
                and isinstance(stmt.target, ast.Name)
            ):
                assigned_rhs[stmt.target.id] = stmt.value
        lists = facts.lists
        for call, arg_name in lists.escapes:
            if lists.literal(arg_name) or arg_name in self.mutable_lists:
                continue
            if self._is_readonly_builtin_call(call):
                continue
            if not self._escape_expects_grown_list(call, arg_name):
                continue
            rhs = assigned_rhs.get(arg_name)
            if rhs is None:
                continue
            try:
                rhs_type = self._type_of(rhs)
            except (JasminCompilerError, ValueError):
                continue
            if (
                rhs_type.startswith("[")
                and rhs_type != "[B"
                and _tuple_items(rhs_type) is None
                and _list_element(rhs_type) is None
            ):
                raise self.error(
                    call,
                    f"cannot pass Java array {arg_name!r} to mutating list "
                    f"parameter; pass list({arg_name}) instead",
                )

    def _call_expects_grown_list(
        self,
        call: ast.Call,
        *,
        arg_index: int | None,
        keyword: str | None,
    ) -> bool:
        if self._is_readonly_builtin_call(call):
            return False
        if isinstance(call.func, ast.Name) and call.func.id in self.locals:
            return True
        pos_types = tuple(
            self._preview_type(a) or _OBJECT
            for a in call.args
            if not isinstance(a, ast.Starred)
        )
        sig = self._resolve_escape_signature(call, pos_types)
        if sig is None:
            return False
        param_desc = self._param_desc_for_arg(
            sig, arg_index=arg_index, keyword=keyword
        )
        return param_desc is not None and _list_element(param_desc) is not None

    def _escape_expects_grown_list(self, call: ast.Call, arg_name: str) -> bool:
        for idx, arg in enumerate(call.args):
            if (
                isinstance(arg, ast.Name)
                and arg.id == arg_name
                and self._call_expects_grown_list(call, arg_index=idx, keyword=None)
            ):
                return True
        return any(
            kw.arg is not None
            and isinstance(kw.value, ast.Name)
            and kw.value.id == arg_name
            and self._call_expects_grown_list(call, arg_index=None, keyword=kw.arg)
            for kw in call.keywords
        )

    def _preview_list_element(self, node: ast.List | None) -> str | None:
        if node is None or not node.elts:
            return None
        element: str | None = None
        for item in node.elts:
            current = self._preview_type(item)
            if current is None:
                return None
            if element is None:
                element = current
            elif current != element:
                return None
        return element

    def _preview_type(self, node: ast.expr) -> str | None:
        if isinstance(node, ast.Constant):
            value = node.value
            if value is None:
                return "null"
            if isinstance(value, bool):
                return "Z"
            if isinstance(value, int):
                return "I"
            if isinstance(value, float):
                return "F"
            if isinstance(value, str):
                return _STRING
            if isinstance(value, bytes):
                return "[B"
            return None
        if isinstance(node, ast.Name):
            preview = self.preview_locals.get(node.id)
            if preview is not None:
                return preview
            local = self.locals.get(node.id)
            return local[1] if local is not None else None
        if isinstance(node, ast.List):
            element = self._preview_list_element(node)
            if element is None:
                return None
            return _array_descriptor(element)
        if isinstance(node, ast.Dict):
            return _LINKED_HASH_MAP
        if isinstance(node, ast.Set):
            return _HASH_SET
        return None

class _HigherOrderMixin(_CompilerBase):
    def _dispatch_higher_order(self, node: ast.Call, *, emit: bool) -> str | None:
        if not isinstance(node.func, ast.Name):
            return None
        name = node.func.id
        if self._is_shadowed(name):
            return None
        if name in {"map", "filter"}:
            return self._lower_map_filter(node, name, emit=emit)
        if name == "sorted":
            return self._lower_sorted(node, emit=emit)
        return None

    def _lower_map_filter(self, node: ast.Call, name: str, *, emit: bool) -> str:
        fn_expr, seq_expr = _two_args(self, node, name)
        element, _seq_type = self._sequence_pair(seq_expr, name)
        fn_type, result = self._resolve_unary(fn_expr, element, name)
        _reject_mapped(self, node, name, result)
        if emit:
            self._emit_map_filter(
                node, name, fn_expr, seq_expr, element, fn_type, result
            )
        return _grown_list(element if name == "filter" else result)

    def _lower_sorted(self, node: ast.Call, *, emit: bool) -> str:
        key_expr, reverse_expr = _sorted_keywords(self, node)
        seq_expr = self._entry_pairs(node.args[0])
        element, _seq_type = self._sequence_pair(seq_expr, "sorted")
        key = self._sorted_key(key_expr, element)
        reverse_kind = self._reverse_kind(reverse_expr)
        if key is None:
            _require_orderable(self, seq_expr, element)
        else:
            _require_orderable(self, key_expr or node, key[1])
        if emit:
            self._emit_sorted(
                node, seq_expr, element, key_expr, key, reverse_expr, reverse_kind
            )
        return _grown_list(element)

    def _entry_pairs(self, node: ast.expr) -> ast.expr:
        """Return ``d.items()`` as a list of tuples, and any other node as it is."""
        if not _has_entries(self._type_of(node)):
            return node
        names = ("$key", "$value")
        pair = ast.Tuple([ast.Name(name, ast.Load()) for name in names], ast.Load())
        target = ast.Tuple([ast.Name(name, ast.Store()) for name in names], ast.Store())
        made = ast.ListComp(pair, [ast.comprehension(target, node, [], 0)])
        return ast.fix_missing_locations(ast.copy_location(made, node))

    def _sequence_pair(self, node: ast.expr, label: str) -> tuple[str, str]:
        seq_type = self._type_of(node)
        element = self._sequence_element(seq_type)
        if element is None and label == "sorted":
            element = _sortable_collection_element(seq_type)
        if element is None or element.startswith("arraylist:"):
            raise self.error(node, f"{label}() needs an array or a list")
        return element, seq_type

    def _resolve_unary(
        self, fn: ast.expr, element: str, label: str
    ) -> tuple[str, str]:
        if isinstance(fn, ast.Lambda):
            result = self._infer_lambda_result(fn, (element,))
            return _function_type((element,), result), result
        if not isinstance(fn, ast.Name):
            raise self.error(fn, f"{label}() needs a function")
        local = self.locals.get(fn.id)
        if local is not None:
            return _checked_function(self, fn, local[1], element, label)
        if fn.id in _BUILTIN_VALUES:
            raise self.error(fn, f"{label}() does not accept builtin {fn.id}")
        binding = self._function_ref_binding(fn.id, fn)
        if binding is None:
            raise self.error(fn, f"unknown local {fn.id!r}")
        signature = binding[2]
        _check_unary(self, fn, signature.parameters, element, label)
        produced = signature.result
        return _function_type(signature.parameters, produced), produced

    def _sorted_key(
        self, key_expr: ast.expr | None, element: str
    ) -> tuple[str, str] | None:
        if key_expr is None or _is_none(key_expr):
            return None
        return self._resolve_unary(key_expr, element, "sorted")

    def _reverse_kind(self, node: ast.expr | None) -> str:
        if node is None:
            return "no"
        if isinstance(node, ast.Constant) and node.value is False:
            return "false"
        if isinstance(node, ast.Constant) and node.value is True:
            return "true"
        if self._type_of(node) != "Z":
            raise self.error(node, "reverse must be bool")
        return "runtime"

    def _emit_map_filter(
        self,
        node: ast.Call,
        name: str,
        fn_expr: ast.expr,
        seq_expr: ast.expr,
        element: str,
        fn_type: str,
        result: str,
    ) -> None:
        self._emit_callable(fn_expr, fn_type)
        fn_local = self._hold_temp(fn_type)
        actual = self._expression(seq_expr)
        if self._sequence_element(actual) != element:
            raise self.error(seq_expr, f"{name}() needs an array or a list")
        seq_local = self._hold_temp(actual)
        out = self._fresh_list(node)
        parsed = _parse_function_type(fn_type)
        if parsed is None:
            raise self.error(fn_expr, f"{name}() needs a function")
        internal = parsed[0]
        if name == "map":
            self._map_loop(
                node, seq_local, actual, element, fn_local, internal, result, out
            )
            return
        self._filter_loop(node, seq_local, actual, element, fn_local, internal, out)

    def _emit_sorted(
        self,
        node: ast.Call,
        seq_expr: ast.expr,
        element: str,
        key_expr: ast.expr | None,
        key: tuple[str, str] | None,
        reverse_expr: ast.expr | None,
        reverse_kind: str,
    ) -> None:
        actual = self._expression(seq_expr)
        actual_element = self._sequence_element(actual)
        if actual_element is None:
            actual_element = _sortable_collection_element(actual)
        if actual_element != element:
            raise self.error(seq_expr, "sorted() needs an array or a list")
        seq_local = self._hold_temp(actual)
        key_local, reverse_local = self._hold_sort_args(
            node, key_expr, key, reverse_expr, reverse_kind
        )
        out = self._fresh_list(node)
        if self._sequence_element(actual) is not None:
            self._copy_sequence(node, seq_local, actual, element, out)
        else:
            self._load_local(out)
            self._load_local(seq_local)
            if actual in {_LINKED_HASH_MAP, "Ljava/util/Map;"}:
                self._instruction(
                    "invokeinterface java/util/Map/keySet()Ljava/util/Set; 1"
                )
            self._instruction(
                "invokevirtual java/util/ArrayList/addAll(Ljava/util/Collection;)Z"
            )
            self._instruction("pop")
        self._load_local(out)
        if key is None and reverse_kind in {"no", "false"}:
            self._sort_natural(node, element)
        else:
            self._sort_compared(node, element, key, key_local, reverse_local)
        self._load_local(out)

    def _hold_sort_args(
        self,
        node: ast.Call,
        key_expr: ast.expr | None,
        key: tuple[str, str] | None,
        reverse_expr: ast.expr | None,
        reverse_kind: str,
    ) -> tuple[str | None, str | None]:
        key_local: str | None = None
        reverse_local: str | None = None
        for keyword in node.keywords:
            if keyword.arg == "key" and key is not None and key_expr is not None:
                self._emit_callable(key_expr, key[0])
                key_local = self._hold_temp(key[0])
            elif keyword.arg == "reverse" and reverse_kind == "true":
                self._instruction("iconst_1")
                reverse_local = self._hold_temp("Z")
            elif keyword.arg == "reverse" and reverse_kind == "runtime":
                if reverse_expr is None or self._expression(reverse_expr) != "Z":
                    raise self.error(node, "reverse must be bool")
                reverse_local = self._hold_temp("Z")
        return key_local, reverse_local

    def _emit_callable(self, node: ast.expr, fn_type: str) -> None:
        if isinstance(node, ast.Lambda):
            _ = self._emit_function_lambda(node, fn_type)
            return
        if isinstance(node, ast.Name) and node.id not in self.locals:
            _ = self._emit_function_ref(node)
            return
        if isinstance(node, ast.Name):
            self._load_local(node.id)
            return
        raise self.error(node, "expected a function")

    def _fresh_list(self, node: ast.AST) -> str:
        init = self._require_method(
            _ARRAY_LIST_OWNER, "<init>", (), static=False, node=node
        )
        self._instruction(f"new {_ARRAY_LIST_OWNER}")
        self._instruction("dup")
        self._instruction(f"invokespecial {_ARRAY_LIST_OWNER}/<init>{init.descriptor}")
        return self._hold_temp(_ARRAY_LIST)

    def _copy_sequence(
        self, node: ast.AST, sequence: str, descriptor: str, element: str, out: str
    ) -> None:
        add = self._list_add(node)

        def copy_at(index: str) -> None:
            self._emit_list_unit(
                sequence, descriptor, element, out, add, index, index
            )

        self._each_index(sequence, descriptor, copy_at)

    def _map_loop(
        self,
        node: ast.AST,
        sequence: str,
        descriptor: str,
        element: str,
        fn_local: str,
        internal: str,
        result: str,
        out: str,
    ) -> None:
        add = self._list_add(node)

        def map_at(index: str) -> None:
            self._load_local(out)
            self._load_local(fn_local)
            self._emit_element(sequence, descriptor, index, element)
            self._instruction(f"invokevirtual {internal}/call({element}){result}")
            self._box(result)
            self._invoke(add, "add")
            self._instruction("pop")

        self._each_index(sequence, descriptor, map_at)
        self._load_local(out)

    def _filter_loop(
        self,
        node: ast.AST,
        sequence: str,
        descriptor: str,
        element: str,
        fn_local: str,
        internal: str,
        out: str,
    ) -> None:
        add = self._list_add(node)
        elem = self._alloc_local(element)

        def filter_at(index: str) -> None:
            self._emit_element(sequence, descriptor, index, element)
            self._store_local(elem)
            skip = self._label("drop")
            self._load_local(fn_local)
            self._load_local(elem)
            self._instruction(f"invokevirtual {internal}/call({element})Z")
            self._instruction(f"ifeq {skip}")
            self._load_local(out)
            self._load_local(elem)
            self._box(element)
            self._invoke(add, "add")
            self._instruction("pop")
            self._instruction(f"{skip}:", indented=False)

        self._each_index(sequence, descriptor, filter_at)
        self._load_local(out)

    def _sort_natural(self, node: ast.AST, element: str) -> None:
        if element not in {"I", "J", "Z"}:
            self._instruction("invokestatic py2apk/sort_items(Ljava/util/ArrayList;)V")
            return
        signature = self._require_method(
            "java/util/Collections",
            "sort",
            ("Ljava/util/List;",),
            static=True,
            node=node,
        )
        self._instruction(
            f"invokestatic java/util/Collections/sort{signature.descriptor}"
        )

    def _sort_compared(
        self,
        node: ast.AST,
        element: str,
        key: tuple[str, str] | None,
        key_local: str | None,
        reverse_local: str | None,
    ) -> None:
        key_descriptor = None if key is None else key[0]
        key_result = None if key is None else key[1]
        self._emit_comparator(
            node, element, key_local, key_descriptor, key_result, reverse_local
        )
        signature = self._require_method(
            "java/util/Collections",
            "sort",
            ("Ljava/util/List;", "Ljava/util/Comparator;"),
            static=True,
            node=node,
        )
        self._instruction(
            f"invokestatic java/util/Collections/sort{signature.descriptor}"
        )

    def _list_add(self, node: ast.AST) -> _MethodSignature:
        return self._require_method(
            _ARRAY_LIST_OWNER,
            "add",
            ("Ljava/lang/Object;",),
            static=False,
            node=node,
        )

    def _alloc_local(self, descriptor: str) -> str:
        self.temp_serial += 1
        name = f"$u{self.temp_serial}"
        stored = _jvm_descriptor(descriptor)
        self.locals[name] = (self.next_local, stored)
        self.next_local += 2 if stored in {"D", "J"} else 1
        return name

    def _store_local(self, name: str) -> None:
        slot, descriptor = self.locals[name]
        self._instruction(f"{self._store_opcode(descriptor)} {slot}")


_BUILTIN_VALUES = {
    "abs",
    "bool",
    "cast",
    "chr",
    "dict",
    "double",
    "filter",
    "float",
    "int",
    "len",
    "list",
    "map",
    "max",
    "min",
    "range",
    "set",
    "sorted",
    "str",
    "tuple",
}


def _two_args(
    compiler: _CompilerBase, node: ast.Call, label: str
) -> tuple[ast.expr, ast.expr]:
    from Py2APK.compiler_j.calls import _keyword_problem

    problem = _keyword_problem(node)
    if problem is not None:
        raise compiler.error(node, problem)
    if node.keywords:
        raise compiler.error(node, "keyword arguments are unsupported")
    if len(node.args) != 2:
        raise compiler.error(node, f"{label}() accepts a function and one sequence")
    return node.args[0], node.args[1]


def _sorted_keywords(
    compiler: _CompilerBase, node: ast.Call
) -> tuple[ast.expr | None, ast.expr | None]:
    from Py2APK.compiler_j.calls import _keyword_problem

    problem = _keyword_problem(node)
    if problem is not None:
        raise compiler.error(node, problem)
    if len(node.args) != 1:
        raise compiler.error(node, "sorted() accepts one sequence")
    key: ast.expr | None = None
    reverse: ast.expr | None = None
    for keyword in node.keywords:
        name = keyword.arg
        if name not in {"key", "reverse"}:
            raise compiler.error(node, f"unknown keyword argument {name!r}")
        if name == "key":
            key = keyword.value
        else:
            reverse = keyword.value
    return key, reverse


def _checked_function(
    compiler: _CompilerBase,
    node: ast.AST,
    descriptor: str,
    element: str,
    label: str,
) -> tuple[str, str]:
    parsed = _parse_function_type(descriptor)
    if parsed is None:
        raise compiler.error(node, f"{label}() needs a function")
    _internal, params, result = parsed
    _check_unary(compiler, node, params, element, label)
    return descriptor, result


def _check_unary(
    compiler: _CompilerBase,
    node: ast.AST,
    params: tuple[str, ...],
    element: str,
    label: str,
) -> None:
    if len(params) != 1:
        raise compiler.error(node, f"{label}() needs a one-argument function")
    if params[0] != element:
        raise compiler.error(
            node, f"function parameter has type {params[0]}, expected {element}"
        )


def _reject_mapped(
    compiler: _CompilerBase, node: ast.AST, label: str, result: str
) -> None:
    if label == "filter":
        if result != "Z":
            raise compiler.error(node, "filter() predicate must return bool")
        return
    if result == "V":
        raise compiler.error(node, "map() cannot return void")
    if result in {"null", "lambda"} or result.startswith("arraylist:"):
        raise compiler.error(node, "map() result must be a value")


def _require_orderable(compiler: _CompilerBase, node: ast.AST, kind: str) -> None:
    if not _has_order(compiler, kind, kind):
        raise compiler.error(node, "sorted() needs numbers, str, or sequences")
