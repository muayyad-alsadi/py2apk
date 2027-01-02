"""Calls, attributes, builtins, and method lookup."""

from __future__ import annotations

import ast
import json
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from itertools import chain
from typing import Any, ClassVar, Literal, cast

from Py2APK.classfile import parameter_descriptors
from Py2APK.compiler_j.base import _CompilerBase, reject_newer_member
from Py2APK.compiler_j.comprehensions import _listed
from Py2APK.compiler_j.generators import (
    _NULLCONTEXT,
    _SUPPRESS,
)
from Py2APK.compiler_j.generic import (
    _OBJECT,
    _is_empty_container,
    _items_of,
    _tuple_items,
    _tuple_of,
)
from Py2APK.compiler_j.methods import BUILTIN_RESULTS
from Py2APK.compiler_j.types import (
    _ARRAY_LIST,
    _BOX_METHODS,
    _HASH_SET,
    _JSON_DUMPS,
    _JSON_OBJECT,
    _LINKED_HASH_MAP,
    _NUMERIC_CASTS,
    _PARSE_METHODS,
    _STRING,
    _STRING_ARRAY,
    _SUPER_INIT_PLACEMENT,
    _UNBOXED,
    _WIDEN,
    BUILTIN_CLASSES,
    JasminCompilerError,
    LocalType,
    _array_descriptor,
    _boxes,
    _converts_box,
    _DefaultField,
    _descriptor,
    _ExcArg,
    _fits_int,
    _function_type,
    _internal_name,
    _is_none,
    _java_method_name,
    _jvm_descriptor,
    _list_element,
    _MethodSignature,
    _Number,
    _parameters_label,
    _parse_function_type,
    _project_constructor,
    _return_opcode,
    _static_matches,
    _super_receiver,
    _TextOf,
    _unboxed,
    _wider_number,
    math_method,
)


def _is_empty_tuple(node: ast.expr) -> bool:
    return isinstance(node, ast.Tuple) and not node.elts


def _has_starred(node: ast.Call) -> bool:
    return any(type(item) is ast.Starred for item in node.args)


def _has_default(signature: _MethodSignature, name: str) -> bool:
    return name in signature.parameter_defaults or name in signature.default_fields


_CallForm = Literal[
    "static",
    "predicate",
    "constructor",
    "nested",
    "super",
    "super_init",
    "instance",
    "builtin",
]


@dataclass(frozen=True)
class _CallPlan:
    """What a call means. Typing and code generation both read it.

    ``nested`` is ``owner.name(...)`` when no static method fits: the name
    can be a nested class. ``instance`` has no signature, because the plan
    does not know the type of the receiver: see ``_instance_method``.
    """

    form: _CallForm
    node: ast.Call
    owner: str = ""
    name: str = ""
    signature: _MethodSignature | None = None


@dataclass(frozen=True)
class _BuiltinPlan:
    """What a builtin call means: the type of its result, and its code.

    To make the plan checks the call, and writes no code. ``emit`` writes it.
    """

    result: str
    emit: Callable[[], object]


@dataclass(frozen=True)
class _BoundCall:
    regular: tuple[ast.expr | _DefaultField, ...]
    varargs: tuple[ast.expr, ...] | None
    kwargs: tuple[tuple[str | None, ast.expr], ...] | None
    needs_eval_order: bool


def _defaults_cover(signature: _MethodSignature, start: int, stop: int) -> bool:
    if start >= stop:
        return True
    if len(signature.parameter_names) < stop:
        return False
    return all(
        _has_default(signature, name)
        for name in signature.parameter_names[start:stop]
    )


def _positional_compatible(
    compiler: _CompilerBase,
    signature: _MethodSignature,
    arguments: tuple[str, ...],
) -> bool:
    pos_count = signature.positional_count
    if len(arguments) > pos_count and signature.vararg is None:
        return False
    direct = min(len(arguments), pos_count)
    if not all(
        compiler._argument_compatible(actual, wanted)
        for actual, wanted in zip(
            arguments[:direct], signature.parameters[:direct], strict=True
        )
    ):
        return False
    if not _defaults_cover(signature, direct, pos_count):
        return False
    if not _defaults_cover(signature, pos_count, signature.regular_count):
        return False
    if signature.vararg is None or len(arguments) <= pos_count:
        return True
    elem = signature.vararg[1]
    return all(
        compiler._argument_compatible(actual, elem)
        for actual in arguments[pos_count:]
    )


# These builtins need a number. Python raises for None, and so does the app.
_NUMBER_CALLS = {"abs", "chr", "double", "float", "int", "max", "min", "range"}
_PROMISE_DESCRIPTOR = "Lpy2apk/Promise;"
_SLICE_DESCRIPTOR = "Lpy2apk/Slice;"
_SLICE_OWNER = "py2apk/Slice"
_SLICE_BOXED_INT = "Ljava/lang/Integer;"
_SLICE_FIELDS = frozenset({"start", "stop", "step"})
_SLICE_ARG_TYPES = frozenset({"I", "Z", _SLICE_BOXED_INT, "null"})
_CONTAINER_OWNERS = frozenset({_ARRAY_LIST, _LINKED_HASH_MAP, _HASH_SET, _OBJECT})
_ASYNC_PROTOCOLS = frozenset({"__aenter__", "__aexit__"})
_UNTYPED_CASTS = {
    "I": (f"invokestatic py2apk/to_int({_OBJECT})I",),
    "F": (f"invokestatic py2apk/to_double({_OBJECT})D", "d2f"),
    "D": (f"invokestatic py2apk/to_double({_OBJECT})D",),
}


def _needs_boxing(parameters: tuple[str, ...], arguments: tuple[str, ...]) -> bool:
    return any(
        _converts_box(actual, wanted)
        or (wanted == "Ljava/lang/Object;" and _boxes(actual))
        for actual, wanted in zip(arguments, parameters, strict=False)
    )


def _at_least_as_specific(
    compiler: _CompilerBase, item: _MethodSignature, other: _MethodSignature
) -> bool:
    """Return whether each call that fits ``item`` also fits ``other``."""
    if item.parameters == other.parameters:
        return True
    call = compiler._keyword_call
    named = call is not None and bool(call.keywords)
    if named and item.parameter_names != other.parameter_names:
        return False
    return _types_match(
        compiler, other.parameters, item.parameters
    ) and not _needs_boxing(other.parameters, item.parameters)


def _most_specific(
    compiler: _CompilerBase,
    matches: list[tuple[_MethodSignature, tuple[str, ...]]],
) -> _MethodSignature | None:
    """Return the match Java chooses, or ``None`` when the call is ambiguous.

    Each match holds a signature and the argument types in its parameter
    order. A match without boxing wins. Then a match wins when its parameters
    fit every other match. The first of two equal matches wins, because the
    nearest class comes first.
    """
    plain = [item for item in matches if not _needs_boxing(item[0].parameters, item[1])]
    pool = [signature for signature, _types in plain or matches]
    for item in pool:
        if all(_at_least_as_specific(compiler, item, other) for other in pool):
            return item
    return None


def _no_match(
    label: str, arguments: tuple[str, ...], known: list[_MethodSignature]
) -> str:
    """Return the error text for a call that fits none of the ``known`` members."""
    if not known:
        return label
    closest = sorted(
        dict.fromkeys(item.parameters for item in known),
        key=lambda parameters: abs(len(parameters) - len(arguments)),
    )
    accepted = " or ".join(_parameters_label(item) for item in closest[:4])
    return f"{label}{_parameters_label(arguments)}; it accepts {accepted}"


def _all_types(compiler: _CompilerBase, node: ast.Call) -> tuple[str, ...]:
    """Return the types of the positional arguments, then of the keywords."""
    named = (compiler._type_of(item.value) for item in node.keywords)
    return (*compiler._argument_types(node), *named)


def _is_plain_fixed(signature: _MethodSignature) -> bool:
    return (
        signature.vararg is None
        and signature.kwarg is None
        and signature.kwonly_count == 0
    )


def _best_signature(
    candidates: list[_MethodSignature],
    arguments: tuple[str, ...],
    compiler: _CompilerBase,
) -> _MethodSignature | None:
    exact = [
        item
        for item in candidates
        if _is_plain_fixed(item) and item.parameters == arguments
    ]
    if len(exact) == 1:
        return exact[0]
    compatible = [
        item
        for item in candidates
        if _is_plain_fixed(item)
        and len(item.parameters) == len(arguments)
        and all(
            compiler._argument_compatible(actual, wanted)
            for actual, wanted in zip(arguments, item.parameters, strict=True)
        )
    ]
    if exact:
        return exact[0]
    if compatible:
        return _most_specific(compiler, [(item, arguments) for item in compatible])
    defaulted = [
        item
        for item in candidates
        if _positional_compatible(compiler, item, arguments)
    ]
    if len(defaulted) == 1:
        return defaulted[0]
    if defaulted and len({(item.parameters, item.result) for item in defaulted}) == 1:
        return defaulted[0]
    return None


_FAILURE_RANK = {
    "duplicate": 6,
    "posonly": 5,
    "collision": 4,
    "unknown": 3,
    "unpacked_kw": 3,
    "starred": 3,
    "starred_pos": 3,
    "missing": 2,
    "nameless": 1,
    "arity": 0,
}


def _keyword_problem(node: ast.Call, *, allow_unpack: bool = False) -> str | None:
    seen: set[str] = set()
    for keyword in node.keywords:
        if keyword.arg is None:
            if not allow_unpack:
                return "unpacked keyword arguments are unsupported"
            continue
        if keyword.arg in seen:
            return f"duplicate keyword argument {keyword.arg!r}"
        seen.add(keyword.arg)
    return None


def _jvm_eval_ids(
    slots: list[ast.expr | _DefaultField],
    varargs: list[ast.expr] | None,
    kwargs: list[tuple[str | None, ast.expr]] | None,
    source_set: set[int],
) -> list[int]:
    ids: list[int] = [
        id(slot) for slot in slots if isinstance(slot, ast.expr) and id(slot) in source_set
    ]
    if varargs is not None:
        ids.extend(
            id(item.value) if isinstance(item, ast.Starred) else id(item)
            for item in varargs
        )
    if kwargs is not None:
        ids.extend(id(value) for _key, value in kwargs)
    return ids


def _bind_positional_args(
    args: list[ast.expr],
    signature: _MethodSignature,
    slots: list[ast.expr | _DefaultField | None],
) -> list[ast.expr] | str:
    pos_count = signature.positional_count
    vararg_items: list[ast.expr] = []
    pos_idx = 0
    for arg in args:
        if isinstance(arg, ast.Starred):
            if signature.vararg is None:
                return "starred"
            if pos_idx < pos_count:
                return "starred_pos"
            vararg_items.append(arg)
            continue
        if pos_idx < pos_count:
            slots[pos_idx] = arg
            pos_idx += 1
            continue
        if signature.vararg is not None:
            vararg_items.append(arg)
            continue
        return "arity"
    return vararg_items


def _bind_keyword_args(
    keywords: list[ast.keyword],
    signature: _MethodSignature,
    names: tuple[str, ...],
    slots: list[ast.expr | _DefaultField | None],
) -> list[tuple[str | None, ast.expr]] | str:
    posonly_count = signature.posonly_count
    kwarg_items: list[tuple[str | None, ast.expr]] = []
    seen_kw: set[str] = set()
    for keyword in keywords:
        name = keyword.arg
        if name is None:
            if signature.kwarg is None:
                return "unpacked_kw"
            kwarg_items.append((None, keyword.value))
            continue
        if name in seen_kw:
            return f"duplicate:{name}"
        seen_kw.add(name)
        if name in names[posonly_count:]:
            idx = names.index(name, posonly_count)
            if slots[idx] is not None:
                return f"collision:{name}"
            slots[idx] = keyword.value
            continue
        if name in names[:posonly_count]:
            if signature.kwarg is not None:
                kwarg_items.append((name, keyword.value))
                continue
            return f"posonly:{name}"
        if signature.kwarg is not None:
            kwarg_items.append((name, keyword.value))
            continue
        return f"unknown:{name}"
    return kwarg_items


def _resolve_bound_slots(
    slots: list[ast.expr | _DefaultField | None],
    names: tuple[str, ...],
    signature: _MethodSignature,
) -> list[ast.expr | _DefaultField] | str:
    resolved: list[ast.expr | _DefaultField] = []
    for idx, slot in enumerate(slots):
        if slot is not None:
            resolved.append(slot)
            continue
        name = names[idx] if idx < len(names) else ""
        if name in signature.parameter_defaults:
            resolved.append(signature.parameter_defaults[name])
            continue
        if name in signature.default_fields:
            resolved.append(signature.default_fields[name])
            continue
        return "nameless" if not name else f"missing:{name}"
    return resolved


def _bind_call(call: ast.Call, signature: _MethodSignature) -> _BoundCall | str:
    reg_count = signature.regular_count
    names = signature.parameter_names[:reg_count]
    if (
        call.keywords
        and reg_count > 0
        and (not names or all(not name for name in names))
        and signature.kwarg is None
    ):
        return "nameless"
    slots: list[ast.expr | _DefaultField | None] = [None] * reg_count
    vararg_items = _bind_positional_args(call.args, signature, slots)
    if isinstance(vararg_items, str):
        return vararg_items
    kwarg_items = _bind_keyword_args(call.keywords, signature, names, slots)
    if isinstance(kwarg_items, str):
        return kwarg_items
    resolved = _resolve_bound_slots(slots, names, signature)
    if isinstance(resolved, str):
        return resolved
    varargs_opt = vararg_items if signature.vararg is not None else None
    kwargs_opt = kwarg_items if signature.kwarg is not None else None
    source_exprs = [
        arg.value if isinstance(arg, ast.Starred) else arg for arg in call.args
    ] + [kw.value for kw in call.keywords]
    source_ids = [id(expr) for expr in source_exprs]
    jvm_ids = _jvm_eval_ids(resolved, varargs_opt, kwargs_opt, set(source_ids))
    has_dynamic = any(not isinstance(expr, ast.Constant) for expr in source_exprs)
    return _BoundCall(
        regular=tuple(resolved),
        varargs=tuple(varargs_opt) if varargs_opt is not None else None,
        kwargs=tuple(kwargs_opt) if kwargs_opt is not None else None,
        needs_eval_order=has_dynamic and source_ids != jvm_ids,
    )


def _failure_message(code: str) -> str:
    if code == "nameless":
        return "keyword arguments need parameter names"
    if code == "arity":
        return "keyword arguments do not match this method"
    if code == "unpacked_kw":
        return "unpacked keyword arguments are unsupported"
    if code == "starred":
        return "starred arguments are unsupported for this call"
    if code == "starred_pos":
        return "cannot unpack starred arguments across positional parameters"
    kind, _, detail = code.partition(":")
    if kind == "duplicate":
        return f"duplicate keyword argument {detail!r}"
    if kind == "posonly":
        return f"positional-only argument {detail!r} passed as keyword"
    if kind == "unknown":
        return f"unknown keyword argument {detail!r}"
    if kind == "collision":
        return f"keyword argument {detail!r} overlaps a positional argument"
    if kind == "missing":
        return f"missing argument for parameter {detail!r}"
    return "keyword arguments are unsupported"


def _note_failure(sink: list[str], code: str) -> None:
    if code.split(":", 1)[0] not in _FAILURE_RANK:
        return
    if not sink or _FAILURE_RANK[code.split(":", 1)[0]] >= _FAILURE_RANK.get(
        sink[0].split(":", 1)[0], -1
    ):
        if sink:
            sink[0] = code
        else:
            sink.append(code)


def _types_match(
    compiler: _CompilerBase,
    parameters: tuple[str, ...],
    arguments: tuple[str, ...],
) -> bool:
    return len(parameters) == len(arguments) and all(
        compiler._argument_compatible(actual, wanted)
        for actual, wanted in zip(arguments, parameters, strict=True)
    )


def _direct_catalog_constructor(
    compiler: _CompilerBase,
    owner: str,
    node: ast.AST,
) -> _MethodSignature | None:
    call = node if isinstance(node, ast.Call) else None
    arguments = compiler._argument_types(call) if call is not None else ()
    candidates = _catalog_signatures(compiler, owner, "<init>", static=False)
    previous_call = compiler._keyword_call
    previous_failures = compiler._keyword_failures
    compiler._keyword_call = call
    compiler._keyword_failures = []
    try:
        found = _select_signature(compiler, candidates, arguments)
    finally:
        failure = compiler._keyword_failures
        compiler._keyword_call = previous_call
        compiler._keyword_failures = previous_failures
    if (
        found is None
        and failure
        and call is not None
        and (call.keywords or _has_starred(call))
    ):
        raise compiler.error(call, _failure_message(failure[0]))
    if found is not None:
        _reject_newer_api(compiler, node, "<init>", found)
    return found


def _direct_constructor(
    compiler: _CompilerBase, owner: str, node: ast.AST
) -> _MethodSignature | None:
    """Return the constructor of ``owner`` itself, with its default values.

    Inherited constructors do not count. When ``node`` is not a call, it is
    the place of an implicit call with no arguments.
    """
    local = _project_constructor(compiler.project, owner)
    if local is not None:
        return local
    return _direct_catalog_constructor(compiler, owner, node)


def _bound_constructor(
    compiler: _CompilerBase, owner: str, node: ast.Call
) -> _MethodSignature:
    found = _direct_constructor(compiler, owner, node)
    if found is None:
        known = _catalog_signatures(compiler, owner, "<init>", static=False)
        label = f"unknown constructor {owner}"
        raise compiler.error(node, _no_match(label, _all_types(compiler, node), known))
    return found


def _reject_newer_member(
    compiler: _CompilerBase,
    node: ast.AST,
    owner: str,
    display_name: str,
    member_key: str,
) -> None:
    """Fail when a catalog member is newer than ``compiler.min_api``."""
    reject_newer_member(compiler, node, owner, member_key, display_name)


def _reject_newer_api(
    compiler: _CompilerBase,
    node: ast.AST,
    name: str,
    signature: _MethodSignature,
) -> None:
    """Fail when a catalog method or constructor is newer than ``compiler.min_api``."""
    if not signature.owner:
        return
    _reject_newer_member(
        compiler, node, signature.owner, name, name + signature.descriptor
    )


def _reject_unsupported_keywords(compiler: _CompilerBase, node: ast.Call) -> None:
    if node.keywords:
        raise compiler.error(node, "keyword arguments are unsupported")


def _guard_builtin_keywords(compiler: _CompilerBase, node: ast.Call) -> None:
    problem = _keyword_problem(node)
    if problem is not None:
        raise compiler.error(node, problem)


def _note_kwonly_missing(
    compiler: _CompilerBase,
    candidates: list[_MethodSignature],
    arguments: tuple[str, ...],
    call: ast.Call,
) -> None:
    for sig in candidates:
        if sig.kwonly_count == 0 or len(arguments) > sig.positional_count:
            continue
        bound = _bind_call(call, sig)
        if isinstance(bound, str) and bound.startswith("missing:"):
            _note_failure(compiler._keyword_failures, bound)


def _select_signature(
    compiler: _CompilerBase,
    candidates: list[_MethodSignature],
    arguments: tuple[str, ...],
) -> _MethodSignature | None:
    call = compiler._keyword_call
    if call is None or (not call.keywords and not _has_starred(call)):
        found = _best_signature(candidates, arguments, compiler)
        if found is None and call is not None:
            _note_kwonly_missing(compiler, candidates, arguments, call)
        return found
    problem = _keyword_problem(call, allow_unpack=True)
    if problem is not None:
        raise compiler.error(call, problem)
    if not candidates:
        return None
    return _select_keywords(compiler, candidates, arguments, call)


def _varargs_compatible(
    compiler: _CompilerBase,
    varargs: tuple[ast.expr, ...],
    elem_desc: str,
) -> bool:
    for item in varargs:
        if isinstance(item, ast.Starred):
            if _is_empty_container(item.value) or _is_empty_tuple(item.value):
                continue
            seq_desc = compiler._type_of(item.value)
            fixed = _tuple_items(seq_desc)
            if fixed is not None:
                if not all(
                    compiler._argument_compatible(t, elem_desc) for t in fixed
                ):
                    return False
                continue
            src_elem = compiler._sequence_element(seq_desc)
            if src_elem is None or not compiler._argument_compatible(
                src_elem, elem_desc
            ):
                return False
            continue
        actual = (
            "null"
            if _is_empty_container(item) or _is_empty_tuple(item)
            else compiler._argument_type(item)
        )
        if not compiler._argument_compatible(actual, elem_desc):
            return False
    return True


def _kwargs_compatible(
    compiler: _CompilerBase,
    kwargs: tuple[tuple[str | None, ast.expr], ...],
    val_desc: str,
) -> bool:
    for key_name, val_expr in kwargs:
        if key_name is None:
            if _is_empty_container(val_expr):
                continue
            dict_desc = compiler._type_of(val_expr)
            if not (
                compiler._is_map(dict_desc)
                or dict_desc in {"Ljava/util/LinkedHashMap;", "Ljava/util/Map;"}
            ):
                return False
            items = _items_of(dict_desc)
            if len(items) == 2 and (
                not compiler._argument_compatible(items[0], _STRING)
                or not compiler._argument_compatible(items[1], val_desc)
            ):
                return False
            continue
        actual = (
            "null"
            if _is_empty_container(val_expr) or _is_empty_tuple(val_expr)
            else compiler._argument_type(val_expr)
        )
        if not compiler._argument_compatible(actual, val_desc):
            return False
    return True


def _select_keywords(
    compiler: _CompilerBase,
    candidates: list[_MethodSignature],
    positional_types: tuple[str, ...],
    call: ast.Call,
) -> _MethodSignature | None:
    matches: list[tuple[_MethodSignature, tuple[str, ...]]] = []
    for signature in candidates:
        bound = _bind_call(call, signature)
        if isinstance(bound, str):
            _note_failure(compiler._keyword_failures, bound)
            continue
        types = _bound_types(compiler, call, positional_types, bound.regular)
        reg_params = signature.parameters[: signature.regular_count]
        if not _types_match(compiler, reg_params, types):
            continue
        if (
            signature.vararg is not None
            and bound.varargs is not None
            and not _varargs_compatible(compiler, bound.varargs, signature.vararg[1])
        ):
            continue
        if (
            signature.kwarg is not None
            and bound.kwargs is not None
            and not _kwargs_compatible(compiler, bound.kwargs, signature.kwarg[1])
        ):
            continue
        matches.append((signature, types))
    if not matches:
        return None
    chosen = _pick_keyword_match(compiler, matches)
    if chosen is None:
        raise compiler.error(call, "ambiguous keyword call")
    return chosen


def _bound_types(
    compiler: _CompilerBase,
    call: ast.Call,
    positional_types: tuple[str, ...],
    ordered: tuple[ast.expr | _DefaultField, ...],
) -> tuple[str, ...]:
    types: list[str] = []
    for expr in ordered:
        if isinstance(expr, _DefaultField):
            types.append(expr.descriptor)
            continue
        matched = False
        for index, argument in enumerate(call.args):
            if argument is expr and index < len(positional_types):
                types.append(positional_types[index])
                matched = True
                break
        if matched:
            continue
        types.append(
            "null"
            if _is_empty_container(expr) or _is_empty_tuple(expr)
            else compiler._type_of(expr)
        )
    return tuple(types)


def _catalog_signatures(
    compiler: _CompilerBase, owner: str, name: str, static: bool
) -> list[_MethodSignature]:
    found: list[_MethodSignature] = []
    for (
        params,
        result,
        method_owner,
        is_static,
        opcode,
        param_names,
    ) in compiler.catalog.methods(owner, name):
        if is_static != static and name != "<init>":
            continue
        found.append(
            _MethodSignature(
                parameter_descriptors(params),
                result,
                opcode,
                method_owner,
                param_names,
            )
        )
    return found


def _pick_keyword_match(
    compiler: _CompilerBase,
    matches: list[tuple[_MethodSignature, tuple[str, ...]]],
) -> _MethodSignature | None:
    exact = [item for item in matches if item[0].parameters == item[1]]
    return _most_specific(compiler, exact or matches)


def _lower_string_call(
    compiler: _CallsMixin, node: ast.Call, receiver_type: str
) -> str | None:
    found = compiler._str_method(node)
    if found is None:
        return None
    name, _receiver = found
    if name == "split":
        return _lower_split(compiler, node, receiver_type)
    if name == "join":
        _emit_str_join(compiler, node)
        return _STRING
    return None


def _lower_split(
    compiler: _CallsMixin, node: ast.Call, receiver_type: str
) -> str | None:
    if receiver_type != _STRING:
        return None
    literal = _split_literal(compiler, node)
    if literal is None:
        return None
    _emit_literal_split(compiler, node)
    return _STRING_ARRAY


def _split_literal(compiler: _CallsMixin, node: ast.Call) -> str | None:
    if node.keywords:
        raise compiler.error(node, "split keywords are unsupported")
    if len(node.args) == 0:
        raise compiler.error(node, "split needs a separator")
    if len(node.args) != 1:
        raise compiler.error(node, "split maxsplit is unsupported")
    argument = node.args[0]
    if isinstance(argument, ast.Constant) and argument.value is None:
        raise compiler.error(node, "split(None) is unsupported")
    literal = compiler._literal_str(argument)
    if literal == "":
        raise compiler.error(node, "empty separator")
    return literal


def _emit_literal_split(compiler: _CallsMixin, node: ast.Call) -> None:
    argument = node.args[0]
    if not isinstance(argument, ast.Constant):
        raise compiler.error(node, "split needs a separator")
    _ = compiler._constant(argument)
    quote = compiler._require_method(
        "java/util/regex/Pattern",
        "quote",
        (_STRING,),
        static=True,
        node=node,
    )
    _reject_newer_api(compiler, node, "quote", quote)
    compiler._invoke(quote, "quote")
    compiler._emit_int(-1)
    split = compiler._require_method(
        "java/lang/String",
        "split",
        (_STRING, "I"),
        static=False,
        node=node,
    )
    _reject_newer_api(compiler, node, "split", split)
    compiler._invoke(split, "split")


def _emit_str_join(compiler: _CallsMixin, node: ast.Call) -> None:
    kind = _join_kind(compiler, node)
    items = node.args[0]
    _ = compiler._expression(_listed(items) if kind == "collection" else items)
    if kind != "array":
        compiler._emit_to_array(_STRING)
    compiler._instruction(
        "invokestatic py2apk/str_join"
        "(Ljava/lang/String;[Ljava/lang/String;)Ljava/lang/String;"
    )


def _join_kind(compiler: _CallsMixin, node: ast.Call) -> str:
    if node.keywords:
        raise compiler.error(node, "join keywords are unsupported")
    if len(node.args) != 1:
        raise compiler.error(node, "join takes one positional argument")
    kind = compiler._string_sequence(compiler._type_of(node.args[0]))
    if kind is None:
        raise compiler.error(node, "join needs a list or tuple of str")
    return kind


def _type_string_call(compiler: _CallsMixin, node: ast.Call) -> str | None:
    found = compiler._str_method(node)
    if found is None:
        return None
    name, _receiver = found
    if name == "split":
        literal = _split_literal(compiler, node)
        if literal is None:
            return None
        return _STRING_ARRAY
    if name != "join":
        return None
    _ = _join_kind(compiler, node)
    return _STRING


def _lower_bytes_call(compiler: _CallsMixin, node: ast.Call) -> str:
    if not isinstance(node.func, ast.Attribute) or node.func.attr != "decode":
        attr = node.func.attr if isinstance(node.func, ast.Attribute) else ""
        raise compiler.error(node, f"unsupported bytes method {attr}")
    action = _bytes_decode_mode(compiler, node)
    _emit_bytes_decode(compiler, action)
    return _STRING


def _type_bytes_call(compiler: _CallsMixin, node: ast.Call) -> str | None:
    if not isinstance(node.func, ast.Attribute) or node.func.attr != "decode":
        return None
    _ = _bytes_decode_mode(compiler, node)
    return _STRING


_UTF8_ENCODINGS = frozenset({"utf-8", "utf8", "utf_8"})
_PRINT_STREAM = "java/io/PrintStream"
_PRINT_PRIMITIVES = frozenset({"I", "J", "F", "D", "Z"})
_SYSTEM_OUT = f"getstatic java/lang/System/out L{_PRINT_STREAM};"


def _bytes_decode_args(
    compiler: _CallsMixin, node: ast.Call
) -> tuple[ast.expr | None, ast.expr | None]:
    problem = _keyword_problem(node)
    if problem is not None:
        raise compiler.error(node, problem)
    if len(node.args) > 2:
        raise compiler.error(node, "bytes.decode takes at most 2 arguments")
    encoding_node: ast.expr | None = node.args[0] if len(node.args) >= 1 else None
    errors_node: ast.expr | None = node.args[1] if len(node.args) >= 2 else None
    for keyword in node.keywords:
        if keyword.arg == "encoding":
            if encoding_node is not None:
                raise compiler.error(
                    node, "keyword argument 'encoding' overlaps a positional argument"
                )
            encoding_node = keyword.value
            continue
        if keyword.arg == "errors":
            if errors_node is not None:
                raise compiler.error(
                    node, "keyword argument 'errors' overlaps a positional argument"
                )
            errors_node = keyword.value
            continue
        raise compiler.error(node, f"unknown keyword argument {keyword.arg!r}")
    return encoding_node, errors_node


def _bytes_decode_mode(compiler: _CallsMixin, node: ast.Call) -> str:
    encoding_node, errors_node = _bytes_decode_args(compiler, node)
    if encoding_node is not None:
        encoding = compiler._literal_str(encoding_node)
        if encoding is None or encoding.lower() not in _UTF8_ENCODINGS:
            raise compiler.error(
                encoding_node, "bytes.decode only supports 'utf-8'"
            )
    if errors_node is None:
        return "REPORT"
    errors = compiler._literal_str(errors_node)
    if errors == "strict":
        return "REPORT"
    if errors == "replace":
        return "REPLACE"
    raise compiler.error(
        errors_node, "bytes.decode errors must be 'strict' or 'replace'"
    )


_PRINT_KEYWORDS = frozenset({"sep", "end", "flush", "file"})
_FLOAT_BOXES = frozenset({"Ljava/lang/Float;", "Ljava/lang/Double;"})
_MATH_PREDICATES = {
    "isinf": "isinf",
    "isInfinite": "isinf",
    "isnan": "isnan",
    "isNaN": "isnan",
    "isfinite": "isfinite",
    "isFinite": "isfinite",
}
_WRAPPED_EXCEPTION_SKIP = frozenset({"py2apk/KeyError", "py2apk/LookupError"})


def _print_words(
    compiler: _CallsMixin, node: ast.Call
) -> dict[str, ast.expr]:
    """Validate and return ``print()`` keyword expressions."""
    words: dict[str, ast.expr] = {}
    for keyword in node.keywords:
        if keyword.arg not in _PRINT_KEYWORDS or keyword.arg in words:
            raise compiler.error(
                node, "print() accepts the keywords sep, end, flush, and file"
            )
        if keyword.arg in {"sep", "end"}:
            kind = compiler._type_of(keyword.value)
            if kind not in {_STRING, "null"}:
                raise compiler.error(
                    keyword.value, f"{keyword.arg} must be a str or None"
                )
        elif keyword.arg == "flush":
            _ = compiler._condition_type(keyword.value)
        elif compiler._type_of(keyword.value) != "null":
            raise compiler.error(
                keyword.value, "print() file argument only supports None"
            )
        if keyword.arg is not None:
            words[keyword.arg] = keyword.value
    return words


def _check_printed(
    compiler: _CallsMixin, node: ast.Call, types: tuple[str, ...]
) -> None:
    _ = _print_words(compiler, node)
    if any(kind in {"V", "lambda"} for kind in types):
        raise compiler.error(node, "unsupported builtin print")


def _print_value(compiler: _CallsMixin, node: ast.expr, method: str) -> None:
    """Print one value as Python writes it."""
    kind = compiler._type_of(node)
    compiler._instruction(_SYSTEM_OUT)
    if kind in _UNBOXED and kind not in {"Ljava/lang/Boolean;", *_FLOAT_BOXES}:
        compiler._name_none(compiler._expression(node))
        kind = "Ljava/lang/Object;"
    elif kind == _STRING or compiler._needs_text(kind):
        kind = compiler._expression(_TextOf(node))
    else:
        _ = compiler._expression(node)
        if kind not in _PRINT_PRIMITIVES:
            compiler._none_text(node, kind)
            kind = "Ljava/lang/Object;"
    compiler._instruction(f"invokevirtual {_PRINT_STREAM}/{method}({kind})V")


def _print_str_or_default(
    compiler: _CallsMixin, expr: ast.expr, default_literal: str
) -> None:
    """Print ``expr`` as ``str``, substituting ``default_literal`` for ``null``."""
    compiler._instruction(_SYSTEM_OUT)
    _ = compiler._expression(expr)
    if not isinstance(expr, ast.Constant | ast.JoinedStr):
        compiler._replace_null(f'ldc "{default_literal}"')
    compiler._instruction(f"invokevirtual {_PRINT_STREAM}/print({_STRING})V")


def _is_none_constant(node: ast.expr | None) -> bool:
    return isinstance(node, ast.Constant) and node.value is None


def _print_needs_hold(node: ast.Call) -> bool:
    items: list[ast.expr] = [*node.args, *(kw.value for kw in node.keywords)]
    last_impure = max(
        (
            index
            for index, expr in enumerate(items)
            if not isinstance(expr, (ast.Constant, ast.Name))
        ),
        default=-1,
    )
    any_impure_kw = any(
        not isinstance(kw.value, (ast.Constant, ast.Name)) for kw in node.keywords
    )
    return last_impure >= 1 or any_impure_kw


def _hold_print_keyword(
    compiler: _CallsMixin, keyword: ast.keyword, held_kw: dict[str, ast.expr]
) -> None:
    if keyword.arg is None:
        return
    val = keyword.value
    if keyword.arg == "file":
        if not isinstance(val, ast.Constant):
            _ = compiler._expression(val)
            compiler._instruction("pop")
        return
    if keyword.arg == "flush":
        if isinstance(val, ast.Constant):
            held_kw["flush"] = val
        else:
            _ = compiler._condition_as_bool(val)
            held_kw["flush"] = compiler._named_temp("Z", val)
        return
    if isinstance(val, ast.Constant):
        held_kw[keyword.arg] = val
        return
    if compiler._type_of(val) == "null":
        _ = compiler._expression(val)
        compiler._instruction("pop")
        held_kw[keyword.arg] = ast.copy_location(ast.Constant(None), val)
        return
    held_kw[keyword.arg] = compiler._hold_value(val)


def _prepare_print_operands(
    compiler: _CallsMixin, node: ast.Call
) -> tuple[list[ast.expr], dict[str, ast.expr]]:
    if not _print_needs_hold(node):
        return list(node.args), {
            kw.arg: kw.value for kw in node.keywords if kw.arg is not None
        }
    args_to_print: list[ast.expr] = [
        arg if isinstance(arg, ast.Constant) else compiler._hold_value(arg)
        for arg in node.args
    ]
    held_kw: dict[str, ast.expr] = {}
    for keyword in node.keywords:
        _hold_print_keyword(compiler, keyword, held_kw)
    return args_to_print, held_kw


def _emit_print_stream(
    compiler: _CallsMixin,
    args_to_print: list[ast.expr],
    sep_expr: ast.expr,
    end_expr: ast.expr | None,
    use_println: bool,
) -> None:
    if not args_to_print and use_println:
        compiler._instruction(_SYSTEM_OUT)
        compiler._instruction(f"invokevirtual {_PRINT_STREAM}/println()V")
        return
    last = len(args_to_print) - 1
    for index, argument in enumerate(args_to_print):
        ends = index == last and use_println
        _print_value(compiler, argument, "println" if ends else "print")
        if index < last:
            _print_str_or_default(compiler, sep_expr, " ")
    if not use_println and end_expr is not None:
        _print_str_or_default(compiler, end_expr, "\\n")


def _emit_print_flush(compiler: _CallsMixin, flush_expr: ast.expr | None) -> None:
    if flush_expr is None:
        return
    if isinstance(flush_expr, ast.Constant):
        if bool(flush_expr.value):
            compiler._instruction(_SYSTEM_OUT)
            compiler._instruction(f"invokevirtual {_PRINT_STREAM}/flush()V")
        return
    _ = compiler._condition_as_bool(flush_expr)
    skip = compiler._label("no_flush")
    compiler._instruction(f"ifeq {skip}")
    compiler._instruction(_SYSTEM_OUT)
    compiler._instruction(f"invokevirtual {_PRINT_STREAM}/flush()V")
    compiler._instruction(f"{skip}:", indented=False)


def _emit_print_call(compiler: _CallsMixin, node: ast.Call) -> None:
    args_to_print, held_kw = _prepare_print_operands(compiler, node)
    sep_expr = held_kw.get("sep")
    if sep_expr is None or _is_none_constant(sep_expr):
        sep_expr = ast.copy_location(ast.Constant(" "), node)
    end_expr = held_kw.get("end")
    use_println = end_expr is None or _is_none_constant(end_expr)
    _emit_print_stream(compiler, args_to_print, sep_expr, end_expr, use_println)
    _emit_print_flush(compiler, held_kw.get("flush"))


def _plan_math_predicate(
    compiler: _CallsMixin, node: ast.Call, name: str
) -> _BuiltinPlan:
    """Plan ``math.isinf``, ``math.isnan``, or ``math.isfinite``."""
    _guard_builtin_keywords(compiler, node)
    if node.keywords or _has_starred(node) or len(node.args) != 1:
        raise compiler.error(
            node, f"unknown method signature java/lang/Math.{name}"
        )
    raw = compiler._argument_type(node.args[0])
    actual = _unboxed(raw)
    if actual not in {"I", "J", "F", "D", "Z"}:
        raise compiler.error(
            node, f"unknown method signature java/lang/Math.{name}"
        )

    def emit() -> None:
        if actual == "Z":
            _ = compiler._expression(node.args[0])
            compiler._instruction("i2d")
        elif raw in _UNBOXED:
            _ = compiler._expression_as(_Number(node.args[0]), "D")
        else:
            _ = compiler._expression_as(node.args[0], "D")
        _emit_predicate_test(compiler, _MATH_PREDICATES[name])

    return _BuiltinPlan("Z", emit)


def _emit_predicate_test(compiler: _CallsMixin, kind: str) -> None:
    """Replace the ``double`` on the stack with the answer of a predicate."""
    if kind == "isnan":
        compiler._instruction("invokestatic java/lang/Double/isNaN(D)Z")
        return
    if kind == "isinf":
        compiler._instruction("invokestatic java/lang/Double/isInfinite(D)Z")
        return
    check_inf = compiler._label("finite_inf")
    is_true = compiler._label("finite_true")
    done = compiler._label("finite_done")
    compiler._instruction("dup2")
    compiler._instruction("invokestatic java/lang/Double/isNaN(D)Z")
    compiler._instruction(f"ifeq {check_inf}")
    compiler._instruction("pop2")
    compiler._instruction("iconst_0")
    compiler._instruction(f"goto {done}")
    compiler._instruction(f"{check_inf}:", indented=False)
    compiler._instruction("invokestatic java/lang/Double/isInfinite(D)Z")
    compiler._instruction(f"ifeq {is_true}")
    compiler._instruction("iconst_0")
    compiler._instruction(f"goto {done}")
    compiler._instruction(f"{is_true}:", indented=False)
    compiler._instruction("iconst_1")
    compiler._instruction(f"{done}:", indented=False)


def _math_builtin_types(name: str, types: tuple[str, ...]) -> tuple[str, ...] | None:
    """Return the ``Math`` parameters for ``abs``, ``min``, or ``max``.

    ``min`` and ``max`` widen two different numbers to the wider type.
    """
    if not all(item in {"I", "J", "F", "D"} for item in types):
        return None
    if name == "abs" and len(types) == 1:
        return types
    if name not in {"min", "max"} or len(types) != 2:
        return None
    wider = _wider_number(types[0], types[1])
    return None if wider is None else (wider, wider)


def _plan_math_builtin(
    compiler: _CallsMixin, node: ast.Call, name: str, types: tuple[str, ...]
) -> _BuiltinPlan:
    parameters = _math_builtin_types(name, types)
    if parameters is None:
        raise compiler.error(node, f"unsupported builtin {name}")
    owner = "java/lang/Math"
    found = compiler._require_method(owner, name, parameters, static=True, node=node)
    return _BuiltinPlan(
        found.result, lambda: compiler._static_invoke(node, owner, name, parameters)
    )


def _plan_parse_builtin(
    compiler: _CallsMixin, node: ast.Call, name: str, types: tuple[str, ...]
) -> _BuiltinPlan:
    """Plan ``int(x)``, ``int(text, base)``, ``float(x)``, or ``double(x)``."""
    result = _PARSE_METHODS[name][2]
    if name == "int" and types == (_STRING, "I"):
        return _BuiltinPlan(result, lambda: compiler._emit_int_base(node))
    if len(types) != 1:
        raise compiler.error(node, f"{name}() accepts one argument")
    actual = types[0]
    if actual == _STRING:
        return _BuiltinPlan(result, lambda: compiler._emit_parse(node, name))
    untyped = actual == _OBJECT and result in _UNTYPED_CASTS
    if not untyped and (actual, result) not in _NUMERIC_CASTS:
        raise compiler.error(node, f"{name}() does not accept {actual}")
    return _BuiltinPlan(result, lambda: compiler._numeric_cast(node, actual, result))


def _emit_slice_arg(compiler: _CallsMixin, arg: ast.expr | None) -> None:
    if arg is None or _is_none(arg):
        compiler._instruction("aconst_null")
        return
    actual = compiler._expression(arg)
    if actual in {"null", _SLICE_BOXED_INT}:
        return
    if actual in {"I", "Z"}:
        compiler._instruction(
            "invokestatic java/lang/Integer/valueOf(I)Ljava/lang/Integer;"
        )
        return
    raise compiler.error(arg, "slice bound must be int or None")


def _emit_slice_call(compiler: _CallsMixin, node: ast.Call) -> None:
    count = len(node.args)
    if count == 1:
        parts: tuple[ast.expr | None, ast.expr | None, ast.expr | None] = (
            None,
            node.args[0],
            None,
        )
    elif count == 2:
        parts = (node.args[0], node.args[1], None)
    else:
        parts = (node.args[0], node.args[1], node.args[2])
    compiler._instruction(f"new {_SLICE_OWNER}")
    compiler._instruction("dup")
    for part in parts:
        _emit_slice_arg(compiler, part)
    compiler._instruction(
        f"invokespecial {_SLICE_OWNER}/<init>"
        f"({_SLICE_BOXED_INT}{_SLICE_BOXED_INT}{_SLICE_BOXED_INT})V"
    )


def _plan_slice_builtin(
    compiler: _CallsMixin, node: ast.Call, types: tuple[str, ...]
) -> _BuiltinPlan:
    if not 1 <= len(types) <= 3:
        raise compiler.error(node, "slice() takes 1 to 3 arguments")
    if not all(kind in _SLICE_ARG_TYPES for kind in types):
        raise compiler.error(node, "slice bound must be int or None")
    return _BuiltinPlan(_SLICE_DESCRIPTOR, lambda: _emit_slice_call(compiler, node))


def _plan_builtin_op(
    compiler: _CallsMixin, node: ast.Call, name: str, types: tuple[str, ...]
) -> _BuiltinPlan:
    imported = compiler.imported_functions.get(name)
    if imported is not None and imported[0] == "java/lang/Math":
        raise compiler.error(
            node, f"unknown method signature java/lang/Math.{imported[1]}"
        )
    if name == "print":
        _check_printed(compiler, node, types)
        return _BuiltinPlan("V", lambda: _emit_print_call(compiler, node))
    if name == "chr" and types == ("I",):
        return _BuiltinPlan(BUILTIN_RESULTS[name], lambda: compiler._emit_chr(node))
    if name == "slice":
        return _plan_slice_builtin(compiler, node, types)
    if name == "range" and 1 <= len(types) <= 3 and set(types) == {"I"}:
        compiler.generator_elements["py2apk$gen$1"] = "I"
        return _BuiltinPlan("Lpy2apk$gen$1;", lambda: compiler._emit_range(node))
    if name == "len" and len(types) == 1:
        if not compiler._len_accepted(types[0]):
            raise compiler.error(node, f"len() does not accept {types[0]}")
        return _BuiltinPlan(
            BUILTIN_RESULTS[name],
            lambda: compiler._emit_len(node, compiler._expression(node.args[0])),
        )
    return _plan_math_builtin(compiler, node, name, types)


def _emit_bytes_decode(compiler: _CallsMixin, action: str) -> None:
    coding_action = (
        f"java/nio/charset/CodingErrorAction/{action} "
        "Ljava/nio/charset/CodingErrorAction;"
    )
    compiler._instruction(
        "invokestatic java/nio/ByteBuffer/wrap([B)Ljava/nio/ByteBuffer;"
    )
    compiler._instruction('ldc "UTF-8"')
    compiler._instruction(
        "invokestatic java/nio/charset/Charset/forName"
        "(Ljava/lang/String;)Ljava/nio/charset/Charset;"
    )
    compiler._instruction(
        "invokevirtual java/nio/charset/Charset/newDecoder"
        "()Ljava/nio/charset/CharsetDecoder;"
    )
    compiler._instruction(f"getstatic {coding_action}")
    compiler._instruction(
        "invokevirtual java/nio/charset/CharsetDecoder/onMalformedInput"
        "(Ljava/nio/charset/CodingErrorAction;)Ljava/nio/charset/CharsetDecoder;"
    )
    compiler._instruction(f"getstatic {coding_action}")
    compiler._instruction(
        "invokevirtual java/nio/charset/CharsetDecoder/onUnmappableCharacter"
        "(Ljava/nio/charset/CodingErrorAction;)Ljava/nio/charset/CharsetDecoder;"
    )
    compiler._instruction("swap")
    compiler._instruction(
        "invokevirtual java/nio/charset/CharsetDecoder/decode"
        "(Ljava/nio/ByteBuffer;)Ljava/nio/CharBuffer;"
    )
    compiler._instruction(
        "invokevirtual java/nio/CharBuffer/toString()Ljava/lang/String;"
    )


def _str_join_signature(
    compiler: _CallsMixin, node: ast.Call, arguments: tuple[str, ...]
) -> _MethodSignature | None:
    if not isinstance(node.func, ast.Attribute) or node.func.attr != "join":
        return None
    if node.keywords or len(node.args) != 1:
        return None
    value = node.func.value
    if isinstance(value, ast.Name) and value.id not in compiler.locals:
        if compiler._preview_type(value) != _STRING:
            return None
    else:
        found = compiler._str_method(node)
        if found is None or found[0] != "join":
            return None
    kind = _signature_parts_kind(compiler, node.args[0], arguments)
    if kind is None:
        return None
    return _MethodSignature((_STRING_ARRAY,), _STRING)


def _signature_parts_kind(
    compiler: _CallsMixin, node: ast.expr, arguments: tuple[str, ...]
) -> str | None:
    if len(arguments) == 1:
        kind = compiler._string_sequence(arguments[0])
        if kind is not None:
            return kind
    preview = compiler._preview_type(node)
    if preview is not None:
        kind = compiler._string_sequence(preview)
        if kind is not None:
            return kind
    if isinstance(node, ast.Name) and node.id not in compiler.locals:
        return None
    return compiler._string_sequence(compiler._type_of(node))


class _CallsMixin(_CompilerBase):
    EXPR_HANDLERS: ClassVar[dict[type[Any], str]] = {
        ast.Attribute: "_attribute",
        ast.Call: "_call",
    }
    TYPE_HANDLERS: ClassVar[dict[type[Any], str]] = {
        ast.Attribute: "_type_of_attribute",
        ast.Call: "_type_call",
        ast.Constant: "_type_constant",
    }

    def _type_constant(self, node: ast.Constant) -> str:
        constant = self._type_of_constant(node)
        if constant is None:
            raise self.error(node, f"unsupported expression {type(node).__name__}")
        return constant

    def _type_call(self, node: ast.Call) -> str:
        call = self._type_of_call(node)
        if call is None:
            raise self.error(node, f"unsupported expression {type(node).__name__}")
        return call

    def _builtin_call(self, node: ast.Call) -> str:
        return self._dispatch_builtin(node, emit=True)

    def _plan_builtin(self, node: ast.Call) -> _BuiltinPlan:
        """Decide what the call of a name means. This writes no code."""
        if not isinstance(node.func, ast.Name):
            raise self.error(node, "call target must be a known constructor or method")
        name = node.func.id
        if name == "anext":
            result = self._type_anext_call(node)
            return _BuiltinPlan(result, lambda: self._emit_anext_call(node))
        problem = _keyword_problem(node, allow_unpack=True)
        if problem is not None:
            raise self.error(node, problem)
        if name == "cast":
            _guard_builtin_keywords(self, node)
            result = self._cast_descriptor(node)
            return _BuiltinPlan(result, lambda: self._emit_cast(node))
        owner, method = self.imported_functions.get(name, ("", ""))
        if owner in {"math", "java/lang/Math"} and method in _MATH_PREDICATES:
            return _plan_math_predicate(self, node, method)
        types = self._argument_types(node)
        bound = self._static_binding(name, types, node)
        if bound is not None:
            return self._plan_bound_call(node, *bound)
        _guard_builtin_keywords(self, node)
        if name in _PARSE_METHODS and not self._is_shadowed(name):
            return _plan_parse_builtin(self, node, name, types)
        if node.keywords and name != "print":
            raise self.error(node, "keyword arguments are unsupported")
        if _has_starred(node) and name != "print":
            raise self.error(node, "starred arguments are unsupported for this call")
        return _plan_builtin_op(self, node, name, types)

    def _plan_bound_call(
        self, node: ast.Call, owner: str, method: str, signature: _MethodSignature
    ) -> _BuiltinPlan:
        """Plan a call of a function that the program defines or imports."""

        def emit() -> None:
            _emit_call_arguments(self, node, signature)
            self._instruction(f"invokestatic {owner}/{method}{signature.descriptor}")

        return _BuiltinPlan(signature.result, emit)

    def _emit_chr(self, node: ast.Call) -> None:
        _ = self._expression(node.args[0])
        self._instruction("invokestatic py2apk/chr(I)Ljava/lang/String;")

    def _emit_int_base(self, node: ast.Call) -> None:
        for argument in node.args:
            _ = self._expression(argument)
        self._instruction(f"invokestatic py2apk/int_base({_STRING}I)I")

    def _emit_parse(self, node: ast.Call, name: str) -> None:
        """Write the code that changes a ``str`` to a number."""
        owner, method, result = _PARSE_METHODS[name]
        _ = self._expression(node.args[0])
        if name in {"float", "double"}:
            self._instruction("invokestatic py2apk/parse_float(Ljava/lang/String;)D")
            if result == "F":
                self._instruction("d2f")
            return
        # Java does not skip the spaces around an ``int``.
        self._instruction("invokevirtual java/lang/String/trim()" + _STRING)
        self._instruction(f"invokestatic {owner}/{method}({_STRING}){result}")

    def _static_binding(
        self,
        name: str,
        types: tuple[str, ...],
        call: ast.Call | None = None,
    ) -> tuple[str, str, _MethodSignature] | None:
        if name in self.methods and self.methods[name].opcode == "invokestatic":
            signature = self._find_method(
                self.class_internal, name, types, static=True, call=call
            )
            if signature is not None:
                return self.class_internal, name, signature
        bound = self._module_static_binding(name, types, call)
        if bound is not None:
            return bound
        imported = self.imported_functions.get(name)
        if imported is None:
            return None
        owner, method = imported
        if owner == "java/lang/Math":
            signature = self._math_signature(
                owner,
                method,
                types,
                call,
                name in self.math_force_double,
            )
            if signature is None:
                return None
            return owner, method, signature
        signature = self._find_method(owner, method, types, static=True, call=call)
        if signature is None:
            return None
        return owner, method, signature

    def _module_static_binding(
        self,
        name: str,
        types: tuple[str, ...],
        call: ast.Call | None,
    ) -> tuple[str, str, _MethodSignature] | None:
        if "/" not in self.class_internal:
            return None
        module_owner = self.class_internal.rsplit("/", 1)[0]
        module_type = self.project.get(module_owner)
        if module_type is None or name not in module_type.methods:
            return None
        if module_type.methods[name].opcode != "invokestatic":
            return None
        signature = self._find_method(
            module_owner, name, types, static=True, call=call
        )
        if signature is None:
            return None
        return module_owner, name, signature

    def _math_signature(
        self,
        owner: str,
        java_name: str,
        types: tuple[str, ...],
        call: ast.Call | None,
        force_double: bool,
    ) -> _MethodSignature | None:
        if owner != "java/lang/Math":
            return None
        if not force_double:
            found = self._find_method(owner, java_name, types, static=True, call=call)
            if found is not None:
                return found
        widened = tuple("D" if item in {"I", "J", "F"} else item for item in types)
        if not force_double and widened == types:
            return None
        return self._find_method(owner, java_name, widened, static=True, call=call)

    def _math_call_signature(
        self, node: ast.Call, owner: str
    ) -> tuple[str, _MethodSignature]:
        func = node.func
        if not isinstance(func, ast.Attribute):
            raise self.error(node, "unknown method signature java/lang/Math")
        java_name = _java_method_name(owner, func.attr)
        row = math_method(func.attr)
        if row is None:
            raise self.error(
                node, f"unknown method signature java/lang/Math.{func.attr}"
            )
        signature = self._math_signature(
            owner,
            java_name,
            tuple(map(_unboxed, self._argument_types(node))),
            node,
            row[2],
        )
        if signature is None:
            raise self.error(
                node, f"unknown method signature java/lang/Math.{java_name}"
            )
        return java_name, signature

    def _emit_char_string(self) -> None:
        code = self._hold_temp("I")
        self._instruction("new java/lang/String")
        self._instruction("dup")
        self._instruction("iconst_1")
        self._instruction("newarray char")
        self._instruction("dup")
        self._instruction("iconst_0")
        self._load_local(code)
        self._instruction("i2c")
        self._instruction("castore")
        self._instruction("invokespecial java/lang/String/<init>([C)V")

    def _builtin_result(self, node: ast.Call) -> str:
        return self._dispatch_builtin(node, emit=False)

    def _dispatch_builtin(self, node: ast.Call, *, emit: bool) -> str:
        node = self._iterated_arguments(node)
        found = _dispatch_named_call(self, node, emit=emit)
        if found is not None:
            return found
        made = self._python_builtin(node, emit=emit)
        if made is not None:
            return made
        higher = self._dispatch_higher_order(node, emit=emit)
        if higher is not None:
            return higher
        plan = self._plan_builtin(self._number_call(node))
        if emit:
            _ = plan.emit()
        return plan.result

    def _number_call(self, node: ast.Call) -> ast.Call:
        """Return the call with a number for each ``int | None`` argument."""
        name = node.func.id if isinstance(node.func, ast.Name) else ""
        if name not in _NUMBER_CALLS:
            return node
        boxed = [
            not isinstance(item, ast.Lambda | ast.Starred)
            and self._argument_type(item) in _UNBOXED
            for item in node.args
        ]
        if not any(boxed):
            return node
        arguments = [
            _Number(item) if wrap else item
            for item, wrap in zip(node.args, boxed, strict=True)
        ]
        return ast.copy_location(ast.Call(node.func, arguments, node.keywords), node)

    def _numeric_cast(self, node: ast.Call, actual: str, target: str) -> str:
        if actual == _OBJECT and target in _UNTYPED_CASTS:
            _ = self._expression(node.args[0])
            for instruction in _UNTYPED_CASTS[target]:
                self._instruction(instruction)
            return target
        if target == "I" and actual in {"F", "D"}:
            _ = self._expression(node.args[0])
            if actual == "F":
                self._instruction("f2d")
            self._instruction("invokestatic py2apk/double_to_int(D)I")
            return "I"
        opcode = _NUMERIC_CASTS[actual, target]
        if _wider_number(actual, target) == target:
            return self._expression_as(node.args[0], target)
        _ = self._expression(node.args[0])
        if opcode:
            self._instruction(opcode)
        return target

    def _value_field(self, node: ast.Attribute) -> tuple[str, str] | None:
        """Return the class and the type of a field on a value.

        Return ``None`` when ``node`` is not a field of a project object. Then
        it can be a static field, such as ``View.GONE``.
        """
        value = node.value
        named = isinstance(value, ast.Name)
        if (
            named
            and value.id not in self.locals
            and value.id not in self.imported_constants
        ):
            return None
        if not named and self._is_type_reference(value):
            return None
        descriptor = _jvm_descriptor(self._type_of(value))
        if descriptor == _SLICE_DESCRIPTOR and node.attr in _SLICE_FIELDS:
            return _SLICE_OWNER, _SLICE_BOXED_INT
        owner = self._owner_of(descriptor)
        field_type = self._instance_field(owner, node.attr, node) if owner else None
        if field_type is not None:
            return owner, field_type
        if owner and self._class_constant(owner, node.attr) is not None:
            return None
        raise self.error(node, f"unknown field {node.attr!r} of {descriptor}")

    def _property(self, node: ast.Attribute) -> _MethodSignature | None:
        """Return the method of a ``@property`` that ``node`` reads."""
        value = node.value
        if (
            isinstance(value, ast.Name)
            and value.id not in self.locals
            and value.id not in self.imported_constants
        ):
            return None
        if not isinstance(value, ast.Name) and self._is_type_reference(value):
            return None
        seen: set[str] = set()
        owner = self._owner_of(self._type_of(value))
        while owner and owner not in seen:
            seen.add(owner)
            local = self.project.get(owner)
            if local is None:
                return None
            if node.attr in local.properties:
                return self._find_method(owner, node.attr, (), static=False)
            owner = local.base or ""
        return None

    def _instance_static(self, node: ast.Call) -> ast.Call | None:
        """Return ``Cls.name(...)`` for ``obj.name(...)`` of a ``@staticmethod``."""
        func = node.func
        if not isinstance(func, ast.Attribute) or not isinstance(func.value, ast.Name):
            return None
        local = self.locals.get(func.value.id)
        owner = self._owner_of(local[1]) if local is not None else ""
        seen: set[str] = set()
        while owner and owner not in seen:
            seen.add(owner)
            held = self.project.get(owner)
            if held is None:
                return None
            method = held.methods.get(func.attr)
            if method is not None and method.opcode == "invokestatic":
                name = f"$class${owner}"
                self.imports[name] = owner
                place = ast.Attribute(ast.Name(name, ast.Load()), func.attr, ast.Load())
                made = ast.Call(place, node.args, node.keywords)
                return ast.fix_missing_locations(ast.copy_location(made, node))
            owner = held.base or ""
        return None

    def _constant_owner(self, node: ast.Attribute) -> tuple[str, str] | None:
        """Return the class and the type of a project constant like ``A.LIMIT``."""
        value = node.value
        local = isinstance(value, ast.Name) and value.id in self.locals
        if local or not self._is_type_reference(value):
            return self._class_constant(self._owner_of(self._type_of(value)), node.attr)
        return self._class_constant(self._resolve_type_name(value), node.attr)

    def _attribute(self, node: ast.Attribute) -> str:
        getter = self._property(node)
        if getter is not None:
            _ = self._expression(node.value)
            self._invoke(getter, node.attr)
            return getter.result
        if isinstance(node.value, ast.Name) and node.value.id == "self":
            field_type = self._instance_field(self.class_internal, node.attr, node)
            if field_type is not None:
                self._load_self()
                self._instruction(
                    f"getfield {self.class_internal}/{node.attr} {field_type}"
                )
                return field_type
            if node.attr in self.methods:
                raise self.error(
                    node, "pass the method as a listener argument, or call it"
                )
            constant = self._class_constant(self.class_internal, node.attr)
            if constant is None:
                raise self.error(node, f"unknown field {node.attr!r}")
            self._instruction(f"getstatic {constant[0]}/{node.attr} {constant[1]}")
            return constant[1]
        held = self._value_field(node)
        if held is not None:
            _ = self._expression(node.value)
            self._instruction(f"getfield {held[0]}/{node.attr} {held[1]}")
            return held[1]

        constant = self._constant_owner(node)
        if constant is not None:
            return self._load_static_field(constant[0], node.attr, constant[1])
        owner = self._resolve_type_name(node.value)
        found = self.catalog.field(owner, node.attr)
        if found is None or not found[1]:
            raise self.error(node, f"unknown static field {owner}.{node.attr}")
        _reject_newer_member(self, node, owner, node.attr, node.attr)
        self._instruction(f"getstatic {owner}/{node.attr} {found[0]}")
        return found[0]

    def _call(self, node: ast.Call) -> str:
        lowered = self._lower_early(node, emit=True)
        if isinstance(lowered, str):
            return lowered
        return self._emit_planned_call(self._plan_call(lowered))

    def _lower_early(self, node: ast.Call, *, emit: bool) -> str | ast.Call:
        """Lower the calls that need no plan, such as a container method.

        Return the result type, or the call that ``_plan_call`` must plan.
        """
        if not _has_vararg_target(self, node):
            node = self._spread(node, emit=emit)
        if emit and self._names_imported(node.func, _SUPPRESS):
            _reject_unsupported_keywords(self, node)
            raise self.error(node, "suppress is only supported in with")
        if self._names_imported(node.func, _JSON_DUMPS):
            if emit:
                return self._emit_json_dumps(node)
            _ = self._json_dumps_plan(node)
            return _STRING
        if not isinstance(node.func, ast.Attribute):
            return node
        node = self._typed_call(node)
        called = _dispatch_named_call(self, node, emit=emit)
        if called is not None:
            return called
        sliced = self._slice_or_delitem_call(node, emit=emit)
        if sliced is not None:
            return sliced
        made = self._container_call(node, emit=emit)
        if made is not None:
            return made
        return self._instance_static(node) or node

    def _slice_or_delitem_call(self, node: ast.Call, *, emit: bool) -> str | None:
        func = node.func
        if not isinstance(func, ast.Attribute) or _is_empty_container(func.value):
            return None
        if self._is_type_reference(func.value):
            return None
        if func.attr == "indices" and self._type_of(func.value) == _SLICE_DESCRIPTOR:
            return self._slice_indices_call(node, func.value, emit=emit)
        if func.attr == "pop" and len(node.args) == 1 and not node.keywords:
            return self._pop_slice_or_delitem(node, func.value, emit=emit)
        return None

    def _slice_indices_call(
        self, node: ast.Call, receiver: ast.expr, *, emit: bool
    ) -> str:
        if node.keywords or len(node.args) != 1:
            raise self.error(node, "slice.indices() takes 1 int argument")
        if self._type_of(node.args[0]) not in {"I", "Z"}:
            raise self.error(node.args[0], "slice.indices() argument must be int")
        if emit:
            _ = self._expression(receiver)
            _ = self._expression(node.args[0])
            self._instruction(f"invokevirtual {_SLICE_OWNER}/indices(I)[I")
        return _tuple_of("I")

    def _pop_slice_or_delitem(
        self, node: ast.Call, receiver_expr: ast.expr, *, emit: bool
    ) -> str | None:
        receiver = self._type_of(receiver_expr)
        if (
            _list_element(receiver) is not None
            and self._type_of(node.args[0]) == _SLICE_DESCRIPTOR
        ):
            if emit:
                _ = self._expression(receiver_expr)
                self._emit_runtime_slice_args(node.args[0])
                self._instruction(
                    "invokestatic py2apk/list_slice_delete_step"
                    "(Ljava/util/ArrayList;IIIII)V"
                )
            return "V"
        if not receiver.startswith("L") or receiver in _CONTAINER_OWNERS:
            return None
        if (
            self._find_method(
                _internal_name(receiver),
                "pop",
                self._argument_types(node),
                static=False,
                call=node,
            )
            is not None
        ):
            return None
        dunder = self._dunder_call(receiver_expr, "__delitem__", [node.args[0]])
        if dunder is None:
            return None
        return self._expression(dunder) if emit else self._type_of(dunder)

    def _plan_call(self, node: ast.Call) -> _CallPlan:
        """Decide the form of a call. This writes no code."""
        func = node.func
        if isinstance(func, ast.Attribute) and self._is_type_reference(func.value):
            return self._plan_static_call(node, func)
        if self._is_type_reference(func):
            return _CallPlan("constructor", node, self._resolve_type_name(func))
        if not isinstance(func, ast.Attribute):
            return _CallPlan("builtin", node)
        if not self._is_super_call(func.value):
            return _CallPlan("instance", node)
        if func.attr == "__init__":
            return _CallPlan("super_init", node, self.super_internal, func.attr)
        signature = self._super_signature(node, func.attr)
        return _CallPlan("super", node, self.super_internal, func.attr, signature)

    def _plan_static_call(self, node: ast.Call, func: ast.Attribute) -> _CallPlan:
        owner = self._resolve_type_name(func.value)
        if owner == "java/lang/Math":
            if func.attr in _MATH_PREDICATES:
                return _CallPlan("predicate", node, owner, func.attr)
            java_name, signature = self._math_call_signature(node, owner)
            return _CallPlan("static", node, owner, java_name, signature)
        found = self._find_method(
            owner, func.attr, self._argument_types(node), static=True, call=node
        )
        if found is None:
            return _CallPlan("nested", node, owner, func.attr)
        return _CallPlan("static", node, owner, func.attr, found)

    def _super_signature(self, node: ast.Call, name: str) -> _MethodSignature:
        signature = self._find_method(
            self.super_internal,
            name,
            self._argument_types(node),
            static=False,
            call=node,
        )
        if signature is None:
            raise self.error(node, f"unknown super call {self.super_internal}.{name}")
        return signature

    def _instance_method(
        self, node: ast.Call, owner: str, attr: str
    ) -> tuple[str, _MethodSignature] | None:
        """Return the Java name and the signature of ``attr`` in ``owner``."""
        name = _java_method_name(owner, attr)
        arguments = self._argument_types(node)
        signature = self._find_method(owner, name, arguments, static=False, call=node)
        if signature is None:
            if name in _ASYNC_PROTOCOLS:
                raise self._async_protocol_failure(node, owner, name, arguments)
            return None
        if name in _ASYNC_PROTOCOLS:
            self._check_async_protocol(node, name, signature)
        return name, signature

    def _planned_result(self, plan: _CallPlan) -> str | None:
        """Return the type of a planned call, or None if it has no type."""
        node = plan.node
        if plan.signature is not None:
            return plan.signature.result
        if plan.form == "constructor":
            return _descriptor(plan.owner)
        if plan.form == "nested":
            return _descriptor(self._resolve_type_name(node.func))
        if plan.form == "predicate":
            return _plan_math_predicate(self, node, plan.name).result
        if plan.form == "super_init":
            return self._super_signature(node, plan.name).result
        if isinstance(node.func, ast.Attribute):
            return self._type_of_attribute_call(node, node.func)
        # Only a name can be a builtin. ``_builtin_call`` rejects the others.
        return self._builtin_result(node) if isinstance(node.func, ast.Name) else None

    def _emit_planned_call(self, plan: _CallPlan) -> str:
        node = plan.node
        if plan.form == "constructor":
            return self._emit_constructor(plan.owner, node)
        if plan.form == "nested":
            self._reject_static_mismatch(node, plan.owner, plan.name)
            return self._emit_constructor(self._resolve_type_name(node.func), node)
        if plan.form == "predicate":
            predicate = _plan_math_predicate(self, node, plan.name)
            _ = predicate.emit()
            return predicate.result
        if plan.form == "super_init":
            return _lower_super_init(self, node)
        if plan.signature is not None:
            return self._emit_found_call(plan, plan.signature)
        if isinstance(node.func, ast.Attribute):
            return self._emit_instance_call(node, node.func)
        return self._builtin_call(node)

    def _emit_found_call(self, plan: _CallPlan, signature: _MethodSignature) -> str:
        if plan.form == "super":
            return _lower_super_call(self, plan.node, plan.name, signature)
        _emit_call_arguments(self, plan.node, signature)
        self._instruction(
            f"invokestatic {signature.owner}/{plan.name}{signature.descriptor}"
        )
        return signature.result

    def _emit_instance_call(self, node: ast.Call, func: ast.Attribute) -> str:
        # The receiver can bind a name that the arguments read, so its code
        # comes before the search for the method.
        receiver_type = self._expression(func.value)
        if receiver_type == "[B":
            return _lower_bytes_call(self, node)
        if self._sequence_element(receiver_type) is not None:
            raise self.error(node, f"a list has no {func.attr}() with this call")
        if not receiver_type.startswith("L"):
            raise self.error(
                node, f"method receiver must be an object, got {receiver_type}"
            )
        lowered = _lower_string_call(self, node, receiver_type)
        if lowered is not None:
            return lowered
        return self._emit_method_call(node, receiver_type, func.attr)

    def _emit_method_call(
        self, node: ast.Call, receiver_type: str, attr: str
    ) -> str:
        owner = _internal_name(receiver_type)
        control = _emit_generator_control(self, node, owner, attr)
        if control is not None:
            return control
        found = self._instance_method(node, owner, attr)
        if found is None:
            method_name = _java_method_name(owner, attr)
            types = _all_types(self, node)
            raise self.error(
                node, self._unknown_method(owner, method_name, types, static=False)
            )
        method_name, signature = found
        _emit_call_arguments(self, node, signature)
        declaring = signature.owner or owner
        instruction = (
            f"{signature.opcode} {declaring}/{method_name}{signature.descriptor}"
        )
        if signature.opcode == "invokeinterface":
            instruction += f" {len(signature.parameters) + 1}"
        self._instruction(instruction)
        if method_name == "next":
            if owner == "java/util/Iterator":
                items = _items_of(receiver_type)
                return self._restore_yield_type(items[0] if items else _OBJECT)
            if owner in self.generator_elements:
                return self._restore_yield_type(self.generator_elements[owner])
        return signature.result

    def _emit_direct_async_call(
        self, node: ast.Call, element: str
    ) -> Literal["promise", "result"] | None:
        func = node.func
        if isinstance(func, ast.Name):
            return self._emit_direct_named_async(node, func, element)
        if not isinstance(func, ast.Attribute):
            return None
        if self._is_super_call(func.value):
            return self._emit_direct_super_async(node, func.attr)
        return self._emit_direct_attr_async(node, func)

    def _emit_direct_named_async(
        self, node: ast.Call, func: ast.Name, element: str
    ) -> Literal["promise", "result"] | None:
        if func.id in self.locals or self._is_type_reference(func):
            return None
        binding = self._named_call_owner(func)
        if binding is None or not self._is_async_def(*binding):
            return None
        if not _has_vararg_target(self, node):
            node = self._spread(node, emit=True)
        bound = self._static_binding(func.id, self._argument_types(node), node)
        if bound is None:
            return None
        owner, method, signature = bound
        _emit_call_arguments(self, node, signature)
        params = "".join(_jvm_descriptor(p) for p in signature.parameters)
        if self._is_plain_async(owner, method):
            self._instruction(
                f"invokestatic {owner}/{method}$plain({params})"
                f"{_jvm_descriptor(element)}"
            )
            return "result"
        self._instruction(
            f"invokestatic {owner}/{method}$enter({params})Lpy2apk/Promise;"
        )
        return "promise"

    def _emit_direct_super_async(
        self, node: ast.Call, attr: str
    ) -> Literal["promise"] | None:
        if not self._is_async_def(self.super_internal, attr):
            return None
        if not _has_vararg_target(self, node):
            node = self._spread(node, emit=True)
        signature = self._find_method(
            self.super_internal,
            attr,
            self._argument_types(node),
            static=False,
            call=node,
        )
        if signature is None:
            raise self.error(
                node, f"unknown super call {self.super_internal}.{attr}"
            )
        enter_sig = _MethodSignature(
            signature.parameters,
            "Lpy2apk/Promise;",
            signature.opcode,
            signature.owner,
        )
        if self.lambda_body:
            self._load_local("self")
            _emit_call_arguments(self, node, signature)
            bridge = _super_bridge(self, f"{attr}$enter", enter_sig)
            self._instruction(
                f"invokevirtual {self.class_internal}/{bridge}{enter_sig.descriptor}"
            )
            return "promise"
        self._instruction("aload_0")
        _emit_call_arguments(self, node, signature)
        self._instruction(
            f"invokespecial {signature.owner or self.super_internal}/{attr}$enter{enter_sig.descriptor}"
        )
        return "promise"

    def _emit_direct_attr_async(
        self, node: ast.Call, func: ast.Attribute
    ) -> Literal["promise"] | None:
        rebound = self._instance_static(node)
        if rebound is not None:
            node = rebound
            if not isinstance(node.func, ast.Attribute):
                return None
            func = node.func
        if self._is_type_reference(func.value):
            return self._emit_direct_static_async(node, func)
        receiver_desc = self._type_of(func.value)
        if not receiver_desc.startswith("L"):
            return None
        owner = _internal_name(receiver_desc)
        if not self._is_async_def(owner, func.attr):
            return None
        if not _has_vararg_target(self, node):
            node = self._spread(node, emit=True)
        receiver_type = self._expression(func.value)
        owner = _internal_name(receiver_type)
        arguments = self._argument_types(node)
        signature = self._find_method(
            owner, func.attr, arguments, static=False, call=node
        )
        if signature is None:
            types = _all_types(self, node)
            raise self.error(
                node, self._unknown_method(owner, func.attr, types, static=False)
            )
        _emit_call_arguments(self, node, signature)
        declaring = signature.owner or owner
        params = "".join(_jvm_descriptor(p) for p in signature.parameters)
        self._instruction(
            f"invokevirtual {declaring}/{func.attr}$enter({params})Lpy2apk/Promise;"
        )
        return "promise"

    def _emit_direct_static_async(
        self, node: ast.Call, func: ast.Attribute
    ) -> Literal["promise"] | None:
        owner = self._resolve_type_name(func.value)
        if not self._is_async_def(owner, func.attr):
            return None
        if not _has_vararg_target(self, node):
            node = self._spread(node, emit=True)
        signature = self._find_method(
            owner,
            func.attr,
            self._argument_types(node),
            static=True,
            call=node,
        )
        if signature is None:
            return None
        _emit_call_arguments(self, node, signature)
        params = "".join(_jvm_descriptor(p) for p in signature.parameters)
        self._instruction(
            f"invokestatic {signature.owner or owner}/{func.attr}$enter({params})Lpy2apk/Promise;"
        )
        return "promise"

    def _emit_constructor(self, owner: str, node: ast.Call) -> str:
        if owner == _NULLCONTEXT and not node.args and not node.keywords:
            self._instruction(f"new {owner}")
            self._instruction("dup")
            self._instruction("aconst_null")
            self._instruction(f"invokespecial {owner}/<init>(Ljava/lang/Object;)V")
            return _descriptor(owner)
        call_node = node
        if (
            owner in BUILTIN_CLASSES.values()
            and owner not in _WRAPPED_EXCEPTION_SKIP
            and len(node.args) == 1
            and not node.keywords
            and not _has_starred(node)
            and self._type_of(node.args[0]) != _STRING
        ):
            wrapped = ast.copy_location(
                ast.Call(node.func, [_TextOf(node.args[0])], []), node
            )
            if _direct_constructor(self, owner, wrapped) is not None:
                call_node = wrapped
        signature = _bound_constructor(self, owner, call_node)
        parameters = signature.parameters
        self._instruction(f"new {owner}")
        self._instruction("dup")
        _emit_call_arguments(self, call_node, signature)
        self._instruction(f"invokespecial {owner}/<init>({''.join(parameters)})V")
        return _descriptor(owner)

    def _argument_types(self, node: ast.Call) -> tuple[str, ...]:
        return tuple(
            "null"
            if _is_empty_container(argument) or _is_empty_tuple(argument)
            else "*"
            if isinstance(argument, ast.Starred)
            else self._argument_type(argument)
            for argument in node.args
        )

    def _type_of_constant(self, node: ast.Constant) -> str | None:
        value = node.value
        if value is None:
            return "null"
        if isinstance(value, bool):
            return "Z"
        if isinstance(value, int):
            return "I" if _fits_int(value) else "J"
        if isinstance(value, float):
            return "F"
        if isinstance(value, str):
            return _STRING
        if isinstance(value, bytes):
            return "[B"
        return None

    def _type_of_attribute(self, node: ast.Attribute) -> str:
        getter = self._property(node)
        if getter is not None:
            return getter.result
        if isinstance(node.value, ast.Name) and node.value.id == "self":
            field_type = self._instance_field(self.class_internal, node.attr, node)
            if field_type is None and node.attr in self.methods:
                return "lambda"
            if field_type is not None:
                return field_type
            constant = self._class_constant(self.class_internal, node.attr)
            if constant is None:
                raise self.error(node, f"unknown field {node.attr!r}")
            return constant[1]
        held = self._value_field(node)
        if held is not None:
            return held[1]
        constant = self._constant_owner(node)
        if constant is not None:
            return constant[1]
        owner = self._resolve_type_name(node.value)
        found = self.catalog.field(owner, node.attr)
        if found is None:
            raise self.error(node, f"unknown static field {node.attr}")
        if found[1]:
            _reject_newer_member(self, node, owner, node.attr, node.attr)
        return found[0]

    def _type_of_call(self, node: ast.Call) -> str | None:
        lowered = self._lower_early(node, emit=False)
        if isinstance(lowered, str):
            return lowered
        return self._planned_result(self._plan_call(lowered))

    def _type_of_attribute_call(
        self, node: ast.Call, func: ast.Attribute
    ) -> str | None:
        typed = _type_string_call(self, node)
        if typed is not None:
            return typed
        receiver = self._type_of(func.value)
        if receiver == "[B":
            return _type_bytes_call(self, node)
        if not receiver.startswith("L"):
            return None
        owner = _internal_name(receiver)
        if (
            func.attr == "close"
            and owner == "java/util/Iterator"
            and not node.args
            and not node.keywords
        ):
            return "V"
        if (
            func.attr == "throw"
            and owner in self.generator_elements
            and len(node.args) == 1
            and not node.keywords
        ):
            return self.generator_elements[owner]
        if (
            func.attr == "aclose"
            and owner in self.async_generator_elements
            and not node.args
            and not node.keywords
        ):
            return _PROMISE_DESCRIPTOR
        found = self._instance_method(node, owner, func.attr)
        if found is None:
            return None
        method_name, signature = found
        return self._yielded_result(owner, method_name, signature.result)

    def _signature_for_call(
        self, node: ast.Call, arguments: tuple[str, ...]
    ) -> _MethodSignature | None:
        joined = _str_join_signature(self, node, arguments)
        if joined is not None:
            return joined
        call_arg = node if (node.keywords or _has_starred(node)) else None
        try:
            if self._is_type_reference(node.func):
                owner = self._resolve_type_name(node.func)
                local = _project_constructor(self.project, owner)
                if local is not None:
                    return local
                return self._find_method(
                    owner, "<init>", arguments, static=False, call=call_arg
                )
            if isinstance(node.func, ast.Name):
                bound = self._static_binding(node.func.id, arguments, call=call_arg)
                return None if bound is None else bound[2]
            if not isinstance(node.func, ast.Attribute):
                return None
            func = node.func
            if isinstance(func.value, ast.Name) and func.value.id == "self":
                return self._find_method(
                    self.class_internal,
                    func.attr,
                    arguments,
                    static=False,
                    call=call_arg,
                )
            if self._is_type_reference(func.value):
                owner = self._resolve_type_name(func.value)
                found = self._find_method(
                    owner, func.attr, arguments, static=True, call=call_arg
                )
                if found is not None:
                    return found
                if self._is_type_reference(func):
                    nested = self._resolve_type_name(func)
                    local = _project_constructor(self.project, nested)
                    if local is not None:
                        return local
                    return self._find_method(
                        nested, "<init>", arguments, static=False, call=call_arg
                    )
                return None
            receiver = self._preview_type(func.value)
            if receiver is None or not receiver.startswith("L"):
                return None
            return self._find_method(
                _internal_name(receiver),
                func.attr,
                arguments,
                static=False,
                call=call_arg,
            )
        except JasminCompilerError:
            return None

    def _str_method(self, node: ast.Call) -> tuple[str, str] | None:
        if not isinstance(node.func, ast.Attribute):
            return None
        attr = node.func.attr
        if attr not in {"split", "join"}:
            return None
        receiver = self._type_of(node.func.value)
        if receiver != _STRING:
            return None
        return attr, receiver

    def _literal_str(self, node: ast.expr) -> str | None:
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return node.value
        return None

    def _string_sequence(self, descriptor: str) -> str | None:
        if descriptor == _STRING_ARRAY:
            return "array"
        if _list_element(descriptor) == _STRING:
            return "arraylist"
        return "collection" if self._iterable_item(descriptor) == _STRING else None

    def _interface_bases(self, internal: str) -> set[str]:
        if self.catalog.is_interface(internal):
            return {internal}
        return set()

    def _json_indent(self, node: ast.Call) -> ast.expr | None:
        if not node.keywords:
            return None
        if len(node.keywords) > 1 or node.keywords[0].arg != "indent":
            raise self.error(node, "json.dumps only supports keyword indent")
        indent = node.keywords[0].value
        if self._type_of(indent) != "I":
            raise self.error(indent, "json.dumps indent must be int")
        return indent

    def _json_dumps_plan(
        self, node: ast.Call
    ) -> tuple[str, str, LocalType | None, ast.expr | None]:
        if len(node.args) != 1:
            raise self.error(node, "json.dumps expects one positional argument")
        indent_expr = self._json_indent(node)
        value_type = self._type_of(node.args[0])
        if value_type in _BOX_METHODS or value_type in {"null", _STRING}:
            return "untyped", value_type, None, indent_expr
        if value_type.startswith("L"):
            owner = _internal_name(value_type)
            local = self.project.get(owner)
            if local is not None and "from_json" in local.methods:
                return "dataclass", value_type, local, indent_expr
        listed = value_type != "[B" and self._sequence_element(value_type)
        if listed or value_type == "Ljava/lang/Object;" or _items_of(value_type):
            return "untyped", value_type, None, indent_expr
        raise self.error(node, f"json.dumps does not support {value_type}")

    def _emit_json_dumps(self, node: ast.Call) -> str:
        kind, value_type, local, indent_expr = self._json_dumps_plan(node)
        if kind == "untyped":
            self._emit_as(node.args[0], _OBJECT)
            indent = indent_expr or ast.copy_location(ast.Constant(None), node)
            self._emit_as(indent, "Ljava/lang/Integer;")
            self._instruction(
                f"invokestatic json/dumps(Ljava/lang/Object;Ljava/lang/Integer;){_STRING}"
            )
            return _STRING
        if local is None:
            raise self.error(node, f"json.dumps does not support {value_type}")
        _ = self._expression(node.args[0])
        item_slot = self.next_local
        self.next_local += 1
        self._instruction(f"astore {item_slot}")
        obj_slot = self.next_local
        self.next_local += 1
        self._instruction(f"new {_JSON_OBJECT}")
        self._instruction("dup")
        self._instruction(f"invokespecial {_JSON_OBJECT}/<init>()V")
        self._instruction(f"astore {obj_slot}")
        for field_name, field_desc in local.fields.items():
            self._instruction(f"aload {obj_slot}")
            self._instruction(f"ldc {json.dumps(field_name)}")
            self._instruction(f"aload {item_slot}")
            self._instruction(
                f"getfield {local.internal}/{field_name} {field_desc}"
            )
            if field_desc == "F":
                self._instruction("f2d")
                put_desc = "D"
            elif field_desc.startswith("L"):
                # ``put`` removes the key for a Java null.
                self._replace_null(
                    f"getstatic {_JSON_OBJECT}/NULL Ljava/lang/Object;"
                )
                put_desc = "Ljava/lang/Object;"
            else:
                put_desc = field_desc
            self._instruction(
                f"invokevirtual {_JSON_OBJECT}/put({_STRING}{put_desc})L{_JSON_OBJECT};"
            )
            self._instruction("pop")
        self._instruction(f"aload {obj_slot}")
        if indent_expr is not None:
            _ = self._expression(indent_expr)
            self._instruction(
                f"invokevirtual {_JSON_OBJECT}/toString(I){_STRING}"
            )
            return _STRING
        self._instruction(f"invokevirtual {_JSON_OBJECT}/toString(){_STRING}")
        return _STRING

    def _is_type_reference(self, node: ast.expr) -> bool:
        if isinstance(node, ast.Attribute) and ast.unparse(node) in self.dotted_modules:
            return True
        root = node
        while isinstance(root, ast.Attribute):
            root = root.value
        if not isinstance(root, ast.Name):
            return False
        known = root.id in self.imports or root.id == self.class_name
        return known or (root.id in BUILTIN_CLASSES and root.id not in self.locals)

    def _is_super_call(self, node: ast.expr) -> bool:
        receiver = _super_receiver(node)
        return receiver is not None and not receiver.args and not receiver.keywords

    def _find_method(
        self,
        owner: str,
        name: str,
        arguments: tuple[str, ...],
        *,
        static: bool,
        call: ast.Call | None = None,
    ) -> _MethodSignature | None:
        previous_call = self._keyword_call
        previous_failures = self._keyword_failures
        self._keyword_call = call
        self._keyword_failures = []
        try:
            found = self._search_method(owner, name, arguments, static)
        finally:
            failure = self._keyword_failures
            self._keyword_call = previous_call
            self._keyword_failures = previous_failures
        if (
            found is None
            and failure
            and call is not None
            and (
                call.keywords
                or _has_starred(call)
                or failure[0].startswith("missing:")
            )
        ):
            raise self.error(call, _failure_message(failure[0]))
        if found is not None and call is not None:
            _reject_newer_api(self, call, name, found)
        return found

    def _validate_implicit_super_init(self, node: ast.AST) -> None:
        """Fail when the Java base class has no no-arg constructor."""
        owner = self.super_internal
        if owner == "java/lang/Object":
            return
        if not _catalog_signatures(self, owner, "<init>", static=False):
            return
        if _direct_catalog_constructor(self, owner, node) is None:
            raise self.error(
                node,
                f"base class {owner} has no no-arg constructor; "
                "call super().__init__(...)",
            )

    def _search_method(
        self, owner: str, name: str, arguments: tuple[str, ...], static: bool
    ) -> _MethodSignature | None:
        """Return the overload Java chooses from ``owner`` and all its bases.

        An exact match in the nearest class ends the search. Any other match
        waits, because a base class can have a better overload.
        """
        call = self._keyword_call
        positional = call is None or (not call.keywords and not _has_starred(call))
        known: list[_MethodSignature] = []
        for level in self._method_levels(owner, name, arguments, static, set()):
            if positional:
                for item in level:
                    if _is_plain_fixed(item) and item.parameters == arguments:
                        return item
            known.extend(level)
        found = _select_signature(self, known, arguments)
        if found is not None or not positional:
            return found
        return self._untyped_match(known, arguments)

    def _untyped_match(
        self, known: list[_MethodSignature], arguments: tuple[str, ...]
    ) -> _MethodSignature | None:
        """Return the only method that can take these untyped arguments."""
        untyped = "Ljava/lang/Object;"
        if untyped not in arguments:
            return None
        fits = [
            item
            for item in {(item.parameters, item.result): item for item in known}.values()
            if _is_plain_fixed(item)
            and len(item.parameters) == len(arguments)
            and all(
                actual == untyped or self._argument_compatible(actual, wanted)
                for actual, wanted in zip(arguments, item.parameters, strict=True)
            )
        ]
        return fits[0] if len(fits) == 1 else None

    def _async_protocol_failure(
        self,
        node: ast.Call,
        owner: str,
        name: str,
        arguments: tuple[str, ...],
    ) -> JasminCompilerError:
        exists = any(self._method_levels(owner, name, arguments, False, set()))
        if exists:
            if name == "__aenter__":
                return self.error(
                    node,
                    "async with requires async def __aenter__(self) "
                    "with no arguments",
                )
            return self.error(
                node,
                "async with requires async def __aexit__"
                "(self, exc_type, exc_value, traceback)",
            )
        sync_name = "__enter__" if name == "__aenter__" else "__exit__"
        has_sync = any(self._method_levels(owner, sync_name, (), False, set()))
        hint = "; use with" if has_sync else ""
        return self.error(node, f"async with requires {name}{hint}")

    def _check_async_protocol(
        self,
        node: ast.Call,
        name: str,
        signature: _MethodSignature,
    ) -> None:
        if signature.result != _PROMISE_DESCRIPTOR:
            raise self.error(node, f"async with requires async def {name}")
        if name == "__aenter__":
            if signature.parameters:
                raise self.error(node, "__aenter__ takes no arguments")
            return
        self._validate_exit_params(signature, name, node)

    def _unknown_method(
        self, owner: str, name: str, arguments: tuple[str, ...], *, static: bool
    ) -> str:
        """Return the error text for a method call that fits no overload."""
        levels = self._method_levels(owner, name, arguments, static, set())
        known = list(chain.from_iterable(levels))
        return _no_match(f"unknown method signature {owner}.{name}", arguments, known)

    def _reject_static_mismatch(self, node: ast.Call, owner: str, name: str) -> None:
        """Fail when ``owner`` has static methods ``name``, but none fits.

        Without this, the name looks like a nested class with no constructor.
        """
        arguments = _all_types(self, node)
        levels = self._method_levels(owner, name, arguments, True, set())
        if any(levels):
            raise self.error(
                node, self._unknown_method(owner, name, arguments, static=True)
            )

    def _method_levels(
        self,
        owner: str,
        name: str,
        arguments: tuple[str, ...],
        static: bool,
        seen: set[str],
    ) -> Iterator[list[_MethodSignature]]:
        """Yield the methods ``name`` of ``owner``, then of each base type."""
        if owner in seen:
            return
        seen.add(owner)
        candidates: list[_MethodSignature] = []
        generated = self._generator_method(owner, name, arguments, static)
        if generated is not None:
            candidates.append(generated)
        if (
            owner == self.class_internal
            and name in self.methods
            and _static_matches(self.methods[name], static)
        ):
            candidates.append(self.methods[name])
        local = self.project.get(owner)
        if (
            local is not None
            and name in local.methods
            and _static_matches(local.methods[name], static)
        ):
            candidates.append(local.methods[name])
        candidates.extend(_catalog_signatures(self, owner, name, static))
        yield candidates
        bases: list[str] = []
        if local is not None and local.base:
            bases.append(local.base)
        if owner == self.class_internal and self.super_internal not in {
            "",
            "java/lang/Object",
        }:
            bases.append(self.super_internal)
        super_name = self.catalog.super_of(owner)
        if super_name:
            bases.append(super_name)
        bases.extend(self.catalog.interfaces_of(owner))
        for base in bases:
            yield from self._method_levels(base, name, arguments, static, seen)

    def _emit_arguments(
        self,
        node: ast.Call,
        expected: tuple[str, ...],
        arguments: tuple[ast.expr, ...] | None = None,
    ) -> None:
        exprs = tuple(node.args) if arguments is None else arguments
        if len(exprs) != len(expected):
            raise self.error(
                node, f"expected {len(expected)} arguments, got {len(exprs)}"
            )
        for argument, wanted in zip(exprs, expected, strict=True):
            self._emit_expected_argument(argument, wanted)

    def _emit_expected_argument(self, argument: ast.expr, wanted: str) -> None:
        if isinstance(argument, _ExcArg):
            self._emit_exit_arg0(
                wanted, lambda: self._expression(argument.value), argument
            )
            return
        if _emit_empty_tuple(self, argument, wanted):
            return
        if _emit_expected_callable(self, argument, wanted):
            return
        grown = _list_element(wanted)
        if grown is not None and isinstance(argument, ast.Name):
            local = self.locals.get(argument.id)
            if local is not None and local[1] == _array_descriptor(grown):
                raise self.error(
                    argument,
                    f"cannot pass fixed array {argument.id!r} to mutating list "
                    f"parameter; pass list({argument.id}) to copy",
                )
        actual = self._expression_as(argument, wanted)
        if wanted == "Ljava/lang/Object;" and _boxes(actual):
            self._box(actual)
            actual = wanted
        if not self._compatible(actual, wanted):
            raise self.error(
                argument, f"argument has type {actual}, expected {wanted}"
            )


def _emit_empty_tuple(
    compiler: _CallsMixin, argument: ast.expr, wanted: str
) -> bool:
    if not _is_empty_tuple(argument) or wanted == _OBJECT:
        return False
    if wanted.startswith("["):
        element = compiler._sequence_element(wanted) or wanted[1:]
        compiler._emit_int(0)
        compiler._emit_blank_array(element)
        return True
    return False


def _emit_generator_control(
    compiler: _CallsMixin, node: ast.Call, owner: str, attr: str
) -> str | None:
    has_args = bool(node.args or node.keywords)
    if attr == "close" and owner == "java/util/Iterator":
        if has_args:
            raise compiler.error(node, "close() takes no arguments")
        compiler._instruction("invokestatic py2apk/close_iterator(Ljava/lang/Object;)V")
        return "V"
    if attr == "throw" and owner in compiler.generator_elements:
        if node.keywords or len(node.args) != 1:
            raise compiler.error(node, "throw() takes one exception argument")
        compiler._emit_expected_argument(node.args[0], "Ljava/lang/Throwable;")
        yield_type = compiler.generator_elements[owner]
        compiler._instruction(
            f"invokevirtual {owner}/py_throw(Ljava/lang/Throwable;){_jvm_descriptor(yield_type)}"
        )
        return yield_type
    if attr == "aclose" and owner in compiler.async_generator_elements:
        if has_args:
            raise compiler.error(node, "aclose() takes no arguments")
        compiler._instruction(f"invokevirtual {owner}/aclose(){_PROMISE_DESCRIPTOR}")
        return _PROMISE_DESCRIPTOR
    return None


def _is_variadic_descriptor(descriptor: str) -> bool:
    parsed = _parse_fn_type(descriptor)
    return parsed is not None and _is_variadic_params(parsed[1])


def _has_vararg_target(compiler: _CallsMixin, node: ast.Call) -> bool:
    """Return whether ``node`` has ``*args`` and targets a vararg callable."""
    if not _has_starred(node):
        return False
    if isinstance(node.func, ast.Lambda):
        return node.func.args.vararg is not None
    if isinstance(node.func, ast.Name):
        local = compiler.locals.get(node.func.id)
        if local is not None and _is_variadic_descriptor(local[1]):
            return True
        return _name_has_vararg(compiler, node.func)
    if isinstance(node.func, ast.Attribute):
        if _self_field_is_variadic(compiler, node.func):
            return True
        return _attr_has_vararg(compiler, node.func)
    return False


def _self_field_is_variadic(compiler: _CallsMixin, func: ast.Attribute) -> bool:
    if not (
        isinstance(func.value, ast.Name)
        and func.value.id == "self"
        and func.attr not in compiler.methods
    ):
        return False
    return _is_variadic_descriptor(
        compiler._instance_field(compiler.class_internal, func.attr) or ""
    )


def _name_has_vararg(compiler: _CallsMixin, func: ast.Name) -> bool:
    if compiler._is_type_reference(func):
        ctor = _project_constructor(
            compiler.project, compiler._resolve_type_name(func)
        )
        return ctor is not None and ctor.vararg is not None
    name = func.id
    if name in compiler.methods and compiler.methods[name].vararg is not None:
        return True
    if "/" in compiler.class_internal:
        module_type = compiler.project.get(compiler.class_internal.rsplit("/", 1)[0])
        if (
            module_type is not None
            and name in module_type.methods
            and module_type.methods[name].vararg is not None
        ):
            return True
    imported = compiler.imported_functions.get(name)
    if imported is None:
        return False
    local = compiler.project.get(imported[0])
    return (
        local is not None
        and imported[1] in local.methods
        and local.methods[imported[1]].vararg is not None
    )


def _levels_have_vararg(
    compiler: _CallsMixin, owner: str, attr: str, *, static: bool
) -> bool:
    return any(
        sig.vararg is not None
        for level in compiler._method_levels(owner, attr, (), static, set())
        for sig in level
    )


def _attr_has_vararg(compiler: _CallsMixin, func: ast.Attribute) -> bool:
    if compiler._is_type_reference(func.value):
        owner = compiler._resolve_type_name(func.value)
        if _levels_have_vararg(compiler, owner, func.attr, static=True):
            return True
        ctor = _project_constructor(
            compiler.project, compiler._resolve_type_name(func)
        )
        return ctor is not None and ctor.vararg is not None
    if compiler._is_super_call(func.value):
        if func.attr == "__init__":
            ctor = _project_constructor(compiler.project, compiler.super_internal)
            return ctor is not None and ctor.vararg is not None
        return _levels_have_vararg(
            compiler, compiler.super_internal, func.attr, static=False
        )
    receiver = compiler._preview_type(func.value)
    if receiver is None or not receiver.startswith("L"):
        return False
    owner = _internal_name(receiver)
    attr = _java_method_name(owner, func.attr)
    return _levels_have_vararg(
        compiler, owner, attr, static=False
    ) or _levels_have_vararg(compiler, owner, attr, static=True)


def _emit_call_arguments(
    compiler: _CallsMixin, node: ast.Call, signature: _MethodSignature
) -> None:
    if (
        not node.keywords
        and not _has_starred(node)
        and signature.vararg is None
        and signature.kwarg is None
        and len(node.args) == len(signature.parameters)
    ):
        compiler._emit_arguments(node, signature.parameters)
        return
    problem = _keyword_problem(node, allow_unpack=True)
    if problem is not None:
        raise compiler.error(node, problem)
    bound = _bind_call(node, signature)
    if isinstance(bound, str):
        if (
            bound == "arity"
            and not node.keywords
            and not _has_starred(node)
            and signature.vararg is None
        ):
            raise compiler.error(
                node,
                f"expected {len(signature.parameters)} arguments, got {len(node.args)}",
            )
        raise compiler.error(node, _failure_message(bound))
    held = (
        _hold_source_arguments(compiler, node, signature, bound)
        if bound.needs_eval_order
        else {}
    )
    reg_params = signature.parameters[: signature.regular_count]
    for slot, wanted in zip(bound.regular, reg_params, strict=True):
        if isinstance(slot, _DefaultField):
            compiler._instruction(
                f"getstatic {slot.owner}/{slot.field_name} {_jvm_descriptor(slot.descriptor)}"
            )
            if wanted == _OBJECT and _boxes(slot.descriptor):
                compiler._box(slot.descriptor)
            continue
        if id(slot) in held:
            compiler._load_local(held[id(slot)][0])
            continue
        compiler._emit_expected_argument(slot, wanted)
    if signature.vararg is not None and bound.varargs is not None:
        _emit_varargs(compiler, signature.vararg[1], bound.varargs, held)
    if signature.kwarg is not None and bound.kwargs is not None:
        _emit_kwargs(compiler, signature.kwarg[1], bound.kwargs, held)


def _expected_arg_descriptors(
    signature: _MethodSignature, bound: _BoundCall
) -> dict[int, str]:
    reg_params = signature.parameters[: signature.regular_count]
    wanted_by_id: dict[int, str] = {
        id(slot): wanted
        for slot, wanted in zip(bound.regular, reg_params, strict=True)
        if isinstance(slot, ast.expr)
    }
    if signature.vararg is not None and bound.varargs is not None:
        elem_desc = signature.vararg[1]
        wanted_by_id.update(
            {
                id(item): elem_desc
                for item in bound.varargs
                if not isinstance(item, ast.Starred)
            }
        )
    if signature.kwarg is not None and bound.kwargs is not None:
        val_desc = signature.kwarg[1]
        wanted_by_id.update(
            {id(val): val_desc for key_name, val in bound.kwargs if key_name is not None}
        )
    return wanted_by_id


def _hold_expected_arg(
    compiler: _CallsMixin,
    expr: ast.expr,
    wanted_by_id: dict[int, str],
    held: dict[int, tuple[str, str]],
) -> None:
    wanted = wanted_by_id[id(expr)]
    compiler._emit_expected_argument(expr, wanted)
    held[id(expr)] = (compiler._hold_temp(wanted), wanted)


def _hold_source_arguments(
    compiler: _CallsMixin,
    node: ast.Call,
    signature: _MethodSignature,
    bound: _BoundCall,
) -> dict[int, tuple[str, str]]:
    """Evaluate call arguments left-to-right into temporaries before reordering."""
    wanted_by_id = _expected_arg_descriptors(signature, bound)
    held: dict[int, tuple[str, str]] = {}
    for arg in node.args:
        if isinstance(arg, ast.Starred):
            val = arg.value
            if not _is_empty_container(val) and not _is_empty_tuple(val):
                desc = compiler._expression(val)
                held[id(val)] = (compiler._hold_temp(desc), desc)
            continue
        _hold_expected_arg(compiler, arg, wanted_by_id, held)
    for kw in node.keywords:
        if kw.arg is None:
            val = kw.value
            if not _is_empty_container(val):
                desc = compiler._expression(val)
                held[id(val)] = (compiler._hold_temp(desc), desc)
            continue
        _hold_expected_arg(compiler, kw.value, wanted_by_id, held)
    return held


def _emit_varargs(
    compiler: _CallsMixin,
    elem_desc: str,
    varargs: tuple[ast.expr, ...],
    held: dict[int, tuple[str, str]],
) -> None:
    if not varargs:
        compiler._emit_int(0)
        compiler._emit_blank_array(elem_desc)
        return
    if not any(isinstance(item, ast.Starred) for item in varargs):
        compiler._emit_int(len(varargs))
        compiler._emit_blank_array(elem_desc)
        for idx, item in enumerate(varargs):
            compiler._instruction("dup")
            compiler._emit_int(idx)
            if id(item) in held:
                compiler._load_local(held[id(item)][0])
            else:
                compiler._emit_expected_argument(item, elem_desc)
            compiler._store_item(elem_desc)
        return
    compiler._instruction("new java/util/ArrayList")
    compiler._instruction("dup")
    compiler._instruction("invokespecial java/util/ArrayList/<init>()V")
    buf = compiler._hold_temp("Ljava/util/ArrayList;")
    for item in varargs:
        if isinstance(item, ast.Starred):
            _emit_starred_into_list(compiler, item, elem_desc, buf, held)
            continue
        compiler._load_local(buf)
        if id(item) in held:
            compiler._load_local(held[id(item)][0])
        else:
            compiler._emit_expected_argument(item, elem_desc)
        compiler._box(elem_desc)
        compiler._instruction(
            "invokevirtual java/util/ArrayList/add(Ljava/lang/Object;)Z"
        )
        compiler._instruction("pop")
    compiler._load_local(buf)
    compiler._emit_to_array(elem_desc)


def _emit_starred_into_list(
    compiler: _CallsMixin,
    item: ast.Starred,
    elem_desc: str,
    buf: str,
    held: dict[int, tuple[str, str]],
) -> None:
    seq_expr = item.value
    if _is_empty_container(seq_expr) or _is_empty_tuple(seq_expr):
        return
    if id(seq_expr) in held:
        seq_name, seq_desc = held[id(seq_expr)]
    else:
        seq_desc = compiler._expression(seq_expr)
        seq_name = compiler._hold_temp(seq_desc)
    fixed = _tuple_items(seq_desc)
    src_elem = _OBJECT if fixed is not None else compiler._sequence_element(seq_desc)
    if src_elem is None:
        raise compiler.error(item, f"cannot unpack {seq_desc} into *args")

    def copy_at(index: str) -> None:
        compiler._load_local(buf)
        compiler._emit_element(seq_name, seq_desc, index, src_elem)
        if src_elem == _OBJECT and elem_desc != _OBJECT:
            compiler._box(compiler._from_object(elem_desc))
        elif (src_elem, elem_desc) in _WIDEN:
            compiler._box(compiler._widen(src_elem, elem_desc))
        else:
            compiler._box(src_elem)
        compiler._instruction(
            "invokevirtual java/util/ArrayList/add(Ljava/lang/Object;)Z"
        )
        compiler._instruction("pop")

    compiler._each_index(seq_name, seq_desc, copy_at)


def _emit_kwargs(
    compiler: _CallsMixin,
    val_desc: str,
    kwargs: tuple[tuple[str | None, ast.expr], ...],
    held: dict[int, tuple[str, str]],
) -> None:
    compiler._instruction("new java/util/LinkedHashMap")
    compiler._instruction("dup")
    compiler._instruction("invokespecial java/util/LinkedHashMap/<init>()V")
    for key_name, val_expr in kwargs:
        if key_name is None:
            if _is_empty_container(val_expr):
                continue
            compiler._instruction("dup")
            if id(val_expr) in held:
                compiler._load_local(held[id(val_expr)][0])
            else:
                _ = compiler._expression(val_expr)
            compiler._instruction(
                "invokevirtual java/util/LinkedHashMap/putAll(Ljava/util/Map;)V"
            )
            continue
        compiler._instruction("dup")
        compiler._instruction(f"ldc {json.dumps(key_name)}")
        if id(val_expr) in held:
            compiler._load_local(held[id(val_expr)][0])
        else:
            compiler._emit_expected_argument(val_expr, val_desc)
        compiler._box(val_desc)
        compiler._instruction(
            "invokevirtual java/util/LinkedHashMap/put"
            "(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;"
        )
        compiler._instruction("pop")


def _super_bridge(
    compiler: _CallsMixin, name: str, signature: _MethodSignature
) -> str:
    target = signature.owner or compiler.super_internal
    key = (name, signature.parameters, signature.result, target)
    existing = compiler.super_bridges.get(key)
    if existing is not None:
        return existing
    bridge = f"$super${name}${len(compiler.super_bridges) + 1}"
    compiler.super_bridges[key] = bridge
    compiler.lines.append(f".method public {bridge}{signature.descriptor}")
    compiler.lines.append("    .limit stack 32")
    locals_count = 1
    for descriptor in signature.parameters:
        locals_count += 2 if descriptor in {"D", "J"} else 1
    compiler.lines.append(f"    .limit locals {max(locals_count, 1)}")
    compiler.lines.append("    aload_0")
    slot = 1
    for descriptor in signature.parameters:
        compiler.lines.append(f"    {compiler._load_opcode(descriptor)} {slot}")
        slot += 2 if descriptor in {"D", "J"} else 1
    compiler.lines.append(f"    invokespecial {target}/{name}{signature.descriptor}")
    compiler.lines.append(f"    {_return_opcode(signature.result)}")
    compiler.lines.append(".end method")
    compiler.lines.append("")
    return bridge


def _lower_super_init(compiler: _CallsMixin, node: ast.Call) -> str:
    if compiler.lambda_body or node is not compiler._pending_super_init:
        raise compiler.error(node, _SUPER_INIT_PLACEMENT)
    compiler._pending_super_init = None
    for part in ast.walk(node):
        # The JVM rejects a read of `this` before the base constructor runs.
        if isinstance(part, ast.Name) and part.id == "self":
            raise compiler.error(
                part, "super().__init__() arguments cannot use self"
            )
    signature = _direct_constructor(compiler, compiler.super_internal, node)
    if signature is None:
        raise compiler.error(
            node, f"unknown super constructor {compiler.super_internal}"
        )
    compiler._instruction("aload_0")
    _emit_call_arguments(compiler, node, signature)
    compiler._instruction(
        f"invokespecial {compiler.super_internal}/<init>{signature.descriptor}"
    )
    return "V"


def _lower_super_call(
    compiler: _CallsMixin, node: ast.Call, name: str, signature: _MethodSignature
) -> str:
    if compiler.lambda_body:
        compiler._load_local("self")
        _emit_call_arguments(compiler, node, signature)
        bridge = _super_bridge(compiler, name, signature)
        compiler._instruction(
            f"invokevirtual {compiler.class_internal}/{bridge}{signature.descriptor}"
        )
    else:
        compiler._instruction("aload_0")
        _emit_call_arguments(compiler, node, signature)
        compiler._instruction(
            f"invokespecial {signature.owner or compiler.super_internal}/{name}{signature.descriptor}"
        )
    return signature.result


_VARIADIC_PARAMS: tuple[str, ...] = ("...",)


def _is_variadic_params(parameters: tuple[str, ...]) -> bool:
    return parameters == _VARIADIC_PARAMS


def _parse_fn_type(descriptor: str) -> tuple[str, tuple[str, ...], str] | None:
    parsed = _parse_function_type(descriptor)
    if parsed is not None:
        return parsed
    prefix = "Lpy2apk$fn$var_r_"
    if not (descriptor.startswith(prefix) and descriptor.endswith(";")):
        return None
    tail = descriptor[len(prefix) :]
    probe = _parse_function_type(f"Lpy2apk$fn$_r_{tail}")
    if probe is None:
        return None
    return descriptor[1:-1], _VARIADIC_PARAMS, probe[2]


def _variadic_fn_type(result: str) -> str:
    zero = _function_type((), result)
    return zero.replace("Lpy2apk$fn$_r_", "Lpy2apk$fn$var_r_", 1)


def _variadic_ref_lambda(node: ast.Name, sig: _MethodSignature) -> ast.Lambda:
    reg = sig.regular_count
    names = sig.parameter_names[:reg] or tuple(f"$p{i}" for i in range(reg))
    pos_count = sig.positional_count
    pos_args = [ast.arg(n) for n in names[:pos_count]]
    kwonly = [ast.arg(n) for n in names[pos_count:]]
    pos_defaults: list[ast.expr] = [
        sig.parameter_defaults[n]
        for n in names[:pos_count]
        if n in sig.parameter_defaults
    ]
    kw_defaults: list[ast.expr | None] = [
        sig.parameter_defaults.get(n) for n in names[pos_count:]
    ]
    vararg = ast.arg(sig.vararg[0]) if sig.vararg is not None else None
    kwarg = ast.arg(sig.kwarg[0]) if sig.kwarg is not None else None
    call_args: list[ast.expr] = [ast.Name(n, ast.Load()) for n in names[:pos_count]]
    if vararg is not None:
        call_args.append(ast.Starred(ast.Name(vararg.arg, ast.Load()), ast.Load()))
    call_kws: list[ast.keyword] = [
        ast.keyword(n, ast.Name(n, ast.Load())) for n in names[pos_count:]
    ]
    if kwarg is not None:
        call_kws.append(ast.keyword(None, ast.Name(kwarg.arg, ast.Load())))
    lam = ast.Lambda(
        ast.arguments(
            [], pos_args, vararg, kwonly, kw_defaults, kwarg, pos_defaults
        ),
        ast.Call(ast.Name(node.id, ast.Load()), call_args, call_kws),
    )
    return ast.fix_missing_locations(ast.copy_location(lam, node))


def _lambda_call_signature(
    compiler: _CompilerBase, func: ast.Lambda, node: ast.Call
) -> tuple[str, tuple[str, ...], str] | None:
    if (
        not node.keywords
        and not _has_starred(node)
        and func.args.kwarg is None
    ):
        arg_types = compiler._argument_types(node)
        result = compiler._infer_lambda_result(func, arg_types)
        return _parse_fn_type(_function_type(arg_types, result))
    if (
        func.args.vararg is not None
        or func.args.kwarg is not None
        or _has_starred(node)
        or any(kw.arg is None for kw in node.keywords)
    ):
        result = compiler._infer_lambda_result(func, _VARIADIC_PARAMS)
        return _parse_fn_type(_variadic_fn_type(result))
    pos_count = len(func.args.posonlyargs) + len(func.args.args)
    kw_count = len(func.args.kwonlyargs)
    probe_sig = _lambda_method_signature(
        func, (_OBJECT,) * (pos_count + kw_count), _OBJECT
    )
    bound = _bind_call(node, probe_sig)
    if isinstance(bound, str):
        raise compiler.error(node, _failure_message(bound))
    arg_types = tuple(
        compiler._type_of(slot) if isinstance(slot, ast.expr) else slot.descriptor
        for slot in bound.regular
    )
    result = compiler._infer_lambda_result(func, arg_types)
    return _parse_fn_type(_function_type(arg_types, result))


def _function_value_signature(
    compiler: _CompilerBase, node: ast.Call
) -> tuple[str, tuple[str, ...], str] | None:
    """Return the function type of a called local, ``self`` field, or lambda."""
    func = node.func
    if isinstance(func, ast.Lambda):
        return _lambda_call_signature(compiler, func, node)
    if isinstance(func, ast.Name) and func.id in compiler.locals:
        return _parse_fn_type(compiler.locals[func.id][1])
    if (
        isinstance(func, ast.Attribute)
        and isinstance(func.value, ast.Name)
        and func.value.id == "self"
        and func.attr not in compiler.methods
    ):
        held = compiler._instance_field(compiler.class_internal, func.attr)
        return _parse_fn_type(held or "")
    return None


def _emit_expected_callable(
    compiler: _CallsMixin, argument: ast.expr, wanted: str
) -> bool:
    function = _parse_fn_type(wanted)
    if isinstance(argument, ast.Lambda) and function is not None:
        _ = compiler._emit_function_lambda(argument, wanted)
        return True
    if (
        function is not None
        and _is_variadic_params(function[1])
        and isinstance(argument, ast.Name)
    ):
        binding = compiler._function_ref_binding(argument.id, argument)
        if binding is not None:
            _ = compiler._emit_function_lambda(
                _variadic_ref_lambda(argument, binding[2]), wanted
            )
            return True
    if (
        function is not None
        and isinstance(argument, ast.Attribute)
        and compiler._is_method_reference(argument)
    ):
        bound = compiler._method_reference_lambda(argument, function[1], function[2])
        _ = compiler._emit_function_lambda(bound, wanted)
        return True
    if isinstance(argument, ast.Lambda) or compiler._is_method_reference(argument):
        compiler._emit_listener(argument, wanted)
        return True
    return False


def _assigned_rhs(stmt: ast.AST, name: str) -> ast.expr | None:
    if (
        isinstance(stmt, ast.AnnAssign)
        and isinstance(stmt.target, ast.Name)
        and stmt.target.id == name
    ):
        return stmt.value
    if isinstance(stmt, ast.Assign) and any(
        isinstance(target, ast.Name) and target.id == name for target in stmt.targets
    ):
        return stmt.value
    return None


def _single_local_assignment(
    fn: ast.FunctionDef | ast.AsyncFunctionDef, name: str
) -> ast.expr | None:
    found: ast.expr | None = None
    for stmt in ast.walk(fn):
        rhs = _assigned_rhs(stmt, name)
        if rhs is None:
            continue
        if found is not None:
            return None
        found = rhs
    return found


def _lambda_method_signature(
    lam: ast.Lambda, params: tuple[str, ...], result: str
) -> _MethodSignature:
    pos_args = list(lam.args.posonlyargs) + list(lam.args.args)
    kwonly = list(lam.args.kwonlyargs)
    names = tuple(a.arg for a in (*pos_args, *kwonly))
    min_pos = len(pos_args) - len(lam.args.defaults)
    defaults: dict[str, ast.Constant] = {}
    for idx, expr in enumerate(lam.args.defaults, start=min_pos):
        if isinstance(expr, ast.Constant):
            defaults[pos_args[idx].arg] = expr
    for param, expr in zip(kwonly, lam.args.kw_defaults, strict=True):
        if isinstance(expr, ast.Constant):
            defaults[param.arg] = expr
    return _MethodSignature(
        parameters=params,
        result=result,
        parameter_names=names,
        parameter_defaults=defaults,
        posonly_count=len(lam.args.posonlyargs),
        kwonly_count=len(kwonly),
    )


def _known_callable_signature(
    compiler: _CompilerBase,
    func: ast.expr,
    params: tuple[str, ...],
    result: str,
) -> _MethodSignature | None:
    if isinstance(func, ast.Lambda):
        return _lambda_method_signature(func, params, result)
    if not isinstance(func, ast.Name) or compiler._current_function is None:
        return None
    rhs = _single_local_assignment(compiler._current_function, func.id)
    if isinstance(rhs, ast.Lambda):
        total = (
            len(rhs.args.posonlyargs)
            + len(rhs.args.args)
            + len(rhs.args.kwonlyargs)
        )
        if total == len(params):
            return _lambda_method_signature(rhs, params, result)
        return None
    if isinstance(rhs, ast.Name):
        binding = compiler._function_ref_binding(rhs.id, func)
        if binding is None:
            return None
        sig = binding[2]
        if len(sig.parameters) != len(params):
            return None
        return _MethodSignature(
            parameters=params,
            result=result,
            parameter_names=sig.parameter_names,
            parameter_defaults=sig.parameter_defaults,
            posonly_count=sig.posonly_count,
            kwonly_count=sig.kwonly_count,
            default_fields=sig.default_fields,
        )
    return None


def _dispatch_keyword_callable(
    compiler: _CompilerBase,
    node: ast.Call,
    internal: str,
    params: tuple[str, ...],
    result: str,
    *,
    emit: bool,
) -> str:
    sig = _known_callable_signature(compiler, node.func, params, result)
    if sig is None:
        raise compiler.error(node, "keyword arguments are unsupported")
    problem = _keyword_problem(node, allow_unpack=False)
    if problem is not None:
        raise compiler.error(node, problem)
    bound = _bind_call(node, sig)
    if isinstance(bound, str):
        msg = (
            "keyword arguments are unsupported"
            if bound == "nameless"
            else _failure_message(bound)
        )
        raise compiler.error(node, msg)
    if emit:
        return _emit_local_function_call(
            compiler, node, (internal, params, result), signature=sig
        )
    return result


def _dispatch_named_call(
    compiler: _CompilerBase, node: ast.Call, *, emit: bool
) -> str | None:
    found = _function_value_signature(compiler, node)
    if found is None:
        return None
    internal, params, result = found
    if _is_variadic_params(params):
        return (
            _emit_variadic_function_call(compiler, node, internal, result)
            if emit
            else result
        )
    if node.keywords:
        return _dispatch_keyword_callable(
            compiler, node, internal, params, result, emit=emit
        )
    if _has_starred(node):
        raise compiler.error(
            node, "starred arguments are unsupported on function values"
        )
    return _emit_local_function_call(compiler, node, found) if emit else result


def _emit_variadic_function_call(
    compiler: _CompilerBase, node: ast.Call, internal: str, result: str
) -> str:
    if isinstance(node.func, ast.Lambda):
        _ = compiler._emit_function_lambda(node.func, _variadic_fn_type(result))
    else:
        _ = compiler._expression(node.func)
    _emit_varargs(cast("_CallsMixin", compiler), _OBJECT, tuple(node.args), {})
    if node.keywords:
        pairs = tuple((kw.arg, kw.value) for kw in node.keywords)
        _emit_kwargs(cast("_CallsMixin", compiler), _OBJECT, pairs, {})
    else:
        compiler._instruction("aconst_null")
    compiler._instruction(
        f"invokevirtual {internal}/call([{_OBJECT}Ljava/util/LinkedHashMap;){result}"
    )
    return result


def _emit_local_function_call(
    compiler: _CompilerBase,
    node: ast.Call,
    fn: tuple[str, tuple[str, ...], str],
    *,
    signature: _MethodSignature | None = None,
) -> str:
    internal, params, result = fn
    if isinstance(node.func, ast.Lambda):
        _ = compiler._emit_function_lambda(
            node.func, _function_type(params, result)
        )
    else:
        _ = compiler._expression(node.func)
    if signature is not None:
        _emit_call_arguments(cast("_CallsMixin", compiler), node, signature)
    else:
        compiler._emit_arguments(node, params)
    compiler._instruction(f"invokevirtual {internal}/call({''.join(params)}){result}")
    return result
