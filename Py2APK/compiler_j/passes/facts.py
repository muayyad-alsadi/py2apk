"""Untyped per-function facts collected in pass 2."""

from __future__ import annotations

import ast
from collections.abc import Iterator
from dataclasses import dataclass
from typing import TYPE_CHECKING

from Py2APK.compiler_j.generic import _is_empty_container
from Py2APK.compiler_j.list_changes import changed_names
from Py2APK.compiler_j.scopes import (
    arg_names,
    function_names,
    has_own_yield,
    own_nodes,
    scope_names,
    store_names,
)
from Py2APK.compiler_j.types import _list_origin

if TYPE_CHECKING:
    from Py2APK.compiler_j.passes.registry import Ctx

_FACTS_ATTR = "_py2apk_function_facts"
_FIELD_LIST_ATTR = "_py2apk_field_list"
_EAGER_CALL_ATTR = "_py2apk_eager"

@dataclass(frozen=True)
class ParamCallPass:
    """One call site where a function parameter is forwarded as an argument."""

    param: str
    call: ast.Call
    arg_index: int | None = None
    keyword: str | None = None
    starred: bool = False


@dataclass(frozen=True)
class FunctionFacts:
    """Untyped facts computed for one function body during pass 2."""

    non_final: frozenset[str] = frozenset()
    is_async: bool = False
    list_origins: tuple[tuple[str, str], ...] = ()
    list_literals: tuple[tuple[str, ast.List], ...] = ()
    list_mutated: frozenset[str] = frozenset()
    list_escapes: tuple[tuple[ast.Call, str], ...] = ()
    unclear_names: frozenset[str] = frozenset()
    maybe_unassigned: tuple[tuple[str, int], ...] = ()
    mutated_field_aliases: frozenset[str] = frozenset()
    list_subscript_stores: tuple[tuple[ast.Subscript, str], ...] = ()
    param_passes: tuple[ParamCallPass, ...] = ()


def get_function_facts(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
) -> FunctionFacts:
    """Return the pass-2 facts attached to *node*, or raise an internal error."""
    facts = getattr(node, _FACTS_ATTR, None)
    if isinstance(facts, FunctionFacts):
        return facts
    raise RuntimeError(
        f"missing function_facts on {node.name} "
        "(was pass 2 'function_facts' disabled?)"
    )


def is_field_list(node: ast.List) -> bool:
    """Return True when pass 2 marked *node* as an inline field list literal."""
    return bool(getattr(node, _FIELD_LIST_ATTR, False))


def eager_call_lambda(call: ast.Call) -> ast.Lambda:
    """Return ``lambda: call``, marked for ``is_eager_call``.

    The writer evaluates the function and the arguments of ``call`` one time,
    left to right, where the lambda is made, not when it runs.
    """
    lam = ast.Lambda(ast.arguments([], [], None, [], [], None, []), call)
    setattr(lam, _EAGER_CALL_ATTR, True)
    return lam


def is_eager_call(node: ast.Lambda) -> bool:
    """Return True when ``eager_call_lambda`` made *node*."""
    return bool(getattr(node, _EAGER_CALL_ATTR, False))


def is_function_facts(node: ast.AST, _ctx: Ctx) -> bool:
    """Match any function or async function definition."""
    return isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)


def collect_function_facts(node: ast.AST, _ctx: Ctx) -> ast.AST:
    """Attach untyped facts to *node* after all child rewrites have run."""
    if not isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef):
        return node
    (
        origins,
        literals,
        mutated,
        escapes,
        mutated_fields,
        subscript_stores,
    ) = _scan_lists(node.body)
    facts = FunctionFacts(
        non_final=frozenset(_non_final_names(node)),
        is_async=isinstance(node, ast.AsyncFunctionDef),
        list_origins=tuple(origins.items()),
        list_literals=tuple(literals.items()),
        list_mutated=frozenset(mutated),
        list_escapes=tuple(escapes),
        unclear_names=frozenset(_unclear_names(node.body)),
        maybe_unassigned=find_maybe_unassigned(node),
        mutated_field_aliases=frozenset(mutated_fields),
        list_subscript_stores=tuple(subscript_stores),
        param_passes=tuple(_param_passes(node)),
    )
    setattr(node, _FACTS_ATTR, facts)
    return node


def _param_passes(
    fn: ast.FunctionDef | ast.AsyncFunctionDef,
) -> Iterator[ParamCallPass]:
    """Yield each call in ``fn`` that gets one of its parameters as an argument."""
    params = set(arg_names(fn.args)) - {"self", "cls"}
    for node in own_nodes(fn.body):
        if not isinstance(node, ast.Call):
            continue
        for index, arg in enumerate(node.args):
            starred = isinstance(arg, ast.Starred)
            value = arg.value if isinstance(arg, ast.Starred) else arg
            if isinstance(value, ast.Name) and value.id in params:
                yield ParamCallPass(value.id, node, index, starred=starred)
        for kw in node.keywords:
            if isinstance(kw.value, ast.Name) and kw.value.id in params:
                yield ParamCallPass(kw.value.id, node, keyword=kw.arg)


def _unclear_names(statements: list[ast.stmt]) -> set[str]:
    """Return the names with ``None``, an empty value, or more values."""
    unclear: set[str] = set()
    seen: set[str] = set()
    for node in ast.walk(ast.Module(statements, [])):
        if isinstance(node, ast.AugAssign) and isinstance(node.target, ast.Name):
            unclear.add(node.target.id)
        if not isinstance(node, ast.Assign):
            continue
        none = isinstance(node.value, ast.Constant) and node.value.value is None
        for target in node.targets:
            for name in store_names(target):
                if none or _is_empty_container(node.value) or name in seen:
                    unclear.add(name)
                seen.add(name)
    return unclear


def _scan_lists(
    statements: list[ast.stmt],
) -> tuple[
    dict[str, str],
    dict[str, ast.List],
    set[str],
    list[tuple[ast.Call, str]],
    set[str],
    list[tuple[ast.Subscript, str]],
]:
    origins: dict[str, str] = {}
    literals: dict[str, ast.List] = {}
    field_names: set[str] = set()
    field_aliases: dict[str, set[str]] = {}
    subscript_stores: list[tuple[ast.Subscript, str]] = []
    appends: set[str] = set()
    captured: set[str] = set()
    escapes: list[tuple[ast.Call, str]] = []
    named: list[ast.stmt] = [
        ast.Assign([node.target], node.value)
        for node in ast.walk(ast.Module(body=statements, type_ignores=[]))
        if isinstance(node, ast.NamedExpr)
    ]
    named.reverse()
    _note_list_assignments(
        named + statements,
        origins,
        literals,
        field_names,
        field_aliases,
        subscript_stores,
    )
    _note_list_uses(statements, origins, appends, captured, escapes)
    mutated: set[str] = set()
    for name in appends | field_names | captured:
        if name in origins:
            mutated.add(_list_origin(name, origins))
    mutated_fields = {attr for name in mutated for attr in field_aliases.get(name, ())}
    return origins, literals, mutated, escapes, mutated_fields, subscript_stores


def _nested_stmt_lists(statement: ast.stmt) -> list[list[ast.stmt]]:
    """Return child statement lists of compound control-flow statements."""
    if isinstance(statement, ast.If | ast.While | ast.For | ast.AsyncFor):
        return [statement.body, statement.orelse]
    if isinstance(statement, ast.With | ast.AsyncWith):
        return [statement.body]
    if isinstance(statement, ast.Try):
        return [
            statement.body,
            *(handler.body for handler in statement.handlers),
            statement.orelse,
            statement.finalbody,
        ]
    if isinstance(statement, ast.Match):
        return [case.body for case in statement.cases]
    return []


def _merge_origins(
    origins: dict[str, str],
    literals: dict[str, ast.List],
    field_aliases: dict[str, set[str]],
    left: str,
    right: str,
) -> str:
    """Merge alias groups of *left* and *right*, preserving literals and field aliases."""
    left_root = _list_origin(origins.setdefault(left, left), origins)
    right_root = _list_origin(origins.setdefault(right, right), origins)
    if left_root != right_root:
        origins[left_root] = right_root
        if left_root in literals and right_root not in literals:
            literals[right_root] = literals[left_root]
        if left_root in field_aliases:
            field_aliases.setdefault(right_root, set()).update(
                field_aliases.pop(left_root)
            )
    return right_root


def _note_list_target(
    statement: ast.stmt,
    origins: dict[str, str],
    literals: dict[str, ast.List],
    field_names: set[str],
    field_aliases: dict[str, set[str]],
    subscript_stores: list[tuple[ast.Subscript, str]],
) -> None:
    targets: list[ast.expr]
    value: ast.expr | None = None
    if isinstance(statement, ast.Assign):
        targets = list(statement.targets)
        value = statement.value
    elif isinstance(statement, ast.AnnAssign):
        targets = [statement.target]
        value = statement.value
    else:
        return
    if not targets or value is None:
        return
    rhs: ast.expr = value.target if isinstance(value, ast.NamedExpr) else value
    name_targets = [t for t in targets if isinstance(t, ast.Name)]
    for target in targets:
        if isinstance(target, ast.Tuple | ast.List):
            for name in store_names(target):
                _ = origins.setdefault(name, name)
        if isinstance(target, ast.Attribute):
            if isinstance(rhs, ast.Name):
                field_names.add(rhs.id)
            elif isinstance(rhs, ast.List):
                setattr(rhs, _FIELD_LIST_ATTR, True)
            for named in name_targets:
                field_names.add(named.id)
        if isinstance(target, ast.Subscript) and not isinstance(
            target.slice, ast.Slice
        ):
            if isinstance(rhs, ast.Name):
                subscript_stores.append((target, rhs.id))
            elif name_targets:
                subscript_stores.append((target, name_targets[0].id))
        if isinstance(target, ast.Name) and isinstance(rhs, ast.List):
            root = _list_origin(origins.setdefault(target.id, target.id), origins)
            literals[target.id] = rhs
            literals.setdefault(root, rhs)
        elif (
            isinstance(target, ast.Name)
            and isinstance(rhs, ast.Name)
            and rhs.id in origins
        ):
            _merge_origins(origins, literals, field_aliases, target.id, rhs.id)
        elif isinstance(target, ast.Name):
            origin = _list_origin(origins.setdefault(target.id, target.id), origins)
            if isinstance(rhs, ast.Attribute):
                field_aliases.setdefault(origin, set()).add(rhs.attr)
    if len(name_targets) > 1:
        anchor = name_targets[0].id
        for extra in name_targets[1:]:
            _merge_origins(origins, literals, field_aliases, extra.id, anchor)


def _note_list_assignments(
    body: list[ast.stmt],
    origins: dict[str, str],
    literals: dict[str, ast.List],
    field_names: set[str],
    field_aliases: dict[str, set[str]],
    subscript_stores: list[tuple[ast.Subscript, str]],
) -> None:
    for statement in body:
        nested = _nested_stmt_lists(statement)
        if nested:
            for block in nested:
                _note_list_assignments(
                    block,
                    origins,
                    literals,
                    field_names,
                    field_aliases,
                    subscript_stores,
                )
            continue
        _note_list_target(
            statement,
            origins,
            literals,
            field_names,
            field_aliases,
            subscript_stores,
        )


def _note_list_uses(
    statements: list[ast.stmt],
    origins: dict[str, str],
    appends: set[str],
    captured: set[str],
    escapes: list[tuple[ast.Call, str]],
) -> None:
    for node in ast.walk(ast.Module(body=statements, type_ignores=[])):
        if isinstance(node, ast.Lambda):
            captured.update(_captured_names(node))
        changed = changed_names(node)
        appends.update(changed)
        if changed or not isinstance(node, ast.Call):
            continue
        for argument in node.args:
            if isinstance(argument, ast.Name) and argument.id in origins:
                escapes.append((node, argument.id))
            elif (
                isinstance(argument, ast.Starred)
                and isinstance(argument.value, ast.Name)
                and argument.value.id in origins
            ):
                escapes.append((node, argument.value.id))
        escapes.extend(
            (node, kw.value.id)
            for kw in node.keywords
            if isinstance(kw.value, ast.Name) and kw.value.id in origins
        )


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


def _non_final_names(node: ast.FunctionDef | ast.AsyncFunctionDef) -> set[str]:
    """Return locals that a nested lambda must not capture."""
    parameters = set(arg_names(node.args))
    counts: dict[str, int] = {}
    looped: set[str] = set()
    for statement in node.body:
        _walk_assignments(statement, in_loop=False, counts=counts, looped=looped)
    chosen = {name for name, count in counts.items() if count > 1}
    chosen.update(looped)
    chosen.update(name for name in parameters if counts.get(name, 0) > 0)
    return chosen


def _walk_assignments(
    node: ast.AST,
    *,
    in_loop: bool,
    counts: dict[str, int],
    looped: set[str],
) -> None:
    if isinstance(
        node, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef | ast.Lambda
    ):
        return
    if isinstance(node, ast.For | ast.AsyncFor):
        _note_targets(node.target, in_loop=True, counts=counts, looped=looped)
        _walk_assignments(node.iter, in_loop=in_loop, counts=counts, looped=looped)
        for child in (*node.body, *node.orelse):
            _walk_assignments(child, in_loop=True, counts=counts, looped=looped)
        return
    if isinstance(node, ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp):
        in_loop = True
    if isinstance(node, ast.While):
        _walk_assignments(node.test, in_loop=True, counts=counts, looped=looped)
        for child in (*node.body, *node.orelse):
            _walk_assignments(child, in_loop=True, counts=counts, looped=looped)
        return
    if isinstance(node, ast.Assign):
        for target in node.targets:
            _note_targets(target, in_loop=in_loop, counts=counts, looped=looped)
        _walk_assignments(node.value, in_loop=in_loop, counts=counts, looped=looped)
        return
    if isinstance(node, ast.AnnAssign):
        _note_targets(node.target, in_loop=in_loop, counts=counts, looped=looped)
        if node.value is not None:
            _walk_assignments(node.value, in_loop=in_loop, counts=counts, looped=looped)
        return
    if isinstance(node, ast.AugAssign | ast.NamedExpr):
        _note_targets(node.target, in_loop=in_loop, counts=counts, looped=looped)
        _walk_assignments(node.value, in_loop=in_loop, counts=counts, looped=looped)
        return
    if isinstance(node, ast.If | ast.Try):
        _walk_branch_assignments(node, in_loop=in_loop, counts=counts, looped=looped)
        return
    if isinstance(node, ast.With):
        _walk_with_assignments(node, in_loop=in_loop, counts=counts, looped=looped)
        return
    if isinstance(node, ast.ExceptHandler):
        if isinstance(node.name, str):
            _note_name(node.name, in_loop=in_loop, counts=counts, looped=looped)
        for child in node.body:
            _walk_assignments(child, in_loop=in_loop, counts=counts, looped=looped)
        return
    for child in ast.iter_child_nodes(node):
        _walk_assignments(child, in_loop=in_loop, counts=counts, looped=looped)


def _walk_branch_assignments(
    node: ast.If | ast.Try,
    *,
    in_loop: bool,
    counts: dict[str, int],
    looped: set[str],
) -> None:
    if isinstance(node, ast.If):
        _walk_assignments(node.test, in_loop=in_loop, counts=counts, looped=looped)
        branches: list[list[ast.AST]] = [list(node.body), list(node.orelse)]
        tail: list[ast.AST] = []
    else:
        branches = [[*node.body, *node.orelse], *([h] for h in node.handlers)]
        tail = list(node.finalbody)
    base = dict(counts)
    merged = dict(base)
    for branch in branches:
        counts.clear()
        counts.update(base)
        for child in branch:
            _walk_assignments(child, in_loop=in_loop, counts=counts, looped=looped)
        for name, count in counts.items():
            merged[name] = max(merged.get(name, 0), count)
    counts.clear()
    counts.update(merged)
    for child in tail:
        _walk_assignments(child, in_loop=in_loop, counts=counts, looped=looped)


def _walk_with_assignments(
    node: ast.With,
    *,
    in_loop: bool,
    counts: dict[str, int],
    looped: set[str],
) -> None:
    for item in node.items:
        if item.optional_vars is not None:
            _note_targets(
                item.optional_vars, in_loop=in_loop, counts=counts, looped=looped
            )
        _walk_assignments(
            item.context_expr, in_loop=in_loop, counts=counts, looped=looped
        )
    for child in node.body:
        _walk_assignments(child, in_loop=in_loop, counts=counts, looped=looped)


def _note_targets(
    node: ast.AST,
    *,
    in_loop: bool,
    counts: dict[str, int],
    looped: set[str],
) -> None:
    for name in store_names(node):
        _note_name(name, in_loop=in_loop, counts=counts, looped=looped)


def _note_name(
    name: str,
    *,
    in_loop: bool,
    counts: dict[str, int],
    looped: set[str],
) -> None:
    counts[name] = counts.get(name, 0) + 1
    if in_loop:
        looped.add(name)


def find_maybe_unassigned(
    node: ast.FunctionDef | ast.AsyncFunctionDef,
) -> tuple[tuple[str, int], ...]:
    """Return ``(name, lineno)`` pairs for locals that may be read unassigned."""
    if has_own_yield(node.body):
        return ()
    names = function_names(node)
    tracked = names.locals - names.params
    if not tracked:
        return ()
    analyzer = _DefiniteAssign(frozenset(tracked))
    analyzer.analyze_block(node.body, set())
    return tuple(sorted(analyzer.flagged.items(), key=lambda item: (item[1], item[0])))


def _is_irrefutable(pattern: ast.pattern) -> bool:
    """Return True when a ``match`` pattern always matches."""
    if isinstance(pattern, ast.MatchAs):
        return pattern.pattern is None or _is_irrefutable(pattern.pattern)
    if isinstance(pattern, ast.MatchOr):
        return any(_is_irrefutable(item) for item in pattern.patterns)
    return False


def _merge_states(
    states: list[set[str]],
    fallback: set[str],
) -> tuple[set[str], bool]:
    if not states:
        return set(fallback), False
    merged = set(states[0])
    for state in states[1:]:
        merged.intersection_update(state)
    return merged, True


class _DefiniteAssign:
    """Forward definite-assignment checker for one function body."""

    def __init__(self, tracked: frozenset[str]) -> None:
        self.tracked = tracked
        self.flagged: dict[str, int] = {}
        self.loop_breaks: list[list[set[str]]] = []

    def note_read(
        self,
        name: str,
        lineno: int,
        assigned: set[str],
        shadowed: frozenset[str] = frozenset(),
    ) -> None:
        if name in shadowed or name not in self.tracked or name in assigned:
            return
        if name not in self.flagged:
            self.flagged[name] = lineno

    def analyze_block(
        self,
        stmts: list[ast.stmt],
        assigned: set[str],
    ) -> tuple[set[str], bool]:
        current = set(assigned)
        for stmt in stmts:
            current, reachable = self.analyze_stmt(stmt, current)
            if not reachable:
                return current, False
        return current, True

    def analyze_stmt(
        self,
        stmt: ast.stmt,
        assigned: set[str],
    ) -> tuple[set[str], bool]:
        if isinstance(stmt, ast.If):
            return self._analyze_if(stmt, assigned)
        if isinstance(stmt, ast.For | ast.AsyncFor):
            return self._analyze_for(stmt, assigned)
        if isinstance(stmt, ast.While):
            return self._analyze_while(stmt, assigned)
        if isinstance(stmt, ast.Try):
            return self._analyze_try(stmt, assigned)
        if isinstance(stmt, ast.With | ast.AsyncWith):
            return self._analyze_with(stmt, assigned)
        if isinstance(stmt, ast.Match):
            return self._analyze_match(stmt, assigned)
        if isinstance(stmt, ast.Return):
            if stmt.value is not None:
                self.eval_expr(stmt.value, assigned)
            return assigned, False
        if isinstance(stmt, ast.Raise):
            if stmt.exc is not None:
                self.eval_expr(stmt.exc, assigned)
            if stmt.cause is not None:
                self.eval_expr(stmt.cause, assigned)
            return assigned, False
        if isinstance(stmt, ast.Break):
            if self.loop_breaks:
                self.loop_breaks[-1].append(set(assigned))
            return assigned, False
        if isinstance(stmt, ast.Continue):
            return assigned, False
        self._analyze_simple_stmt(stmt, assigned)
        return assigned, True

    def _analyze_simple_stmt(self, stmt: ast.stmt, assigned: set[str]) -> None:
        if isinstance(stmt, ast.Assign):
            self.eval_expr(stmt.value, assigned)
            for target in stmt.targets:
                self.eval_target_reads(target, assigned)
                assigned.update(store_names(target))
            return
        if isinstance(stmt, ast.AnnAssign):
            if stmt.value is not None:
                self.eval_expr(stmt.value, assigned)
            self.eval_target_reads(stmt.target, assigned)
            if stmt.value is not None:
                assigned.update(store_names(stmt.target))
            return
        if isinstance(stmt, ast.AugAssign):
            if isinstance(stmt.target, ast.Name):
                self.note_read(
                    stmt.target.id, getattr(stmt.target, "lineno", 0), assigned
                )
            else:
                self.eval_target_reads(stmt.target, assigned)
            self.eval_expr(stmt.value, assigned)
            assigned.update(store_names(stmt.target))
            return
        if isinstance(stmt, ast.Delete):
            for target in stmt.targets:
                if isinstance(target, ast.Name):
                    assigned.discard(target.id)
                else:
                    self.eval_target_reads(target, assigned)
            return
        if isinstance(stmt, ast.Expr):
            self.eval_expr(stmt.value, assigned)
            return
        if isinstance(stmt, ast.Assert):
            self.eval_expr(stmt.test, assigned)
            if stmt.msg is not None:
                self.eval_expr(stmt.msg, set(assigned))
            return
        if isinstance(stmt, ast.Import | ast.ImportFrom):
            for alias in stmt.names:
                if alias.name != "*":
                    assigned.add(alias.asname or alias.name.split(".")[0])
            return
        if isinstance(stmt, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            self._eval_nested_header(stmt, assigned)
            assigned.add(stmt.name)

    def _eval_nested_header(
        self,
        node: ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef,
        assigned: set[str],
    ) -> None:
        for dec in node.decorator_list:
            self.eval_expr(dec, assigned)
        if isinstance(node, ast.ClassDef):
            for base in node.bases:
                self.eval_expr(base, assigned)
            for kw in node.keywords:
                self.eval_expr(kw.value, assigned)
            return
        for default in (*node.args.defaults, *node.args.kw_defaults):
            if default is not None:
                self.eval_expr(default, assigned)

    def _eval_if_test(
        self,
        test: ast.expr,
        assigned: set[str],
    ) -> tuple[set[str], set[str]]:
        if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.And):
            body_in = set(assigned)
            self.eval_expr(test.values[0], body_in)
            else_in = set(body_in)
            for value in test.values[1:]:
                self.eval_expr(value, body_in)
            return body_in, else_in
        if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.Or):
            else_in = set(assigned)
            self.eval_expr(test.values[0], else_in)
            body_in = set(else_in)
            for value in test.values[1:]:
                self.eval_expr(value, else_in)
            return body_in, else_in
        after = set(assigned)
        self.eval_expr(test, after)
        return after, set(after)

    def _analyze_if(
        self,
        stmt: ast.If,
        assigned: set[str],
    ) -> tuple[set[str], bool]:
        body_in, else_in = self._eval_if_test(stmt.test, assigned)
        body_out, body_reach = self.analyze_block(stmt.body, body_in)
        else_out, else_reach = self.analyze_block(stmt.orelse, else_in)
        exits: list[set[str]] = []
        if body_reach:
            exits.append(body_out)
        if else_reach:
            exits.append(else_out)
        return _merge_states(exits, else_in)

    def _analyze_for(
        self,
        stmt: ast.For | ast.AsyncFor,
        assigned: set[str],
    ) -> tuple[set[str], bool]:
        self.eval_expr(stmt.iter, assigned)
        entry = set(assigned)
        body_in = set(entry)
        self.eval_target_reads(stmt.target, body_in)
        body_in.update(store_names(stmt.target))
        self.loop_breaks.append([])
        try:
            self.analyze_block(stmt.body, body_in)
            breaks = self.loop_breaks[-1]
        finally:
            self.loop_breaks.pop()
        else_out, else_reach = self.analyze_block(stmt.orelse, set(entry))
        exits: list[set[str]] = []
        if else_reach:
            exits.append(else_out)
        exits.extend(breaks)
        return _merge_states(exits, entry)

    def _analyze_while(
        self,
        stmt: ast.While,
        assigned: set[str],
    ) -> tuple[set[str], bool]:
        self.eval_expr(stmt.test, assigned)
        entry = set(assigned)
        always_true = isinstance(stmt.test, ast.Constant) and bool(stmt.test.value)
        self.loop_breaks.append([])
        try:
            self.analyze_block(stmt.body, set(entry))
            breaks = self.loop_breaks[-1]
        finally:
            self.loop_breaks.pop()
        exits: list[set[str]] = []
        if not always_true:
            else_out, else_reach = self.analyze_block(stmt.orelse, set(entry))
            if else_reach:
                exits.append(else_out)
        exits.extend(breaks)
        return _merge_states(exits, entry)

    def _analyze_try(
        self,
        stmt: ast.Try,
        assigned: set[str],
    ) -> tuple[set[str], bool]:
        entry = set(assigned)
        break_mark = len(self.loop_breaks[-1]) if self.loop_breaks else 0
        try_out, try_reach = self.analyze_block(stmt.body, set(entry))
        exits: list[set[str]] = []
        if try_reach:
            else_out, else_reach = self.analyze_block(stmt.orelse, try_out)
            if else_reach:
                exits.append(else_out)
        for handler in stmt.handlers:
            if handler.type is not None:
                self.eval_expr(handler.type, set(entry))
            h_in = set(entry)
            if isinstance(handler.name, str):
                h_in.add(handler.name)
            h_out, h_reach = self.analyze_block(handler.body, h_in)
            if isinstance(handler.name, str):
                h_out.discard(handler.name)
            if h_reach:
                exits.append(h_out)
        merged, reach = _merge_states(exits, entry)
        if not stmt.finalbody:
            return merged, reach
        fin_out, fin_reach = self.analyze_block(stmt.finalbody, set(entry))
        if self.loop_breaks:
            for saved in self.loop_breaks[-1][break_mark:]:
                saved.update(fin_out)
        if not fin_reach or not reach:
            return merged | fin_out, False
        return merged | fin_out, True

    def _analyze_with(
        self,
        stmt: ast.With | ast.AsyncWith,
        assigned: set[str],
    ) -> tuple[set[str], bool]:
        current = set(assigned)
        for item in stmt.items:
            self.eval_expr(item.context_expr, current)
            if item.optional_vars is not None:
                self.eval_target_reads(item.optional_vars, current)
                current.update(store_names(item.optional_vars))
        return self.analyze_block(stmt.body, current)

    def _analyze_match(
        self,
        stmt: ast.Match,
        assigned: set[str],
    ) -> tuple[set[str], bool]:
        self.eval_expr(stmt.subject, assigned)
        entry = set(assigned)
        exits: list[set[str]] = []
        exhaustive = False
        for case in stmt.cases:
            case_in = set(entry)
            case_in.update(scope_names([case.pattern]).stored)
            if case.guard is not None:
                self.eval_expr(case.guard, case_in)
            elif _is_irrefutable(case.pattern):
                exhaustive = True
            case_out, case_reach = self.analyze_block(case.body, case_in)
            if case_reach:
                exits.append(case_out)
        if not exhaustive:
            exits.append(set(entry))
        return _merge_states(exits, entry)

    def eval_target_reads(
        self,
        target: ast.AST,
        assigned: set[str],
        shadowed: frozenset[str] = frozenset(),
    ) -> None:
        if isinstance(target, ast.Name):
            return
        if isinstance(target, ast.Attribute):
            self.eval_expr(target.value, assigned, shadowed)
            return
        if isinstance(target, ast.Subscript):
            self.eval_expr(target.value, assigned, shadowed)
            self.eval_expr(target.slice, assigned, shadowed)
            return
        if isinstance(target, ast.Tuple | ast.List):
            for elt in target.elts:
                self.eval_target_reads(elt, assigned, shadowed)
            return
        if isinstance(target, ast.Starred):
            self.eval_target_reads(target.value, assigned, shadowed)

    def eval_expr(
        self,
        expr: ast.AST,
        assigned: set[str],
        shadowed: frozenset[str] = frozenset(),
    ) -> None:
        if isinstance(expr, ast.Name):
            if isinstance(expr.ctx, ast.Load):
                self.note_read(expr.id, getattr(expr, "lineno", 0), assigned, shadowed)
            return
        if isinstance(expr, ast.NamedExpr):
            self.eval_expr(expr.value, assigned, shadowed)
            assigned.update(store_names(expr.target))
            return
        if isinstance(expr, ast.BoolOp):
            self.eval_expr(expr.values[0], assigned, shadowed)
            branch = set(assigned)
            for value in expr.values[1:]:
                self.eval_expr(value, branch, shadowed)
            return
        if isinstance(expr, ast.IfExp):
            self.eval_expr(expr.test, assigned, shadowed)
            body_out = set(assigned)
            else_out = set(assigned)
            self.eval_expr(expr.body, body_out, shadowed)
            self.eval_expr(expr.orelse, else_out, shadowed)
            assigned.intersection_update(body_out & else_out)
            assigned.update(body_out & else_out)
            return
        if isinstance(expr, ast.Lambda):
            for default in (*expr.args.defaults, *expr.args.kw_defaults):
                if default is not None:
                    self.eval_expr(default, assigned, shadowed)
            return
        if isinstance(expr, ast.ListComp | ast.SetComp | ast.GeneratorExp):
            self._eval_comp(expr.generators, [expr.elt], assigned, shadowed)
            return
        if isinstance(expr, ast.DictComp):
            self._eval_comp(expr.generators, [expr.key, expr.value], assigned, shadowed)
            return
        for child in ast.iter_child_nodes(expr):
            self.eval_expr(child, assigned, shadowed)

    def _eval_comp(
        self,
        generators: list[ast.comprehension],
        elements: list[ast.expr],
        assigned: set[str],
        shadowed: frozenset[str],
    ) -> None:
        if not generators:
            return
        self.eval_expr(generators[0].iter, assigned, shadowed)
        comp_assigned = set(assigned)
        comp_shadowed = set(shadowed)
        for idx, gen in enumerate(generators):
            if idx > 0:
                self.eval_expr(gen.iter, comp_assigned, frozenset(comp_shadowed))
            comp_shadowed.update(store_names(gen.target))
            for cond in gen.ifs:
                self.eval_expr(cond, comp_assigned, frozenset(comp_shadowed))
        frozen_shadow = frozenset(comp_shadowed)
        for element in elements:
            self.eval_expr(element, comp_assigned, frozen_shadow)
