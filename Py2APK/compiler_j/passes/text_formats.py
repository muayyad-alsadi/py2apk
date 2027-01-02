"""Pass-2 processors lowering str.format, format(), format_map, and % to f-strings."""

from __future__ import annotations

import ast
import copy
import importlib
import string
from collections.abc import Callable, Iterator
from dataclasses import dataclass
from typing import TYPE_CHECKING

from Py2APK.compiler_j.infer import expr_type_of
from Py2APK.compiler_j.passes.closures import _enclosing_context
from Py2APK.compiler_j.passes.scope import is_bound_locally, is_builtin_shadowed
from Py2APK.compiler_j.types import (
    _STRING,
    PercentPart,
    PercentSpec,
    _constant_annotation_descriptor,
    _parse_percent_template,
)

if TYPE_CHECKING:
    from Py2APK.compiler_j.passes.registry import Ctx

_FIELD_SPLIT: Callable[[str], tuple[str | int, Iterator[tuple[bool, str | int]]]] = (
    importlib.import_module("_string").formatter_field_name_split
)

_CONVERSIONS: dict[str, int] = {"s": 115, "r": 114, "a": 97}
_PCT_INT = frozenset("diuoxX")
_PCT_FLOAT = frozenset("eEfFgG")
_PCT_TEXT = frozenset("sra")


# --- Shared AST builders and helpers ---


def _is_trivial(node: ast.expr) -> bool:
    return isinstance(node, (ast.Constant, ast.Name)) or _literal_int(node) is not None


def _literal_int(node: ast.expr) -> int | None:
    if (
        isinstance(node, ast.Constant)
        and isinstance(node.value, int)
        and not isinstance(node.value, bool)
    ):
        return node.value
    if (
        isinstance(node, ast.UnaryOp)
        and isinstance(node.op, ast.USub)
        and isinstance(node.operand, ast.Constant)
        and isinstance(node.operand.value, int)
        and not isinstance(node.operand.value, bool)
    ):
        return -node.operand.value
    if (
        isinstance(node, ast.UnaryOp)
        and isinstance(node.op, ast.UAdd)
        and isinstance(node.operand, ast.Constant)
        and isinstance(node.operand.value, int)
        and not isinstance(node.operand.value, bool)
    ):
        return node.operand.value
    return None


def _with_holds(holds: list[ast.expr], expr: ast.expr) -> ast.expr:
    if not holds:
        return expr
    return ast.Subscript(
        value=ast.Tuple(elts=[*holds, expr], ctx=ast.Load()),
        slice=ast.Constant(-1),
        ctx=ast.Load(),
    )


def _merge_str_parts(parts: list[ast.expr]) -> list[ast.expr]:
    merged: list[ast.expr] = []
    for part in parts:
        if isinstance(part, ast.Constant) and isinstance(part.value, str):
            if part.value == "":
                continue
            if (
                merged
                and isinstance(merged[-1], ast.Constant)
                and isinstance(merged[-1].value, str)
            ):
                merged[-1] = ast.Constant(merged[-1].value + part.value)
                continue
        merged.append(part)
    return merged


def _joined_str(parts: list[ast.expr]) -> ast.expr:
    merged = _merge_str_parts(parts)
    if not merged:
        return ast.Constant("")
    if (
        len(merged) == 1
        and isinstance(merged[0], ast.Constant)
        and isinstance(merged[0].value, str)
    ):
        return merged[0]
    return ast.JoinedStr(values=merged)


def _spec_node(parts: list[ast.expr]) -> ast.JoinedStr | None:
    merged = _merge_str_parts(parts)
    return ast.JoinedStr(values=merged) if merged else None


def _call1(name: str, arg: ast.expr) -> ast.Call:
    return ast.Call(func=ast.Name(name, ast.Load()), args=[arg], keywords=[])


# --- Module-constant format template and spec resolution ---


def _is_mutable_str_global(name: str, ctx: Ctx) -> bool:
    if name not in ctx.global_names or ctx.module is None:
        return False
    for stmt in ctx.module.body:
        if (
            isinstance(stmt, ast.AnnAssign)
            and isinstance(stmt.target, ast.Name)
            and stmt.target.id == name
        ):
            return _constant_annotation_descriptor(stmt.annotation) == _STRING or (
                isinstance(stmt.value, ast.Constant)
                and isinstance(stmt.value.value, str)
            )
        if (
            isinstance(stmt, ast.Assign)
            and len(stmt.targets) == 1
            and isinstance(stmt.targets[0], ast.Name)
            and stmt.targets[0].id == name
        ):
            return isinstance(stmt.value, ast.Constant) and isinstance(
                stmt.value.value, str
            )
    return False


def _resolve_const_str(node: ast.expr, ctx: Ctx) -> str | None:
    if not isinstance(node, ast.Name):
        return None
    if node.id not in ctx.str_constants:
        return None
    if is_bound_locally(node.id, ctx):
        return None
    return ctx.str_constants[node.id]


def _is_mutable_str_global_ref(node: ast.expr, ctx: Ctx) -> bool:
    if not isinstance(node, ast.Name):
        return False
    if not _is_mutable_str_global(node.id, ctx):
        return False
    return not is_bound_locally(node.id, ctx)


def _const_at(value: str, origin: ast.AST) -> ast.Constant:
    return ast.copy_location(ast.Constant(value), origin)


def _template_name_expr(node: ast.AST, ctx: Ctx) -> ast.Name | None:
    if isinstance(node, ast.Call):
        if (
            isinstance(node.func, ast.Attribute)
            and node.func.attr in {"format", "format_map"}
            and isinstance(node.func.value, ast.Name)
        ):
            return node.func.value
        if (
            isinstance(node.func, ast.Name)
            and node.func.id == "format"
            and len(node.args) == 2
            and not node.keywords
            and isinstance(node.args[1], ast.Name)
            and not is_builtin_shadowed("format", ctx)
        ):
            return node.args[1]
        return None
    if (
        isinstance(node, ast.BinOp)
        and isinstance(node.op, ast.Mod)
        and isinstance(node.left, ast.Name)
    ):
        return node.left
    return None


def _has_const_spec_piece(spec: ast.JoinedStr, ctx: Ctx) -> bool:
    for piece in spec.values:
        if not (
            isinstance(piece, ast.FormattedValue)
            and piece.conversion == -1
            and piece.format_spec is None
            and isinstance(piece.value, ast.Name)
        ):
            continue
        if _resolve_const_str(piece.value, ctx) is not None:
            return True
    return False


def _resolve_or_reject_global(name_node: ast.Name, ctx: Ctx) -> ast.Constant | None:
    value = _resolve_const_str(name_node, ctx)
    if value is not None:
        return _const_at(value, name_node)
    return None


def _is_str_expr(expr: ast.expr, ctx: Ctx) -> bool:
    if isinstance(expr, ast.Constant) and isinstance(expr.value, str):
        return True
    if isinstance(expr, ast.JoinedStr):
        return True
    if isinstance(expr, ast.Name) and _is_mutable_str_global_ref(expr, ctx):
        return True
    known, local = _enclosing_context(ctx)
    ann = expr_type_of(expr, known, local)
    return isinstance(ann, ast.Name) and ann.id == "str"


def _is_bytes_expr(expr: ast.expr, ctx: Ctx) -> bool:
    if isinstance(expr, ast.Constant) and isinstance(expr.value, bytes):
        return True
    known, local = _enclosing_context(ctx)
    ann = expr_type_of(expr, known, local)
    return isinstance(ann, ast.Name) and ann.id == "bytes"


# --- Processor 0: module-constant format templates and specs ---


def is_const_template(node: ast.AST, ctx: Ctx) -> bool:
    if not ctx.str_constants:
        return False
    if isinstance(node, ast.FormattedValue):
        return isinstance(node.format_spec, ast.JoinedStr) and _has_const_spec_piece(
            node.format_spec, ctx
        )
    target = _template_name_expr(node, ctx)
    if target is None:
        return False
    return _resolve_const_str(target, ctx) is not None


def lower_const_template(node: ast.AST, ctx: Ctx) -> ast.AST:
    if isinstance(node, ast.FormattedValue) and isinstance(
        node.format_spec, ast.JoinedStr
    ):
        new_values: list[ast.expr] = []
        for piece in node.format_spec.values:
            if (
                isinstance(piece, ast.FormattedValue)
                and piece.conversion == -1
                and piece.format_spec is None
                and isinstance(piece.value, ast.Name)
            ):
                resolved = _resolve_const_str(piece.value, ctx)
                if resolved is not None:
                    new_values.append(_const_at(resolved, piece.value))
                    continue
            new_values.append(piece)
        node.format_spec.values = new_values
        return node
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr in {"format", "format_map"}
        and isinstance(node.func.value, ast.Name)
    ):
        folded = _resolve_or_reject_global(node.func.value, ctx)
        if folded is not None:
            node.func.value = folded
        return node
    if (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "format"
        and len(node.args) == 2
        and not node.keywords
        and isinstance(node.args[1], ast.Name)
    ):
        resolved = _resolve_const_str(node.args[1], ctx)
        if resolved is not None:
            node.args[1] = _const_at(resolved, node.args[1])
        return node
    if (
        isinstance(node, ast.BinOp)
        and isinstance(node.op, ast.Mod)
        and isinstance(node.left, ast.Name)
    ):
        folded = _resolve_or_reject_global(node.left, ctx)
        if folded is not None:
            node.left = folded
        return node
    return node


# --- Processor 1: format(x) and format(x, literal_spec) ---


def is_format_builtin(node: ast.AST, ctx: Ctx) -> bool:
    if not isinstance(node, ast.Call):
        return False
    if not (isinstance(node.func, ast.Name) and node.func.id == "format"):
        return False
    return not is_builtin_shadowed("format", ctx)


def lower_format_builtin(node: ast.AST, ctx: Ctx) -> ast.AST:
    if not isinstance(node, ast.Call):
        return node
    if node.keywords or any(isinstance(arg, ast.Starred) for arg in node.args):
        ctx.error(node, "format() does not support keyword or starred arguments")
    if not (1 <= len(node.args) <= 2):
        ctx.error(node, "format() takes 1 or 2 arguments")
    value = node.args[0]
    spec_ast: ast.expr | None = None
    if len(node.args) == 2:
        spec_arg = node.args[1]
        if isinstance(spec_arg, ast.Constant):
            if not isinstance(spec_arg.value, str):
                ctx.error(spec_arg, "format() format_spec must be a str")
            if spec_arg.value != "":
                spec_ast = ast.JoinedStr(values=[ast.Constant(spec_arg.value)])
        else:
            spec_ast = spec_arg
    return ast.JoinedStr(
        values=[ast.FormattedValue(value=value, conversion=-1, format_spec=spec_ast)]
    )


# --- Shared str.format / str.format_map parser ---


@dataclass
class _FormatField:
    """One parsed field reference from a ``str.format`` template."""

    root: int | str
    rest: tuple[tuple[bool, int | str], ...]


def _parse_field_path(
    field_name: str,
    node: ast.AST,
    ctx: Ctx,
    numbering: list[str | None],
    auto_idx: list[int],
    *,
    mapping_mode: bool,
) -> _FormatField:
    try:
        first, rest_iter = _FIELD_SPLIT(field_name)
        rest = tuple(rest_iter)
    except ValueError as exc:
        ctx.error(node, str(exc))
    if mapping_mode:
        if first == "":
            ctx.error(node, "format_map() does not allow empty field name")
        return _FormatField(root=str(first), rest=rest)
    if first == "":
        if numbering[0] == "manual":
            ctx.error(
                node,
                "cannot switch from manual field specification to automatic field numbering",
            )
        numbering[0] = "auto"
        root: int | str = auto_idx[0]
        auto_idx[0] += 1
        return _FormatField(root=root, rest=rest)
    if isinstance(first, int):
        if numbering[0] == "auto":
            ctx.error(
                node,
                "cannot switch from automatic field numbering to manual field specification",
            )
        numbering[0] = "manual"
        return _FormatField(root=first, rest=rest)
    return _FormatField(root=first, rest=rest)


def _apply_field_path(
    base: ast.expr, rest: tuple[tuple[bool, int | str], ...]
) -> ast.expr:
    expr = base
    for is_attr, key in rest:
        if is_attr:
            expr = ast.Attribute(value=expr, attr=str(key), ctx=ast.Load())
        else:
            expr = ast.Subscript(
                value=expr, slice=ast.Constant(key), ctx=ast.Load()
            )
    return expr


@dataclass(frozen=True)
class _ParsedFormatItem:
    literal: str
    field: _FormatField | None
    conversion: int
    spec_parts: tuple[str | _FormatField, ...]


def _parse_str_format_template(
    template: str,
    node: ast.AST,
    ctx: Ctx,
    *,
    mapping_mode: bool,
) -> list[_ParsedFormatItem]:
    formatter = string.Formatter()
    try:
        raw_items = list(formatter.parse(template))
    except ValueError as exc:
        ctx.error(node, str(exc))
    numbering: list[str | None] = [None]
    auto_idx: list[int] = [0]
    items: list[_ParsedFormatItem] = []
    for literal, field_name, format_spec, conversion in raw_items:
        if field_name is None:
            items.append(_ParsedFormatItem(literal, None, -1, ()))
            continue
        if conversion is None:
            conv_code = -1
        elif conversion in _CONVERSIONS:
            conv_code = _CONVERSIONS[conversion]
        else:
            ctx.error(node, f"unsupported format conversion {conversion!r}")
        field = _parse_field_path(
            field_name, node, ctx, numbering, auto_idx, mapping_mode=mapping_mode
        )
        spec_parts: list[str | _FormatField] = []
        if format_spec:
            try:
                sub_items = list(formatter.parse(format_spec))
            except ValueError as exc:
                ctx.error(node, str(exc))
            for sub_lit, sub_field, sub_spec, sub_conv in sub_items:
                if sub_lit:
                    spec_parts.append(sub_lit)
                if sub_field is None:
                    continue
                if sub_spec or sub_conv:
                    ctx.error(
                        node,
                        "nested format spec does not support conversion or sub-spec",
                    )
                spec_parts.append(
                    _parse_field_path(
                        sub_field,
                        node,
                        ctx,
                        numbering,
                        auto_idx,
                        mapping_mode=mapping_mode,
                    )
                )
        items.append(_ParsedFormatItem(literal, field, conv_code, tuple(spec_parts)))
    return items


# --- Processor 2: str.format ---


def _py2apk_call(
    name: str,
    args: list[ast.expr],
    ctx: Ctx,
    keywords: list[ast.keyword] | None = None,
) -> ast.Call:
    ctx.ensure_import("py2apk", name)
    return ast.Call(
        func=ast.Name(name, ast.Load()),
        args=args,
        keywords=[] if keywords is None else keywords,
    )


def is_str_format(node: ast.AST, ctx: Ctx) -> bool:
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "format"
        and _is_str_expr(node.func.value, ctx)
    )


def lower_str_format(node: ast.AST, ctx: Ctx) -> ast.AST:
    if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
        return node
    template_node = node.func.value
    has_unpack = any(isinstance(arg, ast.Starred) for arg in node.args) or any(
        kw.arg is None for kw in node.keywords
    )
    if (
        not (isinstance(template_node, ast.Constant) and isinstance(template_node.value, str))
        or has_unpack
    ):
        return _py2apk_call(
            "str_format", [template_node, *node.args], ctx, list(node.keywords)
        )

    all_args: list[ast.expr] = list(node.args)
    kw_index: dict[str, int] = {}
    for kw in node.keywords:
        if kw.arg is None:
            continue
        kw_index[kw.arg] = len(all_args)
        all_args.append(kw.value)

    items = _parse_str_format_template(
        template_node.value, template_node, ctx, mapping_mode=False
    )

    def resolve_index(field: _FormatField) -> int:
        if isinstance(field.root, int):
            if field.root < 0 or field.root >= len(node.args):
                ctx.error(
                    node,
                    f"replacement index {field.root} out of range for positional args",
                )
            return field.root
        idx = kw_index.get(field.root)
        if idx is None:
            ctx.error(node, f"missing keyword argument {field.root!r} in str.format()")
        return idx

    use_order: list[int] = []
    for item in items:
        if item.field is None:
            continue
        use_order.append(resolve_index(item.field))
        use_order.extend(
            resolve_index(sp) for sp in item.spec_parts if isinstance(sp, _FormatField)
        )

    holds, refs = _plan_arg_holds(all_args, use_order, ctx)
    return _with_holds(
        holds,
        _build_format_joined(
            items, lambda f: _apply_field_path(copy.deepcopy(refs[resolve_index(f)]), f.rest)
        ),
    )


def _plan_arg_holds(
    all_args: list[ast.expr], use_order: list[int], ctx: Ctx
) -> tuple[list[ast.expr], list[ast.expr]]:
    holds: list[ast.expr] = []
    refs: list[ast.expr] = list(all_args)
    if use_order == list(range(len(all_args))):
        return holds, refs
    counts = [0] * len(all_args)
    for idx in use_order:
        counts[idx] += 1
    for idx, arg in enumerate(all_args):
        if _is_trivial(arg):
            continue
        if counts[idx] == 0:
            holds.append(arg)
        else:
            name = ctx.new_name("fmt")
            holds.append(ast.NamedExpr(ast.Name(name, ast.Store()), arg))
            refs[idx] = ast.Name(name, ast.Load())
    return holds, refs


def _build_format_joined(
    items: list[_ParsedFormatItem],
    resolve_field: Callable[[_FormatField], ast.expr],
) -> ast.expr:
    parts: list[ast.expr] = []
    for item in items:
        if item.literal:
            parts.append(ast.Constant(item.literal))
        if item.field is None:
            continue
        spec_exprs: list[ast.expr] = [
            ast.Constant(sp)
            if isinstance(sp, str)
            else ast.FormattedValue(value=resolve_field(sp), conversion=-1, format_spec=None)
            for sp in item.spec_parts
        ]
        parts.append(
            ast.FormattedValue(
                value=resolve_field(item.field),
                conversion=item.conversion,
                format_spec=_spec_node(spec_exprs),
            )
        )
    return _joined_str(parts)


# --- Processor 3: str.format_map ---


def is_str_format_map(node: ast.AST, ctx: Ctx) -> bool:
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Attribute)
        and node.func.attr == "format_map"
        and _is_str_expr(node.func.value, ctx)
    )


def lower_str_format_map(node: ast.AST, ctx: Ctx) -> ast.AST:
    if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
        return node
    if node.keywords or len(node.args) != 1 or isinstance(node.args[0], ast.Starred):
        ctx.error(node, "str.format_map() takes exactly one mapping argument")
    template_node = node.func.value
    if not (isinstance(template_node, ast.Constant) and isinstance(template_node.value, str)):
        return _py2apk_call("str_format_map", [template_node, node.args[0]], ctx)
    mapping = node.args[0]
    items = _parse_str_format_template(
        template_node.value, template_node, ctx, mapping_mode=True
    )
    has_fields = any(item.field is not None for item in items)
    holds: list[ast.expr] = []
    map_ref: ast.expr = mapping
    if not isinstance(mapping, ast.Name):
        if has_fields:
            name = ctx.new_name("map")
            holds.append(ast.NamedExpr(ast.Name(name, ast.Store()), mapping))
            map_ref = ast.Name(name, ast.Load())
        elif not _is_trivial(mapping):
            holds.append(mapping)

    def build_map_expr(field: _FormatField) -> ast.expr:
        base: ast.expr = ast.Subscript(
            value=copy.deepcopy(map_ref),
            slice=ast.Constant(str(field.root)),
            ctx=ast.Load(),
        )
        return _apply_field_path(base, field.rest)

    parts: list[ast.expr] = []
    for item in items:
        if item.literal:
            parts.append(ast.Constant(item.literal))
        if item.field is None:
            continue
        spec_exprs: list[ast.expr] = []
        for sp in item.spec_parts:
            if isinstance(sp, str):
                spec_exprs.append(ast.Constant(sp))
            else:
                spec_exprs.append(
                    ast.FormattedValue(
                        value=build_map_expr(sp), conversion=-1, format_spec=None
                    )
                )
        parts.append(
            ast.FormattedValue(
                value=build_map_expr(item.field),
                conversion=item.conversion,
                format_spec=_spec_node(spec_exprs),
            )
        )
    return _with_holds(holds, _joined_str(parts))


# --- Processor 4: % mapping, %*, %.*, and %s/%r ---


def _try_parse_pct_template(template: str) -> list[PercentPart] | None:
    try:
        return _parse_percent_template(template, allow_extended=True)
    except ValueError:
        return None


def _tuple_arity(ann: ast.expr | None) -> int | None:
    """Return fixed tuple element count for ``tuple[T1, ...]``, or ``None``."""
    if not (
        isinstance(ann, ast.Subscript)
        and isinstance(ann.value, ast.Name)
        and ann.value.id == "tuple"
    ):
        return None
    sub = ann.slice
    if isinstance(sub, ast.Tuple):
        if (
            len(sub.elts) == 2
            and isinstance(sub.elts[1], ast.Constant)
            and sub.elts[1].value is Ellipsis
        ):
            return None
        if (
            len(sub.elts) == 1
            and isinstance(sub.elts[0], ast.Tuple)
            and not sub.elts[0].elts
        ):
            return 0
        return len(sub.elts)
    if isinstance(sub, ast.Constant) and sub.value is Ellipsis:
        return None
    return 1


def _tuple_arity_of(expr: ast.expr, ctx: Ctx) -> int | None:
    known, local = _enclosing_context(ctx)
    return _tuple_arity(expr_type_of(expr, known, local))


def _is_varlen_tuple_ann(ann: ast.expr | None) -> bool:
    if isinstance(ann, ast.Name) and ann.id == "tuple":
        return True
    if not (
        isinstance(ann, ast.Subscript)
        and isinstance(ann.value, ast.Name)
        and ann.value.id == "tuple"
    ):
        return False
    sub = ann.slice
    if isinstance(sub, ast.Tuple):
        return (
            len(sub.elts) == 2
            and isinstance(sub.elts[1], ast.Constant)
            and sub.elts[1].value is Ellipsis
        )
    return isinstance(sub, ast.Constant) and sub.value is Ellipsis


def _is_dynamic_pct_rhs(right: ast.expr, ctx: Ctx) -> bool:
    if isinstance(right, ast.Tuple):
        return any(isinstance(item, ast.Starred) for item in right.elts)
    known, local = _enclosing_context(ctx)
    return _is_varlen_tuple_ann(expr_type_of(right, known, local))


def _has_extended_pct_spec(parts: list[PercentPart]) -> bool:
    for part in parts:
        spec = part.spec
        if spec is None:
            continue
        if (
            spec.key is not None
            or spec.star_width
            or spec.star_precision
            or spec.conversion in {"s", "r"}
        ):
            return True
    return False


def is_percent_format(node: ast.AST, ctx: Ctx) -> bool:
    if not (isinstance(node, ast.BinOp) and isinstance(node.op, ast.Mod)):
        return False
    if not (isinstance(node.left, ast.Constant) and isinstance(node.left.value, str)):
        return False
    parts = _try_parse_pct_template(node.left.value)
    if parts is None:
        return False
    if _is_dynamic_pct_rhs(node.right, ctx) or isinstance(node.right, ast.Dict):
        return True
    if (
        not isinstance(node.right, ast.Tuple)
        and _tuple_arity_of(node.right, ctx) is not None
    ):
        return True
    return _has_extended_pct_spec(parts)


def _append_size(
    parts: list[ast.expr],
    static_val: int | None,
    dyn_expr: ast.expr | None,
    prefix: str = "",
) -> None:
    if dyn_expr is not None:
        if prefix:
            parts.append(ast.Constant(prefix))
        parts.append(ast.FormattedValue(dyn_expr, -1, None))
    elif static_val is not None:
        parts.append(ast.Constant(f"{prefix}{static_val}"))


def _pct_spec_parts(
    spec: PercentSpec,
    width_expr: ast.expr | None,
    prec_expr: ast.expr | None,
    node: ast.AST,
    ctx: Ctx,
    *,
    include_width: bool,
) -> tuple[int, ast.JoinedStr | None]:
    _ = (node, ctx)
    conv = spec.conversion
    left_align = "-" in spec.flags
    has_width = include_width and (spec.width is not None or width_expr is not None)

    if conv in _PCT_TEXT or conv == "c":
        parts: list[ast.expr] = []
        if has_width:
            parts.append(ast.Constant("<" if left_align else ">"))
            _append_size(parts, spec.width, width_expr)
        if conv in _PCT_TEXT:
            _append_size(parts, spec.precision, prec_expr, ".")
            return _CONVERSIONS[conv], _spec_node(parts)
        parts.append(ast.Constant("c"))
        return -1, _spec_node(parts)


    parts = []
    if include_width and left_align:
        parts.append(ast.Constant("<"))
    if "+" in spec.flags:
        parts.append(ast.Constant("+"))
    elif " " in spec.flags:
        parts.append(ast.Constant(" "))
    if "#" in spec.flags:
        parts.append(ast.Constant("#"))
    if include_width and "0" in spec.flags and not left_align:
        parts.append(ast.Constant("0"))
    if include_width:
        _append_size(parts, spec.width, width_expr)
    if conv in _PCT_FLOAT:
        _append_size(parts, spec.precision, prec_expr, ".")
    type_code = "d" if conv in {"d", "i", "u"} else conv
    parts.append(ast.Constant(type_code))
    return -1, _spec_node(parts)


def _clamp_precision(prec_expr: ast.expr) -> ast.expr:
    lit = _literal_int(prec_expr)
    if lit is not None:
        return ast.Constant(max(lit, 0))
    return ast.Call(
        func=ast.Name("max", ast.Load()),
        args=[prec_expr, ast.Constant(0)],
        keywords=[],
    )


def _pct_int_width_args(
    spec: PercentSpec, width_expr: ast.expr | None
) -> tuple[ast.expr, ast.expr, ast.expr]:
    """Return ``(width, align, zero)`` AST expressions for ``fmt_int``."""
    left_align = "-" in spec.flags
    zero_pad = "0" in spec.flags and not left_align
    if width_expr is None:
        return (
            ast.Constant(spec.width or 0),
            ast.Constant("<" if left_align else ""),
            ast.Constant(zero_pad),
        )
    lit_w = _literal_int(width_expr)
    if lit_w is not None:
        is_neg = lit_w < 0
        return (
            ast.Constant(-lit_w if is_neg else lit_w),
            ast.Constant("<" if (left_align or is_neg) else ""),
            ast.Constant(zero_pad and not is_neg),
        )
    is_neg_cmp = ast.Compare(copy.deepcopy(width_expr), [ast.Lt()], [ast.Constant(0)])
    align_node: ast.expr = (
        ast.Constant("<")
        if left_align
        else ast.IfExp(is_neg_cmp, ast.Constant("<"), ast.Constant(""))
    )
    zero_node: ast.expr = (
        ast.IfExp(copy.deepcopy(is_neg_cmp), ast.Constant(False), ast.Constant(True))
        if zero_pad
        else ast.Constant(False)
    )
    return _call1("abs", copy.deepcopy(width_expr)), align_node, zero_node


def _build_pct_int_precision(
    spec: PercentSpec,
    val_expr: ast.expr,
    width_expr: ast.expr | None,
    prec_expr: ast.expr | None,
    ctx: Ctx,
) -> ast.FormattedValue:
    """Lower ``%.*d`` / ``%*.3d`` integer precision via ``py2apk.fmt_int``."""
    ctx.ensure_import("py2apk", "fmt_int")
    sign = "+" if "+" in spec.flags else (" " if " " in spec.flags else "")
    kind = "d" if spec.conversion in {"d", "i", "u"} else spec.conversion
    w_node, align_node, zero_node = _pct_int_width_args(spec, width_expr)
    prec_node: ast.expr = (
        copy.deepcopy(prec_expr)
        if prec_expr is not None
        else ast.Constant(spec.precision if spec.precision is not None else -1)
    )
    call = ast.Call(
        func=ast.Name("fmt_int", ast.Load()),
        args=[
            val_expr,
            ast.Constant(" "),
            align_node,
            ast.Constant(sign),
            ast.Constant("#" in spec.flags),
            zero_node,
            w_node,
            ast.Constant(""),
            prec_node,
            ast.Constant(kind),
        ],
        keywords=[],
    )
    return ast.FormattedValue(call, -1, None)


def _build_pct_value_piece(
    spec: PercentSpec,
    val_expr: ast.expr,
    width_expr: ast.expr | None,
    prec_expr: ast.expr | None,
    node: ast.AST,
    ctx: Ctx,
    holds: list[ast.expr],
) -> ast.FormattedValue:
    is_star = spec.star_width or spec.star_precision
    if spec.conversion in {"d", "i", "u"}:
        val_expr = _call1("int", val_expr)
    elif is_star and spec.conversion in _PCT_FLOAT:
        val_expr = _call1("double", val_expr)

    if spec.conversion in _PCT_INT and (
        spec.precision is not None or prec_expr is not None
    ):
        return _build_pct_int_precision(spec, val_expr, width_expr, prec_expr, ctx)

    clamped_prec = None if prec_expr is None else _clamp_precision(prec_expr)
    left_align = "-" in spec.flags
    zero_pad = "0" in spec.flags and not left_align and spec.conversion not in _PCT_TEXT

    if spec.star_width and width_expr is not None:
        if zero_pad:
            lit_w = _literal_int(width_expr)
            if lit_w is not None and lit_w >= 0:
                conv_code, spec_ast = _pct_spec_parts(
                    spec, width_expr, clamped_prec, node, ctx, include_width=True
                )
                return ast.FormattedValue(val_expr, conv_code, spec_ast)
            if lit_w is None:
                pos_conv, pos_spec = _pct_spec_parts(
                    spec,
                    copy.deepcopy(width_expr),
                    clamped_prec,
                    node,
                    ctx,
                    include_width=True,
                )
                pos_f = ast.JoinedStr(
                    values=[
                        ast.FormattedValue(copy.deepcopy(val_expr), pos_conv, pos_spec)
                    ]
                )
                neg_conv, inner_spec = _pct_spec_parts(
                    spec,
                    None,
                    copy.deepcopy(clamped_prec),
                    node,
                    ctx,
                    include_width=False,
                )
                neg_body = ast.JoinedStr(
                    values=[ast.FormattedValue(val_expr, neg_conv, inner_spec)]
                )
                neg_f = ast.JoinedStr(
                    values=[
                        ast.FormattedValue(
                            neg_body,
                            -1,
                            _spec_node(
                                [
                                    ast.Constant("<"),
                                    ast.FormattedValue(
                                        ast.UnaryOp(
                                            ast.USub(), copy.deepcopy(width_expr)
                                        ),
                                        -1,
                                        None,
                                    ),
                                ]
                            ),
                        )
                    ]
                )
                cond = ast.Compare(
                    left=copy.deepcopy(width_expr),
                    ops=[ast.GtE()],
                    comparators=[ast.Constant(0)],
                )
                return ast.FormattedValue(ast.IfExp(cond, pos_f, neg_f), -1, None)

        # Format without width, then pad text so negative width aligns left.
        conv_code, inner_spec = _pct_spec_parts(
            spec, None, clamped_prec, node, ctx, include_width=False
        )
        body = ast.JoinedStr(
            values=[ast.FormattedValue(val_expr, conv_code, inner_spec)]
        )
        lit_w = _literal_int(width_expr)
        if left_align:
            if lit_w is not None:
                pad_spec = _spec_node([ast.Constant(f"<{abs(lit_w)}")])
            else:
                pad_spec = _spec_node(
                    [
                        ast.Constant("<"),
                        ast.FormattedValue(_call1("abs", width_expr), -1, None),
                    ]
                )
            return ast.FormattedValue(body, -1, pad_spec)
        if lit_w is not None:
            align = ">" if lit_w >= 0 else "<"
            pad_spec = _spec_node([ast.Constant(f"{align}{abs(lit_w)}")])
            return ast.FormattedValue(body, -1, pad_spec)

        # Dynamic width without '-' or '0': hold formatted body, branch on w >= 0.
        body_name = ctx.new_name("pad")
        holds.append(ast.NamedExpr(ast.Name(body_name, ast.Store()), body))
        pos_f = ast.JoinedStr(
            values=[
                ast.FormattedValue(
                    ast.Name(body_name, ast.Load()),
                    -1,
                    _spec_node(
                        [
                            ast.Constant(">"),
                            ast.FormattedValue(copy.deepcopy(width_expr), -1, None),
                        ]
                    ),
                )
            ]
        )
        neg_f = ast.JoinedStr(
            values=[
                ast.FormattedValue(
                    ast.Name(body_name, ast.Load()),
                    -1,
                    _spec_node(
                        [
                            ast.Constant("<"),
                            ast.FormattedValue(
                                ast.UnaryOp(ast.USub(), copy.deepcopy(width_expr)),
                                -1,
                                None,
                            ),
                        ]
                    ),
                )
            ]
        )
        cond = ast.Compare(
            left=copy.deepcopy(width_expr),
            ops=[ast.GtE()],
            comparators=[ast.Constant(0)],
        )
        return ast.FormattedValue(ast.IfExp(cond, pos_f, neg_f), -1, None)

    conv_code, spec_ast = _pct_spec_parts(
        spec, None, clamped_prec, node, ctx, include_width=True
    )
    return ast.FormattedValue(val_expr, conv_code, spec_ast)


def _lower_percent_mapping(
    node: ast.BinOp, parts: list[PercentPart], ctx: Ctx
) -> ast.expr:
    specs = [part.spec for part in parts if part.spec is not None]
    for spec in specs:
        if spec.key is None:
            ctx.error(
                node.left,
                "cannot mix mapping keys and positional placeholders in percent formatting",
            )
        if spec.star_width or spec.star_precision:
            ctx.error(
                node.left,
                "mapping keys cannot be combined with '*' width or precision",
            )
    mapping = node.right
    holds: list[ast.expr] = []
    map_ref: ast.expr = mapping
    if not isinstance(mapping, ast.Name):
        if specs:
            name = ctx.new_name("map")
            holds.append(ast.NamedExpr(ast.Name(name, ast.Store()), mapping))
            map_ref = ast.Name(name, ast.Load())
        elif not _is_trivial(mapping):
            holds.append(mapping)

    out_parts: list[ast.expr] = []
    for part in parts:
        if part.literal is not None:
            out_parts.append(ast.Constant(part.literal))
            continue
        if part.spec is None or part.spec.key is None:
            continue
        val_expr = ast.Subscript(
            value=copy.deepcopy(map_ref),
            slice=ast.Constant(part.spec.key),
            ctx=ast.Load(),
        )
        out_parts.append(
            _build_pct_value_piece(
                part.spec, val_expr, None, None, node, ctx, holds
            )
        )
    return _with_holds(holds, _joined_str(out_parts))


def _unpack_tuple_var_rhs(
    node: ast.BinOp, expected: int, arity: int, ctx: Ctx, holds: list[ast.expr]
) -> list[ast.expr]:
    if arity != expected:
        msg = (
            "not enough arguments for format string"
            if arity < expected
            else "not all arguments converted during string formatting"
        )
        ctx.error(node, msg)
    right = node.right
    if isinstance(right, ast.Name):
        base: ast.expr = right
    else:
        held_name = ctx.new_name("pct_tup")
        holds.append(ast.NamedExpr(ast.Name(held_name, ast.Store()), right))
        base = ast.Name(held_name, ast.Load())
    return [
        ast.Subscript(copy.deepcopy(base), ast.Constant(i), ast.Load())
        for i in range(arity)
    ]


def _unpack_pct_rhs(
    node: ast.BinOp, expected: int, ctx: Ctx, holds: list[ast.expr]
) -> list[ast.expr]:
    right = node.right
    if not isinstance(right, ast.Tuple):
        arity = _tuple_arity_of(right, ctx)
        if arity is not None:
            return _unpack_tuple_var_rhs(node, expected, arity, ctx, holds)
    items = list(right.elts) if isinstance(right, ast.Tuple) else [right]
    for item in items:
        if isinstance(item, ast.Starred):
            ctx.error(item, "starred expressions are not supported in percent formatting")
    if expected == 0 and isinstance(right, ast.Dict):
        return []
    if len(items) != expected:
        msg = (
            "not enough arguments for format string"
            if len(items) < expected
            else "not all arguments converted during string formatting"
        )
        ctx.error(node, msg)
    return items


def lower_percent_format(node: ast.AST, ctx: Ctx) -> ast.AST:
    if not isinstance(node, ast.BinOp):
        return node
    if not (isinstance(node.left, ast.Constant) and isinstance(node.left.value, str)):
        return node
    parts = _try_parse_pct_template(node.left.value)
    if parts is None:
        return node
    if _is_dynamic_pct_rhs(node.right, ctx):
        return _py2apk_call("percent_format", [node.left, node.right], ctx)

    specs = [part.spec for part in parts if part.spec is not None]
    if any(spec.key is not None for spec in specs):
        return _lower_percent_mapping(node, parts, ctx)

    if not specs and isinstance(node.right, ast.Dict):
        holds: list[ast.expr] = []
        if not _is_trivial(node.right):
            holds.append(node.right)
        literal = "".join(part.literal for part in parts if part.literal is not None)
        return _with_holds(holds, ast.Constant(literal))

    expected = sum(
        1 + int(s.star_width) + int(s.star_precision) for s in specs
    )
    holds: list[ast.expr] = []
    operands = _unpack_pct_rhs(node, expected, ctx, holds)

    # Hold all non-trivial operands left-to-right when any spec has dynamic '*'
    # so width, precision, and value run in exact CPython order.
    needs_pre_eval = any(s.star_width or s.star_precision for s in specs)
    refs: list[ast.expr] = []
    for op in operands:
        if needs_pre_eval and not _is_trivial(op):
            name = ctx.new_name("pct")
            holds.append(ast.NamedExpr(ast.Name(name, ast.Store()), op))
            refs.append(ast.Name(name, ast.Load()))
        else:
            refs.append(op)

    op_idx = 0
    out_parts: list[ast.expr] = []
    for part in parts:
        if part.literal is not None:
            out_parts.append(ast.Constant(part.literal))
            continue
        if part.spec is None:
            continue
        spec = part.spec
        width_expr: ast.expr | None = None
        prec_expr: ast.expr | None = None
        if spec.star_width:
            width_expr = refs[op_idx]
            op_idx += 1
        if spec.star_precision:
            prec_expr = refs[op_idx]
            op_idx += 1
        val_expr = refs[op_idx]
        op_idx += 1
        out_parts.append(
            _build_pct_value_piece(
                spec, val_expr, width_expr, prec_expr, node, ctx, holds
            )
        )
    return _with_holds(holds, _joined_str(out_parts))
