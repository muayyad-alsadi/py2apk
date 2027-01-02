"""Arithmetic, unary minus, conditionals, and format strings."""

from __future__ import annotations

import ast
import math
from dataclasses import dataclass
from typing import Any, ClassVar

from Py2APK.compiler_j.base import _CompilerBase
from Py2APK.compiler_j.generic import (
    _OBJECT,
    _OBJECT_ARRAY,
    _array_of,
    _fixed_tuple,
    _is_empty_container,
    _is_tuple,
    _tuple_items,
    _tuple_of,
)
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
    _equality_width,
    _list_element,
    _literal_int,
    _negated_literal,
    _Number,
    _numeric,
    _parse_format_spec,
    _parse_percent_template,
    _plan_format_spec,
    _TextOf,
    _unboxed,
    _wide_literal,
    _wider_number,
)


def _boxed_beside_none(left: str, right: str) -> str | None:
    """Return the box of a number that is beside ``None``."""
    if "null" not in {left, right}:
        return None
    return _BOXED.get(right if left == "null" else left)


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
_FLOAT_TEXT_SIG = "invokestatic py2apk/float_text(D)Ljava/lang/String;"
_DOUBLE_MOD_SIG = "invokestatic py2apk/double_mod(DD)D"
_DOUBLE_FLOORDIV_SIG = "invokestatic py2apk/double_floordiv(DD)D"
_FORMAT_VALUE_SIG = (
    "invokestatic py2apk/format_value"
    "(Ljava/lang/Object;Ljava/lang/String;)Ljava/lang/String;"
)
_PERCENT_FORMAT_SIG = (
    "invokestatic py2apk/percent_format"
    "(Ljava/lang/String;Ljava/lang/Object;)Ljava/lang/String;"
)
_BYTES_PERCENT_FORMAT_SIG = (
    "invokestatic py2apk/bytes_percent_format([BLjava/lang/Object;)[B"
)
_PERCENT_CODES = {"s": 115, "r": 114, "a": 97}
_PERCENT_INT_CONVERSIONS = frozenset("diuoxX")


@dataclass(frozen=True)
class _FStringPiece:
    value: ast.expr
    descriptor: str
    conversion: int = -1
    plan: FormatPlan | None = None
    dynamic_spec: ast.expr | None = None


@dataclass(frozen=True)
class _HeldSpec:
    """Locals that hold nested width and precision, already range-checked."""

    width: str | None = None
    precision: str | None = None


_NO_HELD = _HeldSpec()


_ARITHMETIC: dict[type[ast.operator], str] = {
    ast.Add: "add",
    ast.Sub: "sub",
    ast.Mult: "mul",
    ast.Div: "div",
    ast.FloorDiv: "div",
    ast.Mod: "rem",
}
_UNTYPED_OPERATORS: dict[type[ast.operator], str] = {
    ast.Add: "+",
    ast.Sub: "-",
    ast.Mult: "*",
    ast.Div: "/",
    ast.FloorDiv: "//",
    ast.Mod: "%",
    ast.Pow: "**",
    ast.BitOr: "|",
    ast.BitAnd: "&",
    ast.BitXor: "^",
}
"""The operators that ``py2apk.operate`` runs on values with no type."""


_EXACT_METHODS: dict[type[ast.operator], str] = {
    ast.Add: "addExact",
    ast.Sub: "subtractExact",
    ast.Mult: "multiplyExact",
}
"""The methods of ``java.lang.Math`` that raise ``OverflowError``."""

_THROUGH_LONG: dict[type[ast.operator], tuple[str, str]] = {
    ast.Pow: ("int_pow", "exact_pow"),
    ast.LShift: ("exact_shift", "exact_shift"),
}
"""The plain and the exact helper of an operator that ``py2apk`` runs."""

_LOW_BITS = ast.Add | ast.Sub | ast.Mult | ast.BitAnd | ast.BitOr | ast.BitXor


def _low_bit_parts(node: ast.expr) -> list[ast.expr]:
    """Return the operands whose low bits alone give the low bits of ``node``."""
    if isinstance(node, ast.UnaryOp):
        return [node.operand]
    if not isinstance(node, ast.BinOp):
        return []
    if isinstance(node.op, _LOW_BITS):
        return [node.left, node.right]
    return [node.left] if isinstance(node.op, ast.LShift | ast.Pow) else []


def _times_minus_one(node: ast.UnaryOp) -> ast.BinOp:
    minus = ast.copy_location(ast.Constant(-1), node)
    return ast.copy_location(ast.BinOp(node.operand, ast.Mult(), minus), node)


_BIT_OPCODES: dict[type[ast.operator], str] = {
    ast.BitOr: "or",
    ast.BitAnd: "and",
    ast.BitXor: "xor",
    ast.LShift: "shl",
    ast.RShift: "shr",
}


def _arithmetic_kind(descriptor: str) -> str | None:
    """Return the type that arithmetic uses for ``descriptor``."""
    if descriptor in {"I", "J", "F", "D"}:
        return descriptor
    return "I" if descriptor in {"Z", "B", "C", "S"} else None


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
        ast.USub: ("_unary_minus", "_unary_minus_type"),
        ast.UAdd: ("_unary_plus", "_unary_number_type"),
        ast.Invert: ("_unary_invert", "_unary_invert_type"),
    }

    def _plain_number(self, node: _Number) -> str:
        return self._number(node.value)

    def _plain_number_type(self, node: _Number) -> str:
        return self._number_type(node.value)

    def _unary_minus(self, node: ast.UnaryOp) -> str:
        literal = _negated_literal(node)
        if literal is not None:
            return self._expression(literal)
        if self._type_of(node.operand) == _OBJECT:
            return self._expression(_times_minus_one(node))
        actual = _arithmetic_kind(self._number(node.operand))
        if actual is None:
            raise self.error(node, "unary minus needs a number")
        self._emit_negate(node, actual)
        return actual

    def _emit_negate(self, node: ast.UnaryOp, kind: str) -> None:
        if self._is_exact(node, kind):
            self._instruction(f"invokestatic java/lang/Math/negateExact({kind}){kind}")
            return
        self._instruction(f"{kind.lower().replace('j', 'l')}neg")

    def _is_exact(self, node: ast.expr, kind: str) -> bool:
        """Return whether an overflow of ``node`` raises ``OverflowError``."""
        if not self.checked_int or kind not in {"I", "J"}:
            return False
        return id(node) not in self.masked

    def _mark_masked(self, node: ast.BinOp) -> None:
        """Let the operands of ``x & 0xFF`` wrap around. The mask drops the rest."""
        masks = [_literal_int(node.left), _literal_int(node.right)]
        if not any(mask is not None and mask >= 0 for mask in masks):
            return
        parts = _low_bit_parts(node)
        while parts:
            part = parts.pop()
            self.masked[id(part)] = part
            parts.extend(_low_bit_parts(part))

    def _unary_minus_type(self, node: ast.UnaryOp) -> str:
        literal = _negated_literal(node)
        if literal is not None:
            return self._type_of(literal)
        if self._type_of(node.operand) == _OBJECT:
            return _OBJECT
        return self._unary_number_type(node)

    def _unary_number_type(self, node: ast.UnaryOp) -> str:
        kind = _arithmetic_kind(self._number_type(node.operand))
        if kind is None:
            raise self.error(node, "a sign needs a number")
        return kind

    def _unary_plus(self, node: ast.UnaryOp) -> str:
        kind = self._unary_number_type(node)
        _ = self._number(node.operand)
        return kind

    def _unary_invert_type(self, node: ast.UnaryOp) -> str:
        kind = _arithmetic_kind(self._number_type(node.operand))
        if kind not in {"I", "J"}:
            raise self.error(node, "~ needs an int")
        return kind

    def _unary_invert(self, node: ast.UnaryOp) -> str:
        kind = self._unary_invert_type(node)
        _ = self._number(node.operand)
        self._instruction("iconst_m1" if kind == "I" else "ldc2_w -1")
        self._instruction("ixor" if kind == "I" else "lxor")
        return kind

    def _type_of_joined(self, _node: ast.JoinedStr) -> str:
        return _STRING

    def _numeric_kind(
        self, node: ast.AST, op: ast.operator, left: str, right: str
    ) -> str:
        """Return the type of a numeric binop. ``/`` always gives a float."""
        kinds = (_arithmetic_kind(left), _arithmetic_kind(right))
        if None in kinds:
            raise self.error(node, "arithmetic needs int or float")
        self._check_power(node)
        whole = set(kinds) <= {"I", "J"}
        if type(op) in _BIT_OPCODES:
            if not whole:
                raise self.error(node, "bit arithmetic needs int")
            return _bit_kind(op, left, right)
        if isinstance(op, ast.Div):
            return "D" if {"D", "J"} & set(kinds) else "F"
        if isinstance(op, ast.Pow) and whole and self._is_negative(node):
            return "F"
        if isinstance(op, ast.Pow) or type(op) in _ARITHMETIC:
            return _equality_width(kinds[0] or "I", kinds[1] or "I")
        raise self.error(node, "arithmetic needs int or float")

    def _check_power(self, node: ast.AST) -> None:
        """Reject ``2 ** 5000`` and ``1 << 5000``. Smaller ones are folded."""
        if not isinstance(node, ast.BinOp):
            return
        if not isinstance(node.op, ast.Pow | ast.LShift):
            return
        base, count = _literal_int(node.left), _literal_int(node.right)
        if base is None or count is None or count < 64:
            return
        if abs(base) > 1 or (base and isinstance(node.op, ast.LShift)):
            raise self.error(node, "this int does not fit in 64 bits")

    @staticmethod
    def _is_negative(node: ast.AST) -> bool:
        """Return whether the exponent of ``node`` is a negative literal."""
        literal = _literal_int(node.right) if isinstance(node, ast.BinOp) else None
        return literal is not None and literal < 0

    def _operand(self, node: ast.expr, wanted: str) -> None:
        """Push a number for an operation on two ``wanted`` values."""
        literal = _wide_literal(node, wanted)
        if literal is not None:
            self._instruction(f"ldc2_w {literal}")
            return
        if wanted == "J" and self._long_arithmetic(node):
            return
        if self._float_power(node, wanted):
            return
        if wanted in {"F", "D"}:
            const = _negated_literal(node) or node
            if (
                isinstance(const, ast.Constant)
                and not isinstance(const.value, bool)
                and isinstance(const.value, int | float)
            ):
                value = float(const.value)
                if not math.isfinite(value):
                    self._emit_float_const(value, wanted)
                    return
        kind = _arithmetic_kind(self._number(node))
        if kind is None:
            raise self.error(node, "arithmetic needs int or float")
        _ = self._widen(kind, wanted)

    def _float_power(self, node: ast.expr, wanted: str) -> bool:
        """Compute an int power as a float, when the exponent can be negative.

        Return ``False``, and emit nothing, when ``node`` is something else.
        """
        if wanted not in {"F", "D"} or not isinstance(node, ast.BinOp):
            return False
        if not isinstance(node.op, ast.Pow) or _literal_int(node.right) is not None:
            return False
        if self._type_of(node) not in {"I", "J"}:
            return False
        self._emit_power(node, wanted)
        return True

    def _long_arithmetic(self, node: ast.expr) -> bool:
        """Compute int arithmetic in 64 bits, for a place that holds a ``long``.

        Return ``False``, and emit nothing, when ``node`` is something else.
        """
        if not isinstance(node, ast.BinOp | ast.UnaryOp):
            return False
        if self._type_of(node) != "I" or _literal_int(node) is not None:
            return False
        if isinstance(node, ast.BinOp):
            _ = self._arithmetic(node, "J")
            return True
        self._operand(node.operand, "J")
        if isinstance(node.op, ast.USub):
            self._emit_negate(node, "J")
        if isinstance(node.op, ast.Invert):
            self._instruction("ldc2_w -1")
            self._instruction("lxor")
        return True

    def _arithmetic(self, node: ast.BinOp, kind: str) -> str:
        """Emit the operation ``node``, which gives a ``kind``."""
        letter = kind.lower().replace("j", "l").replace("z", "i")
        shift = isinstance(node.op, ast.LShift | ast.RShift)
        exact = self._is_exact(node, kind)
        if isinstance(node.op, ast.BitAnd):
            self._mark_masked(node)
        if isinstance(node.op, ast.Pow) or (exact and isinstance(node.op, ast.LShift)):
            self._emit_power(node, kind)
            return kind
        if isinstance(node.op, ast.Mod) and kind in {"F", "D"}:
            self._emit_float_divop(node, kind, _DOUBLE_MOD_SIG)
            return kind
        if isinstance(node.op, ast.FloorDiv) and kind in {"F", "D"}:
            self._emit_float_divop(node, kind, _DOUBLE_FLOORDIV_SIG)
            return kind
        self._operand(node.left, kind)
        if isinstance(node.op, ast.FloorDiv | ast.Mod) and kind in {"I", "J"}:
            self._emit_whole_floor(node, kind)
            return kind
        self._operand(node.right, "I" if shift else kind)
        method = _EXACT_METHODS.get(type(node.op)) if exact else None
        if method is not None:
            self._instruction(f"invokestatic java/lang/Math/{method}({kind}{kind}){kind}")
            return kind
        name = _ARITHMETIC.get(type(node.op)) or _BIT_OPCODES[type(node.op)]
        self._instruction(f"{letter}{name}")
        return kind

    def _emit_float_divop(self, node: ast.BinOp, kind: str, signature: str) -> None:
        """Delegate float ``%`` / ``//`` to ``py2apk`` helpers for CPython semantics."""
        self._operand(node.left, "D")
        self._operand(node.right, "D")
        self._instruction(signature)
        if kind == "F":
            self._instruction("d2f")

    def _emit_whole_floor(self, node: ast.BinOp, kind: str) -> None:
        """Divide the int on the stack. Python rounds down, and Java to zero."""
        modulo = isinstance(node.op, ast.Mod)
        divisor = _literal_int(node.right)
        if kind == "I" and divisor is not None and 0 < divisor < 2**31:
            self._emit_floor_by(divisor, modulo=modulo)
            return
        self._operand(node.right, kind)
        name = "floor_mod" if modulo else "floor_div"
        self._instruction(f"invokestatic py2apk/{name}({kind}{kind}){kind}")

    def _emit_floor_by(self, divisor: int, *, modulo: bool) -> None:
        """Divide the ``int`` on the stack by a positive literal."""
        done = self._label("floor")
        if modulo:
            self._emit_int(divisor)
            self._instruction("irem")
            self._instruction("dup")
            self._instruction(f"ifge {done}")
            self._emit_int(divisor)
            self._instruction("iadd")
            self._instruction(f"{done}:", indented=False)
            return
        positive = self._label("floorup")
        self._instruction("dup")
        self._instruction(f"ifge {positive}")
        for complement in (True, False):
            if complement:
                self._instruction("iconst_m1")
                self._instruction("ixor")
            self._emit_int(divisor)
            self._instruction("idiv")
            if complement:
                self._instruction("iconst_m1")
                self._instruction("ixor")
                self._instruction(f"goto {done}")
                self._instruction(f"{positive}:", indented=False)
        self._instruction(f"{done}:", indented=False)

    def _emit_power(self, node: ast.BinOp, kind: str) -> None:
        if kind in {"I", "J"}:
            self._operand(node.left, "J")
            self._operand(node.right, "J")
            exact = self._is_exact(node, kind)
            name = _THROUGH_LONG[type(node.op)][exact]
            self._instruction(f"invokestatic py2apk/{name}(JJ)J")
            if kind == "I":
                narrow = "invokestatic java/lang/Math/toIntExact(J)I"
                self._instruction(narrow if exact else "l2i")
            return
        self._operand(node.left, "D")
        self._operand(node.right, "D")
        self._instruction("invokestatic java/lang/Math/pow(DD)D")
        if kind == "F":
            self._instruction("d2f")

    def _yield_or_add(self, node: ast.expr) -> str:
        if isinstance(node, ast.Yield):
            raise self.error(node, "yield expressions are unsupported")
        if not isinstance(node, ast.BinOp):
            raise self.error(node, f"unsupported expression {type(node).__name__}")
        left = self._operand_type(node.left)
        if isinstance(node.op, ast.Mod):
            if left == _STRING:
                return _emit_percent_format(self, node)
            if left == "[B":
                return _emit_bytes_percent_format(self, node)
        right = self._operand_type(node.right)
        dunder = self._bitor_dunder(node, left, right)
        if dunder is not None:
            return self._expression(dunder)
        if _OBJECT in {left, right} and type(node.op) in _UNTYPED_OPERATORS:
            self._emit_as(node.left, _OBJECT)
            self._emit_as(node.right, _OBJECT)
            self._instruction(f'ldc "{_UNTYPED_OPERATORS[type(node.op)]}"')
            self._instruction(
                f"invokestatic py2apk/operate({_OBJECT}{_OBJECT}{_STRING}){_OBJECT}"
            )
            return _OBJECT
        made = self._container_binop(node, left, right, emit=True)
        if made is not None:
            return made
        if isinstance(node.op, ast.Add) and left == _STRING and right == _STRING:
            _ = self._expression(node.left)
            _ = self._expression(node.right)
            self._instruction(
                "invokevirtual java/lang/String/concat(Ljava/lang/String;)Ljava/lang/String;"
            )
            return _STRING
        return self._arithmetic(node, self._numeric_kind(node, node.op, left, right))

    def _bitor_dunder(
        self, node: ast.BinOp, left: str, right: str
    ) -> ast.Call | None:
        if not isinstance(node.op, ast.BitOr) or "null" in {left, right}:
            return None
        return self._dunder_call(node.left, "__or__", [node.right])

    def _operand_type(self, node: ast.expr) -> str:
        """Return the type of an operand. An empty list has no item type."""
        return "null" if _is_empty_container(node) else self._number_type(node)

    def _joined_string(self, node: ast.JoinedStr) -> str:
        pieces = self._string_pieces(node)
        has_spec = any(
            piece.plan is not None
            or piece.dynamic_spec is not None
            or piece.conversion != -1
            for piece in pieces
        )
        if not has_spec:
            return self._builder_string(pieces)
        if _can_single_java_format(pieces):
            return self._format_string(pieces)
        return self._builder_string(pieces)

    def _string_pieces(self, node: ast.JoinedStr) -> list[_FStringPiece]:
        return _collect_string_pieces(self, node)

    def _format_spec(self, node: ast.FormattedValue) -> FormatSpec | None:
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
        if _is_empty_container(node.body):
            return self._type_of(node.orelse)
        with self._narrowed(node.test, [node.body], emit=False):
            body = self._type_of(node.body)
        if _is_empty_container(node.orelse):
            return body
        return self._common_type(node, body, self._type_of(node.orelse))

    def _common_item(self, node: ast.AST, left: str, right: str) -> str:
        """Return one type for an item of two tuples. ``1`` stays an ``int``."""
        if left != right and _numeric(left) and _numeric(right):
            return _OBJECT
        try:
            return self._common_type(node, left, right)
        except JasminCompilerError:
            return _OBJECT

    def _common_sequence(self, node: ast.AST, left: str, right: str) -> str | None:
        """Return the type of two different tuples, or of a tuple and a list."""
        if _is_tuple(left) != _is_tuple(right):
            kinds = (self._sequence_element(left), self._sequence_element(right))
            return None if None in kinds else _OBJECT
        first, second = _tuple_items(left), _tuple_items(right)
        if left != right or left != _OBJECT_ARRAY or first == second:
            return None
        if first is None or second is None or len(first) != len(second):
            return _tuple_of(_OBJECT)
        pairs = zip(first, second, strict=True)
        return _fixed_tuple(tuple(self._common_item(node, *pair) for pair in pairs))

    def _common_type(self, node: ast.AST, left: str, right: str) -> str:
        merged = self._common_sequence(node, left, right)
        if merged is not None:
            return merged
        if left == right or self._compatible(right, left):
            return left
        element = _list_element(left) or _list_element(right)
        if element is not None and _array_of(element) in {left, right}:
            return _array_of(element)
        if self._compatible(left, right):
            return right
        boxed = _boxed_beside_none(left, right)
        if boxed is not None:
            return boxed
        if _converts_box(left, right):
            return left if left in _UNBOXED else right
        wider = _wider_number(left, right)
        if wider is None:
            raise self.error(node, f"conditional arms have types {left} and {right}")
        return wider

    def _conditional(self, node: ast.IfExp, wanted: str | None = None) -> str:
        sink = self.list_sink
        self.list_sink = None
        try:
            result = wanted or self._conditional_type(node)
            else_label = self._label("else")
            end_label = self._label("endif")
            self._condition_jump_false(node.test, else_label)
            with self._narrowed(node.test, [node.body], emit=True):
                self._fit_conditional(node.body, result)
            self._instruction(f"goto {end_label}")
            self._instruction(f"{else_label}:", indented=False)
            self._fit_conditional(node.orelse, result)
            self._instruction(f"{end_label}:", indented=False)
            return result
        finally:
            self.list_sink = sink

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
        left = self._operand_type(node.left)
        if isinstance(node.op, ast.Mod):
            if left == _STRING:
                if _needs_runtime_percent_format(self, node):
                    _validate_runtime_percent_template(self, node)
                else:
                    _ = _validate_percent_format(self, node)
                return _STRING
            if left == "[B":
                _validate_bytes_percent_template(self, node)
                return "[B"
        right = self._operand_type(node.right)
        dunder = self._bitor_dunder(node, left, right)
        if dunder is not None:
            return self._type_of(dunder)
        if _OBJECT in {left, right} and type(node.op) in _UNTYPED_OPERATORS:
            return _OBJECT
        made = self._container_binop(node, left, right, emit=False)
        if made is not None:
            return made
        if isinstance(node.op, ast.Add) and left == _STRING and right == _STRING:
            return _STRING
        return self._numeric_kind(node, node.op, left, right)


def _is_literal_piece(piece: _FStringPiece) -> bool:
    return (
        isinstance(piece.value, ast.Constant)
        and isinstance(piece.value.value, str)
        and piece.plan is None
        and piece.dynamic_spec is None
        and piece.conversion == -1
    )


def _can_single_java_format(pieces: list[_FStringPiece]) -> bool:
    for piece in pieces:
        if _is_literal_piece(piece):
            continue
        if piece.conversion != -1 or piece.dynamic_spec is not None:
            return False
        if piece.plan is None:
            if piece.descriptor in {"Z", "null"} or piece.descriptor in _UNBOXED:
                return False
            continue
        if piece.plan.kind != "java" or piece.plan.java_pattern is None:
            return False
    return True


def _bit_kind(op: ast.operator, left: str, right: str) -> str:
    """Return the type of a bit operation on two whole numbers."""
    if isinstance(op, ast.LShift | ast.RShift):
        return _arithmetic_kind(left) or "I"
    return "Z" if left == right == "Z" else _equality_width(left, right)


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


def _check_ascii_type(compiler: _ExprMixin, node: ast.AST, descriptor: str) -> None:
    if descriptor in {_STRING, "I", "Z", "null"}:
        return
    raise compiler.error(node, f"!a conversion is not supported for type {descriptor}")


def _dynamic_spec_expr(spec: ast.expr) -> ast.expr:
    if (
        isinstance(spec, ast.JoinedStr)
        and len(spec.values) == 1
        and isinstance(spec.values[0], ast.Constant)
        and isinstance(spec.values[0].value, str)
    ):
        return spec.values[0]
    return spec


def _parse_formatted_value_spec(
    compiler: _ExprMixin, node: ast.FormattedValue
) -> FormatSpec | None:
    spec = node.format_spec
    if spec is None:
        return FormatSpec()
    tokens: list[str | ast.FormattedValue] = []
    has_nested = False
    if isinstance(spec, ast.Constant) and isinstance(spec.value, str):
        tokens.append(spec.value)
    elif isinstance(spec, ast.JoinedStr):
        for part in spec.values:
            if isinstance(part, ast.Constant) and isinstance(part.value, str):
                tokens.append(part.value)
            elif isinstance(part, ast.FormattedValue):
                has_nested = True
                tokens.append(part)
            else:
                raise compiler.error(part, "unsupported nested format spec piece")
    else:
        spec_type = compiler._type_of(spec)
        if spec_type not in {_STRING, _OBJECT}:
            raise compiler.error(
                spec, f"format() format_spec must be str, got {spec_type}"
            )
        return None
    try:
        parsed = _parse_format_spec(tokens)
    except ValueError as exc:
        if has_nested:
            return None
        raise compiler.error(node, str(exc)) from exc
    if parsed.width_expr is not None and compiler._type_of(parsed.width_expr) != "I":
        return None
    if (
        parsed.precision_expr is not None
        and compiler._type_of(parsed.precision_expr) != "I"
    ):
        return None
    return parsed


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
    shown = value.value
    if conversion in {114, 115}:
        shown = ast.copy_location(_TextOf(shown, quoted=conversion == 114), shown)
        conversion = -1
    descriptor = compiler._type_of(shown)
    if conversion != -1:
        _check_ascii_type(compiler, value, descriptor)
    if not has_spec or value.format_spec is None:
        return _FStringPiece(
            value=shown, descriptor=descriptor, conversion=conversion
        )
    spec = compiler._format_spec(value)
    if spec is None:
        return _FStringPiece(
            value=shown,
            descriptor=descriptor,
            conversion=conversion,
            dynamic_spec=_dynamic_spec_expr(value.format_spec),
        )
    formatted = _unboxed(descriptor) if conversion == -1 else _STRING
    plan = compiler._check_format_type(value, spec, formatted)
    if plan.kind == "dynamic":
        return _FStringPiece(
            value=shown,
            descriptor=descriptor,
            conversion=conversion,
            dynamic_spec=_dynamic_spec_expr(value.format_spec),
        )
    return _FStringPiece(
        value=shown,
        descriptor=_unboxed(descriptor),
        conversion=conversion,
        plan=plan,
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
    if descriptor in {"F", "D"}:
        if descriptor == "F":
            compiler._instruction("invokestatic py2apk/fmt_f2d(F)D")
        compiler._instruction(_FLOAT_TEXT_SIG)
        return
    if descriptor in {"I", "J"}:
        _emit_static_call(compiler, "java/lang/String", "valueOf", (descriptor,))
        return
    if descriptor in {"V", "lambda"}:
        raise JasminCompilerError(f"cannot convert type {descriptor}")
    name = "text" if conversion == 115 else "represent"
    compiler._instruction(f"invokestatic py2apk/{name}({_OBJECT}){_STRING}")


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
        kind = compiler._expression(value)
        compiler._none_text(value, kind)
        compiler._box(kind)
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
    if piece.dynamic_spec is not None:
        if actual == "F":
            compiler._instruction(_FMT_F2D_SIG)
            actual = "D"
        compiler._box(actual)
        spec_desc = compiler._expression(piece.dynamic_spec)
        if spec_desc == _OBJECT:
            compiler._instruction("checkcast java/lang/String")
        elif spec_desc != _STRING:
            raise compiler.error(
                piece.dynamic_spec,
                f"format() format_spec must be str, got {spec_desc}",
            )
        compiler._instruction(_FORMAT_VALUE_SIG)
        return _STRING
    if piece.plan is not None:
        held = _hold_nested_spec(compiler, piece.plan.spec, actual)
        _emit_plan_value(compiler, piece.plan, actual, held)
        return _STRING
    if actual == "Z":
        compiler._instruction(_FMT_BOOL_SIG)
        return _STRING
    if actual in {"F", "D"}:
        if actual == "F":
            compiler._instruction("invokestatic py2apk/fmt_f2d(F)D")
        compiler._instruction(_FLOAT_TEXT_SIG)
        return _STRING
    if actual == "null":
        compiler._instruction("pop")
        _ = compiler._constant(ast.Constant(value="None"))
        return _STRING
    if actual == _BOXED["Z"]:
        return _emit_optional_bool(compiler, actual)
    if compiler._view_text(actual):
        return _STRING
    if actual not in _UNBOXED and compiler._needs_text(actual):
        compiler._box(actual)
        compiler._instruction(f"invokestatic py2apk/text({_OBJECT}){_STRING}")
        return _STRING
    compiler._none_text(piece.value, actual)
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
        has_width = spec.width is not None and spec.width > 0
        left_align = "-" in spec.flags and has_width
        zero = "0" in spec.flags and not left_align and has_width
        sign = "+" if "+" in spec.flags else (" " if " " in spec.flags else "")
        flags = ("-" if left_align else "") + sign + ("0" if zero else "")
        width_text = str(spec.width) if has_width else ""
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


def _needs_runtime_percent_format(compiler: _ExprMixin, node: ast.BinOp) -> bool:
    if not (isinstance(node.left, ast.Constant) and isinstance(node.left.value, str)):
        return True
    if not isinstance(node.right, ast.Tuple):
        right_desc = compiler._type_of(node.right)
        if _is_tuple(right_desc) or right_desc == _OBJECT:
            return True
    return False


def _validate_runtime_percent_template(compiler: _ExprMixin, node: ast.BinOp) -> None:
    if not (isinstance(node.left, ast.Constant) and isinstance(node.left.value, str)):
        return
    try:
        _ = _parse_percent_template(node.left.value, allow_extended=True)
    except ValueError as exc:
        raise compiler.error(node.left, str(exc)) from exc


def _emit_runtime_percent_format(compiler: _ExprMixin, node: ast.BinOp) -> str:
    _ = compiler._expression(node.left)
    compiler._emit_as(node.right, _OBJECT)
    compiler._instruction(_PERCENT_FORMAT_SIG)
    return _STRING


def _validate_bytes_percent_template(compiler: _ExprMixin, node: ast.BinOp) -> None:
    if not (isinstance(node.left, ast.Constant) and isinstance(node.left.value, bytes)):
        return
    try:
        _ = _parse_percent_template(
            node.left.value.decode("latin-1"),
            allow_extended=True,
            bytes_mode=True,
        )
    except ValueError as exc:
        raise compiler.error(node.left, str(exc)) from exc


def _emit_bytes_percent_format(compiler: _ExprMixin, node: ast.BinOp) -> str:
    _validate_bytes_percent_template(compiler, node)
    _ = compiler._expression(node.left)
    compiler._emit_as(node.right, _OBJECT)
    compiler._instruction(_BYTES_PERCENT_FORMAT_SIG)
    return "[B"


def _emit_percent_format(compiler: _ExprMixin, node: ast.BinOp) -> str:
    if _needs_runtime_percent_format(compiler, node):
        _validate_runtime_percent_template(compiler, node)
        return _emit_runtime_percent_format(compiler, node)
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
