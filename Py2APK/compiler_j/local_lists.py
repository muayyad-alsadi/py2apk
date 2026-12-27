"""Which local lists must grow, and which locals are tuples.

Pass 2 collects a ``LocalLists`` for each function. It has the full answer for
each list that no call receives. For the other lists, only the Jasmin writer
knows if a method takes a Java array. ``growing`` asks the writer that one
question, and makes the decision here.
"""

from __future__ import annotations

import ast
from collections.abc import Callable, Iterator
from dataclasses import dataclass, field

from Py2APK.compiler_j.list_changes import changed_names
from Py2APK.compiler_j.scopes import FunctionNode, own_nodes, store_names

_FIELD_LIST_ATTR = "_py2apk_field_list"


def is_field_list(node: ast.List) -> bool:
    """Return whether ``node`` is the list literal of ``self.x = [...]``."""
    return bool(getattr(node, _FIELD_LIST_ATTR, False))


@dataclass
class LocalLists:
    """The locals of one function that can hold a list, grouped by alias.

    After ``ys = xs`` the two names are one list. They have the same ``root``.
    """

    origins: dict[str, str] = field(default_factory=dict)
    """Each local, with the name that it is an alias of, or its own name."""
    literals: dict[str, ast.List] = field(default_factory=dict)
    changed: set[str] = field(default_factory=set)
    """The roots of the lists that this function changes, stores, or captures."""
    escapes: list[tuple[ast.Call, str]] = field(default_factory=list)
    """Each call that receives a local, with the name of that local."""

    def root(self, name: str) -> str:
        """Return the one name that stands for all aliases of ``name``."""
        seen: set[str] = set()
        while self.origins.get(name, name) != name and name not in seen:
            seen.add(name)
            name = self.origins[name]
        return name

    def literal(self, name: str) -> ast.List | None:
        """Return a list literal that ``name`` or one of its aliases holds."""
        return self.literals.get(self.root(name))

    def aliases_of(self, roots: set[str]) -> set[str]:
        """Return all names of the lists in ``roots``."""
        return {name for name in self.origins if self.root(name) in roots}

    def growing(self, takes_array: Callable[[ast.Call, str, set[str]], bool]) -> set[str]:
        """Return the names whose list must be an ``ArrayList``.

        ``takes_array(call, name, roots)`` tells if ``call`` accepts a Java array
        for ``name``, when the lists in ``roots`` already grow.
        """
        roots = set(self.changed)
        before = -1
        while len(roots) != before:
            before = len(roots)
            for call, name in self.escapes:
                root = self.root(name)
                if root in roots or root not in self.literals:
                    continue
                if not takes_array(call, name, roots):
                    roots.add(root)
        return self.aliases_of(roots)


def collect_local_lists(statements: list[ast.stmt]) -> LocalLists:
    """Return the lists of a function body, and mark the literals of fields."""
    lists = LocalLists()
    block = ast.Module(statements, [])
    named = [node for node in ast.walk(block) if isinstance(node, ast.NamedExpr)]
    stored: set[str] = set()
    for node in reversed(named):
        stored |= _note_assignment(lists, [node.target], node.value)
    for statement in _simple_statements(statements):
        if isinstance(statement, ast.Assign):
            stored |= _note_assignment(lists, statement.targets, statement.value)
        elif isinstance(statement, ast.AnnAssign) and statement.value is not None:
            stored |= _note_assignment(lists, [statement.target], statement.value)
    for node in ast.walk(block):
        stored |= _note_use(lists, node)
    lists.changed = {lists.root(name) for name in stored if name in lists.origins}
    return lists


def _simple_statements(statements: list[ast.stmt]) -> Iterator[ast.stmt]:
    """Yield the statements of a body and of its blocks, in source order."""
    for statement in statements:
        yield statement
        if isinstance(statement, FunctionNode | ast.ClassDef):
            continue
        for name in ("body", "handlers", "cases", "orelse", "finalbody"):
            for part in getattr(statement, name, []):
                inner = [part] if isinstance(part, ast.stmt) else part.body
                yield from _simple_statements(inner)


def _note_assignment(
    lists: LocalLists, targets: list[ast.expr], value: ast.expr
) -> set[str]:
    """Record the aliases of one assignment. Return the names stored in a field."""
    value = value.target if isinstance(value, ast.NamedExpr) else value
    names = [target.id for target in targets if isinstance(target, ast.Name)]
    stored: set[str] = set()
    for target in targets:
        if isinstance(target, ast.Name):
            _note_name(lists, target.id, value)
        elif isinstance(target, ast.Tuple | ast.List):
            for name in store_names(target):
                _ = lists.origins.setdefault(name, name)
        elif isinstance(target, ast.Attribute):
            stored.update(names)
            if isinstance(value, ast.Name):
                stored.add(value.id)
            elif isinstance(value, ast.List):
                setattr(value, _FIELD_LIST_ATTR, True)
    for name in names[1:]:
        _join(lists, name, names[0])
    return stored


def _note_name(lists: LocalLists, name: str, value: ast.expr) -> None:
    if isinstance(value, ast.Name) and value.id in lists.origins:
        _join(lists, name, value.id)
        return
    _ = lists.origins.setdefault(name, name)
    if isinstance(value, ast.List):
        lists.literals[name] = value
        _ = lists.literals.setdefault(lists.root(name), value)


def _join(lists: LocalLists, name: str, other: str) -> None:
    """Make ``name`` and ``other`` aliases of one list."""
    root = lists.root(lists.origins.setdefault(name, name))
    kept = lists.root(lists.origins.setdefault(other, other))
    if root == kept:
        return
    lists.origins[root] = kept
    if root in lists.literals:
        _ = lists.literals.setdefault(kept, lists.literals[root])


def _note_use(lists: LocalLists, node: ast.AST) -> set[str]:
    """Record a call that receives a local. Return the names that ``node`` changes."""
    if isinstance(node, ast.Lambda):
        return _captured_names(node)
    changed = changed_names(node)
    if changed or not isinstance(node, ast.Call):
        return changed
    values = [*node.args, *(keyword.value for keyword in node.keywords)]
    for value in values:
        passed = value.value if isinstance(value, ast.Starred) else value
        if isinstance(passed, ast.Name) and passed.id in lists.origins:
            lists.escapes.append((node, passed.id))
    return changed


def _captured_names(node: ast.Lambda) -> set[str]:
    """Return the names that a lambda reads from outside."""
    bound = {arg.arg for arg in node.args.args}
    return {
        inner.id
        for inner in ast.walk(node.body)
        if isinstance(inner, ast.Name)
        and isinstance(inner.ctx, ast.Load)
        and inner.id not in bound
    }


@dataclass(frozen=True)
class _TupleSources:
    """The functions, methods, and fields that a module declares as tuples."""

    functions: set[str]
    methods: set[str]
    fields: set[str]

    def makes(self, value: ast.expr, names: set[str]) -> bool:
        """Return whether ``value`` is a tuple, when ``names`` are tuples."""
        if isinstance(value, ast.Tuple):
            return True
        if isinstance(value, ast.Name):
            return value.id in names
        if isinstance(value, ast.Attribute):
            return value.attr in self.fields
        if isinstance(value, ast.Call):
            func = value.func
            if isinstance(func, ast.Name):
                return func.id == "tuple" or func.id in self.functions
            return isinstance(func, ast.Attribute) and func.attr in self.methods
        if isinstance(value, ast.BinOp) and isinstance(value.op, ast.Add | ast.Mult):
            return self.makes(value.left, names) or self.makes(value.right, names)
        if isinstance(value, ast.Subscript) and isinstance(value.slice, ast.Slice):
            return self.makes(value.value, names)
        if isinstance(value, ast.IfExp):
            return self.makes(value.body, names) and self.makes(value.orelse, names)
        return False


def tuple_locals(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    statements: list[ast.stmt],
    tree: ast.Module,
) -> set[str]:
    """Return the locals that hold a tuple, so ``+=`` makes a new value."""
    args = node.args
    every = [*args.posonlyargs, *args.args, *args.kwonlyargs]
    names = {arg.arg for arg in every if _is_tuple_annotation(arg.annotation)}
    if args.vararg is not None:
        names.add(args.vararg.arg)
    nodes = list(own_nodes(statements))
    names |= {
        item.target.id
        for item in nodes
        if isinstance(item, ast.AnnAssign)
        and isinstance(item.target, ast.Name)
        and _is_tuple_annotation(item.annotation)
    }
    sources = _tuple_sources(tree, nodes)
    pairs = [pair for item in nodes for pair in _assigned_values(item)]
    before = -1
    while len(names) != before:
        before = len(names)
        names |= {name for name, value in pairs if sources.makes(value, names)}
    return names


def _assigned_values(node: ast.AST) -> Iterator[tuple[str, ast.expr]]:
    """Yield each name that ``node`` assigns, with its value."""
    if isinstance(node, ast.Assign):
        targets = node.targets
    elif isinstance(node, ast.AnnAssign | ast.NamedExpr):
        targets = [node.target]
    else:
        return
    if node.value is None:
        return
    for target in targets:
        yield from _unpacked(target, node.value)


def _unpacked(target: ast.expr, value: ast.expr) -> Iterator[tuple[str, ast.expr]]:
    if isinstance(target, ast.Name):
        yield target.id, value
        return
    if not isinstance(target, ast.Tuple | ast.List) or not isinstance(value, ast.Tuple):
        return
    starred = any(isinstance(place, ast.Starred) for place in target.elts)
    if starred or len(target.elts) != len(value.elts):
        return
    for place, item in zip(target.elts, value.elts, strict=True):
        yield from _unpacked(place, item)


def _tuple_sources(tree: ast.Module, nodes: list[ast.AST]) -> _TupleSources:
    """Return the tuple declarations of the module and of nested functions."""
    functions = {
        item.name
        for item in (*tree.body, *nodes)
        if isinstance(item, FunctionNode) and _is_tuple_annotation(item.returns)
    }
    methods: dict[str, bool] = {}
    fields: dict[str, bool] = {}
    for owner in tree.body:
        for item in owner.body if isinstance(owner, ast.ClassDef) else []:
            if isinstance(item, FunctionNode):
                is_tuple = _is_tuple_annotation(item.returns)
                methods[item.name] = methods.get(item.name, True) and is_tuple
            elif isinstance(item, ast.AnnAssign) and isinstance(item.target, ast.Name):
                name = item.target.id
                is_tuple = _is_tuple_annotation(item.annotation)
                fields[name] = fields.get(name, True) and is_tuple
    return _TupleSources(
        functions,
        {name for name, only_tuples in methods.items() if only_tuples},
        {name for name, only_tuples in fields.items() if only_tuples},
    )


def _is_tuple_annotation(annotation: ast.expr | None) -> bool:
    """Return whether ``annotation`` names a tuple type."""
    if isinstance(annotation, ast.Constant) and isinstance(annotation.value, str):
        try:
            return _is_tuple_annotation(ast.parse(annotation.value, mode="eval").body)
        except SyntaxError:
            return False
    if isinstance(annotation, ast.Name):
        return annotation.id == "tuple"
    if isinstance(annotation, ast.Subscript) and isinstance(annotation.value, ast.Name):
        if annotation.value.id == "Optional":
            return _is_tuple_annotation(annotation.slice)
        return annotation.value.id == "tuple"
    if isinstance(annotation, ast.BinOp) and isinstance(annotation.op, ast.BitOr):
        sides = (annotation.left, annotation.right)
        return any(_is_tuple_annotation(side) for side in sides)
    return False
