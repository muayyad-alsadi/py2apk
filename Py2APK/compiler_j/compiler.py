"""Composed Jasmin compiler and compile_py2j entry point."""

from __future__ import annotations

import ast
from pathlib import Path

from Py2APK.compiler_j.async_await import _AsyncMixin
from Py2APK.compiler_j.base import _CompilerBase
from Py2APK.compiler_j.builtins import _BuiltinsMixin
from Py2APK.compiler_j.calls import _CallsMixin
from Py2APK.compiler_j.collections import _CollectionsMixin, _HigherOrderMixin
from Py2APK.compiler_j.compare import _CompareMixin
from Py2APK.compiler_j.comprehensions import _ComprehensionsMixin, rewrite_calls
from Py2APK.compiler_j.containers import _ContainersMixin
from Py2APK.compiler_j.exceptions import _ExceptionsMixin
from Py2APK.compiler_j.expr import _ExprMixin
from Py2APK.compiler_j.generators import _GeneratorsMixin
from Py2APK.compiler_j.hints import _HintsMixin
from Py2APK.compiler_j.infer import infer_types
from Py2APK.compiler_j.lambdas import _LambdasMixin
from Py2APK.compiler_j.loops import _LoopsMixin
from Py2APK.compiler_j.module import _ModuleMixin
from Py2APK.compiler_j.places import _PlacesMixin
from Py2APK.compiler_j.types import (
    JasminCompilerError,
    LocalType,
    _DefaultValueError,
    _project_root,
)
from Py2APK.jar_index import JarCatalog


class _Compiler(
    _ExceptionsMixin,
    _GeneratorsMixin,
    _AsyncMixin,
    _LambdasMixin,
    _LoopsMixin,
    _ComprehensionsMixin,
    _CallsMixin,
    _HigherOrderMixin,
    _CollectionsMixin,
    _ContainersMixin,
    _BuiltinsMixin,
    _HintsMixin,
    _CompareMixin,
    _ExprMixin,
    _PlacesMixin,
    _ModuleMixin,
    _CompilerBase,
):
    """Lower one typed module through the family mixins."""


def compile_py2j(
    source: Path,
    output: Path,
    catalog: JarCatalog,
    project: dict[str, LocalType],
    min_api: int | None = None,
) -> list[Path]:
    """Compile one typed Python-like source file into a Jasmin ``.j`` file.

    ``min_api`` is the project ``minSdkVersion``; ``None`` disables the check.
    """
    source = Path(source)
    output = Path(output)
    try:
        tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
    except SyntaxError as exc:
        location = f"{source}:{exc.lineno or '?'}"
        raise JasminCompilerError(f"{location}: invalid syntax: {exc.msg}") from exc

    tree = rewrite_calls(infer_types(tree))
    compiler = _Compiler(source, output, tree, catalog, project, min_api)
    compiler.project_root = _project_root(source)
    try:
        jasmin = compiler.emit()
    except _DefaultValueError as exc:
        raise exc.located(source) from exc
    output.parent.mkdir(parents=True, exist_ok=True)
    _ = output.write_text(jasmin, encoding="utf-8")
    written = [output]
    for filename, text in compiler.extra_classes:
        extra = output.parent / filename
        _ = extra.write_text(text, encoding="utf-8")
        written.append(extra)
    return written
