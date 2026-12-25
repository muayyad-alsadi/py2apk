"""Yield iterators and contextmanager classes."""

from __future__ import annotations

import ast
import json
from collections.abc import Callable

from Py2APK.compiler_j.base import _BodyScanState, _CompilerBase
from Py2APK.compiler_j.infer import _own_nodes
from Py2APK.compiler_j.passes.call_forms import all_parameters
from Py2APK.compiler_j.types import (
    _JAVA_ITERATOR,
    _UNBOX_METHODS,
    JasminCompilerError,
    LocalType,
    _async_interface_ref,
    _bare_lines,
    _descriptor,
    _internal_name,
    _jvm_descriptor,
    _list_element,
    _MethodSignature,
    _return_opcode,
    _yielded_type,
)


def _has_yield(node: ast.AST) -> bool:
    return any(isinstance(child, ast.Yield | ast.YieldFrom) for child in ast.walk(node))


def _contains_yield(node: ast.AST) -> bool:
    return any(isinstance(child, ast.Yield) for child in ast.walk(node))


def _yield_in_finally(node: ast.Try) -> ast.Yield | None:
    return next(
        (item for item in _own_nodes(node.finalbody) if isinstance(item, ast.Yield)),
        None,
    )


def _yield_in_loop(statements: list[ast.stmt], in_loop: bool = False) -> bool:
    for statement in statements:
        loop = in_loop or isinstance(statement, ast.For | ast.While)
        if (
            isinstance(statement, ast.Expr)
            and isinstance(statement.value, ast.Yield)
            and loop
        ):
            return True
        nested: list[list[ast.stmt]] = []
        if isinstance(statement, ast.If | ast.For | ast.While | ast.With | ast.Try):
            nested.append(statement.body)
            nested.append(getattr(statement, "orelse", []))
        if isinstance(statement, ast.Try):
            nested.append(statement.finalbody)
            nested.extend(handler.body for handler in statement.handlers)
        if any(_yield_in_loop(block, loop) for block in nested):
            return True
    return False


_CONTEXT_MANAGER = "contextlib/contextmanager"

_NULLCONTEXT = "contextlib/nullcontext"

_SUPPRESS = "contextlib/suppress"


def _names_contextmanager(node: ast.expr, imports: dict[str, str]) -> bool:
    if isinstance(node, ast.Name):
        return imports.get(node.id) == _CONTEXT_MANAGER
    return (
        isinstance(node, ast.Attribute)
        and isinstance(node.value, ast.Name)
        and node.attr == "contextmanager"
        and imports.get(node.value.id) == "contextlib"
    )


def _is_contextmanager_def(
    node: ast.FunctionDef | ast.AsyncFunctionDef, imports: dict[str, str]
) -> bool:
    return len(node.decorator_list) == 1 and _names_contextmanager(
        node.decorator_list[0], imports
    )


def _context_manager_type(internal: str, element: str) -> LocalType:
    throwable = "Ljava/lang/Throwable;"
    return LocalType(
        internal,
        None,
        (),
        {
            "__enter__": _MethodSignature((), element, owner=internal),
            "__exit__": _MethodSignature(
                (throwable, throwable, throwable), "Z", owner=internal
            ),
        },
    )


def _subscript_slice(
    node: ast.expr | None, imports: dict[str, str], *, async_interface: bool
) -> ast.expr | None:
    if node is None:
        return None
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        try:
            parsed = ast.parse(node.value, mode="eval").body
        except SyntaxError:
            return None
        if not isinstance(parsed, ast.expr):
            return None
        return _subscript_slice(parsed, imports, async_interface=async_interface)
    if not isinstance(node, ast.Subscript):
        return None
    if async_interface:
        if _async_interface_ref(node.value, imports) is None:
            return None
        return None if isinstance(node.slice, ast.Tuple) else node.slice
    if not (
        isinstance(node.value, ast.Name)
        and imports.get(node.value.id) == _JAVA_ITERATOR
    ):
        return None
    return _yielded_type(node)


def _iterator_slice(node: ast.expr | None, imports: dict[str, str]) -> ast.expr | None:
    """Return ``T`` from ``Iterator[T]`` when ``Iterator`` is ``java.util.Iterator``."""
    return _subscript_slice(node, imports, async_interface=False)


def _async_iterator_slice(
    node: ast.expr | None, imports: dict[str, str]
) -> ast.expr | None:
    """Return ``T`` from ``AsyncIterator[T]`` or ``AsyncIterable[T]``."""
    return _subscript_slice(node, imports, async_interface=True)


def _async_generator_aclose_lines(internal: str) -> list[str]:
    return [
        ".method public aclose()Lpy2apk/Promise;",
        "    .limit stack 32",
        "    .limit locals 2",
        "    new py2apk/Promise",
        "    dup",
        "    invokespecial py2apk/Promise/<init>()V",
        "    astore_1",
        "    aload_0",
        f"    getfield {internal}/$running Ljava/util/concurrent/atomic/AtomicBoolean;",
        "    iconst_0",
        "    iconst_1",
        "    invokevirtual java/util/concurrent/atomic/AtomicBoolean/compareAndSet(ZZ)Z",
        "    ifne L_aclose_acquired",
        "    aload_1",
        "    new java/lang/IllegalStateException",
        "    dup",
        '    ldc "asynchronous generator is already running"',
        "    invokespecial java/lang/IllegalStateException/<init>(Ljava/lang/String;)V",
        "    invokevirtual py2apk/Promise/fail(Ljava/lang/Throwable;)V",
        "    aload_1",
        "    areturn",
        "L_aclose_acquired:",
        "    aload_0",
        f"    getfield {internal}/$state I",
        "    ifgt L_aclose_run",
        "    aload_0",
        "    iconst_m1",
        f"    putfield {internal}/$state I",
        "    aload_0",
        f"    getfield {internal}/$running Ljava/util/concurrent/atomic/AtomicBoolean;",
        "    iconst_0",
        "    invokevirtual java/util/concurrent/atomic/AtomicBoolean/set(Z)V",
        "    aload_1",
        "    aconst_null",
        "    invokevirtual py2apk/Promise/complete(Ljava/lang/Object;)V",
        "    aload_1",
        "    areturn",
        "L_aclose_run:",
        "    aload_0",
        "    new py2apk/GeneratorExit",
        "    dup",
        '    ldc ""',
        "    invokespecial py2apk/GeneratorExit/<init>(Ljava/lang/String;)V",
        f"    putfield {internal}/$inject Ljava/lang/Throwable;",
        "    aload_0",
        "    iconst_1",
        f"    putfield {internal}/$closing Z",
        "    aload_0",
        "    aload_1",
        f"    putfield {internal}/$promise Lpy2apk/Promise;",
        "    aload_1",
        "    aload_0",
        "    invokevirtual py2apk/Promise/schedule(Ljava/lang/Runnable;)V",
        "    aload_1",
        "    areturn",
        ".end method",
        "",
    ]


def _async_generator_anext_direct_lines(internal: str) -> list[str]:
    return [
        ".method public $anext_direct()Ljava/lang/Object;",
        "    .limit stack 32",
        "    .limit locals 3",
        "    .catch java/lang/Throwable from L_ad_start to L_ad_end using L_ad_fail",
        "    aload_0",
        f"    getfield {internal}/$running Ljava/util/concurrent/atomic/AtomicBoolean;",
        "    iconst_0",
        "    iconst_1",
        "    invokevirtual java/util/concurrent/atomic/AtomicBoolean/compareAndSet(ZZ)Z",
        "    ifne L_ad_start",
        "    new java/lang/IllegalStateException",
        "    dup",
        '    ldc "asynchronous generator is already running"',
        "    invokespecial java/lang/IllegalStateException/<init>(Ljava/lang/String;)V",
        "    athrow",
        "L_ad_start:",
        "    aload_0",
        f"    invokespecial {internal}/$step()Ljava/lang/Object;",
        "L_ad_end:",
        "    astore_1",
        "    aload_0",
        f"    getfield {internal}/$running Ljava/util/concurrent/atomic/AtomicBoolean;",
        "    iconst_0",
        "    invokevirtual java/util/concurrent/atomic/AtomicBoolean/set(Z)V",
        "    aload_1",
        "    areturn",
        "L_ad_fail:",
        "    astore_2",
        "    aload_0",
        "    iconst_m1",
        f"    putfield {internal}/$state I",
        "    aload_0",
        f"    getfield {internal}/$running Ljava/util/concurrent/atomic/AtomicBoolean;",
        "    iconst_0",
        "    invokevirtual java/util/concurrent/atomic/AtomicBoolean/set(Z)V",
        "    aload_2",
        "    athrow",
        ".end method",
        "",
    ]


def _async_generator_aclose_direct_lines(internal: str) -> list[str]:
    return [
        ".method public $aclose_direct()V",
        "    .limit stack 32",
        "    .limit locals 2",
        "    .catch java/lang/Throwable from L_cd_start to L_cd_end using L_cd_fail",
        "    aload_0",
        f"    getfield {internal}/$running Ljava/util/concurrent/atomic/AtomicBoolean;",
        "    iconst_0",
        "    iconst_1",
        "    invokevirtual java/util/concurrent/atomic/AtomicBoolean/compareAndSet(ZZ)Z",
        "    ifne L_cd_acquired",
        "    new java/lang/IllegalStateException",
        "    dup",
        '    ldc "asynchronous generator is already running"',
        "    invokespecial java/lang/IllegalStateException/<init>(Ljava/lang/String;)V",
        "    athrow",
        "L_cd_acquired:",
        "    aload_0",
        f"    getfield {internal}/$state I",
        "    ifgt L_cd_run",
        "    aload_0",
        "    iconst_m1",
        f"    putfield {internal}/$state I",
        "    aload_0",
        f"    getfield {internal}/$running Ljava/util/concurrent/atomic/AtomicBoolean;",
        "    iconst_0",
        "    invokevirtual java/util/concurrent/atomic/AtomicBoolean/set(Z)V",
        "    return",
        "L_cd_run:",
        "    aload_0",
        "    new py2apk/GeneratorExit",
        "    dup",
        '    ldc ""',
        "    invokespecial py2apk/GeneratorExit/<init>(Ljava/lang/String;)V",
        f"    putfield {internal}/$inject Ljava/lang/Throwable;",
        "    aload_0",
        "    iconst_1",
        f"    putfield {internal}/$closing Z",
        "L_cd_start:",
        "    aload_0",
        f"    invokespecial {internal}/$step()Ljava/lang/Object;",
        "    pop",
        "L_cd_end:",
        "    aload_0",
        "    iconst_m1",
        f"    putfield {internal}/$state I",
        "    aload_0",
        "    iconst_0",
        f"    putfield {internal}/$closing Z",
        "    aload_0",
        f"    getfield {internal}/$running Ljava/util/concurrent/atomic/AtomicBoolean;",
        "    iconst_0",
        "    invokevirtual java/util/concurrent/atomic/AtomicBoolean/set(Z)V",
        "    new java/lang/RuntimeException",
        "    dup",
        '    ldc "asynchronous generator ignored GeneratorExit"',
        "    invokespecial java/lang/RuntimeException/<init>(Ljava/lang/String;)V",
        "    athrow",
        "L_cd_fail:",
        "    astore_1",
        "    aload_0",
        "    iconst_m1",
        f"    putfield {internal}/$state I",
        "    aload_0",
        "    iconst_0",
        f"    putfield {internal}/$closing Z",
        "    aload_0",
        f"    getfield {internal}/$running Ljava/util/concurrent/atomic/AtomicBoolean;",
        "    iconst_0",
        "    invokevirtual java/util/concurrent/atomic/AtomicBoolean/set(Z)V",
        "    aload_1",
        "    instanceof py2apk/GeneratorExit",
        "    ifne L_cd_ok",
        "    aload_1",
        "    instanceof py2apk/GeneratorClosed",
        "    ifne L_cd_ok",
        "    aload_1",
        "    athrow",
        "L_cd_ok:",
        "    return",
        ".end method",
        "",
    ]


def _async_generator_run_lines(
    internal: str,
    start: str,
    end: str,
    fail: str,
    normal_done: str,
    fail_normal: str,
    fail_close_ok: str,
) -> list[str]:
    return [
        ".method public run()V",
        "    .limit stack 32",
        "    .limit locals 4",
        f"    .catch java/lang/Throwable from {start} to {end} using {fail}",
        f"{start}:",
        "    aload_0",
        f"    invokespecial {internal}/$step()Ljava/lang/Object;",
        f"{end}:",
        "    astore_2",
        "    aload_0",
        f"    getfield {internal}/$closing Z",
        f"    ifeq {normal_done}",
        "    aload_0",
        "    iconst_m1",
        f"    putfield {internal}/$state I",
        "    aload_0",
        "    iconst_0",
        f"    putfield {internal}/$closing Z",
        "    aload_0",
        f"    getfield {internal}/$promise Lpy2apk/Promise;",
        "    astore_1",
        "    aload_0",
        f"    getfield {internal}/$running Ljava/util/concurrent/atomic/AtomicBoolean;",
        "    iconst_0",
        "    invokevirtual java/util/concurrent/atomic/AtomicBoolean/set(Z)V",
        "    aload_1",
        "    new java/lang/RuntimeException",
        "    dup",
        '    ldc "asynchronous generator ignored GeneratorExit"',
        "    invokespecial java/lang/RuntimeException/<init>(Ljava/lang/String;)V",
        "    invokevirtual py2apk/Promise/fail(Ljava/lang/Throwable;)V",
        "    return",
        f"{normal_done}:",
        "    aload_0",
        f"    getfield {internal}/$promise Lpy2apk/Promise;",
        "    astore_1",
        "    aload_0",
        f"    getfield {internal}/$running Ljava/util/concurrent/atomic/AtomicBoolean;",
        "    iconst_0",
        "    invokevirtual java/util/concurrent/atomic/AtomicBoolean/set(Z)V",
        "    aload_1",
        "    aload_2",
        "    invokevirtual py2apk/Promise/complete(Ljava/lang/Object;)V",
        "    return",
        f"{fail}:",
        "    astore_3",
        "    aload_0",
        "    iconst_m1",
        f"    putfield {internal}/$state I",
        "    aload_0",
        f"    getfield {internal}/$closing Z",
        f"    ifeq {fail_normal}",
        "    aload_0",
        "    iconst_0",
        f"    putfield {internal}/$closing Z",
        "    aload_3",
        "    instanceof py2apk/GeneratorExit",
        f"    ifne {fail_close_ok}",
        "    aload_3",
        "    instanceof py2apk/GeneratorClosed",
        f"    ifeq {fail_normal}",
        f"{fail_close_ok}:",
        "    aload_0",
        f"    getfield {internal}/$promise Lpy2apk/Promise;",
        "    astore_1",
        "    aload_0",
        f"    getfield {internal}/$running Ljava/util/concurrent/atomic/AtomicBoolean;",
        "    iconst_0",
        "    invokevirtual java/util/concurrent/atomic/AtomicBoolean/set(Z)V",
        "    aload_1",
        "    aconst_null",
        "    invokevirtual py2apk/Promise/complete(Ljava/lang/Object;)V",
        "    return",
        f"{fail_normal}:",
        "    aload_0",
        f"    getfield {internal}/$promise Lpy2apk/Promise;",
        "    astore_1",
        "    aload_0",
        f"    getfield {internal}/$running Ljava/util/concurrent/atomic/AtomicBoolean;",
        "    iconst_0",
        "    invokevirtual java/util/concurrent/atomic/AtomicBoolean/set(Z)V",
        "    aload_1",
        "    aload_3",
        "    invokevirtual py2apk/Promise/fail(Ljava/lang/Throwable;)V",
        "    return",
        ".end method",
    ]


def _sync_generator_close_lines(internal: str) -> list[str]:
    return [
        ".method public close()V",
        "    .limit stack 4",
        "    .limit locals 2",
        "    .catch py2apk/GeneratorExit from L_close_start to L_close_end using L_close_done",
        "    .catch py2apk/GeneratorClosed from L_close_start to L_close_end using L_close_done",
        "    .catch java/lang/Throwable from L_close_start to L_close_end using L_close_err",
        "    aload_0",
        f"    getfield {internal}/$state I",
        "    ifgt L_close_run",
        "    aload_0",
        "    iconst_m1",
        f"    putfield {internal}/$state I",
        "    return",
        "L_close_run:",
        "    aload_0",
        "    new py2apk/GeneratorExit",
        "    dup",
        '    ldc ""',
        "    invokespecial py2apk/GeneratorExit/<init>(Ljava/lang/String;)V",
        f"    putfield {internal}/$inject Ljava/lang/Throwable;",
        "    aload_0",
        "    iconst_1",
        f"    putfield {internal}/$closing Z",
        "L_close_start:",
        "    aload_0",
        f"    invokevirtual {internal}/next()Ljava/lang/Object;",
        "    pop",
        "L_close_end:",
        "    aload_0",
        "    iconst_m1",
        f"    putfield {internal}/$state I",
        "    aload_0",
        "    iconst_0",
        f"    putfield {internal}/$closing Z",
        "    new java/lang/RuntimeException",
        "    dup",
        '    ldc "generator ignored GeneratorExit"',
        "    invokespecial java/lang/RuntimeException/<init>(Ljava/lang/String;)V",
        "    athrow",
        "L_close_done:",
        "    pop",
        "    aload_0",
        "    iconst_m1",
        f"    putfield {internal}/$state I",
        "    aload_0",
        "    iconst_0",
        f"    putfield {internal}/$closing Z",
        "    return",
        "L_close_err:",
        "    astore_1",
        "    aload_0",
        "    iconst_m1",
        f"    putfield {internal}/$state I",
        "    aload_0",
        "    iconst_0",
        f"    putfield {internal}/$closing Z",
        "    aload_1",
        "    athrow",
        ".end method",
        "",
    ]


def _sync_generator_throw_lines(internal: str, yield_desc: str) -> list[str]:
    lines = [
        f".method public py_throw(Ljava/lang/Throwable;){yield_desc}",
        "    .limit stack 4",
        "    .limit locals 2",
        "    aload_0",
        f"    getfield {internal}/$state I",
        "    ifgt L_throw_run",
        "    aload_0",
        "    iconst_m1",
        f"    putfield {internal}/$state I",
        "    aload_1",
        "    athrow",
        "L_throw_run:",
        "    aload_0",
        "    aload_1",
        f"    putfield {internal}/$inject Ljava/lang/Throwable;",
        "    aload_0",
        f"    invokevirtual {internal}/next()Ljava/lang/Object;",
    ]
    unbox = _UNBOX_METHODS.get(yield_desc)
    if unbox is not None:
        box_owner, unbox_name, unbox_desc = unbox
        lines.append(f"    checkcast {box_owner}")
        lines.append(f"    invokevirtual {box_owner}/{unbox_name}{unbox_desc}")
    elif yield_desc.startswith("["):
        lines.extend(_bare_lines(yield_desc))
        lines.append(f"    checkcast {yield_desc}")
    elif yield_desc.startswith("L") and yield_desc != "Ljava/lang/Object;":
        lines.append(f"    checkcast {_internal_name(yield_desc)}")
    lines.extend((f"    {_return_opcode(yield_desc)}", ".end method", ""))
    return lines


def _indexed_generator(
    item: ast.FunctionDef | ast.AsyncFunctionDef,
    result: str,
    generators: dict[str, str],
    internal: str,
    serial: int,
) -> tuple[str, int]:
    if result == "V" or not _has_yield(item):
        return result, serial
    serial += 1
    synthetic = f"{internal}$gen${serial}"
    generators[synthetic] = result
    return _descriptor(synthetic), serial


def _uses_super(node: ast.AST) -> bool:
    for child in ast.walk(node):
        if not isinstance(child, ast.Call):
            continue
        func = child.func
        if isinstance(func, ast.Name) and func.id == "super":
            return True
    return False


def _named_targets(node: ast.AST) -> set[str]:
    """Return the names that ``:=`` stores in the body of a lambda."""
    return {
        child.target.id for child in ast.walk(node) if isinstance(child, ast.NamedExpr)
    }


def _loaded_names(node: ast.AST, bound: set[str]) -> list[str]:
    if isinstance(node, ast.Lambda):
        inner = bound | _named_targets(node.body)
        inner.update(arg.arg for arg in node.args.args)
        return _loaded_names(node.body, inner)
    if isinstance(node, ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp):
        return _comprehension_names(node, bound)
    found: list[str] = []
    if (
        isinstance(node, ast.Name)
        and isinstance(node.ctx, ast.Load)
        and node.id not in bound
    ):
        found.append(node.id)
    for child in ast.iter_child_nodes(node):
        for name in _loaded_names(child, bound):
            if name not in found:
                found.append(name)
    return found


def _comprehension_names(
    node: ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp,
    bound: set[str],
) -> list[str]:
    """Return the loaded names. The targets are local to the comprehension."""
    inner = set(bound)
    found: list[str] = []
    for clause in node.generators:
        found.extend(_loaded_names(clause.iter, inner))
        inner.update(
            child.id for child in ast.walk(clause.target) if isinstance(child, ast.Name)
        )
        for test in clause.ifs:
            found.extend(_loaded_names(test, inner))
    items = [node.key, node.value] if isinstance(node, ast.DictComp) else [node.elt]
    for item in items:
        found.extend(_loaded_names(item, inner))
    return list(dict.fromkeys(found))


def _emit_generator_wrapper(
    self: _CompilerBase,
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    internal: str,
    element: str,
    *,
    all_args: bool,
) -> tuple[_MethodSignature, list[tuple[str, str]], str, list[str], int]:
    signature = self.methods[node.name]
    self.method_result = element
    self._bind_parameters(
        node, signature, static=signature.opcode == "invokestatic"
    )
    params = all_parameters(node.args, has_self=False)
    if all_args:
        captures = [
            (argument.arg, self.locals[argument.arg][1]) for argument in params
        ]
    else:
        loaded = set(_loaded_names(node, set()))
        if _uses_super(node):
            loaded.add("self")
        captures = [
            (argument.arg, self.locals[argument.arg][1])
            for argument in params
            if argument.arg in loaded
        ]
    capture_descriptor = "".join(
        _jvm_descriptor(descriptor) for _name, descriptor in captures
    )
    self._instruction(f"new {internal}")
    self._instruction("dup")
    for name, descriptor in captures:
        self._instruction(f"{self._load_opcode(descriptor)} {self.locals[name][0]}")
    self._instruction(f"invokespecial {internal}/<init>({capture_descriptor})V")
    self._instruction("areturn")
    return (
        signature,
        captures,
        capture_descriptor,
        list(self.instructions),
        self.next_local,
    )


def _emit_wrapped_public_method(
    self: _CompilerBase,
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    signature: _MethodSignature,
    owner_body: list[str],
    owner_limit: int,
) -> None:
    access = "public static" if signature.opcode == "invokestatic" else "public"
    self.lines.append(f".method {access} {node.name}{signature.descriptor}")
    self.lines.append("    .limit stack 32")
    self.lines.append(f"    .limit locals {max(owner_limit, 1)}")
    self.lines.extend(owner_body)
    self.lines.append(".end method")
    self.lines.append("")


def _compile_wrapped_generator_method(
    self: _CompilerBase,
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    internal: str,
    element: str,
    suffix: str,
    *,
    all_args: bool,
    build_class: Callable[[list[tuple[str, str]]], str],
) -> None:
    signature, captures, _, owner_body, owner_limit = _emit_generator_wrapper(
        self, node, internal, element, all_args=all_args
    )
    _emit_wrapped_public_method(self, node, signature, owner_body, owner_limit)
    class_text = build_class(captures)
    simple = self.class_internal.rsplit("/", 1)[-1]
    marker = f"${suffix}$"
    serial = internal.rsplit(marker, 1)[-1]
    filename = f"{simple}{marker}{serial}.j"
    if filename == self.output.name or any(
        name == filename for name, _text in self.extra_classes
    ):
        filename = self.class_internal.replace("/", "$") + f"{marker}{serial}.j"
    self.extra_classes.append((filename, class_text))


class _AsyncGeneratorSupportMixin(_CompilerBase):
    def _compile_async_generator_method(self, node: ast.AsyncFunctionDef) -> None:
        internal = self.async_generator_names[node.name]
        element = self.async_generator_elements[internal]
        self._reject_bad_yields(node)

        def build_class(captures: list[tuple[str, str]]) -> str:
            wrapper_promises = dict(self.promise_elements)
            wrapper_async = dict(self.async_elements)
            body, limit, fields = self._compile_generator_body(
                node,
                internal,
                element,
                captures,
                in_async=True,
                promise_elements={
                    name: wrapper_promises[name]
                    for name, _descriptor in captures
                    if name in wrapper_promises
                },
                async_elements={
                    name: wrapper_async[name]
                    for name, _descriptor in captures
                    if name in wrapper_async
                },
            )
            return self._async_generator_class(
                internal, captures, fields, body, limit
            )

        _compile_wrapped_generator_method(
            self,
            node,
            internal,
            element,
            "agen",
            all_args=False,
            build_class=build_class,
        )

    def _async_generator_class(
        self,
        internal: str,
        captures: list[tuple[str, str]],
        fields: list[tuple[str, str]],
        body: list[str],
        limit: int,
    ) -> str:
        lines = [
            f".source {self.source.name}",
            f".class public {internal}",
            ".super java/lang/Object",
            ".implements py2apk/AsyncIterator",
            ".implements py2apk/AsyncIterable",
            ".implements java/lang/Runnable",
            "",
            '.field private "$state" I',
            '.field private "$running" Ljava/util/concurrent/atomic/AtomicBoolean;',
            '.field private "$promise" Lpy2apk/Promise;',
            '.field private "$inject" Ljava/lang/Throwable;',
            '.field private "$closing" Z',
        ]
        for name, descriptor in fields:
            lines.append(
                f".field private {json.dumps(name)} {_jvm_descriptor(descriptor)}"
            )
        lines.append("")
        init_locals = 1
        init_slot = 1
        for _name, descriptor in captures:
            init_locals = init_slot + (2 if descriptor in {"D", "J"} else 1)
            init_slot += 2 if descriptor in {"D", "J"} else 1
        capture_descriptor = "".join(
            _jvm_descriptor(descriptor) for _name, descriptor in captures
        )
        lines.extend(
            (
                f".method public <init>({capture_descriptor})V",
                "    .limit stack 32",
                f"    .limit locals {max(init_locals, 1)}",
                "    aload_0",
                "    invokespecial java/lang/Object/<init>()V",
                "    aload_0",
                "    iconst_0",
                f"    putfield {internal}/$state I",
                "    aload_0",
                "    new java/util/concurrent/atomic/AtomicBoolean",
                "    dup",
                "    iconst_0",
                "    invokespecial java/util/concurrent/atomic/AtomicBoolean/<init>(Z)V",
                f"    putfield {internal}/$running Ljava/util/concurrent/atomic/AtomicBoolean;",
            )
        )
        init_slot = 1
        for name, descriptor in captures:
            lines.append("    aload_0")
            lines.append(f"    {self._load_opcode(descriptor)} {init_slot}")
            lines.append(
                f"    putfield {internal}/{name} {_jvm_descriptor(descriptor)}"
            )
            init_slot += 2 if descriptor in {"D", "J"} else 1
        lines.extend(("    return", ".end method", ""))
        lines.extend(
            (
                ".method public __aiter__()Lpy2apk/AsyncIterator;",
                "    .limit stack 1",
                "    .limit locals 1",
                "    aload_0",
                "    areturn",
                ".end method",
                "",
                ".method public __anext__()Lpy2apk/Promise;",
                "    .limit stack 32",
                "    .limit locals 2",
                "    new py2apk/Promise",
                "    dup",
                "    invokespecial py2apk/Promise/<init>()V",
                "    astore_1",
                "    aload_0",
                f"    getfield {internal}/$running Ljava/util/concurrent/atomic/AtomicBoolean;",
                "    iconst_0",
                "    iconst_1",
                "    invokevirtual java/util/concurrent/atomic/AtomicBoolean/compareAndSet(ZZ)Z",
            )
        )
        acquired = self._label("agenacquired")
        lines.extend(
            (
                f"    ifne {acquired}",
                "    aload_1",
                "    new java/lang/IllegalStateException",
                "    dup",
                '    ldc "asynchronous generator is already running"',
                "    invokespecial java/lang/IllegalStateException/<init>(Ljava/lang/String;)V",
                "    invokevirtual py2apk/Promise/fail(Ljava/lang/Throwable;)V",
                "    aload_1",
                "    areturn",
                f"{acquired}:",
                "    aload_0",
                "    aload_1",
                f"    putfield {internal}/$promise Lpy2apk/Promise;",
                "    aload_1",
                "    aload_0",
                "    invokevirtual py2apk/Promise/schedule(Ljava/lang/Runnable;)V",
                "    aload_1",
                "    areturn",
                ".end method",
                "",
                *_async_generator_aclose_lines(internal),
                *_async_generator_anext_direct_lines(internal),
                *_async_generator_aclose_direct_lines(internal),
                ".method private $step()Ljava/lang/Object;",
                "    .limit stack 32",
                f"    .limit locals {max(limit, 1)}",
            )
        )
        lines.extend(body)
        lines.extend((".end method", ""))
        lines.extend(
            _async_generator_run_lines(
                internal,
                self._label("agenstart"),
                self._label("agenend"),
                self._label("agenfail"),
                self._label("agendone"),
                self._label("agenfailnorm"),
                self._label("agencloseok"),
            )
        )
        return "\n".join(lines) + "\n"


def _compile_generator_family(
    self: _GeneratorsMixin,
    node: ast.FunctionDef | ast.AsyncFunctionDef,
    names: dict[str, str],
    elements: dict[str, str],
    suffix: str,
    *,
    all_args: bool,
    build_class: Callable[[str, str, list[tuple[str, str]]], str],
) -> None:
    internal = names[node.name]
    element = elements[internal]
    _compile_wrapped_generator_method(
        self,
        node,
        internal,
        element,
        suffix,
        all_args=all_args,
        build_class=lambda captures: build_class(internal, element, captures),
    )


def _compile_context_generator(
    self: _GeneratorsMixin, node: ast.FunctionDef | ast.AsyncFunctionDef
) -> None:
    self._reject_bad_yields(node)
    before, yielded, after = self._split_context_body(node)

    def build_class(
        internal: str, element: str, captures: list[tuple[str, str]]
    ) -> str:
        enter_body, enter_limit = self._context_body(
            internal, captures, before, yielded, element, 1
        )
        exit_body, exit_limit = self._context_body(
            internal, captures, after, None, "Z", 4
        )
        return self._context_class(
            internal,
            element,
            captures,
            enter_body,
            enter_limit,
            exit_body,
            exit_limit,
        )

    _compile_generator_family(
        self,
        node,
        self.context_names,
        self.context_elements,
        "cm",
        all_args=True,
        build_class=build_class,
    )


def _compile_sync_generator(
    self: _GeneratorsMixin, node: ast.FunctionDef | ast.AsyncFunctionDef
) -> None:
    self._reject_bad_yields(node)

    def build_class(
        internal: str, element: str, captures: list[tuple[str, str]]
    ) -> str:
        body, limit, fields = self._compile_generator_body(
            node, internal, element, captures, in_async=False
        )
        return self._generator_class(
            internal, element, captures, fields, body, limit
        )

    _compile_generator_family(
        self,
        node,
        self.generator_names,
        self.generator_elements,
        "gen",
        all_args=False,
        build_class=build_class,
    )


class _GeneratorsMixin(_AsyncGeneratorSupportMixin):
    def _compile_context_method(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> None:
        _compile_context_generator(self, node)

    def _split_context_body(
        self,
        node: ast.FunctionDef | ast.AsyncFunctionDef,
    ) -> tuple[list[ast.stmt], ast.expr, list[ast.stmt]]:
        yields = [child for child in ast.walk(node) if isinstance(child, ast.Yield)]
        if len(yields) != 1:
            raise self.error(node, "contextmanager needs one yield")
        if _yield_in_loop(node.body):
            raise self.error(node, "contextmanager yield cannot be inside a loop")
        found = self._split_context_statements(node.body)
        if found is None:
            raise self.error(node, "contextmanager yield must be a statement")
        return found

    def _split_context_statements(
        self,
        statements: list[ast.stmt],
    ) -> tuple[list[ast.stmt], ast.expr, list[ast.stmt]] | None:
        for index, statement in enumerate(statements):
            if isinstance(statement, ast.Expr) and isinstance(
                statement.value, ast.Yield
            ):
                if statement.value.value is None:
                    raise self.error(statement, "contextmanager yield needs a value")
                return (
                    statements[:index],
                    statement.value.value,
                    statements[index + 1 :],
                )
            if isinstance(statement, ast.Try) and _contains_yield(statement):
                if statement.handlers or statement.orelse:
                    raise self.error(
                        statement, "contextmanager try cannot have except or else"
                    )
                inner = self._split_context_statements(statement.body)
                if inner is None:
                    raise self.error(
                        statement, "contextmanager yield must be a statement"
                    )
                before, yielded, after = inner
                return (
                    statements[:index] + before,
                    yielded,
                    after + statement.finalbody + statements[index + 1 :],
                )
        return None

    def _context_body(
        self,
        internal: str,
        captures: list[tuple[str, str]],
        statements: list[ast.stmt],
        yielded: ast.expr | None,
        result: str,
        base_slot: int,
    ) -> tuple[list[str], int]:
        saved = (
            self.instructions,
            self.locals,
            self.next_local,
            self.lambda_body,
            self.list_elements,
            self.preview_locals,
            self.loops,
            self.handlers,
            self.regions,
            self._born_inits,
            self._born_slots,
            self._stmt_depth,
            self._body_scan,
        )
        self.instructions = []
        self.locals = {}
        self.list_elements = {}
        self.preview_locals = {}
        self.loops = []
        self.handlers = []
        self.regions = []
        self._born_inits = []
        self._born_slots = set()
        self._stmt_depth = 0
        self._body_scan = _BodyScanState()
        slot = base_slot
        for name, descriptor in captures:
            self.locals[name] = (slot, descriptor)
            self.preview_locals[name] = descriptor
            slot += 2 if descriptor in {"D", "J"} else 1
        self.next_local = slot
        self.lambda_body = "self" in self.locals
        try:
            for name, descriptor in captures:
                self._instruction("aload_0")
                self._instruction(
                    f"getfield {internal}/{name} {_jvm_descriptor(descriptor)}"
                )
                self._instruction(
                    f"{self._store_opcode(descriptor)} {self.locals[name][0]}"
                )
            if self._current_function is not None:
                self._classify_lists(self._current_function, statements)
            self._statements(statements)
            if yielded is None:
                self._instruction("iconst_0")
                self._instruction("ireturn")
            else:
                actual = self._expression_as(yielded, result)
                if actual != result and not self._compatible(actual, result):
                    raise self.error(
                        yielded, f"yield has type {actual}, expected {result}"
                    )
                self._instruction(_return_opcode(result))
            if self._born_inits:
                self.instructions[:0] = self._born_inits
            return list(self.instructions), self.next_local
        finally:
            (
                self.instructions,
                self.locals,
                self.next_local,
                self.lambda_body,
                self.list_elements,
                self.preview_locals,
                self.loops,
                self.handlers,
                self.regions,
                self._born_inits,
                self._born_slots,
                self._stmt_depth,
                self._body_scan,
            ) = saved

    def _context_class(
        self,
        internal: str,
        element: str,
        captures: list[tuple[str, str]],
        enter_body: list[str],
        enter_limit: int,
        exit_body: list[str],
        exit_limit: int,
    ) -> str:
        lines = [
            f".source {self.source.name}",
            f".class public {internal}",
            ".super java/lang/Object",
            "",
        ]
        for name, descriptor in captures:
            lines.append(
                f".field private {json.dumps(name)} {_jvm_descriptor(descriptor)}"
            )
        if captures:
            lines.append("")
        capture_descriptor = "".join(
            _jvm_descriptor(descriptor) for _name, descriptor in captures
        )
        init_slot = 1
        init_locals = 1
        for _name, descriptor in captures:
            init_locals = init_slot + (2 if descriptor in {"D", "J"} else 1)
            init_slot += 2 if descriptor in {"D", "J"} else 1
        lines.extend(
            (
                f".method public <init>({capture_descriptor})V",
                "    .limit stack 32",
                f"    .limit locals {max(init_locals, 1)}",
                "    aload_0",
                "    invokespecial java/lang/Object/<init>()V",
            )
        )
        init_slot = 1
        for name, descriptor in captures:
            lines.append("    aload_0")
            lines.append(f"    {self._load_opcode(descriptor)} {init_slot}")
            lines.append(
                f"    putfield {internal}/{name} {_jvm_descriptor(descriptor)}"
            )
            init_slot += 2 if descriptor in {"D", "J"} else 1
        lines.extend(("    return", ".end method", ""))
        throwable = "Ljava/lang/Throwable;"
        lines.extend(
            (
                f".method public __enter__(){element}",
                "    .limit stack 32",
                f"    .limit locals {max(enter_limit, 1)}",
            )
        )
        lines.extend(enter_body)
        lines.extend(
            (
                ".end method",
                "",
                f".method public __exit__({throwable}{throwable}{throwable})Z",
                "    .limit stack 32",
                f"    .limit locals {max(exit_limit, 4)}",
            )
        )
        lines.extend(exit_body)
        lines.extend((".end method", ""))
        return "\n".join(lines) + "\n"

    def _compile_generator_method(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> None:
        _compile_sync_generator(self, node)

    def _emit_generator_dispatch(self, internal: str, start_label: str) -> None:
        self._instruction("aload_0")
        self._instruction(f"getfield {internal}/$state I")
        self._instruction("aload_0")
        self._instruction("iconst_m1")
        self._instruction(f"putfield {internal}/$state I")
        self._instruction("lookupswitch")
        self._instruction(f"0 : {start_label}")
        for index, label in enumerate(self.resume_labels, start=1):
            self._instruction(f"{index} : {label}")
        self._instruction(f"default : {self.generator_exhausted}")
        self._instruction(f"{start_label}:", indented=False)

    def _compile_generator_body(
        self,
        node: ast.FunctionDef | ast.AsyncFunctionDef,
        internal: str,
        element: str,
        captures: list[tuple[str, str]],
        *,
        in_async: bool,
        promise_elements: dict[str, str] | None = None,
        async_elements: dict[str, str] | None = None,
    ) -> tuple[list[str], int, list[tuple[str, str]]]:
        yield_count = sum(
            isinstance(child, ast.Expr) and isinstance(child.value, ast.Yield)
            for child in ast.walk(node)
        )
        saved = (
            self.instructions,
            self.locals,
            self.next_local,
            self.lambda_body,
            self.list_elements,
            self.preview_locals,
            self.generator_internal,
            self.generator_element,
            self.generator_fields,
            self.generator_spill_marks,
            self.generator_exhausted,
            self.resume_labels,
            self.yield_cursor,
            self.in_async,
            self.promise_elements,
            self.async_elements,
            self.discard_expression,
            self.regions,
            self.loops,
            self.handlers,
            self._stmt_depth,
            self._body_scan,
        )
        self.instructions, self.locals, self.next_local = [], {}, 1
        self.lambda_body, self.list_elements, self.preview_locals = False, {}, {}
        self.generator_internal, self.generator_element = internal, element
        self.generator_fields, self.generator_spill_marks = {}, []
        self.yield_cursor = 0
        self.resume_labels = [self._label("gen") for _index in range(yield_count)]
        self.generator_exhausted = self._label("genend")
        self.in_async, self.discard_expression = in_async, False
        self.promise_elements = dict(promise_elements or {})
        self.async_elements = dict(async_elements or {})
        self.regions, self.loops, self.handlers = [], [], []
        self._stmt_depth = 0
        self._body_scan = _BodyScanState()
        start_label = self._label("genstart")
        slot = 1
        for name, descriptor in captures:
            self.locals[name] = (slot, descriptor)
            self.generator_fields[slot] = (name, descriptor)
            self.preview_locals[name] = descriptor
            slot += 2 if descriptor in {"D", "J"} else 1
        self.next_local = slot
        self.lambda_body = "self" in self.locals
        try:
            load_mark = len(self.instructions)
            self._emit_generator_dispatch(internal, start_label)
            body_start = self._label("genbody")
            body_end = self._label("genbodyend")
            stop_err = self._label("genstoperr")
            self._instruction(f"{body_start}:", indented=False)
            self._classify_lists(node)
            self._statements(node.body)
            self._instruction(f"goto {self.generator_exhausted}")
            self._instruction(f"{body_end}:", indented=False)
            self._instruction(f"{stop_err}:", indented=False)
            self._instruction("pop")
            self._instruction("aload_0")
            self._emit_int(-1)
            self._instruction(f"putfield {internal}/$state I")
            self._instruction("new java/lang/RuntimeException")
            self._instruction("dup")
            self._instruction('ldc "generator raised StopIteration"')
            self._instruction(
                "invokespecial java/lang/RuntimeException/<init>(Ljava/lang/String;)V"
            )
            self._instruction("athrow")
            self._instruction(
                f".catch java/util/NoSuchElementException from {body_start} to {body_end} using {stop_err}",
                indented=False,
            )
            self._instruction(f"{self.generator_exhausted}:", indented=False)
            self._emit_generator_stop()
            spill_lines = self._spill_generator_fields()
            for mark in reversed(self.generator_spill_marks):
                self.instructions[mark:mark] = spill_lines
            self.instructions[load_mark:load_mark] = self._reload_generator_fields()
            body = list(self.instructions)
            limit = self.next_local
            fields = [self.generator_fields[k] for k in sorted(self.generator_fields)]
        finally:
            (
                self.instructions,
                self.locals,
                self.next_local,
                self.lambda_body,
                self.list_elements,
                self.preview_locals,
                self.generator_internal,
                self.generator_element,
                self.generator_fields,
                self.generator_spill_marks,
                self.generator_exhausted,
                self.resume_labels,
                self.yield_cursor,
                self.in_async,
                self.promise_elements,
                self.async_elements,
                self.discard_expression,
                self.regions,
                self.loops,
                self.handlers,
                self._stmt_depth,
                self._body_scan,
            ) = saved
        return body, limit, fields

    def _generator_class(
        self,
        internal: str,
        element: str,
        captures: list[tuple[str, str]],
        fields: list[tuple[str, str]],
        body: list[str],
        limit: int,
    ) -> str:
        yield_desc = _jvm_descriptor(element)
        lines = [
            f".source {self.source.name}",
            f".class public {internal}",
            ".super java/lang/Object",
            ".implements java/util/Iterator",
            ".implements java/lang/AutoCloseable",
            "",
            '.field private "$state" I',
            '.field private "$inject" Ljava/lang/Throwable;',
            '.field private "$closing" Z',
        ]
        for name, descriptor in fields:
            lines.append(
                f".field private {json.dumps(name)} {_jvm_descriptor(descriptor)}"
            )
        lines.append("")
        init_locals = 1
        init_slot = 1
        for _name, descriptor in captures:
            init_locals = init_slot + (2 if descriptor in {"D", "J"} else 1)
            init_slot += 2 if descriptor in {"D", "J"} else 1
        capture_descriptor = "".join(
            _jvm_descriptor(descriptor) for _name, descriptor in captures
        )
        lines.extend(
            (
                f".method public <init>({capture_descriptor})V",
                "    .limit stack 32",
                f"    .limit locals {max(init_locals, 1)}",
                "    aload_0",
                "    invokespecial java/lang/Object/<init>()V",
                "    aload_0",
                "    iconst_0",
                f"    putfield {internal}/$state I",
            )
        )
        init_slot = 1
        for name, descriptor in captures:
            lines.append("    aload_0")
            lines.append(f"    {self._load_opcode(descriptor)} {init_slot}")
            lines.append(
                f"    putfield {internal}/{name} {_jvm_descriptor(descriptor)}"
            )
            init_slot += 2 if descriptor in {"D", "J"} else 1
        lines.extend(("    return", ".end method", ""))
        lines.extend(
            (
                ".method public hasNext()Z",
                "    .limit stack 2",
                "    .limit locals 1",
                "    aload_0",
                f"    getfield {internal}/$state I",
                "    iconst_m1",
                "    if_icmpeq L_gen_exhausted",
                "    iconst_1",
                "    ireturn",
                "L_gen_exhausted:",
                "    iconst_0",
                "    ireturn",
                ".end method",
                "",
                ".method public next()Ljava/lang/Object;",
                "    .limit stack 32",
                f"    .limit locals {max(limit, 1)}",
            )
        )
        lines.extend(body)
        lines.extend((".end method", ""))
        lines.extend(_sync_generator_close_lines(internal))
        lines.extend(_sync_generator_throw_lines(internal, yield_desc))
        return "\n".join(lines) + "\n"

    def _reject_bad_yields(self, node: ast.AST) -> None:
        for child in ast.walk(node):
            if isinstance(child, ast.YieldFrom):
                raise self.error(child, "yield from is unsupported")
            if isinstance(child, ast.Lambda) and _has_yield(child):
                raise self.error(child, "yield inside a lambda is unsupported")
            if isinstance(child, ast.Try) and (found := _yield_in_finally(child)):
                raise self.error(found, "yield in finally is not supported")

    def _emit_yield(self, node: ast.Yield) -> None:
        if self.generator_internal is None or self.generator_element is None:
            raise self.error(node, "yield is only supported in a generator method")
        if node.value is None:
            raise self.error(node, "yield requires a value")
        if (
            self.yield_cursor >= len(self.resume_labels)
            or self.generator_exhausted is None
        ):
            raise self.error(node, "yield is only supported in a generator method")
        element = self.generator_element
        actual = self._expression_as(node.value, element)
        if actual != element:
            if (
                actual.startswith(("L", "[", "null"))
                and element.startswith(("L", "["))
                and self._compatible(actual, element)
            ):
                cast = element if element.startswith("[") else _internal_name(element)
                self._instruction(f"checkcast {cast}")
                actual = element
            else:
                raise self.error(node, f"yield type {actual} does not match {element}")
        self._hold_named("$yield", actual)
        self.generator_spill_marks.append(len(self.instructions))
        state = self.yield_cursor + 1
        resume = self.resume_labels[self.yield_cursor]
        self.yield_cursor += 1
        self._instruction("aload_0")
        self._emit_int(state)
        self._instruction(f"putfield {self.generator_internal}/$state I")
        self._load_local("$yield")
        self._box(element)
        self._instruction("areturn")
        self._instruction(f"{resume}:", indented=False)
        cont = self._label("genresume")
        self._instruction("aload_0")
        self._instruction(
            f"getfield {self.generator_internal}/$inject Ljava/lang/Throwable;"
        )
        self._instruction("dup")
        self._instruction(f"ifnull {cont}")
        self._instruction("aload_0")
        self._instruction("aconst_null")
        self._instruction(
            f"putfield {self.generator_internal}/$inject Ljava/lang/Throwable;"
        )
        self._instruction("athrow")
        self._instruction(f"{cont}:", indented=False)
        self._instruction("pop")

    def _emit_generator_stop(self) -> None:
        if self.generator_internal is None:
            raise JasminCompilerError("generator stop without a generator class")
        normal = self._label("genstop")
        self._instruction("aload_0")
        self._emit_int(-1)
        self._instruction(f"putfield {self.generator_internal}/$state I")
        self._instruction("aload_0")
        self._instruction(f"getfield {self.generator_internal}/$closing Z")
        self._instruction(f"ifeq {normal}")
        self._instruction("new py2apk/GeneratorClosed")
        self._instruction("dup")
        self._instruction("invokespecial py2apk/GeneratorClosed/<init>()V")
        self._instruction("athrow")
        self._instruction(f"{normal}:", indented=False)
        self._instruction("new java/util/NoSuchElementException")
        self._instruction("dup")
        self._instruction("invokespecial java/util/NoSuchElementException/<init>()V")
        self._instruction("athrow")

    def _spill_generator_fields(self) -> list[str]:
        if self.generator_internal is None or self.generator_fields is None:
            raise JasminCompilerError("generator spill without a generator class")
        lines: list[str] = []
        for slot in sorted(self.generator_fields):
            name, descriptor = self.generator_fields[slot]
            lines.append("    aload_0")
            lines.append(f"    {self._load_opcode(descriptor)} {slot}")
            lines.append(
                f"    putfield {self.generator_internal}/{name} {_jvm_descriptor(descriptor)}"
            )
        return lines

    def _reload_generator_fields(self) -> list[str]:
        if self.generator_internal is None or self.generator_fields is None:
            raise JasminCompilerError("generator reload without a generator class")
        lines: list[str] = []
        for slot in sorted(self.generator_fields):
            name, descriptor = self.generator_fields[slot]
            lines.append("    aload_0")
            lines.append(
                f"    getfield {self.generator_internal}/{name} {_jvm_descriptor(descriptor)}"
            )
            lines.append(f"    {self._store_opcode(descriptor)} {slot}")
        return lines

    def _yielded_result(self, owner: str, method_name: str, result: str) -> str:
        if method_name == "next" and owner in self.generator_elements:
            return self.generator_elements[owner]
        return result

    def _generator_method(
        self,
        owner: str,
        name: str,
        arguments: tuple[str, ...],
        static: bool,
    ) -> _MethodSignature | None:
        if static:
            return None
        if owner in self.async_generator_elements:
            if name == "aclose" and arguments == ():
                return _MethodSignature(
                    (), "Lpy2apk/Promise;", "invokevirtual", owner
                )
            return None
        if owner not in self.generator_elements:
            return None
        if arguments == ():
            if name == "next":
                return _MethodSignature((), "Ljava/lang/Object;", "invokevirtual", owner)
            if name == "hasNext":
                return _MethodSignature((), "Z", "invokevirtual", owner)
            if name == "close":
                return _MethodSignature((), "V", "invokevirtual", owner)
        if name == "py_throw" and len(arguments) == 1:
            result = _jvm_descriptor(self.generator_elements[owner])
            return _MethodSignature(
                ("Ljava/lang/Throwable;",), result, "invokevirtual", owner
            )
        return None

    def _restore_yield_type(self, element: str) -> str:
        unbox = _UNBOX_METHODS.get(element)
        if unbox is not None:
            owner, name, descriptor = unbox
            self._instruction(f"checkcast {owner}")
            self._instruction(f"invokevirtual {owner}/{name}{descriptor}")
            return element
        if element.startswith("["):
            for line in _bare_lines(element):
                self._instruction(line.strip())
            self._instruction(f"checkcast {element}")
            return element
        if element.startswith("L") or _list_element(element) is not None:
            owner = _internal_name(_jvm_descriptor(element))
            self._instruction(f"checkcast {owner}")
            return element
        raise JasminCompilerError(f"cannot restore yield type {element}")

    def _hold_temp(self, descriptor: str) -> str:
        self.temp_serial += 1
        return self._hold_named(f"$u{self.temp_serial}", descriptor)

    def _hold_named(self, name: str, descriptor: str) -> str:
        stored = _jvm_descriptor(descriptor)
        local = self.locals.get(name)
        if local is None:
            local = (self.next_local, stored)
            self.locals[name] = local
            self.next_local += 2 if stored in {"D", "J"} else 1
        elif local[1] != stored:
            raise JasminCompilerError(
                f"cannot change local {name!r} from {local[1]} to {stored}"
            )
        self._instruction(f"{self._store_opcode(stored)} {local[0]}")
        return name
