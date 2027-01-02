"""Project type index built before lowering."""

from __future__ import annotations

import ast
from collections.abc import Generator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path

import Py2APK.compiler_j.ast_util
import Py2APK.compiler_j.list_promotion
from Py2APK.compiler_j.call_forms import (
    collect_module_constants,
    normalize_signatures,
    regular_parameters,
)
from Py2APK.compiler_j.generators import (
    _async_iterator_slice,
    _context_manager_type,
    _has_yield,
    _indexed_generator,
    _is_contextmanager_def,
    _iterator_slice,
)
from Py2APK.compiler_j.generic import (
    _array_of,
    _container_type,
    _grown_list,
    _items_of,
    _map_type,
    _tuple_of,
    _Typed,
)
from Py2APK.compiler_j.infer import InferredField, get_global_names, infer_types
from Py2APK.compiler_j.types import (
    _ASYNCIO_QUEUE,
    _BUILTIN_TYPES,
    _DATACLASS_DECORATOR,
    _DATACLASS_FIELD_TYPES,
    _JAVA_ITERATOR,
    _PY2APK_ASYNC_ITERABLE,
    _PY2APK_ASYNC_ITERATOR,
    _PY2APK_CALLABLE,
    _PY2APK_PROMISE,
    _STRING,
    BUILTIN_CLASSES,
    JasminCompilerError,
    LocalType,
    _async_interface_ref,
    _await_generator_return,
    _callable_parts,
    _constant_annotation_descriptor,
    _dataclass_default_message,
    _dataclass_options,
    _DefaultField,
    _descriptor,
    _field_default,
    _function_type,
    _internal_name,
    _is_asyncio_queue_ref,
    _is_promise_ref,
    _MethodSignature,
    _module_constant_literal,
    _NodeError,
    _optional_descriptor,
    _optional_member,
    _package_for,
    _parameter_defaults,
    _promise_type,
    _unboxed,
    _yielded_type,
)


@dataclass(frozen=True)
class _ParsedSource:
    source: Path
    tree: ast.Module
    package: str
    imports: dict[str, str]
    classes: list[ast.ClassDef]
    functions: list[ast.FunctionDef | ast.AsyncFunctionDef]
    constants: dict[str, str]
    reexports: dict[str, str]
    has_module: bool
    has_reexports: bool
    class_package: str
    module_internal: str


def index_project_types(
    source_root: Path,
    extra_sources: list[Path] | None = None,
    catalog: object | None = None,
) -> dict[str, LocalType]:
    """Read class bases, constructors, and methods from the project sources."""
    found: dict[str, LocalType] = {}
    sources = sorted(source_root.rglob("*.py")) if source_root.is_dir() else []
    parsed: list[_ParsedSource] = []
    for source in list(extra_sources or []) + sources:
        with _errors_of(source):
            parsed.append(_parse_source_for_index(source))
    modules = [
        (item.module_internal, item.tree, item.imports, item.class_package)
        for item in parsed
    ]
    Py2APK.compiler_j.list_promotion.compute_promoted_list_params(modules, catalog=catalog)
    for item in parsed:
        with _errors_of(item.source):
            _index_parsed_source(item, found)
    _normalize_single_class_bases(found)
    for local in found.values():
        for name in local.inferred & set(local.fields):
            if _base_has_field(local, name, found):
                del local.fields[name]
    return found


def _normalize_single_class_bases(found: dict[str, LocalType]) -> None:
    for local in found.values():
        if local.base and local.base not in found and "/" in local.base:
            parent, _, leaf = local.base.rpartition("/")
            if parent.rsplit("/", 1)[-1] == leaf and parent in found:
                local.base = parent


@contextmanager
def _errors_of(source: Path) -> Generator[None]:
    """Name ``source`` in each error of the block, in the text and as ``source``."""
    try:
        yield
    except SyntaxError as exc:
        text = f"{source}:{exc.lineno or '?'}: invalid syntax: {exc.msg}"
        raise JasminCompilerError(text).of(source) from exc
    except _NodeError as exc:
        raise exc.located(source).of(source) from exc
    except JasminCompilerError as exc:
        text = str(exc)
        located = text if text.startswith(f"{source}:") else f"{source}: {text}"
        raise JasminCompilerError(located).of(source) from exc


def _base_has_field(
    local: LocalType, name: str, found: dict[str, LocalType]
) -> bool:
    """Return whether a project base of ``local`` owns the field ``name``."""
    seen: set[str] = set()
    base = local.base
    while base and base in found and base not in seen:
        seen.add(base)
        if name in found[base].fields:
            return True
        base = found[base].base
    return False


def _parse_source_for_index(source: Path) -> _ParsedSource:
    tree = _read_tree(source)
    package = _package_for(source, source)
    imports = _collect_imports(tree, package, source)
    classes = [node for node in tree.body if isinstance(node, ast.ClassDef)]
    functions = [
        node
        for node in tree.body
        if isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef)
    ]
    module_internal = _indexed_module_name(source)
    constants = _index_module_constants(tree, source)
    has_module = bool(functions or constants)
    class_package = (
        module_internal
        if has_module or (_in_stdlib(source) and len(classes) != 1)
        else package
    )
    for node in classes:
        imports.setdefault(
            node.name, "/".join(filter(None, (class_package, node.name)))
        )
    _index_module_globals(tree, imports, module_internal, constants)
    reexports = _module_reexports(tree)
    has_reexports = _in_stdlib(source) and len(classes) > 1 and any(
        not target.startswith(("java/", "javax/")) for target in reexports.values()
    )
    return _ParsedSource(
        source=source,
        tree=tree,
        package=package,
        imports=imports,
        classes=classes,
        functions=functions,
        constants=constants,
        reexports=reexports,
        has_module=has_module,
        has_reexports=has_reexports,
        class_package=class_package,
        module_internal=module_internal,
    )


def _index_parsed_source(parsed: _ParsedSource, found: dict[str, LocalType]) -> None:
    if parsed.has_module or parsed.has_reexports:
        _index_functions(
            parsed.functions,
            parsed.module_internal,
            parsed.imports,
            found,
            static_fields=parsed.constants,
            reexports=parsed.reexports,
        )
    if len(parsed.classes) == 1 and not parsed.has_module:
        _index_class(parsed.classes[0], parsed.package, parsed.imports, found)
        return
    for node in parsed.classes:
        _index_class(node, parsed.class_package, parsed.imports, found)


def _index_module_constants(tree: ast.Module, source: Path) -> dict[str, str]:
    constants: dict[str, str] = {}
    folded_constants = collect_module_constants(tree)
    for statement in tree.body:
        if not isinstance(statement, ast.AnnAssign) or statement.value is None:
            continue
        if not isinstance(statement.target, ast.Name):
            continue
        descriptor = _constant_annotation_descriptor(statement.annotation)
        if descriptor is None:
            continue
        if (
            _module_constant_literal(
                statement.value, descriptor, folded_constants
            )
            is None
        ):
            continue
        if statement.target.id in constants:
            raise JasminCompilerError(
                f"{source}:{statement.lineno}: duplicate module constant {statement.target.id!r}"
            )
        constants[statement.target.id] = descriptor
    return constants


_LIST_GLOBAL_TYPES = frozenset(
    {"int", "str", "float", "bool", "long", "double", "bytes", "object"}
)


def _global_value_descriptor(
    annotation: ast.expr,
    imports: dict[str, str],
    module_internal: str,
) -> str | None:
    """Return the typed descriptor for a module-level mutable global."""
    if (
        isinstance(annotation, ast.Subscript)
        and isinstance(annotation.value, ast.Name)
        and annotation.value.id == "list"
    ):
        try:
            elem = _type_from_expr(annotation.slice, imports, module_internal, "")
        except _NodeError:
            return None
        return _grown_list(elem)
    try:
        return _type_from_expr(annotation, imports, module_internal, "")
    except _NodeError:
        return None


def _index_module_globals(
    tree: ast.Module,
    imports: dict[str, str],
    module_internal: str,
    constants: dict[str, str],
) -> None:
    """Record mutable module globals and their ``$glob_<name>`` box statics."""
    global_names = get_global_names(tree)
    if not global_names:
        return
    for statement in tree.body:
        if not isinstance(statement, ast.AnnAssign) or not isinstance(
            statement.target, ast.Name
        ):
            continue
        name = statement.target.id
        if name not in global_names:
            continue
        descriptor = _global_value_descriptor(
            statement.annotation, imports, module_internal
        )
        if descriptor is None or descriptor == "V":
            continue
        constants[name] = descriptor
        use_list = (
            ast.unparse(statement.annotation) in _LIST_GLOBAL_TYPES
            and statement.value is not None
            and _module_constant_literal(statement.value, descriptor) is not None
        )
        constants[f"$glob_{name}"] = (
            _array_of(descriptor)
            if use_list
            else _descriptor(f"{module_internal}/$GBox_{name}")
        )


def _read_tree(source: Path) -> ast.Module:
    text = source.read_text(encoding="utf-8")
    tree = ast.parse(text, filename=str(source))
    return infer_types(normalize_signatures(tree))




def _in_stdlib(source: Path) -> bool:
    from Py2APK.module_resolve import stdlib_root

    try:
        source.resolve().relative_to(stdlib_root().resolve())
    except ValueError:
        return False
    return True


def _indexed_module_name(source: Path) -> str:
    from Py2APK.module_resolve import module_internal

    found = module_internal(source)
    if found:
        return found
    package = _package_for(source, source)
    stem = source.parent.name if source.name == "__init__.py" else source.stem
    return "/".join(filter(None, (package, stem)))


def _module_reexports(tree: ast.Module) -> dict[str, str]:
    reexports: dict[str, str] = {}
    skip = {"__future__", "typing", "collections.abc", "dataclasses", "math"}
    for statement in tree.body:
        if not isinstance(statement, ast.ImportFrom):
            continue
        if statement.level or not statement.module or statement.module in skip:
            continue
        module_internal = statement.module.replace(".", "/")
        for alias in statement.names:
            if alias.name == "*":
                continue
            reexports[alias.asname or alias.name] = f"{module_internal}/{alias.name}"
    return reexports


@dataclass(frozen=True)
class _CallableParams:
    parameters: tuple[str, ...]
    names: tuple[str, ...]
    defaults: dict[str, ast.Constant]
    default_fields: dict[str, _DefaultField]
    posonly_count: int = 0
    kwonly_count: int = 0
    vararg: tuple[str, str] | None = None
    kwarg: tuple[str, str] | None = None


def _index_callable_params(
    item: ast.FunctionDef | ast.AsyncFunctionDef,
    imports: dict[str, str],
    internal: str,
    class_name: str,
    *,
    has_self: bool,
) -> _CallableParams:
    regular, posonly_count, kwonly_count = regular_parameters(
        item.args, has_self=has_self
    )
    reg_params, reg_names = _annotated_parameters(
        regular,
        imports,
        internal,
        class_name,
        promoted=Py2APK.compiler_j.list_promotion.promoted_list_params_of(item),
    )
    params = list(reg_params)
    names = list(reg_names)
    vararg: tuple[str, str] | None = None
    if item.args.vararg is not None and item.args.vararg.annotation is not None:
        elem = _type_from_expr(
            item.args.vararg.annotation, imports, internal, class_name
        )
        vararg = (item.args.vararg.arg, elem)
        params.append(_tuple_of(elem))
        names.append(item.args.vararg.arg)
    kwarg: tuple[str, str] | None = None
    if item.args.kwarg is not None and item.args.kwarg.annotation is not None:
        val = _type_from_expr(
            item.args.kwarg.annotation, imports, internal, class_name
        )
        kwarg = (item.args.kwarg.arg, val)
        params.append(_map_type(_STRING, val))
        names.append(item.args.kwarg.arg)
    defaults, default_fields = _parameter_defaults(
        item,
        dict(zip(reg_names, reg_params, strict=True)),
        has_self=has_self,
        owner=internal,
        allow_non_literal=True,
    )
    return _CallableParams(
        parameters=tuple(params),
        names=tuple(names),
        defaults=defaults,
        default_fields=default_fields,
        posonly_count=posonly_count,
        kwonly_count=kwonly_count,
        vararg=vararg,
        kwarg=kwarg,
    )


def _index_functions(
    functions: list[ast.FunctionDef | ast.AsyncFunctionDef],
    internal: str,
    imports: dict[str, str],
    found: dict[str, LocalType],
    *,
    static_fields: dict[str, str] | None = None,
    reexports: dict[str, str] | None = None,
) -> None:
    found[internal] = _index_function_type(
        functions, internal, imports, found, static_fields, reexports
    )


def _index_function_type(
    functions: list[ast.FunctionDef | ast.AsyncFunctionDef],
    internal: str,
    imports: dict[str, str],
    found: dict[str, LocalType],
    static_fields: dict[str, str] | None,
    reexports: dict[str, str] | None = None,
) -> LocalType:
    methods: dict[str, _MethodSignature] = {}
    generators: dict[str, str] = {}
    promises: dict[str, str] = {}
    async_defs: set[str] = set()
    async_generators: dict[str, str] = {}
    async_iter_returns: dict[str, str] = {}
    serial = 0
    async_serial = 0
    context_serial = 0
    class_name = internal.rsplit("/", 1)[-1]
    for item in functions:
        cparams = _index_callable_params(
            item, imports, internal, class_name, has_self=False
        )
        if isinstance(item, ast.AsyncFunctionDef):
            if _has_yield(item):
                methods[item.name], async_serial = _indexed_async_generator(
                    item,
                    cparams,
                    imports,
                    internal,
                    class_name,
                    async_generators,
                    async_serial,
                    opcode="invokestatic",
                )
            else:
                methods[item.name], promises[item.name] = _async_member_signature(
                    item,
                    cparams,
                    imports,
                    internal,
                    class_name,
                    opcode="invokestatic",
                )
                async_defs.add(item.name)
            continue
        result = _callable_result(item, imports, internal, class_name)
        sliced = _async_iterator_slice(item.returns, imports)
        if sliced is not None:
            async_iter_returns[item.name] = _type_from_expr(
                sliced, imports, internal, class_name
            )
        if _is_contextmanager_def(item, imports):
            context_serial += 1
            synthetic = f"{internal}$cm${context_serial}"
            methods[item.name] = _indexed_signature(
                cparams,
                _descriptor(synthetic),
                internal,
                opcode="invokestatic",
            )
            found[synthetic] = _context_manager_type(synthetic, result)
            continue
        result, serial = _indexed_generator(
            item, result, generators, internal, serial
        )
        _record_indexed_promise(promises, item.name, result)
        methods[item.name] = _indexed_signature(
            cparams,
            result,
            internal,
            opcode="invokestatic",
        )
    return LocalType(
        internal,
        None,
        (),
        methods,
        generators,
        static_fields=dict(static_fields or {}),
        promises=promises,
        async_defs=async_defs,
        async_generators=async_generators,
        async_iter_returns=async_iter_returns,
        reexports=dict(reexports or {}),
    )


@dataclass
class _ClassIndex:
    internal: str
    class_name: str
    imports: dict[str, str]
    is_dataclass: bool
    found: dict[str, LocalType]
    fields: dict[str, str] = field(default_factory=dict)
    static_fields: dict[str, str] = field(default_factory=dict)
    properties: set[str] = field(default_factory=set)
    setters: set[str] = field(default_factory=set)
    deleters: set[str] = field(default_factory=set)
    inferred: set[str] = field(default_factory=set)
    methods: dict[str, _MethodSignature] = field(default_factory=dict)
    generators: dict[str, str] = field(default_factory=dict)
    promises: dict[str, str] = field(default_factory=dict)
    async_defs: set[str] = field(default_factory=set)
    async_generators: dict[str, str] = field(default_factory=dict)
    async_iter_returns: dict[str, str] = field(default_factory=dict)
    constructor: tuple[str, ...] = ()
    constructor_names: tuple[str, ...] = ()
    constructor_defaults: dict[str, ast.Constant] = field(default_factory=dict)
    constructor_posonly_count: int = 0
    constructor_kwonly_count: int = 0
    constructor_vararg: tuple[str, str] | None = None
    constructor_kwarg: tuple[str, str] | None = None
    constructor_default_fields: dict[str, _DefaultField] = field(
        default_factory=dict
    )
    dc_init: bool = False
    dc_params: list[str] = field(default_factory=list)
    dc_names: list[str] = field(default_factory=list)
    dc_defaults: dict[str, ast.Constant] = field(default_factory=dict)
    serial: int = 0
    async_serial: int = 0
    context_serial: int = 0


def _local_type_from_class_index(
    state: _ClassIndex, base: str | None
) -> LocalType:
    return LocalType(
        state.internal,
        base,
        state.constructor,
        state.methods,
        state.generators,
        state.fields,
        state.static_fields,
        constructor_names=state.constructor_names,
        constructor_defaults=state.constructor_defaults,
        constructor_posonly_count=state.constructor_posonly_count,
        constructor_kwonly_count=state.constructor_kwonly_count,
        constructor_vararg=state.constructor_vararg,
        constructor_kwarg=state.constructor_kwarg,
        constructor_default_fields=state.constructor_default_fields,
        is_dataclass=state.is_dataclass,
        promises=state.promises,
        async_defs=state.async_defs,
        async_generators=state.async_generators,
        async_iter_returns=state.async_iter_returns,
        properties=state.properties,
        setters=state.setters,
        deleters=state.deleters,
        inferred=state.inferred,
    )


def _index_class(
    node: ast.ClassDef,
    package: str,
    imports: dict[str, str],
    found: dict[str, LocalType],
) -> None:
    if len(node.bases) > 1:
        return
    internal = "/".join(filter(None, (package, node.name)))
    base_type = (
        _type_from_expr(node.bases[0], imports, internal, node.name)
        if node.bases
        else None
    )
    base = base_type[1:-1] if base_type and base_type.startswith("L") else base_type
    dc_options = _dataclass_options(node, imports)
    state = _ClassIndex(
        internal,
        node.name,
        imports,
        dc_options is not None,
        found,
        dc_init=dc_options.init if dc_options is not None else False,
    )
    for item in node.body:
        _index_class_member(state, item)
    if state.dc_init and not state.constructor:
        state.constructor = tuple(state.dc_params)
        state.constructor_names = tuple(state.dc_names)
        state.constructor_defaults = state.dc_defaults
    text_fields = all(
        _unboxed(kind) in _DATACLASS_FIELD_TYPES for kind in state.fields.values()
    )
    if state.dc_init and text_fields and "from_json" not in state.methods:
        state.methods["from_json"] = _MethodSignature(
            (_STRING,),
            f"L{internal};",
            opcode="invokestatic",
            owner=internal,
            parameter_names=("text",),
        )
    found[internal] = _local_type_from_class_index(state, base)


def _index_class_value(state: _ClassIndex, item: ast.AnnAssign) -> None:
    """Record a field, or a constant of the class."""
    name = item.target.id if isinstance(item.target, ast.Name) else ""
    if item.value is not None and not state.is_dataclass:
        state.static_fields[name] = _type_from_expr(
            item.annotation, state.imports, state.internal, state.class_name
        )
        return
    if isinstance(item, InferredField):
        state.inferred.add(name)
    _index_class_field(
        item,
        state.imports,
        state.internal,
        state.class_name,
        state.is_dataclass,
        state.fields,
        state.dc_params,
        state.dc_names,
        state.dc_defaults,
    )


def _index_class_member(state: _ClassIndex, item: ast.AST) -> None:
    if isinstance(item, ast.AnnAssign):
        _index_class_value(state, item)
        return
    if not isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef):
        return
    kind = Py2APK.compiler_j.ast_util.method_kind(item)
    static = kind == "staticmethod"
    if kind == "property":
        state.properties.add(item.name)
    elif kind == "setter":
        state.setters.add(item.name)
    elif kind == "deleter":
        state.deleters.add(item.name)
    cparams = _index_callable_params(
        item,
        state.imports,
        state.internal,
        state.class_name,
        has_self=not static,
    )
    if isinstance(item, ast.AsyncFunctionDef):
        _index_class_async(state, item, cparams)
        return
    _index_class_function(state, item, cparams)


def _index_class_async(
    state: _ClassIndex,
    item: ast.AsyncFunctionDef,
    cparams: _CallableParams,
) -> None:
    if item.name == "__init__":
        return
    if _has_yield(item):
        signature, state.async_serial = _indexed_async_generator(
            item,
            cparams,
            state.imports,
            state.internal,
            state.class_name,
            state.async_generators,
            state.async_serial,
        )
        state.methods[item.name] = signature
        return
    signature, element = _async_member_signature(
        item,
        cparams,
        state.imports,
        state.internal,
        state.class_name,
    )
    state.methods[item.name] = signature
    state.promises[item.name] = element
    state.async_defs.add(item.name)


def _index_class_function(
    state: _ClassIndex,
    item: ast.FunctionDef,
    cparams: _CallableParams,
) -> None:
    result = _callable_result(item, state.imports, state.internal, state.class_name)
    if item.name == "__init__":
        state.constructor = cparams.parameters
        state.constructor_names = cparams.names
        state.constructor_defaults = dict(cparams.defaults)
        state.constructor_posonly_count = cparams.posonly_count
        state.constructor_kwonly_count = cparams.kwonly_count
        state.constructor_vararg = cparams.vararg
        state.constructor_kwarg = cparams.kwarg
        state.constructor_default_fields = dict(cparams.default_fields)
        return
    sliced = _async_iterator_slice(item.returns, state.imports)
    if sliced is not None:
        state.async_iter_returns[item.name] = _type_from_expr(
            sliced, state.imports, state.internal, state.class_name
        )
    if _is_contextmanager_def(item, state.imports):
        state.context_serial += 1
        synthetic = f"{state.internal}$cm${state.context_serial}"
        state.methods[item.name] = _indexed_signature(
            cparams, _descriptor(synthetic), state.internal
        )
        state.found[synthetic] = _context_manager_type(synthetic, result)
        return
    result, state.serial = _indexed_generator(
        item, result, state.generators, state.internal, state.serial
    )
    _record_indexed_promise(state.promises, item.name, result)
    kind = Py2APK.compiler_j.ast_util.method_kind(item)
    static = kind == "staticmethod"
    if kind == "setter":
        key = f"$set${item.name}"
    elif kind == "deleter":
        key = f"$del${item.name}"
    else:
        key = item.name
    state.methods[key] = _indexed_signature(
        cparams,
        result,
        state.internal,
        opcode="invokestatic" if static else "invokevirtual",
    )


def _record_indexed_promise(
    promises: dict[str, str], name: str, result: str
) -> None:
    if result == _descriptor(_PY2APK_PROMISE):
        items = _items_of(result)
        if items:
            promises[name] = items[0]


def _indexed_signature(
    cparams: _CallableParams,
    result: str,
    owner: str,
    *,
    opcode: str = "invokevirtual",
) -> _MethodSignature:
    return _MethodSignature(
        cparams.parameters,
        result,
        opcode=opcode,
        owner=owner,
        parameter_names=cparams.names,
        parameter_defaults=dict(cparams.defaults),
        posonly_count=cparams.posonly_count,
        kwonly_count=cparams.kwonly_count,
        vararg=cparams.vararg,
        kwarg=cparams.kwarg,
        default_fields=dict(cparams.default_fields),
    )


def _async_member_signature(
    item: ast.AsyncFunctionDef,
    cparams: _CallableParams,
    imports: dict[str, str],
    internal: str,
    class_name: str,
    *,
    opcode: str = "invokevirtual",
) -> tuple[_MethodSignature, str]:
    element = _callable_result(item, imports, internal, class_name)
    signature = _indexed_signature(
        cparams, _promise_type(element), internal, opcode=opcode
    )
    return signature, element


def _async_generator_element(
    item: ast.AsyncFunctionDef,
    imports: dict[str, str],
    internal: str,
    class_name: str,
) -> str:
    _ = _type_from_expr(item.returns, imports, internal, class_name)
    sliced = _async_iterator_slice(item.returns, imports)
    if sliced is not None:
        return _type_from_expr(sliced, imports, internal, class_name)
    return _type_from_expr(item.returns, imports, internal, class_name)


def _indexed_async_generator(
    item: ast.AsyncFunctionDef,
    cparams: _CallableParams,
    imports: dict[str, str],
    internal: str,
    class_name: str,
    async_generators: dict[str, str],
    serial: int,
    *,
    opcode: str = "invokevirtual",
) -> tuple[_MethodSignature, int]:
    element = _async_generator_element(item, imports, internal, class_name)
    serial += 1
    synthetic = f"{internal}$agen${serial}"
    async_generators[synthetic] = element
    signature = _indexed_signature(
        cparams, _descriptor(synthetic), internal, opcode=opcode
    )
    return signature, serial


def _callable_result(
    item: ast.FunctionDef | ast.AsyncFunctionDef,
    imports: dict[str, str],
    internal: str,
    class_name: str,
) -> str:
    if item.name == "__await__" and not _has_yield(item):
        awaited = _await_generator_return(item.returns, imports)
        if awaited is not None:
            return _promise_type(
                _type_from_expr(awaited, imports, internal, class_name)
            )
    returns = (
        Py2APK.compiler_j.list_promotion.promote_list_annotation(item.returns)
        if item.returns is not None and Py2APK.compiler_j.list_promotion.has_promoted_list_return(item)
        else item.returns
    )
    result = (
        _type_from_expr(returns, imports, internal, class_name)
        if returns is not None
        else "V"
    )
    yielded = _iterator_slice(item.returns, imports)
    if yielded is not None and _has_yield(item):
        result = _type_from_expr(yielded, imports, internal, class_name)
    return result


def _annotated_parameters(
    arguments: list[ast.arg],
    imports: dict[str, str],
    internal: str,
    class_name: str,
    *,
    promoted: frozenset[str] = frozenset(),
) -> tuple[tuple[str, ...], tuple[str, ...]]:
    chosen = [
        (argument.arg, argument.annotation)
        for argument in arguments
        if argument.annotation is not None
    ]
    parameters = tuple(
        _type_from_expr(
            Py2APK.compiler_j.list_promotion.promote_list_annotation(ann) if name in promoted else ann,
            imports,
            internal,
            class_name,
        )
        for name, ann in chosen
    )
    names = tuple(name for name, _ in chosen)
    return parameters, names


def _index_class_field(
    item: ast.AnnAssign,
    imports: dict[str, str],
    internal: str,
    class_name: str,
    is_dataclass: bool,
    fields: dict[str, str],
    dc_params: list[str],
    dc_names: list[str],
    constructor_defaults: dict[str, ast.Constant],
) -> None:
    if not isinstance(item.target, ast.Name) or item.annotation is None:
        return
    if item.value is not None and not is_dataclass:
        return
    descriptor = _type_from_expr(item.annotation, imports, internal, class_name)
    if item.value is not None:
        default = _field_default(item, descriptor)
        if default is None:
            raise _NodeError(
                item.value, _dataclass_default_message(item.target.id)
            )
        constructor_defaults[item.target.id] = default
    fields[item.target.id] = descriptor
    if is_dataclass:
        dc_params.append(descriptor)
        dc_names.append(item.target.id)


def _relative_holder(source: Path, package: str, module: str) -> str:
    """Return the internal name that holds the classes of a sibling module.

    A file that has functions or constants is a class of its own, and its
    classes are below that name. The classes of any other file are directly
    in the package.
    """
    *folders, stem = module.split(".")
    holder = "/".join(filter(None, (package, *folders)))
    sibling = source.parent.joinpath(*folders, f"{stem}.py")
    if not sibling.is_file():
        return holder
    tree = _read_tree(sibling)
    has_function = any(
        isinstance(node, ast.FunctionDef | ast.AsyncFunctionDef) for node in tree.body
    )
    if has_function or _index_module_constants(tree, sibling):
        return "/".join(filter(None, (holder, stem)))
    return holder


def _collect_from_import(
    statement: ast.ImportFrom, package: str, imports: dict[str, str], source: Path
) -> None:
    if statement.level:
        if statement.level != 1 or not statement.module:
            return
        holder = _relative_holder(source, package, statement.module)
        for alias in statement.names:
            imports[alias.asname or alias.name] = "/".join(
                filter(None, (holder, alias.name))
            )
        return
    if statement.module is None:
        return
    if statement.module in {"collections.abc", "typing"}:
        _collect_type_alias(statement, imports)
        return
    if statement.module == "dataclasses":
        for alias in statement.names:
            if alias.name == "dataclass":
                imports[alias.asname or alias.name] = _DATACLASS_DECORATOR
        return
    module = statement.module.replace(".", "/")
    for alias in statement.names:
        if alias.name != "*":
            imports[alias.asname or alias.name] = f"{module}/{alias.name}"


def _collect_imports(tree: ast.Module, package: str, source: Path) -> dict[str, str]:
    imports: dict[str, str] = {}
    statements = list(tree.body)
    for statement in tree.body:
        if (
            isinstance(statement, ast.If)
            and isinstance(statement.test, ast.Name)
            and statement.test.id == "TYPE_CHECKING"
        ):
            statements.extend(statement.body)
    for statement in statements:
        if isinstance(statement, ast.ImportFrom):
            _collect_from_import(statement, package, imports, source)
        elif isinstance(statement, ast.Import):
            _collect_import(statement, imports)
    return imports


def _collect_import(statement: ast.Import, imports: dict[str, str]) -> None:
    for alias in statement.names:
        internal = alias.name.replace(".", "/")
        dotted = "." in alias.name and alias.asname is None
        local_name = (
            alias.name.rsplit(".", 1)[-1]
            if dotted
            else alias.asname or alias.name.split(".", 1)[0]
        )
        imports[local_name] = internal
        imports[f"__mod__:{local_name}"] = internal
        if dotted:
            imports[alias.name] = internal
            imports[f"__mod__:{alias.name}"] = internal


def _parsed_annotation(text: str) -> ast.expr:
    try:
        return ast.parse(text, mode="eval").body
    except SyntaxError as exc:
        raise JasminCompilerError(f"invalid string annotation {text!r}") from exc


def _type_from_expr(
    node: ast.expr | None,
    imports: dict[str, str],
    class_internal: str,
    class_name: str,
) -> str:
    if node is None:
        return "V"
    if isinstance(node, ast.Constant) and node.value is None:
        return "V"
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        parsed = _parsed_annotation(node.value)
        try:
            return _type_from_expr(parsed, imports, class_internal, class_name)
        except _NodeError as exc:
            raise _NodeError(node, exc.reason) from exc
    if isinstance(node, ast.Name) and node.id in _BUILTIN_TYPES:
        return _BUILTIN_TYPES[node.id]
    if isinstance(node, ast.Name) and imports.get(node.id) in {
        _PY2APK_ASYNC_ITERATOR,
        _PY2APK_ASYNC_ITERABLE,
    }:
        raise _NodeError(
            node, "AsyncIterator and AsyncIterable require a type argument"
        )
    optional = _optional_member(node)
    if optional is not None:
        return _optional_descriptor(
            _type_from_expr(optional, imports, class_internal, class_name)
        )
    if not isinstance(node, ast.Name) or node.id not in imports:
        container = _container_type(
            node,
            lambda part: _type_from_expr(part, imports, class_internal, class_name),
        )
        if container is not None:
            return container
    named = _named_subscript_type(node, imports, class_internal, class_name)
    if named is not None:
        return named
    if isinstance(node, ast.Name):
        if node.id == class_name:
            return _descriptor(class_internal)
        imported = imports.get(node.id) or BUILTIN_CLASSES.get(node.id)
        if imported is None:
            raise _NodeError(node, f"unknown type {node.id!r}")
        return _descriptor(imported)
    if isinstance(node, ast.Attribute):
        dotted = imports.get(ast.unparse(node))
        if dotted is not None:
            return _descriptor(dotted)
        owner = ast.unparse(node.value)
        module_owner = imports.get(f"__mod__:{owner}")
        if module_owner is not None:
            return _descriptor(f"{module_owner}/{node.attr}")
        return _descriptor(
            f"{_internal_name(_type_from_expr(node.value, imports, class_internal, class_name))}${node.attr}"
        )
    raise _NodeError(node, f"unsupported annotation {type(node).__name__}")


def _collect_type_alias(statement: ast.ImportFrom, imports: dict[str, str]) -> None:
    module = statement.module
    for alias in statement.names:
        if alias.name == "*":
            continue
        target = _type_alias_target(module, alias.name)
        if target is None:
            continue
        imports[alias.asname or alias.name] = target


def _type_alias_target(module: str | None, name: str) -> str | None:
    if module == "collections.abc" and name in {"Iterator", "Generator"}:
        return _JAVA_ITERATOR
    if module == "collections.abc" and name == "AsyncIterator":
        return _PY2APK_ASYNC_ITERATOR
    if module == "collections.abc" and name == "AsyncIterable":
        return _PY2APK_ASYNC_ITERABLE
    if name == "Callable" and module in {"collections.abc", "typing"}:
        return _PY2APK_CALLABLE
    return None


def _single_type_arg(node: ast.Subscript, label: str) -> ast.expr:
    if isinstance(node.slice, ast.Tuple):
        raise _NodeError(node, f"{label} accepts one type argument")
    return node.slice


def _named_subscript_type(
    node: ast.expr,
    imports: dict[str, str],
    class_internal: str,
    class_name: str,
) -> str | None:
    if not isinstance(node, ast.Subscript):
        return None
    if (
        isinstance(node.value, ast.Name)
        and node.value.id == "type"
        and node.value.id not in imports
    ):
        arg = _single_type_arg(node, "type")
        _ = _type_from_expr(arg, imports, class_internal, class_name)
        return _descriptor("java/lang/Class")
    if _is_asyncio_queue_ref(node.value, imports):
        arg = _single_type_arg(node, "Queue")
        _ = _type_from_expr(arg, imports, class_internal, class_name)
        return _descriptor(_ASYNCIO_QUEUE)
    if _is_promise_ref(node.value, imports):
        arg = _single_type_arg(node, "Promise")
        return _promise_type(
            _type_from_expr(arg, imports, class_internal, class_name)
        )
    interface = _async_interface_ref(node.value, imports)
    if interface is not None:
        arg = _single_type_arg(node, "async iterator annotations")
        _ = _type_from_expr(arg, imports, class_internal, class_name)
        return _descriptor(interface)
    if not isinstance(node.value, ast.Name):
        return None
    iterator = imports.get(node.value.id) == _JAVA_ITERATOR
    yielded = _yielded_type(node) if iterator else None
    if yielded is not None:
        item = _type_from_expr(yielded, imports, class_internal, class_name)
        return _Typed(_descriptor(_JAVA_ITERATOR), (item,))
    return _callable_type_from_expr(node, imports, class_internal, class_name)


def _callable_type_from_expr(
    node: ast.expr,
    imports: dict[str, str],
    class_internal: str,
    class_name: str,
) -> str | None:
    parts = _callable_parts(node, imports)
    if parts is None:
        return None
    parameters, result = parts
    decoded = (
        ("...",)
        if parameters is None
        else tuple(
            _type_from_expr(item, imports, class_internal, class_name)
            for item in parameters
        )
    )
    produced = _type_from_expr(result, imports, class_internal, class_name)
    return _function_type(decoded, produced)
