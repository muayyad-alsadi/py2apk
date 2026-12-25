"""Comparisons, truth tests, boolean operators, and len."""

from __future__ import annotations

import ast
from typing import Any, ClassVar

from Py2APK.compiler_j.base import _CompilerBase
from Py2APK.compiler_j.generic import (
    _OBJECT_ARRAY,
    _conflict,
    _fixed_tuple,
    _has_entries,
    _is_empty_container,
    _is_tuple,
    _items_of,
)
from Py2APK.compiler_j.types import (
    _ARRAY_LIST_OWNER,
    _HASH_SET,
    _HASH_SET_OWNER,
    _LINKED_HASH_MAP,
    _STRING,
    _UNBOXED,
    _WIDEN,
    ORDER_METHODS,
    _equality_width,
    _internal_name,
    _is_none,
    _jvm_descriptor,
    _list_element,
    _literal_int,
    _MethodSignature,
    _numeric,
    _reference,
    _unboxed,
)

_OBJECT = "Ljava/lang/Object;"
_SET = "Ljava/util/Set;"
_SET_TYPES = frozenset({_HASH_SET, _SET})
_UNTYPED = "untyped"
"""Two untyped values on the stack. They can hold numbers."""
_ORDER_ERROR = (
    "an order needs two numbers, two str, two sets, or two sequences"
)


def _is_set(descriptor: str) -> bool:
    """Return whether ``descriptor`` is a ``HashSet`` or ``java.util.Set``."""
    return descriptor in _SET_TYPES


def _empty_operand(node: ast.expr) -> str | None:
    """Return the type of an inline ``[]``, ``()``, ``set()``, or a similar call."""
    if isinstance(node, ast.List | ast.Tuple):
        blank = _OBJECT_ARRAY if isinstance(node, ast.List) else _fixed_tuple(())
        return None if node.elts else blank
    if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
        return None
    if node.args or node.keywords:
        return None
    kinds = {"set": _HASH_SET, "list": _OBJECT_ARRAY, "tuple": _fixed_tuple(())}
    return kinds.get(node.func.id)


def _sequence_kind(compiler: _CompilerBase, node: ast.expr, kind: str) -> str | None:
    """Return ``list`` or ``tuple``, or None for a value that is no sequence."""
    if isinstance(node, ast.Tuple) or _is_tuple(kind):
        return "tuple"
    is_list = isinstance(node, ast.List) or compiler._sequence_element(kind)
    return "list" if is_list else None


def _has_order(compiler: _CompilerBase, left: str, right: str) -> bool:
    """Return whether ``<`` accepts two types. An ``object`` is tested later."""
    if _OBJECT in {left, right} or (_is_tuple(left) and _is_tuple(right)):
        return True
    first, second = _unboxed(left), _unboxed(right)
    if first == second == _STRING or (_numeric(first) and _numeric(second)):
        return True
    if _is_set(first) and _is_set(second):
        return not _set_element_conflict(left, right)
    if "[B" in {left, right}:
        return left == right
    if compiler._has_order_method(left) or compiler._has_order_method(right):
        return True
    one, other = compiler._sequence_element(left), compiler._sequence_element(right)
    return one is not None and other is not None and _has_order(compiler, one, other)


def _set_element_conflict(left: str, right: str) -> bool:
    """Return whether two typed sets have incompatible element types."""
    left_items = _items_of(left)
    right_items = _items_of(right)
    if len(left_items) != 1 or len(right_items) != 1:
        return False
    first, second = left_items[0], right_items[0]
    if _OBJECT in {first, second} or (_is_tuple(first) and _is_tuple(second)):
        return False
    if _numeric(_unboxed(first)) and _numeric(_unboxed(second)):
        return False
    return first != second or _conflict(first, second)


def _small_literal(node: ast.AST) -> bool:
    """Return whether one side of a comparison is an int that a float can hold."""
    if not isinstance(node, ast.Compare) or len(node.ops) != 1:
        return False
    found = (_literal_int(side) for side in (node.left, *node.comparators))
    return any(value is not None and abs(value) <= 2**24 for value in found)


class _CompareMixin(_CompilerBase):
    EXPR_HANDLERS: ClassVar[dict[type[Any], str]] = {
        ast.BoolOp: "_bool_value",
        ast.Compare: "_compare_value",
    }
    TYPE_HANDLERS: ClassVar[dict[type[Any], str]] = {
        ast.BoolOp: "_bool_type",
        ast.Compare: "_compare_type",
    }
    UNARY_HANDLERS: ClassVar[dict[type[Any], tuple[str, str]]] = {
        ast.Not: ("_unary_not", "_unary_not_type")
    }
    _ORDERED_FALSE: ClassVar[dict[type[Any], str]] = {
        ast.Lt: "if_icmpge",
        ast.LtE: "if_icmpgt",
        ast.Gt: "if_icmple",
        ast.GtE: "if_icmplt",
    }
    _SET_HELPERS: ClassVar[dict[type[Any], str]] = {
        ast.Lt: "set_lt",
        ast.LtE: "set_le",
        ast.Gt: "set_gt",
        ast.GtE: "set_ge",
    }

    def _compare_value(self, node: ast.Compare) -> str:
        return self._condition_as_bool(node)

    def _bool_value(self, node: ast.BoolOp) -> str:
        """Leave the value that ``and`` or ``or`` chooses, as in Python."""
        result = self._bool_type(node)
        if result == "Z":
            return self._condition_as_bool(node)
        done = self._label("chosen")
        for value in node.values[:-1]:
            held = self._hold_value(value)
            following = self._label("choose")
            if isinstance(node.op, ast.Or):
                self._condition_jump_false(held, following)
            else:
                chosen = self._label("choosefalse")
                self._condition_jump_false(held, chosen)
                self._instruction(f"goto {following}")
                self._instruction(f"{chosen}:", indented=False)
            if self._type_of(held) != "null" or result.startswith(("L", "[")):
                self._fit_conditional(held, result)
                self._instruction(f"goto {done}")
            self._instruction(f"{following}:", indented=False)
        self._fit_conditional(node.values[-1], result)
        self._instruction(f"{done}:", indented=False)
        return result

    def _unary_not(self, node: ast.UnaryOp) -> str:
        return self._condition_as_bool(node)

    def _unary_not_type(self, node: ast.UnaryOp) -> str:
        return self._condition_type(node.operand)

    def _compare_operand_type(self, node: ast.expr) -> str:
        """Return the type of a comparison operand. It can be an empty literal."""
        return _empty_operand(node) or self._type_of(node)

    def _emit_compare_operand(self, node: ast.expr) -> str:
        """Push a comparison operand. An empty literal needs no item type."""
        empty = _empty_operand(node)
        if empty is None:
            return self._expression(node)
        if empty == _OBJECT_ARRAY:
            self._instruction("iconst_0")
            self._instruction("anewarray java/lang/Object")
            return empty
        self._instruction(f"new {_HASH_SET_OWNER}")
        self._instruction("dup")
        self._instruction(f"invokespecial {_HASH_SET_OWNER}/<init>()V")
        return empty

    def _compare_number(self, node: ast.expr) -> str:
        return self._unbox(self._emit_compare_operand(node))

    def _compare_object(self, node: ast.expr) -> None:
        """Push a comparison operand as an ``Object``."""
        if _empty_operand(node) is None:
            self._emit_as(node, _OBJECT)
            return
        self._box(self._emit_compare_operand(node))

    def _compare_type(self, node: ast.Compare) -> str:
        if len(node.ops) != len(node.comparators) or not node.ops:
            raise self.error(node, "only single comparisons are supported")
        left_node = node.left
        left = self._compare_operand_type(left_node)
        for op, right_node in zip(node.ops, node.comparators, strict=True):
            right = self._compare_operand_type(right_node)
            if type(op) in self._ORDERED_FALSE:
                self._check_order(node, (left_node, right_node), left, right)
            else:
                self._check_compare_link(node, op, left, right)
            left_node, left = right_node, right
        return "Z"

    def _check_order(
        self,
        node: ast.AST,
        sides: tuple[ast.expr, ast.expr],
        left: str,
        right: str,
    ) -> None:
        """Raise an error for two operands of ``<`` that never have an order."""
        pairs = zip(sides, (left, right), strict=True)
        kinds = {_sequence_kind(self, node, kind) for node, kind in pairs}
        if kinds == {"list", "tuple"} or not _has_order(self, left, right):
            raise self.error(node, _ORDER_ERROR)

    def _order_method(self, owner: str, name: str) -> _MethodSignature | None:
        """Return the order method ``name`` of a project class or of its base."""
        seen: set[str] = set()
        while owner and owner not in seen:
            seen.add(owner)
            if owner == self.class_internal and name in self.methods:
                return self.methods[name]
            local = self.project.get(owner)
            if local is None:
                return None
            if name in local.methods:
                return local.methods[name]
            owner = local.base or ""
        return None

    def _has_order_method(self, descriptor: str) -> bool:
        owner = self._owner_of(descriptor)
        return any(self._order_method(owner, name) for name in ORDER_METHODS)

    def _bool_type(self, node: ast.BoolOp) -> str:
        """Return the type of the value that ``and`` or ``or`` chooses.

        The value before ``or`` is true, so it is never None. A mix of a bool
        and another type has no common type, and it gives a bool.
        """
        if isinstance(node.op, ast.And):
            self._check_all(node.values)
            if self._condition_like(node.values):
                return "Z"
        kinds: list[str] = []
        for value in node.values:
            self._declare_named(value)
            kinds.append("null" if _is_empty_container(value) else self._type_of(value))
        if "Z" in kinds:
            return "Z"
        if isinstance(node.op, ast.Or):
            kinds = [*map(_unboxed, kinds[:-1]), kinds[-1]]
            kinds = [kind for kind in kinds[:-1] if kind != "null"] + kinds[-1:]
        result = kinds[0]
        for kind in kinds[1:]:
            result = self._common_type(node, result, kind)
        return result

    def _check_all(self, values: list[ast.expr]) -> None:
        """Check each value of ``and``. An ``isinstance`` narrows the next ones."""
        self._declare_named(values[0])
        _ = self._condition_type(values[0])
        rest = values[1:]
        if not rest:
            return
        with self._narrowed(values[0], list(rest), emit=False):
            self._check_all(rest)

    def _condition_like(self, values: list[ast.expr]) -> bool:
        """Return whether one of the values is a test, so ``and`` gives a bool."""
        return any(
            isinstance(value, ast.Compare)
            or (isinstance(value, ast.UnaryOp) and isinstance(value.op, ast.Not))
            or (
                isinstance(value, ast.Call)
                and isinstance(value.func, ast.Name)
                and value.func.id == "isinstance"
            )
            for value in values
        )

    def _condition_type(self, node: ast.expr) -> str:
        """Return ``Z`` when ``node`` is a legal condition. Does not emit."""
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            return self._condition_type(node.operand)
        if isinstance(node, ast.Compare):
            return self._compare_type(node)
        if isinstance(node, ast.BoolOp) and isinstance(node.op, ast.And):
            self._check_all(node.values)
            return "Z"
        if isinstance(node, ast.BoolOp):
            for value in node.values:
                self._declare_named(value)
                _ = self._condition_type(value)
            return "Z"
        if self._supports_truth(self._type_of(node)):
            return "Z"
        raise self.error(node, "a condition needs a value")

    def _condition_as_bool(self, node: ast.expr) -> str:
        """Leave 1 or 0 for a condition. ``if`` and ``while`` keep the jump."""
        false_label = self._label("false")
        done = self._label("bool")
        self._condition_jump_false(node, false_label)
        self._instruction("iconst_1")
        self._instruction(f"goto {done}")
        self._instruction(f"{false_label}:", indented=False)
        self._instruction("iconst_0")
        self._instruction(f"{done}:", indented=False)
        return "Z"

    def _check_compare_link(
        self, node: ast.Compare, op: ast.cmpop, left: str, right: str
    ) -> None:
        if isinstance(op, ast.Eq | ast.NotEq):
            numeric = _numeric(left) and _numeric(right)
            refs = _reference(left) and _reference(right)
            mixed = (_reference(left) and _numeric(right)) or (
                _numeric(left) and _reference(right)
            )
            if _OBJECT in {left, right}:
                return
            if (left in {"I", "Z"} and right in {"I", "Z"}) or numeric or refs or mixed:
                return
            raise self.error(node, "only integer/boolean comparisons are supported")
        if isinstance(op, ast.Is | ast.IsNot):
            refs = _reference(left) and _reference(right)
            mixed = (_reference(left) and _numeric(right)) or (
                _numeric(left) and _reference(right)
            )
            if refs or mixed:
                return
            raise self.error(node, "is compares references")
        if isinstance(op, ast.In | ast.NotIn):
            self._check_contains(node, left, right)
            return
        raise self.error(node, f"unsupported comparison {type(op).__name__}")

    def _none_is_identity(self, node: ast.Compare) -> None:
        """Test ``x == None`` as ``x is None``. No ``equals`` call can change it."""
        if not any(_is_none(side) for side in (node.left, *node.comparators)):
            return
        same: dict[type[ast.cmpop], ast.cmpop] = {ast.Eq: ast.Is(), ast.NotEq: ast.IsNot()}
        node.ops = [same.get(type(op), op) for op in node.ops]

    def _condition_jump_false(self, node: ast.expr, label: str) -> None:
        if isinstance(node, ast.BoolOp):
            self._bool_jump_false(node, label)
            return
        if isinstance(node, ast.Compare):
            if len(node.ops) > 1 and len(node.comparators) == len(node.ops):
                self._chained_compare_jump(node, label)
                return
            if len(node.ops) != 1 or len(node.comparators) != 1:
                raise self.error(node, "only single comparisons are supported")
            if isinstance(node.ops[0], ast.In | ast.NotIn):
                _ = self._compare_type(node)
                self._emit_contains(node, node.left, node.comparators[0])
                absent = isinstance(node.ops[0], ast.NotIn)
                self._instruction(f"{'ifne' if absent else 'ifeq'} {label}")
                return
            self._none_is_identity(node)
            left, right, swapped = self._comparison_operands(node)
            if type(node.ops[0]) in self._ORDERED_FALSE:
                self._check_order(node, (node.left, node.comparators[0]), left, right)
                self._ordered_jump(node, node.ops[0], left, right, label)
                return
            if isinstance(node.ops[0], ast.Eq):
                self._equality_jump(
                    node, left, right, label, equal=True, swapped=swapped
                )
                return
            if isinstance(node.ops[0], ast.NotEq):
                self._equality_jump(
                    node, left, right, label, equal=False, swapped=swapped
                )
                return
            if isinstance(node.ops[0], ast.Is):
                self._identity_jump(
                    node, left, right, label, same=True, swapped=swapped
                )
                return
            if isinstance(node.ops[0], ast.IsNot):
                self._identity_jump(
                    node, left, right, label, same=False, swapped=swapped
                )
                return
            raise self.error(
                node, f"unsupported comparison {type(node.ops[0]).__name__}"
            )
        negated = False
        operand = node
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.Not):
            negated = True
            operand = node.operand
        if isinstance(operand, ast.BoolOp | ast.Compare) and negated:
            _ = self._condition_as_bool(operand)
            self._instruction(f"ifne {label}")
            return
        preview = self._type_of(operand)
        if preview in {"I", "Z"}:
            _ = self._expression(operand)
            self._instruction(f"{'ifne' if negated else 'ifeq'} {label}")
            return
        self._truth_jump_false(operand, label, negated=negated)

    def _ordered_jump(
        self, node: ast.AST, op: ast.cmpop, left: str, right: str, label: str
    ) -> None:
        """Jump to ``label`` when ``left < right`` is false. Both are on the stack."""
        opcode = self._ORDERED_FALSE[type(op)]
        set_helper = self._SET_HELPERS[type(op)]
        if left in {"I", "Z"} and right in {"I", "Z"}:
            self._instruction(f"{opcode} {label}")
            return
        if _OBJECT in {left, right} or _reference(left) != _reference(right):
            left_slot, right_slot = self._park_pair(left, right, swapped=False)
            self._reload(left_slot, left)
            self._box(left)
            self._reload(right_slot, right)
            self._box(right)
            self._instruction(
                f"invokestatic py2apk/{set_helper}({_OBJECT}{_OBJECT})Z"
            )
            self._instruction(f"ifeq {label}")
            return
        if left == right == _STRING:
            self._instruction(f"invokestatic py2apk/text_order({_STRING}{_STRING})I")
        elif _numeric(left) and _numeric(right):
            left_slot, right_slot = self._park_pair(left, right, swapped=False)
            if self._mixes_long(left, right):
                self._long_order_jump(op, (left_slot, left), (right_slot, right), label)
                return
            target = self._compare_width(node, left, right)
            self._load_widened(left_slot, left, target)
            self._load_widened(right_slot, right, target)
            # A comparison with NaN is false, so NaN must take the jump.
            nan = "g" if isinstance(op, ast.Lt | ast.LtE) else "l"
            self._instruction(
                {"J": "lcmp", "F": f"fcmp{nan}", "D": f"dcmp{nan}"}[target]
            )
        else:
            self._instruction(
                f"invokestatic py2apk/{set_helper}({_OBJECT}{_OBJECT})Z"
            )
            self._instruction(f"ifeq {label}")
            return
        self._instruction(f"{opcode.replace('if_icmp', 'if')} {label}")

    @staticmethod
    def _mixes_long(left: str, right: str) -> bool:
        """Return whether one number is a ``long`` and the other is a real one."""
        pair = {left, right}
        return "J" in pair and bool(pair & {"F", "D"})

    @staticmethod
    def _compare_width(node: ast.AST, left: str, right: str) -> str:
        """Return a type that holds both numbers exactly."""
        width = _equality_width(left, right)
        whole = {left, right} & {"I", "Z"}
        return "D" if width == "F" and whole and not _small_literal(node) else width

    def _emit_long_order(self, *sides: tuple[int, str]) -> None:
        """Leave -1, 0, or 1 for a ``long`` and a real number, or 2 for NaN.

        Each side is the slot and the type of one number.
        """
        for slot, kind in sides:
            self._load_widened(slot, kind, "J" if kind == "J" else "D")
        whole_first = sides[0][1] == "J"
        name = "whole_order(JD)I" if whole_first else "real_order(DJ)I"
        self._instruction(f"invokestatic py2apk/{name}")

    def _long_order_jump(
        self,
        op: ast.cmpop,
        left: tuple[int, str],
        right: tuple[int, str],
        label: str,
    ) -> None:
        """Jump to ``label`` when the order is false. 2 (NaN) is never below."""
        below = isinstance(op, ast.Lt | ast.LtE)
        self._emit_long_order(*((left, right) if below else (right, left)))
        strict = isinstance(op, ast.Lt | ast.Gt)
        self._instruction(f"{'ifge' if strict else 'ifgt'} {label}")

    def _bool_jump_false(self, node: ast.BoolOp, label: str) -> None:
        """Jump to ``label`` when ``and`` or ``or`` is false. The right arm is skipped when it cannot change the result."""
        if isinstance(node.op, ast.And):
            self._and_jump_false(node.values, label)
            return
        if isinstance(node.op, ast.Or):
            done = self._label("or")
            for value in node.values[:-1]:
                nxt = self._label("or")
                self._condition_jump_false(value, nxt)
                self._instruction(f"goto {done}")
                self._instruction(f"{nxt}:", indented=False)
            self._condition_jump_false(node.values[-1], label)
            self._instruction(f"{done}:", indented=False)
            return
        raise self.error(node, f"unsupported boolean operator {type(node.op).__name__}")

    def _and_jump_false(self, values: list[ast.expr], label: str) -> None:
        self._condition_jump_false(values[0], label)
        rest = values[1:]
        if not rest:
            return
        with self._narrowed(values[0], list(rest), emit=True):
            self._and_jump_false(rest, label)

    def _java_equals(self, left: str, right: str) -> bool:
        """Return whether Java ``equals`` gives the Python result for two values."""
        pair = {left, right}
        if "null" in pair:
            return True
        if _OBJECT in pair or (self._is_map(left) and self._is_map(right)):
            return False
        kinds = (_unboxed(left), _unboxed(right))
        if _numeric(kinds[0]) and _numeric(kinds[1]):
            return kinds[0] == kinds[1] and kinds[0] not in {"F", "D"}
        if _is_set(left) and _is_set(right):
            if _has_entries(left) or _has_entries(right):
                return False
            return self._java_equals(self._item_of(left), self._item_of(right))
        return self._arrays_equal(left, right)

    def _arrays_equal(self, left: str, right: str) -> bool:
        """Return whether ``Arrays.equals`` is right. A type without items is."""
        first, second = self._sequence_element(left), self._sequence_element(right)
        if first is None or second is None:
            return True
        if _is_tuple(left) != _is_tuple(right):
            return False
        nested = self._sequence_element(first) and self._sequence_element(second)
        if nested and not (first == second and first.startswith("[")):
            return False
        return self._java_equals(first, second)

    def _supports_truth(self, descriptor: str) -> bool:
        """Return whether a condition accepts the type. Each value has a truth."""
        return descriptor not in {"V", "lambda"}

    def _number_jump_false(self, kind: str, label: str, *, negated: bool) -> None:
        """Jump on the number on the stack. Only zero is false."""
        compare = {
            "J": ("lconst_0", "lcmp"),
            "F": ("fconst_0", "fcmpl"),
            "D": ("dconst_0", "dcmpl"),
        }
        for instruction in compare.get(kind, ()):
            self._instruction(instruction)
        self._instruction(f"{'ifne' if negated else 'ifeq'} {label}")

    def _truth_jump_false(self, node: ast.expr, label: str, *, negated: bool) -> None:
        """Jump to ``label`` when the value is false, or true when ``negated``."""
        descriptor = self._type_of(node)
        if not self._supports_truth(descriptor):
            raise self.error(node, "a condition needs a value")
        _ = self._expression(node)
        if not _reference(_jvm_descriptor(descriptor)):
            self._number_jump_false(descriptor, label, negated=negated)
            return
        if descriptor == _OBJECT:
            self._instruction(f"invokestatic py2apk/truth({_OBJECT})Z")
            self._instruction(f"{'ifne' if negated else 'ifeq'} {label}")
            return
        boolean = self._bool_method(descriptor)
        measured = boolean is not None or self._len_accepted(descriptor)
        if descriptor not in _UNBOXED and not measured:
            self._instruction(f"{'ifnonnull' if negated else 'ifnull'} {label}")
            return
        is_null = self._label("truthnull")
        done = self._label("truthdone")
        self._instruction("dup")
        self._instruction(f"ifnull {is_null}")
        kind = "I"
        if boolean is not None:
            self._invoke(boolean, "__bool__")
        elif descriptor in _UNBOXED:
            kind = self._unbox(descriptor)
        else:
            self._emit_len(node, descriptor)
        self._number_jump_false(kind, label, negated=negated)
        self._instruction(f"goto {done}")
        self._instruction(f"{is_null}:", indented=False)
        self._instruction("pop")
        if not negated:
            self._instruction(f"goto {label}")
        self._instruction(f"{done}:", indented=False)

    def _bool_method(self, descriptor: str) -> _MethodSignature | None:
        jvm = _jvm_descriptor(descriptor)
        if not (jvm.startswith("L") and jvm.endswith(";")):
            return None
        found = self._find_method(_internal_name(jvm), "__bool__", (), static=False)
        if found is None or found.result != "Z":
            return None
        return found

    def _size_owner(self, descriptor: str) -> str | None:
        """Return the Java interface that gives the size of a container."""
        owner = self._owner_of(descriptor)
        if not owner or _list_element(descriptor) is not None:
            return None
        for interface in ("java/util/Collection", "java/util/Map"):
            if self._related(owner, interface, set()):
                return interface
        return "java/util/Map" if descriptor == _LINKED_HASH_MAP else None

    def _len_method(self, descriptor: str) -> _MethodSignature | None:
        """Return the ``__len__`` of a project class."""
        owner = self._owner_of(descriptor)
        if owner != self.class_internal and owner not in self.project:
            return None
        found = self._find_method(owner, "__len__", (), static=False)
        return found if found is not None and found.result == "I" else None

    def _len_accepted(self, descriptor: str) -> bool:
        return (
            descriptor in {_STRING, _HASH_SET, _OBJECT}
            or descriptor.startswith("[")
            or _list_element(descriptor) is not None
            or self._size_owner(descriptor) is not None
            or self._len_method(descriptor) is not None
            or (
                descriptor != "null"
                and self._compatible(descriptor, "Ljava/lang/CharSequence;")
            )
        )

    def _emit_len(self, node: ast.AST, descriptor: str) -> None:
        """Replace the value on the stack with its length."""
        if descriptor == _STRING:
            signature = self._require_method(
                "java/lang/String", "length", (), static=False, node=node
            )
            self._invoke(signature, "length")
            return
        if descriptor == _OBJECT:
            self._instruction(f"invokestatic py2apk/size({_OBJECT})I")
            return
        if descriptor != "null" and self._compatible(
            descriptor, "Ljava/lang/CharSequence;"
        ):
            signature = self._require_method(
                "java/lang/CharSequence", "length", (), static=False, node=node
            )
            self._invoke(signature, "length")
            return
        if descriptor.startswith("[") or _list_element(descriptor) is not None:
            if _list_element(descriptor) is not None:
                signature = self._require_method(
                    _ARRAY_LIST_OWNER, "size", (), static=False, node=node
                )
                self._invoke(signature, "size")
            else:
                self._instruction("arraylength")
            return
        if descriptor == _HASH_SET:
            signature = self._require_method(
                _HASH_SET_OWNER, "size", (), static=False, node=node
            )
            self._invoke(signature, "size")
            return
        container = self._size_owner(descriptor)
        if container is not None:
            self._instruction(f"invokeinterface {container}/size()I 1")
            return
        own = self._len_method(descriptor)
        if own is None:
            raise self.error(node, f"len() does not accept {descriptor}")
        self._invoke(own, "__len__")

    def _chained_compare_jump(self, node: ast.Compare, label: str) -> None:
        """Jump to ``label`` when a chain fails. Each comparator is emitted once."""
        left_node: ast.expr = node.left
        ordered = all(type(op) in self._ORDERED_FALSE for op in node.ops)
        push = self._compare_number if ordered else self._emit_compare_operand
        left_desc = push(left_node)
        left_slot = self._park(left_desc)
        for op, right_node in zip(node.ops, node.comparators, strict=True):
            right_desc = push(right_node)
            right_slot = self._park(right_desc)
            self._compare_link_jump(
                node,
                op,
                left_node,
                right_node,
                left_desc,
                right_desc,
                left_slot,
                right_slot,
                label,
            )
            left_node = right_node
            left_desc = right_desc
            left_slot = right_slot

    def _compare_link_jump(
        self,
        node: ast.Compare,
        op: ast.cmpop,
        left_node: ast.expr,
        right_node: ast.expr,
        left: str,
        right: str,
        left_slot: int,
        right_slot: int,
        label: str,
    ) -> None:
        if type(op) in self._ORDERED_FALSE:
            self._check_order(node, (left_node, right_node), left, right)
            if _OBJECT in {left, right}:
                self._reload(left_slot, left)
                self._reload(right_slot, right)
                self._ordered_jump(node, op, left, right, label)
                return
            self._reload(left_slot, left)
            left_u = self._unbox(left)
            self._reload(right_slot, right)
            right_u = self._unbox(right)
            self._ordered_jump(node, op, left_u, right_u, label)
            return
        if isinstance(op, ast.In | ast.NotIn):
            self._check_contains(node, left, right)
            left_name = self._cursor_name("chain_l")
            right_name = self._cursor_name("chain_r")
            self.locals[left_name] = (left_slot, left)
            self.locals[right_name] = (right_slot, right)
            left_ref = ast.copy_location(ast.Name(left_name, ast.Load()), left_node)
            right_ref = ast.copy_location(ast.Name(right_name, ast.Load()), right_node)
            try:
                self._emit_contains(node, left_ref, right_ref)
            finally:
                _ = self.locals.pop(left_name, None)
                _ = self.locals.pop(right_name, None)
            absent = isinstance(op, ast.NotIn)
            self._instruction(f"{'ifne' if absent else 'ifeq'} {label}")
            return
        swapped = isinstance(right_node, ast.Constant) and not isinstance(
            left_node, ast.Constant
        )
        if isinstance(op, ast.Eq | ast.NotEq) and self._boxes_link(left, right):
            self._reload(left_slot, left)
            self._box(left)
            self._reload(right_slot, right)
            self._box(right)
            left = right = _UNTYPED
            swapped = False
        else:
            self._reload_pair(left_slot, left, right_slot, right, swapped)
        if isinstance(op, ast.Eq):
            self._equality_jump(node, left, right, label, equal=True, swapped=swapped)
            return
        if isinstance(op, ast.NotEq):
            self._equality_jump(
                node, left, right, label, equal=False, swapped=swapped
            )
            return
        if isinstance(op, ast.Is):
            self._identity_jump(node, left, right, label, same=True, swapped=swapped)
            return
        if isinstance(op, ast.IsNot):
            self._identity_jump(
                node, left, right, label, same=False, swapped=swapped
            )
            return
        raise self.error(node, f"unsupported comparison {type(op).__name__}")

    def _boxes_link(self, left: str, right: str) -> bool:
        """Return whether a link of a chain compares two boxed values."""
        if _numeric(left) and _numeric(right):
            return False
        one_box = (left in _UNBOXED and _numeric(right)) or (
            right in _UNBOXED and _numeric(left)
        )
        return one_box or not self._java_equals(left, right)

    def _reload(self, slot: int, descriptor: str) -> None:
        self._instruction(f"{self._load_opcode(descriptor)} {slot}")

    def _reload_pair(
        self,
        left_slot: int,
        left: str,
        right_slot: int,
        right: str,
        swapped: bool,
    ) -> None:
        if swapped:
            self._reload(right_slot, right)
            self._reload(left_slot, left)
            return
        self._reload(left_slot, left)
        self._reload(right_slot, right)

    def _comparison_operands(self, node: ast.Compare) -> tuple[str, str, bool]:
        """Push a constant before a variable so the constant is the left operand.

        The third value is true when that swap happened, so the source
        left operand is on top of the stack.
        """
        if isinstance(node.ops[0], ast.Lt | ast.LtE | ast.Gt | ast.GtE):
            left = self._compare_number(node.left)
            right = self._compare_number(node.comparators[0])
            return left, right, False
        if isinstance(node.ops[0], ast.Eq | ast.NotEq):
            types = [
                self._compare_operand_type(node.left),
                self._compare_operand_type(node.comparators[0]),
            ]
            text = any(
                isinstance(side, ast.Constant) and isinstance(side.value, str)
                for side in (node.left, node.comparators[0])
            )
            numbers = all(map(_numeric, types))
            if not numbers and not text and not self._java_equals(*types):
                self._compare_object(node.left)
                self._compare_object(node.comparators[0])
                return _UNTYPED, _UNTYPED, False
            boxed = next((kind for kind in types if kind in _UNBOXED), None)
            if boxed is not None and any(map(_numeric, types)):
                _ = self._expression_as(node.left, boxed)
                _ = self._expression_as(node.comparators[0], boxed)
                return boxed, boxed, False
        if isinstance(node.comparators[0], ast.Constant) and not isinstance(
            node.left, ast.Constant
        ):
            right = self._emit_compare_operand(node.comparators[0])
            left = self._emit_compare_operand(node.left)
            return left, right, True
        left = self._emit_compare_operand(node.left)
        right = self._emit_compare_operand(node.comparators[0])
        return left, right, False

    def _equality_jump(
        self,
        node: ast.Compare,
        left: str,
        right: str,
        label: str,
        *,
        equal: bool,
        swapped: bool,
    ) -> None:
        if left in {"I", "Z"} and right in {"I", "Z"}:
            opcode = "if_icmpne" if equal else "if_icmpeq"
            self._instruction(f"{opcode} {label}")
            return
        if _numeric(left) and _numeric(right):
            self._numeric_equality(
                node, left, right, label, equal=equal, swapped=swapped
            )
            return
        if self._equality_call(node, left, right, swapped=swapped):
            self._instruction(f"{'ifeq' if equal else 'ifne'} {label}")
            return
        if _reference(left) and _reference(right):
            self._reference_equality(left, right, label, equal=equal, swapped=swapped)
            return
        # A number and a reference are never equal.
        self._drop_pair(left, right, swapped)
        if equal:
            self._instruction(f"goto {label}")

    def _equality_call(
        self, node: ast.Compare, left: str, right: str, *, swapped: bool
    ) -> bool:
        """Compare with one call that leaves 1 or 0, or return ``False``."""
        if left == _UNTYPED:
            self._instruction(f"invokestatic py2apk/same({_OBJECT}{_OBJECT})Z")
            return True
        if self._sequence_element(left) and self._sequence_element(right):
            pair = (right, left) if swapped else (left, right)
            self._sequence_equality(node, *pair)
            return True
        first = right if swapped else left
        literal = swapped or isinstance(node.left, ast.Constant)
        if not literal or len(node.ops) != 1 or first != _STRING or _numeric(left):
            return False
        # The literal is never null, so it can receive the call.
        self._instruction(f"invokevirtual java/lang/String/equals({_OBJECT})Z")
        return True

    def _drop_pair(self, left: str, right: str, swapped: bool) -> None:
        """Remove the two values of a comparison from the stack."""
        top, bottom = (left, right) if swapped else (right, left)
        self._pop_value(top)
        self._pop_value(bottom)

    def _sequence_equality(self, node: ast.AST, first: str, second: str) -> None:
        """Replace two lists on the stack with 1 when their items are equal."""
        element = self._sequence_element(first)
        if element is None or element != self._sequence_element(second):
            raise self.error(node, f"cannot compare {first} with {second}")
        if _list_element(second) is not None:
            self._emit_to_array(element)
        if _list_element(first) is not None:
            self._instruction("swap")
            self._emit_to_array(element)
        nested = element.startswith("[") or element == _OBJECT
        name = "deepEquals" if nested else "equals"
        array = f"[{_OBJECT}" if element.startswith(("L", "[")) else f"[{element}"
        self._instruction(f"invokestatic java/util/Arrays/{name}({array}{array})Z")

    def _identity_jump(
        self,
        node: ast.Compare,
        left: str,
        right: str,
        label: str,
        *,
        same: bool,
        swapped: bool,
    ) -> None:
        """Jump to ``label`` when ``is`` is false, or when ``is not`` is false."""
        if not (_reference(left) and _reference(right)):
            mixed = (_reference(left) and _numeric(right)) or (
                _numeric(left) and _reference(right)
            )
            if mixed:
                self._drop_pair(left, right, swapped)
                if same:
                    self._instruction(f"goto {label}")
                return
            raise self.error(node, "is compares references")
        left_slot, right_slot = self._park_pair(left, right, swapped)
        if left == "null" and right == "null":
            if not same:
                self._instruction(f"goto {label}")
            return
        if left == "null" or right == "null":
            slot = right_slot if left == "null" else left_slot
            opcode = "ifnonnull" if same else "ifnull"
            self._instruction(f"aload {slot}")
            self._instruction(f"{opcode} {label}")
            return
        opcode = "if_acmpne" if same else "if_acmpeq"
        self._instruction(f"aload {left_slot}")
        self._instruction(f"aload {right_slot}")
        self._instruction(f"{opcode} {label}")

    def _numeric_equality(
        self,
        node: ast.Compare,
        left: str,
        right: str,
        label: str,
        *,
        equal: bool,
        swapped: bool,
    ) -> None:
        left_slot, right_slot = self._park_pair(left, right, swapped)
        if self._mixes_long(left, right):
            self._emit_long_order((left_slot, left), (right_slot, right))
        else:
            target = self._compare_width(node, left, right)
            self._load_widened(left_slot, left, target)
            self._load_widened(right_slot, right, target)
            self._instruction({"J": "lcmp", "F": "fcmpg", "D": "dcmpg"}[target])
        self._instruction(f"{'ifne' if equal else 'ifeq'} {label}")

    def _reference_equality(
        self,
        left: str,
        right: str,
        label: str,
        *,
        equal: bool,
        swapped: bool,
    ) -> None:
        left_slot, right_slot = self._park_pair(left, right, swapped)
        null_left = self._label("eqnull")
        done = self._label("eqdone")
        self._instruction(f"aload {left_slot}")
        self._instruction(f"ifnull {null_left}")
        self._instruction(f"aload {left_slot}")
        self._instruction(f"aload {right_slot}")
        self._instruction("invokevirtual java/lang/Object/equals(Ljava/lang/Object;)Z")
        self._instruction(f"{'ifeq' if equal else 'ifne'} {label}")
        self._instruction(f"goto {done}")
        self._instruction(f"{null_left}:", indented=False)
        self._instruction(f"aload {right_slot}")
        self._instruction(f"{'ifnonnull' if equal else 'ifnull'} {label}")
        self._instruction(f"{done}:", indented=False)

    def _park_pair(self, left: str, right: str, swapped: bool) -> tuple[int, int]:
        if swapped:
            left_slot = self._park(left)
            right_slot = self._park(right)
            return left_slot, right_slot
        right_slot = self._park(right)
        left_slot = self._park(left)
        return left_slot, right_slot

    def _park(self, descriptor: str) -> int:
        slot = self.next_local
        self.next_local += 2 if descriptor in {"J", "D"} else 1
        self._instruction(f"{self._store_opcode(descriptor)} {slot}")
        return slot

    def _load_widened(self, slot: int, source: str, target: str) -> None:
        kind = "I" if source in {"I", "Z"} else source
        self._instruction(f"{self._load_opcode(source)} {slot}")
        opcode = _WIDEN.get((kind, target))
        if opcode:
            self._instruction(opcode)

    def _pop_value(self, descriptor: str) -> None:
        self._instruction("pop2" if descriptor in {"J", "D"} else "pop")
