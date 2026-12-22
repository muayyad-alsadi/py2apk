"""Two-pass AST lowering: type inference, then one children-first walk."""

from __future__ import annotations

import ast
from collections.abc import Callable, Collection, Generator
from contextlib import contextmanager
from dataclasses import dataclass
from pathlib import Path
from typing import NoReturn

from Py2APK.compiler_j.infer import infer_types
from Py2APK.compiler_j.types import JasminCompilerError

_STMT_LIST_FIELDS = frozenset({"body", "orelse", "finalbody"})


@dataclass
class Ctx:
    """State shared with AST processors during pass 2."""

    source: Path | None = None
    in_async_function: bool = False
    processor: str = ""
    _counter: int = 0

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
    for field in node._fields:
        value = getattr(node, field)
        if isinstance(value, ast.AST):
            lowered = _visit_node(value, active, ctx, in_stmt_list=False)
            if lowered is not value:
                setattr(node, field, lowered)
            continue
        if not isinstance(value, list):
            continue
        if field in _STMT_LIST_FIELDS:
            setattr(node, field, _visit_stmt_list(value, active, ctx))
        else:
            _visit_expr_list(value, active, ctx)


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
    """Walk ``node`` children-first, maintaining ``in_async_function``."""
    if isinstance(node, (ast.AsyncFunctionDef, ast.FunctionDef)):
        prev_async = ctx.in_async_function
        ctx.in_async_function = isinstance(node, ast.AsyncFunctionDef)
        try:
            _visit_children(node, active, ctx)
        finally:
            ctx.in_async_function = prev_async
    else:
        _visit_children(node, active, ctx)
    return _apply_processors(node, active, ctx, in_stmt_list=in_stmt_list)


def run_pass2(
    tree: ast.Module,
    *,
    source: Path | None = None,
    disabled: Collection[str] = (),
) -> ast.Module:
    """Run pass 2 (one children-first walk) over ``tree``."""
    skip = _DISABLED | set(disabled)
    active = tuple(proc for proc in _PROCESSORS if proc.name not in skip)
    ctx = Ctx(source=source)
    _visit_node(tree, active, ctx, in_stmt_list=False)
    return tree


def lower(
    tree: ast.Module,
    *,
    source: Path | None = None,
    disabled: Collection[str] = (),
) -> ast.Module:
    """Run pass 1 (``infer_types``) and pass 2 (registered processors)."""
    typed = infer_types(tree)
    return run_pass2(typed, source=source, disabled=disabled)


# --- Processor registration (order here is execution order on one node) ---

from Py2APK.compiler_j.passes import calls as _calls  # noqa: E402
from Py2APK.compiler_j.passes import facts as _facts  # noqa: E402
from Py2APK.compiler_j.passes import statements as _statements  # noqa: E402
from Py2APK.compiler_j.passes import sugar as _sugar  # noqa: E402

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
    "starred_sequence", _calls.is_starred_sequence, _calls.lower_starred_sequence
)
register_processor("yield_from", _calls.is_yield_from, _calls.lower_yield_from)
register_processor("math_constant", _calls.is_math_constant, _calls.lower_math_constant)
register_processor("builtin_key", _calls.is_builtin_key, _calls.lower_builtin_key)
register_processor("asyncio_task", _calls.is_asyncio_task, _calls.lower_asyncio_task)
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
    "function_facts", _facts.is_function_facts, _facts.collect_function_facts
)
