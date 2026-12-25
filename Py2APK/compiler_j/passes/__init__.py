"""Two-pass AST lowering: type inference, then one children-first walk."""

from __future__ import annotations

import ast
from collections.abc import Callable, Collection, Generator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import NoReturn

from Py2APK.compiler_j.infer import clear_global_names, get_global_names, infer_types
from Py2APK.compiler_j.passes.call_forms import normalize_signatures
from Py2APK.compiler_j.types import (
    _STRING,
    JasminCompilerError,
    _constant_annotation_descriptor,
    _module_constant_literal,
)

_STMT_LIST_FIELDS = frozenset({"body", "orelse", "finalbody"})


def _module_has_import(tree: ast.Module | None, module: str, name: str) -> bool:
    if tree is None:
        return False
    for stmt in tree.body:
        if (
            isinstance(stmt, ast.ImportFrom)
            and stmt.module == module
            and any(alias.name == name and alias.asname is None for alias in stmt.names)
        ):
            return True
    return False


@dataclass
class Ctx:
    """State shared with AST processors during pass 2."""

    source: Path | None = None
    module: ast.Module | None = None
    in_async_function: bool = False
    enclosing_class: ast.ClassDef | None = None
    func_stack: list[ast.FunctionDef | ast.AsyncFunctionDef] = field(
        default_factory=list
    )
    parents: list[tuple[ast.AST, str]] = field(default_factory=list)
    processor: str = ""
    _counter: int = 0
    box_classes: dict[str, str] = field(default_factory=dict)
    global_names: frozenset[str] = frozenset()
    global_boxes: dict[str, str] = field(default_factory=dict)
    str_constants: dict[str, str] = field(default_factory=dict)
    _added_top_level: list[ast.stmt] = field(default_factory=list)
    _added_imports: list[tuple[str, str]] = field(default_factory=list)

    @property
    def enclosing_function(self) -> ast.FunctionDef | ast.AsyncFunctionDef | None:
        """Return the innermost enclosing function, or ``None`` at module scope."""
        return self.func_stack[-1] if self.func_stack else None

    @property
    def parent(self) -> tuple[ast.AST, str] | None:
        """Return ``(parent_node, field_name)`` for the current node."""
        return self.parents[-1] if self.parents else None

    def add_top_level(self, stmt: ast.stmt) -> None:
        """Queue ``stmt`` to be appended to the module after the pass-2 walk."""
        self._added_top_level.append(stmt)

    def ensure_import(self, module: str, name: str) -> None:
        """Queue ``from <module> import <name>`` if not already in the module."""
        key = (module, name)
        if key in self._added_imports or _module_has_import(self.module, module, name):
            return
        self._added_imports.append(key)

    def new_name(self, prefix: str = "held") -> str:
        """Return a fresh synthetic name that no user can write."""
        self._counter += 1
        return f"${prefix}{self._counter}"

    def error(self, node: ast.AST, msg: str) -> NoReturn:
        """Raise a compiler error naming the user line and processor."""
        path = str(self.source) if self.source is not None else "<source>"
        line = getattr(node, "lineno", "?")
        tag = f" [{self.processor}]" if self.processor else ""
        raise JasminCompilerError(f"{path}:{line}:{tag} {msg}")


Predicate = Callable[[ast.AST, Ctx], bool]
Transform = Callable[[ast.AST, Ctx], ast.AST | list[ast.stmt]]


@dataclass(frozen=True)
class Processor:
    """One registered AST rewrite."""

    name: str
    is_applicable: Predicate
    process: Transform


_PROCESSORS: list[Processor] = []
_PROCESSOR_NAMES: set[str] = set()
_DISABLED: set[str] = set()


def register_processor(
    name: str,
    is_applicable: Predicate,
    process: Transform,
) -> None:
    """Register one pass-2 processor in execution order."""
    if name in _PROCESSOR_NAMES:
        raise ValueError(f"duplicate processor: {name}")
    _PROCESSOR_NAMES.add(name)
    _PROCESSORS.append(Processor(name, is_applicable, process))


def processor_names() -> tuple[str, ...]:
    """Return the registered processor names in execution order."""
    return tuple(proc.name for proc in _PROCESSORS)


@contextmanager
def processor_off(name: str) -> Generator[None]:
    """Temporarily disable one processor by name."""
    was_disabled = name in _DISABLED
    _DISABLED.add(name)
    try:
        yield
    finally:
        if not was_disabled:
            _DISABLED.discard(name)


def _stamp_node(node: ast.AST, origin: ast.AST) -> ast.AST:
    """Copy source location from ``origin`` and fill only missing child locs."""
    return ast.fix_missing_locations(ast.copy_location(node, origin))


def _stamp_stmts(stmts: list[ast.stmt], origin: ast.AST) -> list[ast.stmt]:
    """Stamp source locations onto each statement in a replacement list."""
    return [
        ast.fix_missing_locations(ast.copy_location(stmt, origin)) for stmt in stmts
    ]


def _visit_stmt_list(
    items: list[ast.stmt],
    active: tuple[Processor, ...],
    ctx: Ctx,
) -> list[ast.stmt]:
    """Visit each statement in a statement list, expanding list results."""
    result: list[ast.stmt] = []
    for item in items:
        lowered = _visit_node(item, active, ctx, in_stmt_list=True)
        if isinstance(lowered, list):
            result.extend(lowered)
        elif isinstance(lowered, ast.stmt):
            result.append(lowered)
    return result


def _visit_expr_list(
    items: list[object],
    active: tuple[Processor, ...],
    ctx: Ctx,
) -> None:
    """Visit AST items inside a non-statement list in place."""
    for idx, item in enumerate(items):
        if isinstance(item, ast.AST):
            lowered = _visit_node(item, active, ctx, in_stmt_list=False)
            if lowered is not item:
                items[idx] = lowered


def _visit_children(
    node: ast.AST,
    active: tuple[Processor, ...],
    ctx: Ctx,
) -> None:
    """Visit all child nodes of ``node`` before running processors on it."""
    for field_name in node._fields:
        value = getattr(node, field_name)
        if isinstance(value, ast.AST):
            ctx.parents.append((node, field_name))
            try:
                lowered = _visit_node(value, active, ctx, in_stmt_list=False)
            finally:
                ctx.parents.pop()
            if lowered is not value:
                setattr(node, field_name, lowered)
            continue
        if not isinstance(value, list):
            continue
        ctx.parents.append((node, field_name))
        try:
            if field_name in _STMT_LIST_FIELDS:
                setattr(node, field_name, _visit_stmt_list(value, active, ctx))
            else:
                _visit_expr_list(value, active, ctx)
        finally:
            ctx.parents.pop()


def _apply_processors(
    node: ast.AST,
    active: tuple[Processor, ...],
    ctx: Ctx,
    *,
    in_stmt_list: bool,
) -> ast.AST | list[ast.stmt]:
    """Run all applicable processors on ``node`` in registration order."""
    current: ast.AST = node
    for proc in active:
        ctx.processor = proc.name
        if not proc.is_applicable(current, ctx):
            continue
        result = proc.process(current, ctx)
        if isinstance(result, list):
            if not in_stmt_list:
                ctx.error(
                    current, "returned statement list outside statement position"
                )
            ctx.processor = ""
            return _stamp_stmts(result, current)
        if result is not current:
            current = _stamp_node(result, current)
    ctx.processor = ""
    return current


def _visit_node(
    node: ast.AST,
    active: tuple[Processor, ...],
    ctx: Ctx,
    *,
    in_stmt_list: bool,
) -> ast.AST | list[ast.stmt]:
    """Walk ``node`` children-first, maintaining enclosing scope state."""
    if isinstance(node, (ast.AsyncFunctionDef, ast.FunctionDef)):
        prev_async = ctx.in_async_function
        ctx.in_async_function = isinstance(node, ast.AsyncFunctionDef)
        ctx.func_stack.append(node)
        try:
            _visit_children(node, active, ctx)
        finally:
            ctx.func_stack.pop()
            ctx.in_async_function = prev_async
    elif isinstance(node, ast.ClassDef):
        prev_class = ctx.enclosing_class
        ctx.enclosing_class = node
        try:
            _visit_children(node, active, ctx)
        finally:
            ctx.enclosing_class = prev_class
    else:
        _visit_children(node, active, ctx)
    return _apply_processors(node, active, ctx, in_stmt_list=in_stmt_list)


def _import_insert_index(body: list[ast.stmt]) -> int:
    idx = 0
    if idx < len(body):
        first = body[idx]
        if (
            isinstance(first, ast.Expr)
            and isinstance(first.value, ast.Constant)
            and isinstance(first.value.value, str)
        ):
            idx += 1
    while idx < len(body):
        stmt = body[idx]
        if isinstance(stmt, ast.ImportFrom) and stmt.module == "__future__":
            idx += 1
        else:
            break
    return idx


def _flush_added(tree: ast.Module, ctx: Ctx, *, run_facts: bool) -> None:
    if ctx._added_imports:
        pos = _import_insert_index(tree.body)
        origin: ast.AST = tree.body[0] if tree.body else tree
        imports: list[ast.stmt] = []
        for module, name in ctx._added_imports:
            imp = ast.ImportFrom(module=module, names=[ast.alias(name=name)], level=0)
            ast.fix_missing_locations(ast.copy_location(imp, origin))
            imports.append(imp)
        tree.body[pos:pos] = imports
    for stmt in ctx._added_top_level:
        tree.body.append(stmt)
        if not run_facts:
            continue
        if isinstance(stmt, ast.FunctionDef | ast.AsyncFunctionDef):
            _facts.collect_function_facts(stmt, ctx)
        elif isinstance(stmt, ast.ClassDef):
            for member in stmt.body:
                if isinstance(member, ast.FunctionDef | ast.AsyncFunctionDef):
                    _facts.collect_function_facts(member, ctx)


def _collect_str_constants(
    tree: ast.Module, global_names: frozenset[str]
) -> dict[str, str]:
    """Collect module-level ``str`` constant literals, excluding mutable globals."""
    constants: dict[str, str] = {}
    for stmt in tree.body:
        if not isinstance(stmt, ast.AnnAssign) or stmt.value is None:
            continue
        if not isinstance(stmt.target, ast.Name):
            continue
        name = stmt.target.id
        if name in global_names:
            continue
        if _constant_annotation_descriptor(stmt.annotation) != _STRING:
            continue
        literal = _module_constant_literal(stmt.value, _STRING)
        if isinstance(literal, ast.Constant) and isinstance(literal.value, str):
            constants[name] = literal.value
    return constants


def run_pass2(
    tree: ast.Module,
    *,
    source: Path | None = None,
    disabled: Collection[str] = (),
) -> ast.Module:
    """Run pass 2 (one children-first walk) over ``tree``."""
    skip = _DISABLED | set(disabled)
    active = tuple(proc for proc in _PROCESSORS if proc.name not in skip)
    global_names = get_global_names(tree)
    ctx = Ctx(
        source=source,
        module=tree,
        global_names=global_names,
        str_constants=_collect_str_constants(tree, global_names),
    )
    if global_names and "global_decl" not in skip and "global_refs" not in skip:
        _closures.prepare_globals(tree, ctx)
    _visit_node(tree, active, ctx, in_stmt_list=False)
    _flush_added(tree, ctx, run_facts="function_facts" not in skip)
    if ctx.global_boxes:
        clear_global_names(tree)
    return tree


def lower(
    tree: ast.Module,
    *,
    source: Path | None = None,
    disabled: Collection[str] = (),
) -> ast.Module:
    """Run pass 1 (``infer_types``) and pass 2 (registered processors)."""
    normalized = normalize_signatures(tree)
    typed = infer_types(normalized)
    return run_pass2(typed, source=source, disabled=disabled)


# --- Processor registration (order here is execution order on one node) ---

from Py2APK.compiler_j.passes import await_suspend as _await_suspend  # noqa: E402
from Py2APK.compiler_j.passes import calls as _calls  # noqa: E402
from Py2APK.compiler_j.passes import closures as _closures  # noqa: E402
from Py2APK.compiler_j.passes import facts as _facts  # noqa: E402
from Py2APK.compiler_j.passes import statements as _statements  # noqa: E402
from Py2APK.compiler_j.passes import sugar as _sugar  # noqa: E402
from Py2APK.compiler_j.passes import text_formats as _text_formats  # noqa: E402

register_processor(
    "match_statement",
    _statements.is_match_statement,
    _statements.lower_match_statement,
)
register_processor(
    "del_subscript", _statements.is_del_subscript, _statements.lower_del_subscript
)
register_processor(
    "assert_statement",
    _statements.is_assert_statement,
    _statements.lower_assert_statement,
)
register_processor(
    "aug_assign", _statements.is_aug_assign, _statements.lower_aug_assign
)
register_processor(
    "spread_print", _statements.is_spread_print, _statements.lower_spread_print
)
register_processor(
    "divmod_call", _statements.is_divmod_call, _statements.lower_divmod_call
)
register_processor("chained_in", _sugar.is_chained_in, _sugar.lower_chained_in)
register_processor("map_multi", _sugar.is_map_multi, _sugar.lower_map_multi)
register_processor("filter_none", _sugar.is_filter_none, _sugar.lower_filter_none)
register_processor(
    "const_template",
    _text_formats.is_const_template,
    _text_formats.lower_const_template,
)
register_processor(
    "format_builtin",
    _text_formats.is_format_builtin,
    _text_formats.lower_format_builtin,
)
register_processor(
    "str_format", _text_formats.is_str_format, _text_formats.lower_str_format
)
register_processor(
    "str_format_map",
    _text_formats.is_str_format_map,
    _text_formats.lower_str_format_map,
)
register_processor(
    "percent_format",
    _text_formats.is_percent_format,
    _text_formats.lower_percent_format,
)
register_processor(
    "starred_sequence", _calls.is_starred_sequence, _calls.lower_starred_sequence
)
register_processor("yield_from", _calls.is_yield_from, _calls.lower_yield_from)
register_processor("iter_builtin", _calls.is_iter_builtin, _calls.lower_iter_builtin)
register_processor("math_constant", _calls.is_math_constant, _calls.lower_math_constant)
register_processor("builtin_key", _calls.is_builtin_key, _calls.lower_builtin_key)
register_processor("asyncio_task", _calls.is_asyncio_task, _calls.lower_asyncio_task)
register_processor(
    "asyncio_to_thread", _calls.is_asyncio_to_thread, _calls.lower_asyncio_to_thread
)
register_processor("pow_call", _calls.is_pow_call, _calls.lower_pow_call)
register_processor("empty_test", _calls.is_empty_test, _calls.lower_empty_test)
register_processor("from_keys", _calls.is_from_keys, _calls.lower_from_keys)
register_processor("many_loops", _calls.is_many_loops, _calls.lower_many_loops)
register_processor("made_container", _calls.is_made_container, _calls.lower_made_container)
register_processor(
    "loaded_dataclass", _calls.is_loaded_dataclass, _calls.lower_loaded_dataclass
)
register_processor(
    "dataclass_dumps", _calls.is_dataclass_dumps, _calls.lower_dataclass_dumps
)
register_processor(
    "reads_all_items", _calls.is_reads_all_items, _calls.lower_reads_all_items
)
register_processor(
    "genexpr_value", _closures.is_genexpr_value, _closures.lower_genexpr_value
)
register_processor(
    "enumerate_value", _closures.is_enumerate_value, _closures.lower_enumerate_value
)
register_processor(
    "global_decl", _closures.is_global_decl, _closures.lower_global_decl
)
register_processor(
    "global_refs", _closures.is_global_refs, _closures.lower_global_refs
)
register_processor(
    "async_with", _statements.is_async_with, _statements.lower_async_with
)
register_processor(
    "chained_assign", _statements.is_chained_assign, _statements.lower_chained_assign
)
register_processor(
    "await_suspend",
    _await_suspend.is_await_suspend,
    _await_suspend.lower_await_suspend,
)
register_processor(
    "closures_nested", _closures.is_closure_root, _closures.lower_closure_root
)
register_processor(
    "function_facts", _facts.is_function_facts, _facts.collect_function_facts
)
