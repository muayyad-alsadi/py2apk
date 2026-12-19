"""Arithmetic, unary minus, conditionals, and format strings."""

from __future__ import annotations

import ast
from dataclasses import dataclass
from typing import Any, ClassVar

from Py2APK.compiler_j.base import _CompilerBase
from Py2APK.compiler_j.types import (
    _BOXED,
    _LOCALE,
    _STRING,
    _STRING_BUILDER,
    _UNBOXED,
    FormatPlan,
    FormatSpec,
    JasminCompilerError,
    PercentPart,
    PercentSpec,
    _converts_box,
    _Number,
    _parse_format_spec,
    _parse_percent_template,
    _plan_format_spec,
    _unboxed,
    _wider_number,
)

_OBJECT_ARRAY = "[Ljava/lang/Object;"
_FMT_STR_SIG = (
    "invokestatic py2apk/fmt_str"
    "(Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;II)Ljava/lang/String;"
)
_FMT_INT_SIG = (
    "invokestatic py2apk/fmt_int"
    "(ILjava/lang/String;Ljava/lang/String;Ljava/lang/String;ZZILjava/lang/String;ILjava/lang/String;)Ljava/lang/String;"
)
_FMT_FLOAT_SIG = (
    "invokestatic py2apk/fmt_float"
    "(DLjava/lang/String;Ljava/lang/String;Ljava/lang/String;ZZILjava/lang/String;ILjava/lang/String;)Ljava/lang/String;"
)
_FMT_CHAR_SIG = (
    "invokestatic py2apk/fmt_char"
    "(ILjava/lang/String;Ljava/lang/String;I)Ljava/lang/String;"
)
_FMT_PCT_CHAR_STR_SIG = (
    "invokestatic py2apk/fmt_pct_char_str"
    "(Ljava/lang/String;Ljava/lang/String;Ljava/lang/String;I)Ljava/lang/String;"
)
_FMT_BOOL_SIG = "invokestatic py2apk/fmt_bool(Z)Ljava/lang/String;"
_FMT_REPR_STR_SIG = (
    "invokestatic py2apk/fmt_repr_str(Ljava/lang/String;Z)Ljava/lang/String;"
)
_FMT_NONNEG_SIG = "invokestatic py2apk/fmt_nonneg(I)I"
_FMT_FLOAT_TO_INT_SIG = "invokestatic py2apk/fmt_float_to_int(D)I"
_FMT_F2D_SIG = "invokestatic py2apk/fmt_f2d(F)D"
_PERCENT_CODES = {"s": 115, "r": 114, "a": 97}
_PERCENT_INT_CONVERSIONS = frozenset("diuoxX")


@dataclass(frozen=True)
class _FStringPiece:
    value: ast.expr
    descriptor: str
    conversion: int = -1
    plan: FormatPlan | None = None


@dataclass(frozen=True)
class _HeldSpec:
    """Locals that hold nested width and precision, already range-checked."""

    width: str | None = None
    precision: str | None = None


_NO_HELD = _HeldSpec()


class _ExprMixin(_CompilerBase):
    EXPR_HANDLERS: ClassVar[dict[type[Any], str]] = {
        ast.BinOp: "_yield_or_add",
        ast.Yield: "_yield_or_add",
        ast.JoinedStr: "_joined_string",
        ast.IfExp: "_conditional",
        _Number: "_plain_number",
    }
    TYPE_HANDLERS: ClassVar[dict[type[Any], str]] = {
        ast.BinOp: "_type_of_binop",
        ast.JoinedStr: "_type_of_joined",
        ast.IfExp: "_conditional_type",
        _Number: "_plain_number_type",
    }
    UNARY_HANDLERS: ClassVar[dict[type[Any], tuple[str, str]]] = {
        ast.USub: ("_unary_minus", "_unary_minus_type")
    }

    def _plain_number(self, node: _Number) -> str:
        return self._number(node.value)

    def _plain_number_type(self, node: _Number) -> str:
        return self._number_type(node.value)

    def _unary_minus(self, node: ast.UnaryOp) -> str:
        actual = self._number(node.operand)
        if actual != "I":
            raise self.error(node, "unary minus needs an int")
        self._instruction("ineg")
        return "I"

    def _unary_minus_type(self, node: ast.UnaryOp) -> str:
        if self._number_type(node.operand) != "I":
            raise self.error(node, "unary minus needs an int")
        return "I"

    def _type_of_joined(self, _node: ast.JoinedStr) -> str:
        return _STRING

    def _numeric_kind(
        self, node: ast.AST, op: ast.operator, left: str, right: str
    ) -> str:
        """Return ``I`` or ``F`` for a numeric binop. ``/`` is always ``F``."""
        if left not in {"I", "F"} or right not in {"I", "F"}:
            raise self.error(node, "arithmetic needs int or float")
        if isinstance(op, ast.Div):
            return "F"
        if type(op) in {ast.BitOr, ast.BitAnd, ast.BitXor} and left == right == "I":
            return "I"
        promoted = left == "F" or right == "F"
        if type(op) in {ast.Add, ast.Sub, ast.Mult, ast.FloorDiv, ast.Mod}:
            if left == "I" and right == "I":
                return "I"
            if promoted:
                return "F"
        raise self.error(node, "arithmetic needs int or float")

    def _emit_as_float(self, node: ast.expr) -> None:
        descriptor = self._number(node)
        if descriptor == "I":
            self._instruction("i2f")
            return
        if descriptor == "F":
            return
        raise self.error(node, "arithmetic needs int or float")

    def _emit_float_floor(self, node: ast.AST) -> None:
        """Replace two ``F`` values with their floor quotient as ``F``."""
        self._instruction("fdiv")
        self._instruction("f2d")
        signature = self._require_method(
            "java/lang/Math",
            "floor",
            ("D",),
            static=True,
            node=node,
        )
        self._invoke(signature, "floor")
        self._instruction("d2f")

    def _park_float(self) -> int:
        slot = self.next_local
        self.next_local += 1
        self._instruction(f"fstore {slot}")
        return slot

    def _emit_float_mod(self, node: ast.BinOp) -> None:
        """Python ``%`` is ``a - (a // b) * b``. ``frem`` keeps the dividend sign."""
        self._emit_as_float(node.left)
        left_slot = self._park_float()
        self._emit_as_float(node.right)
        right_slot = self._park_float()
        self._instruction(f"fload {left_slot}")
        self._instruction(f"fload {right_slot}")
        self._emit_float_floor(node)
        quotient = self._park_float()
        self._instruction(f"fload {left_slot}")
        self._instruction(f"fload {quotient}")
        self._instruction(f"fload {right_slot}")
        self._instruction("fmul")
        self._instruction("fsub")

    def _emit_int_binop(self, node: ast.BinOp) -> str:
        left = self._number(node.left)
        right = self._number(node.right)
        if left != "I" or right != "I":
            raise self.error(node, "arithmetic needs int or float")
        opcode = {
            ast.Add: "iadd",
            ast.Sub: "isub",
            ast.Mult: "imul",
            ast.FloorDiv: "idiv",
            ast.Mod: "irem",
            ast.BitOr: "ior",
            ast.BitAnd: "iand",
            ast.BitXor: "ixor",
        }.get(type(node.op))
        if opcode is None:
            raise self.error(node, "arithmetic needs int or float")
        self._instruction(opcode)
        return "I"

    def _emit_float_binop(self, node: ast.BinOp) -> str:
        if isinstance(node.op, ast.Mod):
            self._emit_float_mod(node)
            return "F"
        self._emit_as_float(node.left)
        self._emit_as_float(node.right)
        if isinstance(node.op, ast.FloorDiv):
            self._emit_float_floor(node)
            return "F"
        opcode = {
            ast.Add: "fadd",
            ast.Sub: "fsub",
            ast.Mult: "fmul",
            ast.Div: "fdiv",
        }.get(type(node.op))
        if opcode is None:
            raise self.error(node, "arithmetic needs int or float")
        self._instruction(opcode)
        return "F"

    def _yield_or_add(self, node: ast.expr) -> str:
        if isinstance(node, ast.Yield):
            raise self.error(node, "yield expressions are unsupported")
        if not isinstance(node, ast.BinOp):
            raise self.error(node, f"unsupported expression {type(node).__name__}")
        left = self._number_type(node.left)
        if isinstance(node.op, ast.Mod):
            if left == _STRING:
                return _emit_percent_format(self, node)
            if left == "[B":
                raise self.error(node, "bytes percent formatting is not supported")
        right = self._number_type(node.right)
        if isinstance(node.op, ast.Add) and left == _STRING and right == _STRING:
            _ = self._expression(node.left)
            _ = self._expression(node.right)
            self._instruction(
                "invokevirtual java/lang/String/concat(Ljava/lang/String;)Ljava/lang/String;"
            )
            return _STRING
        if self._numeric_kind(node, node.op, left, right) == "I":
            return self._emit_int_binop(node)
        return self._emit_float_binop(node)

    def _joined_string(self, node: ast.JoinedStr) -> str:
        pieces = self._string_pieces(node)
        has_spec = any(
            piece.plan is not None or piece.conversion != -1 for piece in pieces
        )
        if not has_spec:
            return self._builder_string(pieces)
        if _can_single_java_format(pieces):
            return self._format_string(pieces)
        return self._builder_string(pieces)

    def _string_pieces(self, node: ast.JoinedStr) -> list[_FStringPiece]:
        return _collect_string_pieces(self, node)

    def _format_spec(self, node: ast.FormattedValue) -> FormatSpec:
        return _parse_formatted_value_spec(self, node)

    def _check_format_type(
        self, node: ast.AST, spec: FormatSpec, descriptor: str
    ) -> FormatPlan:
        try:
            return _plan_format_spec(spec, descriptor)
        except ValueError as exc:
            raise self.error(node, str(exc)) from exc

    def _builder_string(self, pieces: list[_FStringPiece]) -> str:
        init = self._require_method(_STRING_BUILDER, "<init>", (), static=False)
        self._instruction(f"new {_STRING_BUILDER}")
        self._instruction("dup")
        self._instruction(f"invokespecial {_STRING_BUILDER}/<init>{init.descriptor}")
        for piece in pieces:
            parameter = _emit_builder_piece(self, piece)
            signature = self._require_method(
                _STRING_BUILDER, "append", (parameter,), static=False
            )
            self._invoke(signature, "append")
        finished = self._require_method(_STRING_BUILDER, "toString", (), static=False)
        self._invoke(finished, "toString")
        return _STRING

    def _append_parameter(self, actual: str, expected: str) -> str:
        descriptor = actual or expected
        if descriptor in {"I", "Z", "F", "D", "J", _STRING}:
            return descriptor
        if descriptor != "null" and self._compatible(
            descriptor, "Ljava/lang/CharSequence;"
        ):
            return "Ljava/lang/CharSequence;"
        if descriptor == "null" or descriptor.startswith(("L", "[")):
            return "Ljava/lang/Object;"
        raise JasminCompilerError(f"cannot append type {descriptor}")

    def _format_string(self, pieces: list[_FStringPiece]) -> str:
        pattern: list[str] = []
        fields: list[ast.expr] = []
        for piece in pieces:
            if (
                isinstance(piece.value, ast.Constant)
                and isinstance(piece.value.value, str)
                and piece.plan is None
                and piece.conversion == -1
            ):
                pattern.append(piece.value.value.replace("%", "%%"))
                continue
            conv = (
                "%s"
                if piece.plan is None or piece.plan.java_pattern is None
                else piece.plan.java_pattern
            )
            pattern.append(conv)
            fields.append(piece.value)
        return _emit_root_format(self, "".join(pattern), fields)


    def _conditional_type(self, node: ast.IfExp) -> str:
        self._declare_named(node.test)
        return self._common_type(
            node, self._type_of(node.body), self._type_of(node.orelse)
        )

    def _common_type(self, node: ast.AST, left: str, right: str) -> str:
        if left == right or self._compatible(right, left):
            return left
        if self._compatible(left, right):
            return right
        if "null" in {left, right}:
            boxed = _BOXED.get(right if left == "null" else left)
            if boxed is not None:
                return boxed
        if _converts_box(left, right):
            return left if left in _UNBOXED else right
        wider = _wider_number(left, right)
        if wider is None:
            raise self.error(node, f"conditional arms have types {left} and {right}")
        return wider

    def _conditional(self, node: ast.IfExp, wanted: str | None = None) -> str:
        result = wanted or self._conditional_type(node)
        else_label = self._label("else")
        end_label = self._label("endif")
        self._condition_jump_false(node.test, else_label)
        self._fit_conditional(node.body, result)
        self._instruction(f"goto {end_label}")
        self._instruction(f"{else_label}:", indented=False)
        self._fit_conditional(node.orelse, result)
        self._instruction(f"{end_label}:", indented=False)
        return result

    def _fit_conditional(self, node: ast.expr, result: str) -> None:
        produced = self._expression_as(node, result)
        if produced == result or produced == "null":
            return
        if not self._compatible(produced, result):
            raise self.error(
                node, f"conditional arm has type {produced}, expected {result}"
            )
        if produced.startswith("L") and result.startswith("L"):
            self._instruction(f"checkcast {result[1:-1]}")

    def _type_of_binop(self, node: ast.BinOp) -> str:
        left = self._number_type(node.left)
        if isinstance(node.op, ast.Mod):
            if left == _STRING:
                _ = _validate_percent_format(self, node)
                return _STRING
            if left == "[B":
                raise self.error(node, "bytes percent formatting is not supported")
        right = self._number_type(node.right)
        if isinstance(node.op, ast.Add) and left == _STRING and right == _STRING:
            return _STRING
        return self._numeric_kind(node, node.op, left, right)


def _is_literal_piece(piece: _FStringPiece) -> bool:
    return (
        isinstance(piece.value, ast.Constant)
        and isinstance(piece.value.value, str)
        and piece.plan is None
        and piece.conversion == -1
    )


def _can_single_java_format(pieces: list[_FStringPiece]) -> bool:
    for piece in pieces:
        if _is_literal_piece(piece):
            continue
        if piece.conversion != -1:
            return False
        if piece.plan is None:
            if piece.descriptor in {"Z", "null"} or piece.descriptor in _UNBOXED:
                return False
            continue
        if piece.plan.kind != "java" or piece.plan.java_pattern is None:
            return False
    return True


def _is_empty_spec(spec: ast.expr) -> bool:
    if isinstance(spec, ast.Constant) and isinstance(spec.value, str):
        return spec.value == ""
    if isinstance(spec, ast.JoinedStr):
        return all(
            isinstance(part, ast.Constant)
            and isinstance(part.value, str)
            and part.value == ""
            for part in spec.values
        )
    return False


def _check_conversion_type(
    compiler: _ExprMixin, node: ast.AST, conversion: int, descriptor: str
) -> None:
    if conversion == 115:
        if descriptor in {_STRING, "I", "F", "D", "Z", "null"}:
            return
        raise compiler.error(
            node, f"!s conversion is not supported for type {descriptor}"
        )
    if descriptor in {_STRING, "I", "Z", "null"}:
        return
    flag = "!r" if conversion == 114 else "!a"
    raise compiler.error(
        node, f"{flag} conversion is not supported for type {descriptor}"
    )


def _check_nested_spec_types(compiler: _ExprMixin, spec: FormatSpec) -> None:
    if spec.width_expr is not None:
        actual = compiler._number_type(spec.width_expr)
        if actual != "I":
            raise compiler.error(
                spec.width_expr, f"nested format width requires int, got {actual}"
            )
    if spec.precision_expr is not None:
        actual = compiler._number_type(spec.precision_expr)
        if actual != "I":
            raise compiler.error(
                spec.precision_expr,
                f"nested format precision requires int, got {actual}",
            )


def _parse_formatted_value_spec(
    compiler: _ExprMixin, node: ast.FormattedValue
) -> FormatSpec:
    spec = node.format_spec
    if spec is None:
        return FormatSpec()
    tokens: list[str | ast.FormattedValue] = []
    if isinstance(spec, ast.Constant) and isinstance(spec.value, str):
        tokens.append(spec.value)
    elif isinstance(spec, ast.JoinedStr):
        for part in spec.values:
            if isinstance(part, ast.Constant) and isinstance(part.value, str):
                tokens.append(part.value)
            elif isinstance(part, ast.FormattedValue):
                tokens.append(part)
            else:
                raise compiler.error(part, "unsupported nested format spec piece")
    else:
        raise compiler.error(node, "unsupported format spec expression")
    try:
        return _parse_format_spec(tokens)
    except ValueError as exc:
        raise compiler.error(node, str(exc)) from exc


def _collect_string_pieces(
    compiler: _ExprMixin, node: ast.JoinedStr
) -> list[_FStringPiece]:
    pieces: list[_FStringPiece] = []
    for value in node.values:
        if isinstance(value, ast.Constant) and isinstance(value.value, str):
            pieces.append(_FStringPiece(value=value, descriptor=_STRING))
        elif isinstance(value, ast.FormattedValue):
            pieces.append(_formatted_piece(compiler, value))
        else:
            raise compiler.error(value, "unsupported f-string piece")
    return pieces


def _formatted_piece(
    compiler: _ExprMixin, value: ast.FormattedValue
) -> _FStringPiece:
    conversion = value.conversion
    if conversion not in {-1, 115, 114, 97}:
        raise compiler.error(value, f"unsupported format conversion {conversion!r}")
    has_spec = value.format_spec is not None and not _is_empty_spec(value.format_spec)
    descriptor = compiler._type_of(value.value)
    if descriptor in _UNBOXED and conversion == 115:
        conversion = -1  # The text of a number and of None is already str().
    if has_spec:
        descriptor = _unboxed(descriptor)
    if conversion != -1:
        _check_conversion_type(compiler, value, conversion, descriptor)
    plan = None
    spec = compiler._format_spec(value)
    if has_spec:
        _check_nested_spec_types(compiler, spec)
        formatted = descriptor if conversion == -1 else _STRING
        plan = compiler._check_format_type(value, spec, formatted)
    return _FStringPiece(
        value=value.value, descriptor=descriptor, conversion=conversion, plan=plan
    )


def _emit_conversion(compiler: _ExprMixin, conversion: int, descriptor: str) -> None:
    if descriptor == "null":
        compiler._instruction("pop")
        _ = compiler._constant(ast.Constant(value="None"))
        return
    if descriptor == "Z":
        compiler._instruction(_FMT_BOOL_SIG)
        return
    if descriptor == _STRING:
        if conversion == 115:
            return
        compiler._emit_int(1 if conversion == 97 else 0)
        compiler._instruction(_FMT_REPR_STR_SIG)
        return
    if descriptor in {"I", "F", "D"}:
        _emit_static_call(compiler, "java/lang/String", "valueOf", (descriptor,))
        return
    raise JasminCompilerError(f"cannot convert type {descriptor}")


def _emit_static_call(
    compiler: _ExprMixin, owner: str, name: str, arguments: tuple[str, ...]
) -> None:
    """Call a static Java method that the project's ``jars.db`` lists."""
    signature = compiler._require_method(owner, name, arguments, static=True)
    declaring = signature.owner or owner
    compiler._instruction(f"invokestatic {declaring}/{name}{signature.descriptor}")


def _emit_locale_root(compiler: _ExprMixin) -> None:
    found = compiler.catalog.field("java/util/Locale", "ROOT")
    if found is None or not found[1]:
        raise JasminCompilerError("unknown static field java/util/Locale.ROOT")
    compiler._instruction(f"getstatic java/util/Locale/ROOT {found[0]}")


def _emit_root_format_call(compiler: _ExprMixin) -> None:
    _emit_static_call(
        compiler, "java/lang/String", "format", (_LOCALE, _STRING, _OBJECT_ARRAY)
    )


def _emit_root_format(
    compiler: _ExprMixin, pattern: str, values: list[ast.expr]
) -> str:
    """``String.format(Locale.ROOT, pattern, values)``; values run left to right."""
    _emit_locale_root(compiler)
    _ = compiler._constant(ast.Constant(value=pattern))
    _ = compiler._constant(ast.Constant(value=len(values)))
    compiler._instruction("anewarray java/lang/Object")
    for index, value in enumerate(values):
        compiler._instruction("dup")
        _ = compiler._constant(ast.Constant(value=index))
        compiler._box(compiler._expression(value))
        compiler._instruction("aastore")
    _emit_root_format_call(compiler)
    return _STRING


def _emit_as_double(compiler: _ExprMixin, descriptor: str) -> None:
    """Widen to ``D``. A ``float`` widens through its shortest decimal text."""
    if descriptor in {"I", "Z"}:
        compiler._instruction("i2d")
    elif descriptor == "F":
        compiler._instruction(_FMT_F2D_SIG)


def _hold_spec_size(compiler: _ExprMixin, expr: ast.expr | None) -> str | None:
    if expr is None:
        return None
    _ = compiler._expression(expr)
    compiler._instruction(_FMT_NONNEG_SIG)
    return compiler._hold_temp("I")


def _hold_nested_spec(
    compiler: _ExprMixin, spec: FormatSpec, descriptor: str
) -> _HeldSpec:
    """Store the value, then run nested width and precision once, left to right."""
    if spec.width_expr is None and spec.precision_expr is None:
        return _NO_HELD
    value = compiler._hold_temp(descriptor)
    width = _hold_spec_size(compiler, spec.width_expr)
    precision = _hold_spec_size(compiler, spec.precision_expr)
    compiler._load_local(value)
    return _HeldSpec(width=width, precision=precision)


def _emit_spec_size(
    compiler: _ExprMixin, held: str | None, literal: int | None, default: int
) -> None:
    if held is not None:
        compiler._load_local(held)
        return
    compiler._emit_int(default if literal is None else literal)


def _emit_pad_args(
    compiler: _ExprMixin, spec: FormatSpec, held: _HeldSpec, default_align: str
) -> None:
    """Push fill, align, and width: the padding arguments every text helper takes."""
    _ = compiler._constant(ast.Constant(value=spec.fill))
    _ = compiler._constant(ast.Constant(value=spec.align or default_align))
    _emit_spec_size(compiler, held.width, spec.width, 0)


def _emit_str_helper(compiler: _ExprMixin, spec: FormatSpec, held: _HeldSpec) -> None:
    _emit_pad_args(compiler, spec, held, "<")
    _emit_spec_size(compiler, held.precision, spec.precision, -1)
    compiler._instruction(_FMT_STR_SIG)


def _emit_char_helper(
    compiler: _ExprMixin, spec: FormatSpec, held: _HeldSpec, signature: str
) -> None:
    _emit_pad_args(compiler, spec, held, ">")
    compiler._instruction(signature)


def _emit_number_helper(
    compiler: _ExprMixin, spec: FormatSpec, held: _HeldSpec, kind: str, signature: str
) -> None:
    """Push the shared ``fmt_int``/``fmt_float`` arguments after the value."""
    _ = compiler._constant(ast.Constant(value=spec.fill))
    _ = compiler._constant(ast.Constant(value=spec.align))
    _ = compiler._constant(ast.Constant(value=spec.sign))
    compiler._emit_int(1 if spec.alt else 0)
    compiler._emit_int(1 if spec.zero else 0)
    _emit_spec_size(compiler, held.width, spec.width, 0)
    _ = compiler._constant(ast.Constant(value=spec.grouping))
    _emit_spec_size(compiler, held.precision, spec.precision, -1)
    _ = compiler._constant(ast.Constant(value=kind))
    compiler._instruction(signature)


def _emit_java_plan(compiler: _ExprMixin, pattern: str, descriptor: str) -> None:
    """Wrap the value on the stack in ``String.format(Locale.ROOT, pattern, ...)``."""
    compiler._box(descriptor)
    compiler._instruction("iconst_1")
    compiler._instruction("anewarray java/lang/Object")
    compiler._instruction("dup_x1")
    compiler._instruction("swap")
    compiler._instruction("iconst_0")
    compiler._instruction("swap")
    compiler._instruction("aastore")
    _emit_locale_root(compiler)
    compiler._instruction("swap")
    _ = compiler._constant(ast.Constant(value=pattern))
    compiler._instruction("swap")
    _emit_root_format_call(compiler)


def _emit_plan_value(
    compiler: _ExprMixin, plan: FormatPlan, descriptor: str, held: _HeldSpec
) -> None:
    spec = plan.spec
    if plan.kind == "java" and plan.java_pattern is not None:
        _emit_java_plan(compiler, plan.java_pattern, descriptor)
        return
    if plan.kind == "fmt_str":
        _emit_str_helper(compiler, spec, held)
        return
    if plan.kind == "fmt_char":
        _emit_char_helper(compiler, spec, held, _FMT_CHAR_SIG)
        return
    if plan.kind == "fmt_int":
        _emit_number_helper(compiler, spec, held, spec.type_code or "d", _FMT_INT_SIG)
        return
    if plan.kind != "fmt_float":
        raise JasminCompilerError(f"unsupported format plan {plan.kind!r}")
    _emit_as_double(compiler, descriptor)
    if spec.type_code == "%":
        compiler._instruction("ldc2_w 100.0")
        compiler._instruction("dmul")
    _emit_number_helper(compiler, spec, held, spec.type_code, _FMT_FLOAT_SIG)


def _emit_optional_bool(compiler: _ExprMixin, actual: str) -> str:
    """Change a ``bool | None`` to ``True``, ``False``, or ``None``."""
    known = compiler._label("known")
    done = compiler._label("named")
    compiler._instruction("dup")
    compiler._instruction(f"ifnonnull {known}")
    compiler._instruction("pop")
    compiler._instruction('ldc "None"')
    compiler._instruction(f"goto {done}")
    compiler._instruction(f"{known}:", indented=False)
    _ = compiler._unbox(actual)
    compiler._instruction(_FMT_BOOL_SIG)
    compiler._instruction(f"{done}:", indented=False)
    return _STRING


def _emit_builder_piece(compiler: _ExprMixin, piece: _FStringPiece) -> str:
    if _is_literal_piece(piece) and isinstance(piece.value, ast.Constant):
        _ = compiler._constant(piece.value)
        return _STRING
    actual = compiler._expression(piece.value)
    if piece.plan is not None:
        actual = compiler._unbox(actual)
    if piece.conversion != -1:
        _emit_conversion(compiler, piece.conversion, actual)
        actual = _STRING
    if piece.plan is not None:
        held = _hold_nested_spec(compiler, piece.plan.spec, actual)
        _emit_plan_value(compiler, piece.plan, actual, held)
        return _STRING
    if actual == "Z":
        compiler._instruction(_FMT_BOOL_SIG)
        return _STRING
    if actual == "null":
        compiler._instruction("pop")
        _ = compiler._constant(ast.Constant(value="None"))
        return _STRING
    if actual == _BOXED["Z"]:
        return _emit_optional_bool(compiler, actual)
    compiler._name_none(actual)
    return compiler._append_parameter(actual, piece.descriptor)


def _percent_operands(
    compiler: _ExprMixin, node: ast.BinOp, expected: int
) -> list[ast.expr]:
    right = node.right
    if isinstance(right, ast.Tuple):
        for element in right.elts:
            if isinstance(element, ast.Starred):
                raise compiler.error(
                    element,
                    "starred expressions are not supported in percent formatting",
                )
        if len(right.elts) < expected:
            raise compiler.error(node, "not enough arguments for format string")
        if len(right.elts) > expected:
            raise compiler.error(
                node, "not all arguments converted during string formatting"
            )
        return list(right.elts)
    if expected == 0:
        raise compiler.error(
            node, "not all arguments converted during string formatting"
        )
    if expected > 1:
        raise compiler.error(node, "not enough arguments for format string")
    return [right]


def _check_percent_operand(
    compiler: _ExprMixin, node: ast.AST, spec: PercentSpec, descriptor: str
) -> None:
    conv = spec.conversion
    if descriptor in {"I", "Z"}:
        return
    if descriptor in {"F", "D"}:
        if conv in {"s", "d", "i", "u", "e", "E", "f", "F", "g", "G"}:
            return
        raise compiler.error(
            node, f"percent conversion %{conv} is not supported for float"
        )
    if descriptor == _STRING:
        if conv in {"s", "r", "a", "c"}:
            return
        raise compiler.error(
            node, f"percent conversion %{conv} is not supported for str"
        )
    if descriptor == "null":
        if conv in {"s", "r", "a"}:
            return
        raise compiler.error(
            node, f"percent conversion %{conv} is not supported for None"
        )
    raise compiler.error(
        node, f"percent formatting is not supported for type {descriptor}"
    )


def _validate_percent_format(
    compiler: _ExprMixin, node: ast.BinOp
) -> tuple[list[PercentPart], list[tuple[PercentSpec, ast.expr, str]]]:
    if not (isinstance(node.left, ast.Constant) and isinstance(node.left.value, str)):
        raise compiler.error(
            node.left, "percent formatting requires a string literal template"
        )
    try:
        parts = _parse_percent_template(node.left.value)
    except ValueError as exc:
        raise compiler.error(node.left, str(exc)) from exc
    specs = [part.spec for part in parts if part.spec is not None]
    operands = _percent_operands(compiler, node, len(specs))
    bound: list[tuple[PercentSpec, ast.expr, str]] = []
    for spec, operand in zip(specs, operands, strict=True):
        descriptor = compiler._type_of(operand)
        _check_percent_operand(compiler, operand, spec, descriptor)
        bound.append((spec, operand, descriptor))
    return parts, bound


def _percent_java_pattern(spec: PercentSpec, descriptor: str) -> str | None:
    if descriptor == _STRING and spec.conversion == "s":
        if spec.width is None and spec.precision is None:
            return "%s"
        return None
    if (
        descriptor == "I"
        and spec.conversion in {"d", "i", "u"}
        and spec.precision is None
        and "#" not in spec.flags
    ):
        left_align = "-" in spec.flags
        zero = "0" in spec.flags and not left_align
        sign = "+" if "+" in spec.flags else (" " if " " in spec.flags else "")
        flags = ("-" if left_align else "") + sign + ("0" if zero else "")
        width_text = "" if spec.width is None else str(spec.width)
        return f"%{flags}{width_text}d"
    return None


def _percent_format_spec(spec: PercentSpec, *, numeric: bool) -> FormatSpec:
    """Map ``%`` flags onto the format spec model the helpers share."""
    left_align = "-" in spec.flags
    sign = "+" if "+" in spec.flags else (" " if " " in spec.flags else "")
    return FormatSpec(
        align="<" if left_align else ("" if numeric else ">"),
        sign=sign,
        alt="#" in spec.flags,
        zero="0" in spec.flags and not left_align,
        width=spec.width,
        precision=spec.precision,
    )


def _emit_percent_operand(
    compiler: _ExprMixin, spec: PercentSpec, operand: ast.expr
) -> None:
    actual = compiler._expression(operand)
    conv = spec.conversion
    if conv in _PERCENT_CODES:
        _emit_conversion(compiler, _PERCENT_CODES[conv], actual)
        if spec.width is not None or spec.precision is not None:
            text_spec = _percent_format_spec(spec, numeric=False)
            _emit_str_helper(compiler, text_spec, _NO_HELD)
        return
    if conv == "c":
        signature = _FMT_PCT_CHAR_STR_SIG if actual == _STRING else _FMT_CHAR_SIG
        text_spec = _percent_format_spec(spec, numeric=False)
        _emit_char_helper(compiler, text_spec, _NO_HELD, signature)
        return
    number_spec = _percent_format_spec(spec, numeric=True)
    if conv not in _PERCENT_INT_CONVERSIONS:
        _emit_as_double(compiler, actual)
        _emit_number_helper(compiler, number_spec, _NO_HELD, conv, _FMT_FLOAT_SIG)
        return
    if actual in {"F", "D"}:
        _emit_as_double(compiler, actual)
        compiler._instruction(_FMT_FLOAT_TO_INT_SIG)
    kind = "d" if conv in {"d", "i", "u"} else conv
    _emit_number_helper(compiler, number_spec, _NO_HELD, kind, _FMT_INT_SIG)


def _percent_pattern_text(parts: list[PercentPart], patterns: list[str]) -> str:
    pending = iter(patterns)
    return "".join(
        next(pending) if part.literal is None else part.literal.replace("%", "%%")
        for part in parts
    )


def _emit_percent_format(compiler: _ExprMixin, node: ast.BinOp) -> str:
    parts, bound = _validate_percent_format(compiler, node)
    if not bound:
        literal = "".join(part.literal for part in parts if part.literal is not None)
        _ = compiler._constant(ast.Constant(value=literal))
        return _STRING
    java_patterns = [
        pattern
        for spec, _operand, descriptor in bound
        if (pattern := _percent_java_pattern(spec, descriptor)) is not None
    ]
    if len(java_patterns) == len(bound):
        operands = [operand for _spec, operand, _descriptor in bound]
        pattern = _percent_pattern_text(parts, java_patterns)
        return _emit_root_format(compiler, pattern, operands)
    init = compiler._require_method(_STRING_BUILDER, "<init>", (), static=False)
    compiler._instruction(f"new {_STRING_BUILDER}")
    compiler._instruction("dup")
    compiler._instruction(f"invokespecial {_STRING_BUILDER}/<init>{init.descriptor}")
    append_str = compiler._require_method(
        _STRING_BUILDER, "append", (_STRING,), static=False
    )
    spec_index = 0
    for part in parts:
        if part.literal is not None:
            _ = compiler._constant(ast.Constant(value=part.literal))
            compiler._invoke(append_str, "append")
            continue
        spec, operand, _descriptor = bound[spec_index]
        spec_index += 1
        _emit_percent_operand(compiler, spec, operand)
        compiler._invoke(append_str, "append")
    finished = compiler._require_method(_STRING_BUILDER, "toString", (), static=False)
    compiler._invoke(finished, "toString")
    return _STRING
