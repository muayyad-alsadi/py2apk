"""The type of a local that its first value does not show.

``found = None`` and ``items = []`` do not name a type. The later values in
the same function do, so this pass reads them before the code is emitted.
"""

from __future__ import annotations

import ast
from contextlib import suppress

from Py2APK.compiler_j.base import _CompilerBase
from Py2APK.compiler_j.generic import (
    _grown_list,
    _is_empty_container,
    _map_type,
    _set_type,
    _tuple_items,
)
from Py2APK.compiler_j.passes.facts import get_function_facts
from Py2APK.compiler_j.types import (
    _STRING,
    JasminCompilerError,
    _list_origin,
    _optional_descriptor,
)

_EMPTY = ""
_UNCLEAR = "?"


class _HintsMixin(_CompilerBase):
    def _hint_locals(
        self,
        node: ast.FunctionDef | ast.AsyncFunctionDef,
        statements: list[ast.stmt] | None = None,
    ) -> None:
        """Find the types of the locals that need a later value."""
        self.local_hints = {}
        facts = get_function_facts(node)
        origins = dict(facts.list_origins)
        unclear_roots = {
            _list_origin(name, origins)
            for name in facts.unclear_names
            if name in origins
        }
        unclear = set(facts.unclear_names) | {
            name
            for name in origins
            if _list_origin(name, origins) in unclear_roots
        }
        if not unclear:
            return
        body = node.body if statements is None else statements
        found: dict[str, str] = {}
        empty_names: set[str] = set()
        with self._inner_scope():
            fixed = set(self.locals)
            for _pass in range(3):
                self._walk_types(body, found, fixed, empty_names)
                self._propagate_alias_hints(node, origins, found, fixed, empty_names)
        self.local_hints = {
            name: kind
            for name, kind in found.items()
            if name in unclear and kind not in {_EMPTY, _UNCLEAR, "null"}
        }

    def _propagate_alias_hints(
        self,
        node: ast.AST,
        origins: dict[str, str],
        found: dict[str, str],
        fixed: set[str],
        empty_names: set[str],
    ) -> None:
        """Propagate empty-container hints across alias groups and reject conflicts."""
        groups: dict[str, list[str]] = {}
        for name in origins:
            groups.setdefault(_list_origin(name, origins), []).append(name)
        for members in groups.values():
            if not any(
                m in empty_names or found.get(m) == _EMPTY for m in members
            ):
                continue
            for m in members:
                empty_names.add(m)
            resolved: str | None = None
            for m in members:
                kind = found.get(m)
                if kind is None or kind in {_EMPTY, "null"}:
                    continue
                if kind == _UNCLEAR:
                    raise self.error(
                        node,
                        f"conflicting inferred element types for empty container {m!r}",
                    )
                if resolved is None:
                    resolved = kind
                else:
                    merged = self._merge_types(resolved, kind)
                    if merged == _UNCLEAR:
                        raise self.error(
                            node,
                            f"conflicting inferred element types for empty container {m!r}: "
                            f"{resolved} and {kind}",
                        )
                    resolved = merged
            if resolved is None:
                continue
            for m in members:
                if m in fixed:
                    continue
                found[m] = resolved
                self._declare(ast.Name(m), resolved)

    def _read_type(self, node: ast.expr) -> str | None:
        """Return the type of ``node``, or ``None`` when it is not known yet."""
        if _is_empty_container(node):
            return _EMPTY
        try:
            return self._type_of(node)
        except (JasminCompilerError, ValueError):
            return None

    def _note_type(
        self,
        name: str,
        kind: str | None,
        found: dict[str, str],
        fixed: set[str],
        empty_names: set[str] | None = None,
        where: ast.AST | None = None,
    ) -> None:
        if name in fixed or kind is None or kind in {"V", "lambda"}:
            return
        if kind == _EMPTY and empty_names is not None:
            empty_names.add(name)
        known = found.get(name)
        merged = self._merge_types(known, kind)
        if (
            merged == _UNCLEAR
            and empty_names is not None
            and name in empty_names
            and known not in {None, _EMPTY, _UNCLEAR, "null"}
        ):
            raise self.error(
                where or ast.Pass(),
                f"conflicting inferred element types for empty container {name!r}: "
                f"{known} and {kind}",
            )
        found[name] = merged
        if merged not in {_EMPTY, _UNCLEAR, "null"}:
            self._declare(ast.Name(name), merged)

    def _merge_types(self, known: str | None, kind: str) -> str:
        if known is None or known == kind:
            return kind
        if _EMPTY in {known, kind}:
            return known or kind
        if _UNCLEAR in {known, kind}:
            return _UNCLEAR
        try:
            if known == "null":
                return _optional_descriptor(kind)
            if kind == "null":
                return _optional_descriptor(known)
            return self._common_type(ast.Pass(), known, kind)
        except JasminCompilerError:
            return _UNCLEAR

    def _walk_types(
        self,
        statements: list[ast.stmt],
        found: dict[str, str],
        fixed: set[str],
        empty_names: set[str],
    ) -> None:
        for node in statements:
            if isinstance(node, ast.Assign):
                for target in node.targets:
                    self._note_target(target, node.value, found, fixed, empty_names)
            elif isinstance(node, ast.AugAssign):
                self._note_aug_assign(node, found, fixed, empty_names)
            elif isinstance(node, ast.AnnAssign):
                self._note_annotation(node, found, fixed, empty_names)
            elif isinstance(node, ast.Return):
                self._note_returned(node, found, fixed, empty_names)
            elif isinstance(node, ast.Expr):
                self._note_growth(node.value, found, fixed, empty_names)
            self._walk_inner(node, found, fixed, empty_names)

    def _walk_inner(
        self,
        node: ast.stmt,
        found: dict[str, str],
        fixed: set[str],
        empty_names: set[str],
    ) -> None:
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            return
        if isinstance(node, ast.For):
            with suppress(JasminCompilerError, ValueError):
                self._preview_target(node.target, node.iter)
        if isinstance(node, ast.If | ast.While):
            with suppress(JasminCompilerError, ValueError):
                self._declare_named(node.test)
        for name in ("body", "orelse", "finalbody"):
            inner = getattr(node, name, None)
            if isinstance(inner, list):
                self._walk_types(inner, found, fixed, empty_names)
        for handler in getattr(node, "handlers", []):
            self._walk_types(handler.body, found, fixed, empty_names)
        for case in getattr(node, "cases", []):
            self._walk_types(case.body, found, fixed, empty_names)

    def _grown_kind(self, name: str, kind: str) -> str:
        """Return the growable list type when ``name`` is a list that changes."""
        if name not in self.mutable_lists:
            return kind
        if kind == "[B" or _tuple_items(kind) is not None:
            return kind
        element = self._sequence_element(kind)
        return kind if element is None else _grown_list(element)

    def _note_target(
        self,
        target: ast.expr,
        value: ast.expr,
        found: dict[str, str],
        fixed: set[str],
        empty_names: set[str],
    ) -> None:
        if isinstance(target, ast.Name):
            self._note_name_target(target, value, found, fixed, empty_names)
        elif isinstance(target, ast.Attribute):
            self._note_field_target(target, value, found, fixed, empty_names)
        elif isinstance(target, ast.Subscript):
            self._note_item_target(target, value, found, fixed, empty_names)
        elif isinstance(target, ast.Tuple | ast.List):
            self._note_unpack_target(target, value, found, fixed, empty_names)

    def _note_name_target(
        self,
        target: ast.Name,
        value: ast.expr,
        found: dict[str, str],
        fixed: set[str],
        empty_names: set[str],
    ) -> None:
        kind = self._read_type(value)
        if kind is None and isinstance(value, ast.Name) and value.id in found:
            kind = found[value.id]
        if kind is not None:
            kind = self._grown_kind(target.id, kind)
        self._note_type(target.id, kind, found, fixed, empty_names, target)

    def _note_field_target(
        self,
        target: ast.Attribute,
        value: ast.expr,
        found: dict[str, str],
        fixed: set[str],
        empty_names: set[str],
    ) -> None:
        """Give an empty container the type of the field that takes it."""
        if not isinstance(value, ast.Name):
            return
        if value.id not in empty_names and found.get(value.id) != _EMPTY:
            return
        kind = self._read_type(target)
        if kind is None or kind in {_EMPTY, _UNCLEAR, "null"}:
            return
        kind = self._grown_kind(value.id, kind)
        self._note_type(value.id, kind, found, fixed, empty_names, target)

    def _note_item_target(
        self,
        target: ast.Subscript,
        value: ast.expr,
        found: dict[str, str],
        fixed: set[str],
        empty_names: set[str],
    ) -> None:
        """Read the map type from ``items[key] = value``."""
        owner = target.value
        if not isinstance(owner, ast.Name):
            return
        key, item = self._read_type(target.slice), self._read_type(value)
        if found.get(owner.id) != _EMPTY and owner.id not in empty_names:
            return
        if key and item:
            self._note_type(
                owner.id, _map_type(key, item), found, fixed, empty_names, target
            )

    def _note_unpack_target(
        self,
        target: ast.Tuple | ast.List,
        value: ast.expr,
        found: dict[str, str],
        fixed: set[str],
        empty_names: set[str],
    ) -> None:
        stars = any(isinstance(place, ast.Starred) for place in target.elts)
        same = isinstance(value, ast.Tuple) and len(value.elts) == len(target.elts)
        if isinstance(value, ast.Tuple) and same and not stars:
            for place, item in zip(target.elts, value.elts, strict=True):
                self._note_target(place, item, found, fixed, empty_names)
            return
        self._note_spread(target, value, found, fixed, empty_names)

    def _note_spread(
        self,
        target: ast.Tuple | ast.List,
        value: ast.expr,
        found: dict[str, str],
        fixed: set[str],
        empty_names: set[str],
    ) -> None:
        """Give the unpacked names the item types of one value."""
        stars = any(isinstance(place, ast.Starred) for place in target.elts)
        kind = self._read_type(value)
        if not kind:
            return
        items = None if stars else _tuple_items(kind)
        one = _STRING if kind == _STRING else self._sequence_element(kind)
        for index, place in enumerate(target.elts):
            if isinstance(place, ast.Starred) and isinstance(place.value, ast.Name):
                rest = _grown_list(one) if one else None
                self._note_type(place.value.id, rest, found, fixed, empty_names, place)
            if not isinstance(place, ast.Name):
                continue
            known = items[index] if items and index < len(items) else one
            self._note_type(place.id, known, found, fixed, empty_names, place)

    def _iter_element(self, node: ast.expr) -> str | None:
        """Return the element type of an iterable expression, or ``None``."""
        kind = self._read_type(node)
        if not kind or kind == "null":
            return None
        if kind != "[B":
            element = self._sequence_element(kind)
            if element is not None:
                return element
        try:
            return self._iterated_type(node)
        except (JasminCompilerError, ValueError):
            return None

    def _note_aug_assign(
        self,
        node: ast.AugAssign,
        found: dict[str, str],
        fixed: set[str],
        empty_names: set[str],
    ) -> None:
        if not isinstance(node.target, ast.Name):
            return
        name = node.target.id
        if isinstance(node.op, ast.Add) and (
            found.get(name) == _EMPTY or name in empty_names
        ):
            element = self._iter_element(node.value)
            if element is not None:
                self._note_type(
                    name, _grown_list(element), found, fixed, empty_names, node
                )
                return
        value = ast.copy_location(ast.BinOp(node.target, node.op, node.value), node)
        self._note_type(
            name, self._read_type(value), found, fixed, empty_names, node
        )

    def _note_annotation(
        self,
        node: ast.AnnAssign,
        found: dict[str, str],
        fixed: set[str],
        empty_names: set[str],
    ) -> None:
        if not isinstance(node.target, ast.Name):
            return
        try:
            kind = self._annotation(node.annotation)
        except JasminCompilerError:
            return
        kind = self._grown_kind(node.target.id, kind)
        self._note_type(node.target.id, kind, found, fixed, empty_names, node)

    def _note_returned(
        self,
        node: ast.Return,
        found: dict[str, str],
        fixed: set[str],
        empty_names: set[str],
    ) -> None:
        value = node.value
        if not isinstance(value, ast.Name) or (
            found.get(value.id) != _EMPTY and value.id not in empty_names
        ):
            return
        kind = self._grown_kind(value.id, self.method_result)
        self._note_type(value.id, kind, found, fixed, empty_names, node)

    def _note_growth(
        self,
        node: ast.expr,
        found: dict[str, str],
        fixed: set[str],
        empty_names: set[str],
    ) -> None:
        """Read the item type from ``items.append(value)`` and its relatives."""
        if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
            return
        owner = node.func.value
        if not isinstance(owner, ast.Name) or not node.args:
            return
        if owner.id in fixed or (
            found.get(owner.id) != _EMPTY and owner.id not in empty_names
        ):
            return
        name = node.func.attr
        if name == "extend":
            element = self._iter_element(node.args[-1])
            if element is not None:
                self._note_type(
                    owner.id, _grown_list(element), found, fixed, empty_names, node
                )
            return
        kind = self._read_type(node.args[-1])
        if not kind or kind == "null":
            return
        if name in {"append", "insert"}:
            self._note_type(
                owner.id, _grown_list(kind), found, fixed, empty_names, node
            )
        elif name == "add":
            self._note_type(
                owner.id, _set_type(kind), found, fixed, empty_names, node
            )
