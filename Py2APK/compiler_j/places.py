"""Places that an assignment writes: fields, items, and unpacked names."""

from __future__ import annotations

import ast

from Py2APK.compiler_j.base import _CompilerBase
from Py2APK.compiler_j.calls import _reject_newer_member
from Py2APK.compiler_j.comprehensions import _listed
from Py2APK.compiler_j.generic import (
    _OBJECT,
    _OBJECT_ARRAY,
    _is_tuple,
    _tuple_items,
)
from Py2APK.compiler_j.types import (
    _ARRAY_LIST_OWNER,
    _STRING,
    JasminCompilerError,
    LocalType,
    _descriptor,
    _internal_name,
    _jvm_descriptor,
    _literal_int,
    _MethodSignature,
)

_BAD_VALUE = "java/lang/IllegalArgumentException"
_READERS = {"all", "any", "enumerate", "filter", "max", "min", "sorted", "sum", "zip"}
"""The builtins that read the items of an argument."""


def _is_self(node: ast.expr) -> bool:
    return isinstance(node, ast.Name) and node.id == "self"


def _star_index(targets: list[ast.expr]) -> int | None:
    """Return the position of the starred target."""
    stars = [i for i, item in enumerate(targets) if isinstance(item, ast.Starred)]
    return stars[0] if stars else None


def _item_node(value: ast.expr, index: int, where: ast.AST) -> ast.expr:
    item = ast.Subscript(value, ast.Constant(index), ast.Load())
    return ast.fix_missing_locations(ast.copy_location(item, where))


def _number_node(value: int) -> ast.expr:
    if value >= 0:
        return ast.Constant(value)
    return ast.UnaryOp(ast.USub(), ast.Constant(-value))


def _spread_at(
    node: ast.Call, place: int, value: ast.expr, count: int
) -> ast.Call:
    """Return the call with ``count`` items of ``value`` at ``place``."""
    items = [_item_node(value, index, node) for index in range(count)]
    arguments = [*node.args[:place], *items, *node.args[place + 1 :]]
    return ast.copy_location(ast.Call(node.func, arguments, node.keywords), node)


def _starred_tuple(targets: list[ast.expr], value: ast.Tuple) -> ast.Tuple | None:
    """Return ``1, [2, 3]`` for the targets ``a, *b`` and the value ``1, 2, 3``."""
    star = _star_index(targets)
    after = len(targets) - 1 - (star or 0)
    if star is None or len(value.elts) < len(targets) - 1:
        return None
    end = len(value.elts) - after
    middle = ast.copy_location(ast.List(value.elts[star:end], ast.Load()), value)
    elements = [*value.elts[:star], middle, *value.elts[end:]]
    return ast.copy_location(ast.Tuple(elements, ast.Load()), value)


class _PlacesMixin(_CompilerBase):
    def _base_of(self, owner: str) -> str | None:
        """Return the class that ``owner`` extends."""
        local = self.project.get(owner)
        base = local.base if local is not None else None
        if owner == self.class_internal:
            return base or self.super_internal
        return base or self.catalog.super_of(owner)

    def _instance_field(
        self, owner: str, name: str, node: ast.AST | None = None
    ) -> str | None:
        """Return the type of a field of ``owner``, or of one of its bases."""
        seen: set[str] = set()
        current: str | None = owner
        while current and current not in seen:
            seen.add(current)
            if current == self.class_internal and name in self.fields:
                return self.fields[name]
            local = self.project.get(current)
            if local is not None and name in local.fields:
                return local.fields[name]
            found = self.catalog.field(current, name) if local is None else None
            if found is not None and not found[1]:
                if node is not None:
                    _reject_newer_member(self, node, current, name, name)
                return found[0]
            current = self._base_of(current)
        return None

    def _class_constant(self, owner: str, name: str) -> tuple[str, str] | None:
        """Return the class that holds the constant ``name``, and its type."""
        seen: set[str] = set()
        current: str | None = owner
        while current and current not in seen:
            seen.add(current)
            local = self.project.get(current)
            if local is None:
                return None
            if name in local.static_fields:
                return current, local.static_fields[name]
            current = self._base_of(current)
        return None

    def _load_self(self) -> None:
        if self.lambda_body:
            self._load_local("self")
            return
        self._instruction("aload_0")

    def _local_mro(self, start: str) -> list[LocalType]:
        seen: set[str] = set()
        chain: list[LocalType] = []
        owner = start
        while owner and owner not in seen:
            seen.add(owner)
            local = self.project.get(owner)
            if local is None:
                break
            chain.append(local)
            owner = local.base or ""
        return chain

    def _property_member(
        self, target: ast.Attribute, kind: str
    ) -> _MethodSignature | None:
        value = target.value
        if isinstance(value, ast.Name) and value.id not in self.locals:
            return None
        if not isinstance(value, ast.Name) and self._is_type_reference(value):
            return None
        chain = self._local_mro(self._owner_of(self._type_of(value)))
        if not any(target.attr in local.properties for local in chain):
            return None
        prefix = "$set$" if kind == "setter" else "$del$"
        method_name = f"{prefix}{target.attr}"
        for local in chain:
            members = local.setters if kind == "setter" else local.deleters
            if target.attr in members and method_name in local.methods:
                return local.methods[method_name]
        raise self.error(target, f"property {target.attr!r} has no {kind}")

    def _property_setter(self, target: ast.Attribute) -> _MethodSignature | None:
        """Return the setter signature if ``target`` names a ``@property``."""
        return self._property_member(target, "setter")

    def _property_deleter(self, target: ast.Attribute) -> _MethodSignature | None:
        """Return the deleter signature if ``target`` names a ``@property``."""
        return self._property_member(target, "deleter")

    def _property_access(
        self, target: ast.Attribute
    ) -> tuple[_MethodSignature, _MethodSignature] | None:
        """Return ``(getter, setter)`` if ``target`` is a ``@property``.

        Raises ``JasminCompilerError`` if ``target`` is a read-only property.
        """
        setter = self._property_setter(target)
        if setter is None:
            return None
        seen: set[str] = set()
        owner = self._owner_of(self._type_of(target.value))
        while owner and owner not in seen:
            seen.add(owner)
            local = self.project.get(owner)
            if local is None:
                break
            if target.attr in local.properties:
                getter = self._find_method(owner, target.attr, (), static=False)
                if getter is not None:
                    return getter, setter
                break
            owner = local.base or ""
        raise self.error(target, f"property {target.attr!r} has no getter")

    def _emit_property_get(
        self, target: ast.Attribute, getter: _MethodSignature
    ) -> tuple[str | None, str]:
        """Evaluate the receiver once, call ``getter``, and return ``(recv, type)``."""
        if _is_self(target.value):
            self._load_self()
            self._invoke(getter, target.attr)
            return None, getter.result
        recv_type = self._expression(target.value)
        recv_local = self._hold_temp(recv_type)
        self._load_local(recv_local)
        self._invoke(getter, target.attr)
        return recv_local, getter.result

    def _coerce_attr_value(
        self,
        target: ast.Attribute,
        field_type: str,
        descriptor: str,
        *,
        kind: str,
    ) -> str | None:
        """Coerce the stack value to ``field_type`` and hold wide values."""
        descriptor = self._fit_list(target, descriptor, field_type)
        descriptor = self._widen(descriptor, field_type)
        if _jvm_descriptor(descriptor) != field_type and not self._compatible(
            descriptor, field_type
        ):
            raise self.error(
                target, f"{kind} {target.attr!r} expects {field_type}, got {descriptor}"
            )
        return self._hold_temp(field_type) if field_type in {"D", "J"} else None

    def _emit_property_set(
        self,
        target: ast.Attribute,
        setter: _MethodSignature,
        recv_local: str | None,
        descriptor: str,
    ) -> None:
        """Store the value on the stack through ``setter`` using ``recv_local``."""
        owner, field_type = setter.owner, setter.parameters[0]
        held = self._coerce_attr_value(
            target, field_type, descriptor, kind="property"
        )
        if recv_local is None:
            self._load_self()
        else:
            self._load_local(recv_local)
        if held is None:
            self._instruction("swap")
        else:
            self._load_local(held)
        self._instruction(
            f"invokevirtual {owner}/$set${target.attr}{setter.descriptor}"
        )

    def _field_place(self, target: ast.Attribute) -> tuple[str, str]:
        """Return the class and the type of the field that ``target`` names."""
        setter = self._property_setter(target)
        if setter is not None:
            return setter.owner, setter.parameters[0]
        if _is_self(target.value):
            field_type = self._instance_field(self.class_internal, target.attr, target)
            if field_type is None:
                raise self.error(target, f"unknown field {target.attr!r}")
            return self.class_internal, field_type
        place = self._value_field(target)
        if place is None:
            raise self.error(target, f"cannot assign to the constant {target.attr!r}")
        return place

    def _store_attribute(self, target: ast.Attribute, descriptor: str) -> None:
        """Store the value on the stack in a field or property setter."""
        setter = self._property_setter(target)
        if setter is not None:
            owner, field_type = setter.owner, setter.parameters[0]
        else:
            owner, field_type = self._field_place(target)
        kind = "property" if setter is not None else "field"
        held = self._coerce_attr_value(target, field_type, descriptor, kind=kind)
        # The value is already on the stack; putfield/invokevirtual need object, value.
        if _is_self(target.value):
            self._load_self()
        else:
            _ = self._expression(target.value)
        if held is None:
            self._instruction("swap")
        else:
            self._load_local(held)
        if setter is not None:
            self._instruction(
                f"invokevirtual {owner}/$set${target.attr}{setter.descriptor}"
            )
            return
        self._instruction(f"putfield {owner}/{target.attr} {field_type}")

    def _wrap_index(self, index: ast.expr, sequence: str) -> None:
        """Count a negative index from the end.

        The stack has the sequence and the index, and it keeps both.
        """
        literal = _literal_int(index)
        if literal is not None and literal >= 0:
            return
        done = self._label("index")
        if literal is None:
            self._instruction("dup")
            self._instruction(f"ifge {done}")
        self._instruction("swap")
        self._instruction("dup_x1")
        if sequence == _STRING:
            self._instruction("invokevirtual java/lang/String/length()I")
        elif sequence.startswith("["):
            self._instruction("arraylength")
        else:
            self._instruction(f"invokevirtual {_ARRAY_LIST_OWNER}/size()I")
        self._instruction("iadd")
        if literal is None:
            self._instruction(f"{done}:", indented=False)

    def _unpack_sequence(
        self, targets: list[ast.expr], value: ast.expr, node: ast.AST
    ) -> None:
        """Store the items of ``value``. The length must match, as in Python."""
        sequence = self._type_of(value)
        items = _tuple_items(sequence)
        if items is not None and _star_index(targets) is None:
            if len(items) != len(targets):
                raise self.error(node, "assignment unpack length does not match")
            held = self._hold_value(value)
            for index, target in enumerate(targets):
                self._unpack_item(target, _item_node(held, index, target))
            return
        if sequence == _OBJECT:
            _ = self._expression(value)
            self._instruction(f"invokestatic py2apk/as_array({_OBJECT}){_OBJECT_ARRAY}")
            held = self._named_temp(_OBJECT_ARRAY, value)
        elif sequence == _STRING or self._sequence_element(sequence) is not None:
            held = self._hold_value(value)
        else:
            raise self.error(value, f"cannot unpack a value of type {sequence}")
        star = _star_index(targets)
        if star is None:
            self._check_unpack_length(held, len(targets), node)
        else:
            self._check_unpack_length(held, len(targets) - 1, node, starred=True)
        for index, target in enumerate(targets):
            item = self._unpacked(held, index, star, len(targets))
            place = target.value if isinstance(target, ast.Starred) else target
            self._unpack_item(place, ast.fix_missing_locations(
                ast.copy_location(item, target)
            ))

    def _unpacked(
        self, held: ast.Name, index: int, star: int | None, count: int
    ) -> ast.expr:
        """Return the item at ``index``, or the list that a star takes."""
        if star is None or index < star:
            return ast.Subscript(held, ast.Constant(index), ast.Load())
        if index > star:
            return ast.Subscript(held, _number_node(index - count), ast.Load())
        items = _tuple_items(self._type_of(held))
        after = count - 1 - star
        if items is not None:
            places = range(star, len(items) - after)
            return ast.List(
                [ast.Subscript(held, ast.Constant(i), ast.Load()) for i in places],
                ast.Load(),
            )
        bounds = ast.Slice(_number_node(star), _number_node(-after) if after else None)
        rest = ast.Subscript(held, bounds, ast.Load())
        kind = self._type_of(held)
        return _listed(rest) if kind == _STRING or _is_tuple(kind) else rest

    def _check_unpack_length(
        self, held: ast.Name, count: int, node: ast.AST, *, starred: bool = False
    ) -> None:
        matches = self._label("unpack")
        descriptor = self._expression(held)
        self._emit_len(node, descriptor)
        self._emit_int(count)
        self._instruction(f"{'if_icmpge' if starred else 'if_icmpeq'} {matches}")
        self._instruction(f"new {_BAD_VALUE}")
        self._instruction("dup")
        least = "at least " if starred else ""
        self._instruction(f'ldc "expected {least}{count} values to unpack"')
        self._instruction(f"invokespecial {_BAD_VALUE}/<init>({_STRING})V")
        self._instruction("athrow")
        self._instruction(f"{matches}:", indented=False)

    def _unpack_assign(self, target: ast.Tuple | ast.List, value: ast.expr) -> None:
        stars = sum(isinstance(element, ast.Starred) for element in target.elts)
        if stars > 1:
            raise self.error(target, "only one target can have a star")
        if not isinstance(value, ast.Tuple):
            self._unpack_sequence(target.elts, value, target)
            return
        if any(isinstance(element, ast.Starred) for element in value.elts):
            joined = ast.copy_location(ast.List(value.elts, ast.Load()), value)
            self._unpack_sequence(target.elts, joined, target)
            return
        places = target.elts
        if stars:
            value = _starred_tuple(places, value) or value
            places = [i.value if isinstance(i, ast.Starred) else i for i in places]
        if len(places) != len(value.elts):
            raise self.error(target, "assignment unpack length does not match")
        temps: list[ast.expr] = []
        for place, element in zip(places, value.elts, strict=True):
            wanted = self._held_number(place)
            descriptor = (
                self._expression(element)
                if wanted is None
                else self._expression_as(element, wanted)
            )
            temps.append(self._named_temp(descriptor, element))
        for place, held in zip(places, temps, strict=True):
            self._unpack_item(place, held)

    def _dunder_call(
        self, value: ast.expr, name: str, arguments: list[ast.expr]
    ) -> ast.Call | None:
        """Return the call of a method such as ``__getitem__``, when there is one."""
        owner = self._owner_of(self._type_of(value))
        if not owner or owner.startswith("java/"):
            return None
        kinds = tuple(self._type_of(argument) for argument in arguments)
        if self._find_method(owner, name, kinds, static=False) is None:
            return None
        call = ast.Call(ast.Attribute(value, name, ast.Load()), arguments, [])
        return ast.fix_missing_locations(ast.copy_location(call, value))

    def _spread(self, node: ast.Call, *, emit: bool) -> ast.Call:
        """Replace each ``*pair`` in a call with the items of the tuple."""
        if not any(isinstance(item, ast.Starred) for item in node.args):
            return node
        place, held = next(
            (i, item.value)
            for i, item in enumerate(node.args)
            if isinstance(item, ast.Starred)
        )
        items = _tuple_items(self._type_of(held))
        counts = range(9) if items is None else (len(items),)
        calls = [_spread_at(node, place, held, count) for count in counts]
        if items is None:
            calls = [call for call in calls if self._is_valid_call(call)]
        if len(calls) != 1:
            raise self.error(node, "cannot tell how many arguments the star gives")
        if not emit:
            return self._spread(calls[0], emit=False)
        count = len(calls[0].args) - len(node.args) + 1
        if not isinstance(held, ast.Name):
            held = self._hold_value(held)
        if items is None:
            self._check_unpack_length(ast.Name(held.id, ast.Load()), count, node)
        return self._spread(_spread_at(node, place, held, count), emit=True)

    def _is_valid_call(self, call: ast.Call) -> bool:
        try:
            return self._type_of(call) is not None
        except JasminCompilerError:
            return False

    def _iterated_call(self, value: ast.expr) -> ast.expr:
        """Return ``value.__iter__()`` for an object that has that method."""
        if isinstance(value, ast.Lambda | ast.Starred | ast.GeneratorExp):
            return value
        if self._is_generator_type(self._type_of(value)):
            return value
        return self._dunder_call(value, "__iter__", []) or value

    def _iterated_arguments(self, node: ast.Call) -> ast.Call:
        """Let ``sorted(bag)`` and its relatives read an iterable object."""
        if not isinstance(node.func, ast.Name) or node.func.id not in _READERS:
            return node
        if self._is_shadowed(node.func.id):
            return node
        arguments = [self._iterated_call(item) for item in node.args]
        if node.func.id == "sorted" and len(arguments) == 1:
            kind = self._type_of(arguments[0])
            if self._is_generator_type(kind):
                arguments = [_listed(arguments[0])]
        return ast.copy_location(ast.Call(node.func, arguments, node.keywords), node)


    def _unpack_item(self, target: ast.expr, item: ast.expr) -> None:
        """Assign one unpacked item. ``_`` can take items of any type."""
        if isinstance(target, ast.Name) and target.id == "_":
            known = self.locals.get("_")
            if known is not None and known[1] != _jvm_descriptor(self._type_of(item)):
                return
        self._assign(target, item)

    def _chained_assign(self, targets: list[ast.expr], value: ast.expr) -> None:
        """Lower ``a = b = value``. Python evaluates ``value`` one time."""
        if isinstance(value, ast.Constant):
            held: ast.expr = value
        else:
            sink = next(
                (
                    target.id
                    for target in targets
                    if isinstance(target, ast.Name)
                    and target.id in self.mutable_lists
                ),
                None,
            )
            previous = self.list_sink
            self.list_sink = sink
            try:
                held = self._hold_value(value)
            finally:
                self.list_sink = previous
        for target in targets:
            self._assign(target, held)

    def _self_type(self) -> str:
        return _descriptor(self.class_internal)

    def _owner_of(self, descriptor: str) -> str:
        """Return the class name of a reference type, or an empty name."""
        jvm = _jvm_descriptor(descriptor)
        return _internal_name(jvm) if jvm.startswith("L") else ""
