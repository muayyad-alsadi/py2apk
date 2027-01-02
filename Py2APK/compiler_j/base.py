"""Shared compiler state, emitters, and AST dispatch."""

from __future__ import annotations

import ast
import json
import math
from collections.abc import Callable, Generator, Sequence
from contextlib import AbstractContextManager, contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any, ClassVar, Literal, cast

from Py2APK.compiler_j.generic import (
    _OBJECT,
    _conflict,
    _container_type,
    _is_tuple,
    _items_of,
    _tuple_items,
    _Typed,
)
from Py2APK.compiler_j.types import (
    _ARRAY_LIST,
    _ARRAY_LIST_OWNER,
    _ARRAY_LOAD,
    _ARRAY_STORE,
    _ASYNCIO_QUEUE,
    _BOX_METHODS,
    _BUILTIN_TYPES,
    _EXIT_ARG,
    _JAVA_ITERATOR,
    _STRING,
    _STRING_BUILDER,
    _UNBOX_METHODS,
    _UNBOXED,
    _WIDEN,
    BUILTIN_CLASSES,
    JasminCompilerError,
    LocalType,
    Target,
    _array_descriptor,
    _boxes,
    _callable_parts,
    _converts_box,
    _descriptor,
    _fits_int,
    _fits_long,
    _float_text,
    _function_type,
    _internal_name,
    _is_asyncio_queue_ref,
    _is_function_type,
    _is_none,
    _list_element,
    _literal_int,
    _MethodSignature,
    _optional_descriptor,
    _optional_member,
    _package_for,
    _unboxed,
    _wide_literal,
    _yielded_type,
)
from Py2APK.jar_index import API_CLASS_MEMBER, JarCatalog

# The JVM types that are not a reference, so they cannot be None.
_NUMBERS = frozenset("ZBCSIJFD")


@dataclass
class _BodyScanState:
    """Per-function typed scan results computed by the Jasmin writer."""

    mutable_lists: set[str] = field(default_factory=set)
    local_hints: dict[str, str] = field(default_factory=dict)


def _copy_node_location(parsed: ast.AST, source: ast.AST) -> None:
    """Copy ``source`` line metadata onto every node in ``parsed``."""
    for item in ast.walk(parsed):
        _ = ast.copy_location(item, source)


def reject_newer_member(
    compiler: _CompilerCore,
    node: ast.AST,
    owner: str,
    member_key: str,
    display_name: str = "",
) -> None:
    """Fail when a catalog owner or member is newer than ``compiler.min_api``.

    An empty ``display_name`` reports the owner class itself.
    """
    if compiler.min_api is None or not owner:
        return
    if owner == compiler.class_internal or owner in compiler.project:
        return
    since = compiler.catalog.api_since(owner, member_key)
    if since is None or since <= compiler.min_api:
        return
    dotted = owner.replace("/", ".")
    name = f"{dotted}.{display_name}" if display_name else dotted
    raise compiler.error(
        node,
        f"{name} requires API {since}, minSdkVersion is {compiler.min_api}",
    )


def _colliding_short_names(project: dict[str, LocalType]) -> set[str]:
    seen: set[str] = set()
    colliding: set[str] = set()
    for internal in project:
        short = internal.rsplit("/", 1)[-1]
        if short in seen:
            colliding.add(short)
        else:
            seen.add(short)
    return colliding


@dataclass
class _Region:
    """A protected range of code that a jump must leave.

    ``cleanup`` emits the ``finally`` or ``__exit__`` code. ``loops`` and
    ``handlers`` are the depths outside the region. ``spans`` has the label
    pairs, because each jump out of the region splits the range.
    """

    cleanup: Callable[[], None] | None
    loops: int
    handlers: int
    start: str
    spans: list[tuple[str, str]] = field(default_factory=list)


class _CompilerCore:
    STMT_HANDLERS: ClassVar[dict[type[Any], str]] = {}
    EXPR_HANDLERS: ClassVar[dict[type[Any], str]] = {ast.Constant: "_constant"}
    TYPE_HANDLERS: ClassVar[dict[type[Any], str]] = {}
    UNARY_HANDLERS: ClassVar[dict[type[Any], tuple[str, str]]] = {}
    promises: dict[str, str]
    async_defs: set[str]
    promise_elements: dict[str, str]
    async_elements: dict[str, str]
    async_generator_names: dict[str, str]
    async_generator_defs: dict[str, str]
    async_generator_elements: dict[str, str]
    async_iter_returns: dict[str, str]
    in_async: bool
    async_serial: int
    discard_expression: bool

    def __init_subclass__(cls, **kwargs: object) -> None:
        super().__init_subclass__(**kwargs)
        tables = (
            "STMT_HANDLERS",
            "EXPR_HANDLERS",
            "TYPE_HANDLERS",
            "UNARY_HANDLERS",
        )
        for name in tables:
            merged: dict[type[Any], object] = {}
            owners: dict[type[Any], str] = {}
            for base in reversed(cls.__mro__):
                table = base.__dict__.get(name)
                if not isinstance(table, dict):
                    continue
                for key, value in table.items():
                    previous = merged.get(key)
                    if previous is not None and previous != value:
                        raise TypeError(
                            f"{name} conflict on {getattr(key, '__name__', key)}: "
                            f"{previous} from {owners[key]}, {value} from {base.__name__}"
                        )
                    merged[key] = value
                    owners[key] = base.__name__
            setattr(cls, name, merged)

    def _statement(self, node: ast.stmt) -> None:
        method_name = type(self).STMT_HANDLERS.get(type(node))
        if method_name is None:
            raise self.error(node, f"unsupported statement {type(node).__name__}")
        getattr(self, method_name)(node)

    def _expression(self, node: ast.expr) -> str:
        if isinstance(node, ast.UnaryOp):
            found = type(self).UNARY_HANDLERS.get(type(node.op))
            if found is None:
                raise self.error(node, f"unsupported expression {type(node).__name__}")
            method_name, _type_method = found
            return cast("str", getattr(self, method_name)(node))
        method_name = type(self).EXPR_HANDLERS.get(type(node))
        if method_name is None:
            raise self.error(node, f"unsupported expression {type(node).__name__}")
        return cast("str", getattr(self, method_name)(node))

    def _type_of(self, node: ast.expr) -> str:
        if isinstance(node, ast.UnaryOp):
            found = type(self).UNARY_HANDLERS.get(type(node.op))
            if found is None:
                raise self.error(node, f"unsupported expression {type(node).__name__}")
            _method_name, type_method = found
            return cast("str", getattr(self, type_method)(node))
        method_name = type(self).TYPE_HANDLERS.get(type(node))
        if method_name is None:
            raise self.error(node, f"unsupported expression {type(node).__name__}")
        return cast("str", getattr(self, method_name)(node))

    def __init__(
        self,
        source: Path,
        output: Path,
        tree: ast.Module,
        catalog: JarCatalog,
        project: dict[str, LocalType],
        target: Target | None = None,
    ) -> None:
        self.source: Path = source
        self._init_target(target or Target())
        self.output: Path = output
        self.tree: ast.Module = tree
        self.catalog: JarCatalog = catalog
        self.project: dict[str, LocalType] = project
        self.package: str = _package_for(source, output)
        stem = source.parent.name if source.name == "__init__.py" else source.stem
        self.module_internal: str = "/".join(filter(None, (self.package, stem)))
        self._init_imports()
        self.project_root: Path = source.parent
        self.method_result: str = "V"
        self.class_name: str = ""
        self.class_internal: str = ""
        self.super_internal: str = "java/lang/Object"
        self.fields: dict[str, str] = {}
        self.methods: dict[str, _MethodSignature] = {}
        self.lines: list[str] = []
        self.instructions: list[str] = []
        self.locals: dict[str, tuple[int, str]] = {}
        self.next_local: int = 0
        self.label_counter: int = 0
        self.lambda_body: bool = False
        self.lambda_serial: int = 0
        self.extra_classes: list[tuple[str, str]] = []
        self.colliding_class_names: set[str] = _colliding_short_names(project)
        self.emitted_function_bases: set[str] = set()
        self._current_function: ast.FunctionDef | ast.AsyncFunctionDef | None = None
        self.list_sink: str | None = None
        self._body_scan: _BodyScanState = _BodyScanState()
        self.wanted_items: dict[int, tuple[str, ...]] = {}
        self.list_elements: dict[str, str] = {}
        self.preview_locals: dict[str, str] = {}
        self.generator_elements: dict[str, str] = {}
        for local in project.values():
            self.generator_elements.update(local.generators)
        self.generator_names: dict[str, str] = {}
        self.context_names: dict[str, str] = {}
        self.context_elements: dict[str, str] = {}
        self.generator_internal: str | None = None
        self.generator_element: str | None = None
        self.suspend_internal: str | None = None
        self.generator_fields: dict[int, tuple[str, str]] | None = None
        self.generator_spill_marks: list[int] = []
        self.generator_exhausted: str | None = None
        self.resume_labels: list[str] = []
        self.yield_cursor: int = 0
        self.temp_serial: int = 0
        self.for_serial: int = 0
        self._init_regions()
        self._keyword_call: ast.Call | None = None
        self._keyword_failures: list[str] = []
        self.super_bridges: dict[tuple[str, tuple[str, ...], str, str], str] = {}
        self._init_async_state(project)

    @property
    def mutable_lists(self) -> set[str]:
        return self._body_scan.mutable_lists

    @mutable_lists.setter
    def mutable_lists(self, value: set[str]) -> None:
        self._body_scan.mutable_lists = value

    @property
    def local_hints(self) -> dict[str, str]:
        return self._body_scan.local_hints

    @local_hints.setter
    def local_hints(self, value: dict[str, str]) -> None:
        self._body_scan.local_hints = value

    def _init_async_state(self, project: dict[str, LocalType]) -> None:
        raise NotImplementedError(project)

    def _init_imports(self) -> None:
        self.imports: dict[str, str] = {}
        self.dotted_modules: dict[str, str] = {}
        self.imported_functions: dict[str, tuple[str, str]] = {}
        self.imported_constants: dict[str, tuple[str, str, str]] = {}
        self.math_force_double: set[str] = set()
        self._pending_super_init: ast.Call | None = None

    def error(self, node: ast.AST, message: str) -> JasminCompilerError:
        line = getattr(node, "lineno", "?")
        return JasminCompilerError(f"{self.source}:{line}: {message}")

    def _names_imported(self, node: ast.expr, internal: str) -> bool:
        if isinstance(node, ast.Name):
            return self.imports.get(node.id) == internal
        return (
            isinstance(node, ast.Attribute)
            and isinstance(node.value, ast.Name)
            and self.imports.get(node.value.id) == internal.rsplit("/", 1)[0]
            and node.attr == internal.rsplit("/", 1)[-1]
        )

    def _init_target(self, target: Target) -> None:
        self.min_api: int | None = target.min_api
        self.checked_int: bool = target.checked_int
        self.masked: dict[int, ast.expr] = {}

    def _init_regions(self) -> None:
        self.loops: list[tuple[str, str]] = []
        self.handlers: list[str] = []
        self.regions: list[_Region] = []
        self._born_inits: list[str] = []
        self._born_slots: set[int] = set()
        self._stmt_depth: int = 0

    @contextmanager
    def _nested_scope(self) -> Generator[None, None, None]:
        self._stmt_depth += 1
        try:
            yield
        finally:
            self._stmt_depth -= 1

    def _leaving(self, depth: int) -> AbstractContextManager[None]:
        raise NotImplementedError(depth)

    def _keep(self, name: str, descriptor: str, node: ast.AST) -> None:
        target = ast.Name(id=name, ctx=ast.Store())
        ast.copy_location(target, node)
        self._store(target, descriptor)

    def _cursor_name(self, role: str) -> str:
        self.for_serial += 1
        return f"py2apk_for_{role}_{self.for_serial}"

    def _is_generator_type(self, descriptor: str) -> bool:
        if not descriptor.startswith("L") or not descriptor.endswith(";"):
            return False
        owner = _internal_name(descriptor)
        return owner == "java/util/Iterator" or owner in self.generator_elements

    def _async_iterator_element(self, owner: str) -> str | None:
        raise NotImplementedError(owner)

    def _async_protocol(self, owner: str) -> tuple[str, str] | None:
        raise NotImplementedError(owner)

    def _async_related(self, actual: str, wanted: str) -> bool:
        _ = (actual, wanted)
        return False

    def _named_async_annotation(self, node: ast.Subscript) -> str | None:
        _ = node
        return None

    def _raw_async_annotation(self, node: ast.expr) -> bool:
        _ = node
        return False

    def _sequence_element(self, descriptor: str) -> str | None:
        listed = _list_element(descriptor)
        if listed is not None:
            return listed
        if not descriptor.startswith("["):
            return None
        if _tuple_items(descriptor) is not None:
            return _OBJECT
        items = _items_of(descriptor)
        return items[0] if items else descriptor[1:]

    def _load_item(self, element: str) -> None:
        """Replace an array and an index with the ``element`` there."""
        self._instruction(_ARRAY_LOAD.get(element, "aaload"))
        if _is_tuple(element):
            _ = self._restore_yield_type(element)

    def _store_item(self, element: str) -> None:
        """Store the ``element`` on the stack in the array below it."""
        if _is_tuple(element):
            self._box(element)
        self._instruction(_ARRAY_STORE.get(element, "aastore"))

    def _box(self, descriptor: str) -> None:
        if _is_tuple(descriptor):
            self._instruction(
                f"invokestatic py2apk/tuple_of({_OBJECT})Lpy2apk/Tuple;"
            )
            return
        if descriptor == "null" or descriptor.startswith(("L", "[")):
            return
        if _list_element(descriptor) is not None:
            return
        boxed = _BOX_METHODS.get(descriptor)
        if boxed is None:
            raise JasminCompilerError(f"cannot box type {descriptor}")
        owner, name = boxed
        signature = self._require_method(owner, name, (descriptor,), static=True)
        self._instruction(
            f"invokestatic {signature.owner or owner}/{name}{signature.descriptor}"
        )

    def _emit_cast(self, node: ast.Call) -> str:
        return self._cast_descriptor(node, emit=True)

    def _cast_descriptor(self, node: ast.Call, *, emit: bool = False) -> str:
        if len(node.args) != 2:
            raise self.error(node, "cast() accepts a type and a value")
        expected = self._annotation(node.args[0])
        actual = (
            self._expression_expected(node.args[1], expected)
            if emit
            else self._type_expected(node.args[1], expected)
        )
        if self._compatible(actual, expected):
            return expected
        if actual == _OBJECT:
            return self._from_object(expected) if emit else expected
        if not self._is_downcast(actual, expected):
            raise self.error(node.args[1], f"cast expects {expected}, got {actual}")
        if emit:
            self._instruction(f"checkcast {_internal_name(expected)}")
        return expected

    def _is_downcast(self, actual: str, wanted: str) -> bool:
        if not (actual.startswith("L") and wanted.startswith("L")):
            return False
        return self._related(_internal_name(wanted), _internal_name(actual), set())

    def _static_invoke(
        self, node: ast.Call, owner: str, name: str, types: tuple[str, ...]
    ) -> str:
        signature = self._require_method(owner, name, types, static=True, node=node)
        self._emit_arguments(node, signature.parameters)
        declaring = signature.owner or owner
        self._instruction(f"invokestatic {declaring}/{name}{signature.descriptor}")
        return signature.result

    def _require_method(
        self,
        owner: str,
        name: str,
        arguments: tuple[str, ...],
        *,
        static: bool,
        node: ast.AST | None = None,
    ) -> _MethodSignature:
        signature = self._find_method(owner, name, arguments, static=static)
        if signature is None:
            message = self._unknown_method(owner, name, arguments, static=static)
            if node is None:
                raise JasminCompilerError(message)
            raise self.error(node, message)
        return signature

    def _invoke(self, signature: _MethodSignature, name: str) -> None:
        declaring = signature.owner or _STRING_BUILDER
        instruction = f"{signature.opcode} {declaring}/{name}{signature.descriptor}"
        if signature.opcode == "invokeinterface":
            instruction += f" {len(signature.parameters) + 1}"
        self._instruction(instruction)

    def _constant(self, node: ast.Constant) -> str:
        value = node.value
        if value is None:
            self._instruction("aconst_null")
            return "null"
        if isinstance(value, bool):
            self._instruction("iconst_1" if value else "iconst_0")
            return "Z"
        if isinstance(value, int):
            if not _fits_long(value):
                raise self.error(node, "this int does not fit in 64 bits")
            if not _fits_int(value):
                self._instruction(f"ldc2_w {value}")
                return "J"
            self._emit_int(value)
            return "I"
        if isinstance(value, float):
            self._emit_float_const(value, "F")
            return "F"
        if isinstance(value, str):
            self._instruction(f"ldc {json.dumps(value)}")
            return _STRING
        if isinstance(value, bytes):
            return self._emit_bytes_literal(value)
        raise self.error(node, f"unsupported constant {value!r}")

    def _emit_bytes_literal(self, value: bytes) -> str:
        self._emit_int(len(value))
        self._instruction("newarray byte")
        for index, byte in enumerate(value):
            self._instruction("dup")
            self._emit_int(index)
            self._emit_int(byte)
            self._instruction("bastore")
        return "[B"

    def _emit_float_const(self, value: float, desc: str) -> None:
        """Emit a float or double constant, using static fields for non-finite values."""
        if desc == "D":
            if math.isnan(value):
                self._instruction("getstatic java/lang/Double/NaN D")
            elif math.isinf(value):
                field_name = "POSITIVE_INFINITY" if value > 0 else "NEGATIVE_INFINITY"
                self._instruction(f"getstatic java/lang/Double/{field_name} D")
            else:
                self._instruction(f"ldc2_w {_float_text(value)}")
            return
        if math.isnan(value):
            self._instruction("getstatic java/lang/Float/NaN F")
        elif math.isinf(value):
            field_name = "POSITIVE_INFINITY" if value > 0 else "NEGATIVE_INFINITY"
            self._instruction(f"getstatic java/lang/Float/{field_name} F")
        else:
            self._instruction(f"ldc {_float_text(value)}")

    def _emit_int(self, value: int) -> None:
        if -1 <= value <= 5:
            name = "m1" if value == -1 else str(value)
            self._instruction(f"iconst_{name}")
            return
        if -128 <= value <= 127:
            self._instruction(f"bipush {value}")
            return
        if -32768 <= value <= 32767:
            self._instruction(f"sipush {value}")
            return
        self._instruction(f"ldc {value}")

    def _load_local(self, name: str) -> None:
        slot, descriptor = self.locals[name]
        self._instruction(f"{self._load_opcode(descriptor)} {slot}")

    def _compatible(self, actual: str, wanted: str) -> bool:
        if actual == "lambda":
            return self._lambda_target(wanted)
        if _conflict(actual, wanted):
            return False
        element = _list_element(actual)
        if element is not None:
            array = _array_descriptor(element)
            if wanted == array:
                return not _conflict(array, wanted)
            held = _list_element(wanted)
            if held is not None:
                return held in {element, _OBJECT}
            actual = _ARRAY_LIST
        held = _list_element(wanted)
        if held is not None and actual == _array_descriptor(held):
            return True
        if actual == "null":
            return wanted not in _NUMBERS
        if actual == wanted:
            return True
        if wanted == "Ljava/lang/Object;" and actual.startswith(("L", "[")):
            return True
        if wanted in {
            "Ljava/util/Iterator;",
            "Ljava/lang/AutoCloseable;",
        } and self._is_generator_type(actual):
            return True
        if not (actual.startswith("L") and wanted.startswith("L")):
            return False
        return self._related(_internal_name(actual), _internal_name(wanted), set())

    def _is_throwable(self, descriptor: str) -> bool:
        if not descriptor.startswith("L") or not descriptor.endswith(";"):
            return False
        name = _internal_name(descriptor)
        seen: set[str] = set()
        while name and name not in seen:
            if name in {
                "java/lang/Throwable",
                "java/lang/Exception",
                "java/lang/Error",
                "java/lang/RuntimeException",
            }:
                return True
            seen.add(name)
            local = self.project.get(name)
            base = local.base if local is not None else None
            if name == self.class_internal:
                base = base or self.super_internal
            if base:
                name = base
                continue
            name = self.catalog.super_of(name) or ""
        return False

    def _exit_param_kind(self, descriptor: str) -> str | None:
        if descriptor == _OBJECT:
            return "object"
        if descriptor == "Ljava/lang/Class;":
            return "class"
        if descriptor == "Ljava/lang/Throwable;":
            return "throwable"
        return None

    def _validate_exit_params(
        self, method: _MethodSignature, name: str, node: ast.AST
    ) -> None:
        if method.vararg is not None and method.regular_count == 0:
            if self._exit_param_kind(method.vararg[1]) is None:
                raise self.error(
                    node,
                    f"{name} parameters must be object, type[BaseException] | None "
                    "(BaseException | None), or BaseException",
                )
            return
        if len(method.parameters) != 3:
            raise self.error(node, f"{name} must take three arguments")
        first = self._exit_param_kind(method.parameters[0])
        second = self._exit_param_kind(method.parameters[1])
        third = self._exit_param_kind(method.parameters[2])
        if (
            first is None
            or second not in {"object", "throwable"}
            or third not in {"object", "throwable"}
        ):
            raise self.error(
                node,
                f"{name} parameters must be object, type[BaseException] | None "
                "(BaseException | None), or BaseException",
            )

    def _emit_exit_arg0(
        self,
        descriptor: str,
        push: Callable[[], object],
        node: ast.AST,
    ) -> None:
        kind = self._exit_param_kind(descriptor)
        if kind == "throwable":
            _ = push()
            return
        if kind in {"object", "class"}:
            _ = push()
            self._instruction(
                "invokevirtual java/lang/Object/getClass()Ljava/lang/Class;"
            )
            return
        raise self.error(
            node,
            "exit parameters must be object, type[BaseException] | None "
            "(BaseException | None), or BaseException",
        )

    def _argument_compatible(self, actual: str, wanted: str) -> bool:
        if actual == _EXIT_ARG:
            return self._exit_param_kind(wanted) is not None
        if self._compatible(actual, wanted) or (actual, wanted) in _WIDEN:
            return True
        if _converts_box(actual, wanted):
            return True
        return wanted == "Ljava/lang/Object;" and _boxes(actual)

    def _unbox(self, actual: str) -> str:
        """Change an ``Integer`` on the stack to an ``int``. ``None`` raises."""
        kind = _unboxed(actual)
        if kind != actual:
            owner, name, descriptor = _UNBOX_METHODS[kind]
            self._instruction(f"invokevirtual {owner}/{name}{descriptor}")
        return kind

    def _name_none(self, actual: str) -> None:
        """Change a null ``int | None`` on the stack to the text ``None``."""
        if actual in _UNBOXED:
            self._replace_null('ldc "None"')

    def _none_text(self, node: ast.expr, kind: str) -> None:
        """Put the text ``None`` in place of a null ``node`` on the stack."""
        if kind.startswith("L") and not isinstance(node, ast.Constant | ast.JoinedStr):
            self._replace_null('ldc "None"')

    def _replace_null(self, push: str) -> None:
        """Run ``push`` in place of the value on the stack, if that is null."""
        known = self._label("known")
        self._instruction("dup")
        self._instruction(f"ifnonnull {known}")
        self._instruction("pop")
        self._instruction(push)
        self._instruction(f"{known}:", indented=False)

    def _number_type(self, node: ast.expr) -> str:
        """Return the type of ``node`` where the program needs its number."""
        return _unboxed(self._type_of(node))

    def _number(self, node: ast.expr) -> str:
        return self._unbox(self._expression(node))

    def _widen(self, actual: str, wanted: str) -> str:
        """Widen the number on the stack to ``wanted``. Return the new type.

        It also boxes an ``int`` for ``int | None``, and the reverse. A value
        that Java does not widen stays as it is.
        """
        if _converts_box(actual, wanted):
            number = self._widen(self._unbox(actual), _unboxed(wanted))
            if number != wanted:
                self._box(number)
            return wanted
        opcode = _WIDEN.get((actual, wanted))
        if opcode is None:
            return actual
        if opcode:
            self._instruction(opcode)
        return wanted

    def _expression_as(self, node: ast.expr, wanted: str) -> str:
        """Emit ``node`` for a place of type ``wanted``. Return the stack type.

        This is the one place that widens a number for its destination. The
        caller still checks the result, because other types do not change.
        """
        if isinstance(node, ast.IfExp) and (
            wanted in {"J", "F", "D", _OBJECT}
            or wanted in _UNBOXED
            or _items_of(wanted)
        ):
            return self._conditional(node, wanted)
        placed = self._literal_for(node, wanted)
        if placed is not None:
            return placed
        if isinstance(node, ast.BoolOp) and wanted == "Z":
            return self._condition_as_bool(node)
        if self._wide_number(node, wanted):
            return wanted
        actual = self._widen(self._expression_expected(node, wanted), wanted)
        if wanted == _OBJECT and _boxes(actual):
            self._box(actual)
            return wanted
        if actual == _OBJECT and wanted not in {_OBJECT, "V"}:
            return self._from_object(wanted)
        return self._fit_list(node, actual, wanted)

    def _wide_number(self, node: ast.expr, wanted: str) -> bool:
        """Emit a literal or int arithmetic with 64 bits, if ``wanted`` has them.

        ``2 ** n`` in a ``float`` place is a float power, because ``n`` can be
        negative.
        """
        if self._float_power(node, _unboxed(wanted)):
            _ = self._widen(_unboxed(wanted), wanted)
            return True
        literal = _wide_literal(node, wanted)
        if literal is None:
            if _unboxed(wanted) != "J" or not self._long_arithmetic(node):
                return False
            _ = self._widen("J", wanted)
            return True
        if wanted == "D":
            self._emit_float_const(float(literal), "D")
        else:
            self._instruction(f"ldc2_w {literal}")
        return True

    def _fit_list(self, node: ast.AST, actual: str, wanted: str) -> str:
        """Change the list on the stack between ``ArrayList`` and an array."""
        element = _list_element(actual)
        if element is not None and wanted == _array_descriptor(element):
            self._emit_to_array(element)
            return wanted
        grown = _list_element(wanted)
        if grown is not None and actual == _array_descriptor(grown):
            self._emit_grown(grown, node)
            return wanted
        return actual

    def _expression_expected(self, node: ast.expr, wanted: str) -> str:
        _ = wanted
        return self._expression(node)

    def _type_expected(self, node: ast.expr, wanted: str) -> str:
        _ = wanted
        return self._type_of(node)

    def _argument_type(self, node: ast.expr) -> str:
        return self._type_of(node)

    def _declare_named(self, node: ast.AST) -> None:
        """Declare the locals that ``:=`` stores in ``node``. Does not emit.

        Use it when the type of some other code is read before ``node``. A
        lambda and a comprehension have their own names.
        """
        if isinstance(
            node,
            ast.Lambda | ast.ListComp | ast.SetComp | ast.DictComp | ast.GeneratorExp,
        ):
            return
        if isinstance(node, ast.NamedExpr):
            _ = self._type_of(node)
            return
        for child in ast.iter_child_nodes(node):
            self._declare_named(child)

    def _record_promise_store(
        self,
        target: ast.expr,
        value: ast.expr,
        descriptor: str,
        annotation: ast.expr | None,
    ) -> None:
        _ = (target, value, descriptor, annotation)

    def _record_async_store(
        self,
        target: ast.expr,
        value: ast.expr,
        descriptor: str,
        annotation: ast.expr | None,
    ) -> None:
        _ = (target, value, descriptor, annotation)

    def _note_parameter_annotations(self, arguments: list[ast.arg]) -> None:
        _ = arguments

    def _set_mapped_element(
        self,
        mapping: dict[str, str],
        target: ast.Name,
        element: str,
        label: str,
    ) -> None:
        previous = mapping.get(target.id)
        if previous not in {None, element}:
            raise self.error(
                target,
                f"cannot change {label} {target.id!r} from {previous} to {element}",
            )
        mapping[target.id] = element

    def _lambda_target(self, wanted: str) -> bool:
        return self._is_interface_type(wanted) or _is_function_type(wanted)

    def _related(self, actual: str, wanted: str, seen: set[str]) -> bool:
        if actual == wanted or actual in seen:
            return actual == wanted
        if self._async_related(actual, wanted):
            return True
        seen.add(actual)
        local = self.project.get(actual)
        base = local.base if local is not None else None
        if actual == self.class_internal:
            base = base or self.super_internal
        if base and self._related(base, wanted, seen):
            return True
        super_name = self.catalog.super_of(actual)
        if super_name and self._related(super_name, wanted, seen):
            return True
        return any(
            self._related(name, wanted, seen)
            for name in self.catalog.interfaces_of(actual)
        )

    def _annotation(self, node: ast.expr) -> str:
        if isinstance(node, ast.Constant) and node.value is None:
            return "V"
        if isinstance(node, ast.Constant) and isinstance(node.value, str):
            return self._text_annotation(node, node.value)
        if self._raw_async_annotation(node):
            raise self.error(
                node, "AsyncIterator and AsyncIterable require a type argument"
            )
        if isinstance(node, ast.Name) and node.id in _BUILTIN_TYPES:
            return _BUILTIN_TYPES[node.id]
        optional = _optional_member(node)
        if optional is not None:
            try:
                return _optional_descriptor(self._annotation(optional))
            except JasminCompilerError as exc:
                raise self.error(node, str(exc)) from exc
        imported = isinstance(node, ast.Name) and node.id in self.imports
        container = None if imported else _container_type(node, self._annotation)
        if container is not None:
            return container
        named = self._named_subscript_annotation(node)
        if named is not None:
            return named
        return _descriptor(self._resolve_type_name(node))

    def _text_annotation(self, node: ast.expr, text: str) -> str:
        try:
            parsed = ast.parse(text, mode="eval").body
        except SyntaxError as exc:
            raise self.error(node, f"invalid string annotation {text!r}") from exc
        _copy_node_location(parsed, node)
        return self._annotation(parsed)

    def _named_subscript_annotation(self, node: ast.expr) -> str | None:
        if not isinstance(node, ast.Subscript):
            return None
        if (
            isinstance(node.value, ast.Name)
            and node.value.id == "type"
            and node.value.id not in self.imports
        ):
            if isinstance(node.slice, ast.Tuple):
                raise self.error(node, "type accepts one type argument")
            _ = self._annotation(node.slice)
            return _descriptor("java/lang/Class")
        if _is_asyncio_queue_ref(node.value, self.imports):
            if isinstance(node.slice, ast.Tuple):
                raise self.error(node, "Queue accepts one type argument")
            _ = self._annotation(node.slice)
            return _descriptor(_ASYNCIO_QUEUE)
        special = self._named_async_annotation(node)
        if special is not None:
            return special
        if not isinstance(node.value, ast.Name):
            return None
        iterator = self.imports.get(node.value.id) == _JAVA_ITERATOR
        yielded = _yielded_type(node) if iterator else None
        if yielded is not None:
            return _Typed(_descriptor(_JAVA_ITERATOR), (self._annotation(yielded),))
        return self._callable_annotation(node)

    def _callable_annotation(self, node: ast.expr) -> str | None:
        try:
            parts = _callable_parts(node, self.imports)
        except JasminCompilerError as exc:
            raise self.error(node, str(exc)) from exc
        if parts is None:
            return None
        parameters, result = parts
        decoded = (
            ("...",)
            if parameters is None
            else tuple(self._annotation(item) for item in parameters)
        )
        return _function_type(decoded, self._annotation(result))

    def _java_class(self, internal: str) -> bool:
        if self.catalog.super_of(internal) is not None or self.catalog.is_interface(
            internal
        ):
            return True
        return bool(self.catalog.methods_of(internal))

    def _reexported_type(self, owner: str, name: str) -> str | None:
        seen: set[tuple[str, str]] = set()
        current_owner, current_name = owner, name
        while (current_owner, current_name) not in seen:
            seen.add((current_owner, current_name))
            local = self.project.get(current_owner)
            if local is None:
                return None
            target = local.reexports.get(current_name)
            if target is None:
                return None
            if (
                target in self.project
                or target in BUILTIN_CLASSES.values()
                or self._java_class(target)
            ):
                return target
            if "/" not in target:
                return None
            current_owner, current_name = target.rsplit("/", 1)
        return None

    def _is_project_module(self, internal: str) -> bool:
        if internal in self.project:
            return True
        prefix = f"{internal}/"
        return any(name.startswith(prefix) for name in self.project)

    def _reject_newer_class(self, node: ast.AST, internal: str) -> None:
        """Fail when a platform class reference is newer than ``self.min_api``."""
        reject_newer_member(self, node, internal, API_CLASS_MEMBER)

    def _resolve_attribute_type(self, node: ast.Attribute) -> str:
        module = self.dotted_modules.get(ast.unparse(node))
        if module is not None:
            return module
        parent = self._resolve_type_name_raw(node.value)
        candidate = f"{parent}/{node.attr}"
        if candidate in self.project:
            return candidate
        reexported = self._reexported_type(parent, node.attr)
        if reexported is not None:
            return reexported
        if self._is_project_module(candidate):
            return candidate
        if self._is_project_module(parent):
            raise self.error(node, f"unknown type {ast.unparse(node)!r}")
        return f"{parent}${node.attr}"

    def _resolve_type_name_raw(self, node: ast.expr) -> str:
        if isinstance(node, ast.Name):
            if node.id == self.class_name:
                return self.class_internal
            imported = self.imports.get(node.id)
            found = imported or BUILTIN_CLASSES.get(node.id)
            if found is not None:
                return found
            raise self.error(node, f"unknown type {node.id!r}")
        if isinstance(node, ast.Attribute):
            return self._resolve_attribute_type(node)
        raise self.error(node, f"expected a type name, got {type(node).__name__}")

    def _resolve_type_name(self, node: ast.expr) -> str:
        internal = self._resolve_type_name_raw(node)
        self._reject_newer_class(node, internal)
        return internal

    def _label(self, prefix: str) -> str:
        self.label_counter += 1
        return f"L_{prefix}_{self.label_counter}"

    def _instruction(self, text: str, *, indented: bool = True) -> None:
        self.instructions.append(f"    {text}" if indented else text)

    @staticmethod
    def _load_opcode(descriptor: str) -> str:
        if descriptor in {"I", "Z", "B"}:
            return "iload"
        if descriptor == "F":
            return "fload"
        if descriptor == "D":
            return "dload"
        if descriptor == "J":
            return "lload"
        return "aload"

    @staticmethod
    def _store_opcode(descriptor: str) -> str:
        if descriptor in {"I", "Z", "B"}:
            return "istore"
        if descriptor == "F":
            return "fstore"
        if descriptor == "D":
            return "dstore"
        if descriptor == "J":
            return "lstore"
        return "astore"

    def _emit_slice_step(self, bounds: ast.Slice | None, _node: ast.AST) -> None:
        step = None if bounds is None else bounds.step
        if step is None or _is_none(step):
            self._emit_int(1)
            return
        literal = _literal_int(step)
        if literal is not None:
            if literal == 0:
                raise self.error(step, "slice step cannot be zero")
            self._emit_int(literal)
            return
        if self._type_of(step) == "Ljava/lang/Integer;":
            is_null = self._label("stepnull")
            done = self._label("stepval")
            _ = self._expression(step)
            for op in (
                "dup",
                f"ifnull {is_null}",
                "invokevirtual java/lang/Integer/intValue()I",
                f"goto {done}",
            ):
                self._instruction(op)
            self._instruction(f"{is_null}:", indented=False)
            self._instruction("pop")
            self._emit_int(1)
            self._instruction(f"{done}:", indented=False)
        else:
            self._emit_int_expr(step)
        ok = self._label("stepok")
        self._instruction("dup")
        self._instruction(f"ifne {ok}")
        self._instruction("pop")
        self._instruction("new java/lang/IllegalArgumentException")
        self._instruction("dup")
        self._instruction("invokespecial java/lang/IllegalArgumentException/<init>()V")
        self._instruction("athrow")
        self._instruction(f"{ok}:", indented=False)

    def _emit_int_expr(self, node: ast.expr) -> None:
        literal = _literal_int(node)
        if literal is not None:
            self._emit_int(literal)
            return
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
            self._emit_int_expr(node.operand)
            self._instruction("ineg")
            return
        if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.UAdd):
            self._emit_int_expr(node.operand)
            return
        actual = self._number(node)
        if actual != "I":
            raise self.error(node, "slice bound must be int")

    def _reject_zero_step(
        self, bounds: ast.Slice | None, step: str, node: ast.AST
    ) -> None:
        _ = node
        step_expr = None if bounds is None else bounds.step
        if step_expr is None or _literal_int(step_expr) is not None:
            return
        bad = self._label("badstep")
        ok = self._label("stepok")
        self._load_local(step)
        self._instruction(f"ifne {ok}")
        self._instruction(f"{bad}:", indented=False)
        self._instruction("new java/lang/IllegalArgumentException")
        self._instruction("dup")
        self._instruction("invokespecial java/lang/IllegalArgumentException/<init>()V")
        self._instruction("athrow")
        self._instruction(f"{ok}:", indented=False)

    def _emit_slice_bound(
        self,
        bound: ast.expr | None,
        *,
        is_start: bool,
        length: str,
        step: str,
    ) -> None:
        name = "slice_start" if is_start else "slice_stop"
        self._load_local(length)
        if bound is None or _is_none(bound):
            self._emit_int(0)
            self._load_local(step)
            self._emit_int(0)
            self._instruction(f"invokestatic py2apk/{name}(IIII)I")
            return
        if self._type_of(bound) == "Ljava/lang/Integer;":
            is_null = self._label("slicenull")
            done = self._label("slicedone")
            _ = self._expression(bound)
            self._instruction("dup")
            self._instruction(f"ifnull {is_null}")
            self._instruction("invokevirtual java/lang/Integer/intValue()I")
            self._load_local(step)
            self._emit_int(1)
            self._instruction(f"goto {done}")
            self._instruction(f"{is_null}:", indented=False)
            self._instruction("pop")
            self._emit_int(0)
            self._load_local(step)
            self._emit_int(0)
            self._instruction(f"{done}:", indented=False)
            self._instruction(f"invokestatic py2apk/{name}(IIII)I")
            return
        self._emit_int_expr(bound)
        self._load_local(step)
        self._emit_int(1)
        self._instruction(f"invokestatic py2apk/{name}(IIII)I")

    def _emit_sequence_length(self, sequence: str, descriptor: str) -> None:
        self._load_local(sequence)
        if descriptor == _STRING:
            self._instruction("invokevirtual java/lang/String/length()I")
            return
        if descriptor.startswith("["):
            self._instruction("arraylength")
            return
        self._instruction(f"invokevirtual {_ARRAY_LIST_OWNER}/size()I")

    def _emit_element(
        self, sequence: str, descriptor: str, index: str, element: str
    ) -> None:
        self._load_local(sequence)
        self._load_local(index)
        if descriptor == _STRING:
            self._emit_character()
            return
        if descriptor == "[B" and element == "I":
            self._instruction("baload")
            self._emit_int(255)  # A Python byte is 0 to 255.
            self._instruction("iand")
            return
        if descriptor.startswith("["):
            self._load_item(element)
            return
        self._instruction(f"invokevirtual {_ARRAY_LIST_OWNER}/get(I)Ljava/lang/Object;")
        boxed = {
            "I": "java/lang/Integer",
            "Z": "java/lang/Boolean",
            "F": "java/lang/Float",
            "D": "java/lang/Double",
            "J": "java/lang/Long",
        }.get(element)
        if boxed is not None:
            self._instruction(f"checkcast {boxed}")
        _ = self._restore_yield_type(element)

    def _emit_character(self) -> None:
        """Replace a str and an index with the ``str`` of one character."""
        self._instruction("invokevirtual java/lang/String/charAt(I)C")
        self._instruction(f"invokestatic java/lang/String/valueOf(C){_STRING}")

    def _bind_slice_locals(
        self, origin: ast.AST, descriptor: str, bounds: ast.expr
    ) -> tuple[str, str, str, str, str]:
        """Keep the sequence, then length, step, start, and stop."""
        sequence = self._cursor_name("seq")
        length = self._cursor_name("len")
        step = self._cursor_name("step")
        start = self._cursor_name("start")
        stop = self._cursor_name("stop")
        self._keep(sequence, descriptor, origin)
        self._emit_sequence_length(sequence, descriptor)
        self._keep(length, "I", origin)
        if not isinstance(bounds, ast.Slice):
            bounds_arr = self._cursor_name("sidx")
            _ = self._expression(bounds)
            self._load_local(length)
            self._instruction("invokevirtual py2apk/Slice/indices(I)[I")
            self._keep(bounds_arr, "[I", origin)
            for idx, target in enumerate((start, stop, step)):
                self._load_local(bounds_arr)
                self._emit_int(idx)
                self._instruction("iaload")
                self._keep(target, "I", origin)
            return sequence, length, step, start, stop
        self._emit_slice_step(bounds, origin)
        self._keep(step, "I", origin)
        self._reject_zero_step(bounds, step, origin)
        self._emit_slice_bound(bounds.lower, is_start=True, length=length, step=step)
        self._keep(start, "I", origin)
        self._emit_slice_bound(bounds.upper, is_start=False, length=length, step=step)
        self._keep(stop, "I", origin)
        return sequence, length, step, start, stop

    # Mixins override these cross-family entry points.
    def _bind_parameters(
        self,
        node: ast.FunctionDef | ast.AsyncFunctionDef,
        signature: _MethodSignature,
        *,
        static: bool,
    ) -> None:
        raise NotImplementedError((node, signature, static))

    def _classify_lists(
        self,
        node: ast.FunctionDef | ast.AsyncFunctionDef,
        statements: list[ast.stmt] | None = None,
    ) -> None:
        raise NotImplementedError((node, statements))

    def _compile_context_method(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> None:
        raise NotImplementedError(node)

    def _compile_generator_method(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> None:
        raise NotImplementedError(node)

    def _compile_async_method(self, node: ast.AsyncFunctionDef) -> None:
        raise NotImplementedError(node)

    def _compile_async_generator_method(self, node: ast.AsyncFunctionDef) -> None:
        raise NotImplementedError(node)

    def _is_async_def(self, owner: str, name: str) -> bool:
        raise NotImplementedError((owner, name))

    def _promises_for_owner(self, owner: str, name: str) -> str | None:
        raise NotImplementedError((owner, name))

    def _named_call_owner(self, func: ast.Name) -> tuple[str, str] | None:
        raise NotImplementedError(func)

    def _emit_async_override_enter(
        self, node: ast.FunctionDef, signature: Any
    ) -> None:
        raise NotImplementedError((node, signature))

    def _is_plain_async(self, owner: str, name: str) -> bool:
        raise NotImplementedError((owner, name))

    def _async_task_suspend_run(
        self, task_internal: str, current: Sequence[str] = ("    aload_0",)
    ) -> list[str]:
        raise NotImplementedError((task_internal, current))

    def _state_dispatch_lines(
        self, internal: str, start_label: str, done_label: str
    ) -> list[str]:
        """Return the jump to the resume label of ``$state``, which becomes -1."""
        lines = [
            "    aload_0",
            f"    getfield {internal}/$state I",
            "    aload_0",
            "    iconst_m1",
            f"    putfield {internal}/$state I",
            "    lookupswitch",
            f"    0 : {start_label}",
        ]
        for index, label in enumerate(self.resume_labels, start=1):
            lines.append(f"    {index} : {label}")
        lines.append(f"    default : {done_label}")
        lines.append(f"{start_label}:")
        return lines

    def _emit_direct_async_call(
        self, node: ast.Call, element: str
    ) -> Literal["promise", "result"] | None:
        """Call an ``async def`` on this stack. Return what is on the stack now.

        ``None`` means that no code was written.
        """
        raise NotImplementedError((node, element))

    def _emit_suspend_return(self, node: ast.Return) -> None:
        raise NotImplementedError(node)

    def _emit_suspend_on_stack_promise(self) -> None:
        raise NotImplementedError

    def _spill_generator_fields(self) -> list[str]:
        raise NotImplementedError

    def _reload_generator_fields(self) -> list[str]:
        raise NotImplementedError

    def _can_suspend(self) -> bool:
        return self.suspend_internal is not None or (
            self.generator_internal is not None and self.in_async
        )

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
        raise NotImplementedError("compile_generator_body")

    def _emit_anext_call(self, node: ast.Call) -> str:
        raise NotImplementedError(node)

    def _type_anext_call(self, node: ast.Call) -> str:
        raise NotImplementedError(node)

    def _reject_bad_yields(self, node: ast.AST) -> None:
        raise NotImplementedError(node)

    def _condition_jump_false(self, node: ast.expr, label: str) -> None:
        raise NotImplementedError((node, label))

    def _emit_arguments(self, node: ast.Call, expected: tuple[str, ...]) -> None:
        raise NotImplementedError((node, expected))

    def _emit_char_string(self) -> None:
        raise NotImplementedError

    def _emit_len(self, node: ast.AST, descriptor: str) -> None:
        raise NotImplementedError((node, descriptor))

    def _slice_delete(self, target: ast.Subscript, bounds: ast.Slice) -> None:
        raise NotImplementedError((target, bounds))

    def _load_static_field(self, owner: str, name: str, descriptor: str) -> str:
        raise NotImplementedError((owner, name, descriptor))

    def _constant_owner(self, node: ast.Attribute) -> tuple[str, str] | None:
        raise NotImplementedError(node)

    def _emit_runtime_slice_args(self, slice_expr: ast.expr) -> None:
        raise NotImplementedError(slice_expr)

    def _property_deleter(
        self, target: ast.Attribute
    ) -> _MethodSignature | None:
        raise NotImplementedError(target)

    def _emit_listener(self, node: ast.expr, expected: str) -> None:
        raise NotImplementedError((node, expected))

    def _emit_function_lambda(self, node: ast.Lambda, expected: str) -> str:
        raise NotImplementedError((node, expected))

    def _infer_lambda_result(
        self, node: ast.Lambda, param_types: tuple[str, ...]
    ) -> str:
        raise NotImplementedError((node, param_types))

    def _emit_function_ref(self, node: ast.Name) -> str:
        raise NotImplementedError(node)

    def _function_ref_binding(
        self, name: str, node: ast.AST
    ) -> tuple[str, str, _MethodSignature] | None:
        raise NotImplementedError((name, node))

    def _emit_range(self, node: ast.Call) -> str:
        raise NotImplementedError(node)

    def _emit_to_array(self, element: str) -> None:
        raise NotImplementedError(element)

    def _emit_yield(self, node: ast.Yield) -> None:
        raise NotImplementedError(node)

    def _emit_default(self, descriptor: str) -> None:
        raise NotImplementedError(descriptor)

    def _argument_types(self, node: ast.Call) -> tuple[str, ...]:
        raise NotImplementedError(node)

    def _find_method(
        self,
        owner: str,
        name: str,
        arguments: tuple[str, ...],
        *,
        static: bool,
        call: ast.Call | None = None,
    ) -> _MethodSignature | None:
        raise NotImplementedError((owner, name, arguments, static, call))

    def _validate_implicit_super_init(self, node: ast.AST) -> None:
        raise NotImplementedError(node)

    def _generator_method(
        self,
        owner: str,
        name: str,
        arguments: tuple[str, ...],
        static: bool,
    ) -> _MethodSignature | None:
        raise NotImplementedError((owner, name, arguments, static))

    def _conditional(self, node: ast.IfExp, wanted: str | None = None) -> str:
        raise NotImplementedError((node, wanted))

    def _unknown_method(
        self, owner: str, name: str, arguments: tuple[str, ...], *, static: bool
    ) -> str:
        raise NotImplementedError((owner, name, arguments, static))

    def _method_reference_lambda(
        self, node: ast.Attribute, parameters: tuple[str, ...], result: str
    ) -> ast.Lambda:
        raise NotImplementedError((node, parameters, result))

    def _each_index(
        self, sequence: str, descriptor: str, step: Callable[[str], None]
    ) -> None:
        """Run ``step`` with the name of the index, for each item."""
        self._emit_sequence_length(sequence, descriptor)
        length = self._hold_temp("I")
        self._emit_int(0)
        index = self._hold_temp("I")
        test = self._label("seq")
        end = self._label("seqend")
        self._instruction(f"{test}:", indented=False)
        self._load_local(index)
        self._load_local(length)
        self._instruction(f"if_icmpge {end}")
        step(index)
        self._load_local(index)
        self._emit_int(1)
        self._instruction("iadd")
        self._keep(index, "I", ast.Pass())
        self._instruction(f"goto {test}")
        self._instruction(f"{end}:", indented=False)

    def _literal_for(self, node: ast.expr, wanted: str) -> str | None:
        raise NotImplementedError((node, wanted))

    def _from_object(self, wanted: str) -> str:
        raise NotImplementedError(wanted)

    def _emit_grown(self, element: str, node: ast.AST) -> None:
        raise NotImplementedError((element, node))

    def _emit_as(self, node: ast.expr, wanted: str) -> None:
        raise NotImplementedError((node, wanted))

    def _emit_tuple(self, node: ast.Tuple, items: tuple[str, ...]) -> str:
        raise NotImplementedError((node, items))

    def _restore(self, descriptor: str) -> None:
        raise NotImplementedError(descriptor)

    def _item_of(self, receiver: str) -> str:
        raise NotImplementedError(receiver)

    def _emit_find_key(self, actual: str) -> None:
        raise NotImplementedError(actual)

    def _emit_align(self, container: str) -> None:
        raise NotImplementedError(container)

    def _special_item(self, node: ast.Subscript) -> str | None:
        raise NotImplementedError(node)

    def _special_item_type(self, node: ast.Subscript) -> str | None:
        raise NotImplementedError(node)

    def _dict_store(self, target: ast.Subscript, value: ast.expr) -> bool:
        raise NotImplementedError((target, value))

    def _typed_call(self, node: ast.Call) -> ast.Call:
        raise NotImplementedError(node)

    def _container_call(self, node: ast.Call, *, emit: bool) -> str | None:
        raise NotImplementedError((node, emit))

    def _container_binop(
        self, node: ast.BinOp, left: str, right: str, *, emit: bool
    ) -> str | None:
        raise NotImplementedError((node, left, right, emit))

    def _note_iterator(self, descriptor: str) -> None:
        raise NotImplementedError(descriptor)

    def _comprehension_type(
        self, kind: type[ast.expr], items: tuple[str, ...]
    ) -> str:
        raise NotImplementedError((kind, items))

    def _iterable_item(self, descriptor: str) -> str | None:
        raise NotImplementedError(descriptor)

    def _for_iterable(self, node: ast.For, descriptor: str, element: str) -> None:
        raise NotImplementedError((node, descriptor, element))

    def _emit_tuple_item(self, descriptor: str, position: int) -> str:
        raise NotImplementedError((descriptor, position))

    def _store_for_target(
        self, node: ast.AST, target: ast.expr, element: str
    ) -> None:
        raise NotImplementedError((node, target, element))

    def _python_builtin(self, node: ast.Call, *, emit: bool) -> str | None:
        raise NotImplementedError((node, emit))

    def _order_method(self, owner: str, name: str) -> _MethodSignature | None:
        raise NotImplementedError((owner, name))

    def _has_order_method(self, descriptor: str) -> bool:
        raise NotImplementedError(descriptor)

    def _view_text(self, descriptor: str) -> bool:
        raise NotImplementedError(descriptor)

    def _freeze(self) -> None:
        raise NotImplementedError

    def _side_item(self, node: ast.expr) -> str:
        raise NotImplementedError(node)

    def _emit_collection(
        self, node: ast.expr, receiver: str, *, any_type: bool = False
    ) -> None:
        raise NotImplementedError((node, receiver, any_type))

    def _needs_text(self, descriptor: str) -> bool:
        raise NotImplementedError(descriptor)

    def _narrowed(
        self, test: ast.expr, users: list[ast.AST], *, emit: bool
    ) -> AbstractContextManager[None]:
        raise NotImplementedError((test, users, emit))

    def _hint_locals(
        self,
        node: ast.FunctionDef | ast.AsyncFunctionDef,
        statements: list[ast.stmt] | None = None,
    ) -> None:
        raise NotImplementedError((node, statements))

    def _inner_scope(self) -> AbstractContextManager[None]:
        raise NotImplementedError

    def _declare(self, name: ast.Name, descriptor: str) -> None:
        raise NotImplementedError((name, descriptor))

    def _iterated_type(self, node: ast.expr) -> str:
        raise NotImplementedError(node)

    def _preview_target(self, target: ast.expr, iterable: ast.expr) -> None:
        raise NotImplementedError((target, iterable))

    def _condition_type(self, node: ast.expr) -> str:
        raise NotImplementedError(node)

    def _literal_str(self, node: ast.expr) -> str | None:
        raise NotImplementedError(node)

    def _is_super_call(self, node: ast.expr) -> bool:
        raise NotImplementedError(node)

    def _hold_temp(self, descriptor: str) -> str:
        raise NotImplementedError(descriptor)

    def _hold_value(self, node: ast.expr) -> ast.Name:
        raise NotImplementedError(node)

    def _named_temp(self, descriptor: str, node: ast.AST) -> ast.Name:
        raise NotImplementedError((descriptor, node))

    def _instance_field(
        self, owner: str, name: str, node: ast.AST | None = None
    ) -> str | None:
        raise NotImplementedError((owner, name, node))

    def _class_constant(self, owner: str, name: str) -> tuple[str, str] | None:
        raise NotImplementedError((owner, name))

    def _value_field(self, node: ast.Attribute) -> tuple[str, str] | None:
        raise NotImplementedError(node)

    def _field_place(self, target: ast.Attribute) -> tuple[str, str]:
        raise NotImplementedError(target)

    def _store_attribute(self, target: ast.Attribute, descriptor: str) -> None:
        raise NotImplementedError((target, descriptor))

    def _load_self(self) -> None:
        raise NotImplementedError

    def _owner_of(self, descriptor: str) -> str:
        raise NotImplementedError(descriptor)

    def _wrap_index(self, index: ast.expr, sequence: str) -> None:
        raise NotImplementedError((index, sequence))

    def _unpack_sequence(
        self, targets: list[ast.expr], value: ast.expr, node: ast.AST
    ) -> None:
        raise NotImplementedError((targets, value, node))

    def _unpack_item(self, target: ast.expr, item: ast.expr) -> None:
        raise NotImplementedError((target, item))

    def _unpack_assign(self, target: ast.Tuple | ast.List, value: ast.expr) -> None:
        raise NotImplementedError((target, value))

    def _dunder_call(
        self, value: ast.expr, name: str, arguments: list[ast.expr]
    ) -> ast.Call | None:
        raise NotImplementedError((value, name, arguments))

    def _spread(self, node: ast.Call, *, emit: bool) -> ast.Call:
        raise NotImplementedError((node, emit))

    def _statements(self, statements: list[ast.stmt]) -> None:
        raise NotImplementedError(statements)

    def _assign(self, target: ast.expr, value: ast.expr) -> None:
        raise NotImplementedError((target, value))

    def _held_number(self, target: ast.expr) -> str | None:
        raise NotImplementedError(target)

    def _emit_blank_array(self, element: str) -> None:
        raise NotImplementedError(element)

    def _each_value(
        self, node: ast.AST, source: ast.expr, body: Callable[[ast.expr], list[ast.stmt]]
    ) -> None:
        raise NotImplementedError((node, source, body))

    def _is_map(self, descriptor: str) -> bool:
        raise NotImplementedError(descriptor)

    def _is_shadowed(self, name: str) -> bool:
        raise NotImplementedError(name)

    def _enumerate_call(self, node: ast.expr) -> ast.Call | None:
        raise NotImplementedError(node)

    def _iterated_call(self, value: ast.expr) -> ast.expr:
        raise NotImplementedError(value)

    def _iterated_arguments(self, node: ast.Call) -> ast.Call:
        raise NotImplementedError(node)

    def _chained_assign(self, targets: list[ast.expr], value: ast.expr) -> None:
        raise NotImplementedError((targets, value))

    def _common_type(self, node: ast.AST, left: str, right: str) -> str:
        raise NotImplementedError((node, left, right))

    def _fit_conditional(self, node: ast.expr, result: str) -> None:
        raise NotImplementedError((node, result))

    def _float_power(self, node: ast.expr, wanted: str) -> bool:
        raise NotImplementedError((node, wanted))

    def _long_arithmetic(self, node: ast.expr) -> bool:
        raise NotImplementedError(node)

    def _condition_as_bool(self, node: ast.expr) -> str:
        raise NotImplementedError(node)

    def _check_contains(self, node: ast.AST, left: str, right: str) -> None:
        raise NotImplementedError((node, left, right))

    def _emit_contains(self, node: ast.AST, left: ast.expr, right: ast.expr) -> None:
        raise NotImplementedError((node, left, right))

    def _enumerate_targets(
        self, target: ast.expr, call: ast.Call
    ) -> tuple[ast.Name, ast.expr]:
        raise NotImplementedError((target, call))

    def _interface_bases(self, internal: str) -> set[str]:
        raise NotImplementedError(internal)

    def _is_interface_type(self, descriptor: str) -> bool:
        raise NotImplementedError(descriptor)

    def _is_method_reference(self, node: ast.expr) -> bool:
        raise NotImplementedError(node)

    def _is_type_reference(self, node: ast.expr) -> bool:
        raise NotImplementedError(node)

    def _len_accepted(self, descriptor: str) -> bool:
        raise NotImplementedError(descriptor)

    def _preview_type(self, node: ast.expr) -> str | None:
        raise NotImplementedError(node)

    def _protocol(self, owner: str, name: str, node: ast.AST) -> _MethodSignature:
        raise NotImplementedError((owner, name, node))

    def _restore_yield_type(self, element: str) -> str:
        raise NotImplementedError(element)

    def _signature_for_call(
        self, node: ast.Call, arguments: tuple[str, ...]
    ) -> _MethodSignature | None:
        raise NotImplementedError((node, arguments))

    def _store(self, target: ast.expr, descriptor: str) -> None:
        raise NotImplementedError((target, descriptor))

    def _for_target_names(self, target: ast.expr) -> list[ast.Name]:
        raise NotImplementedError(target)

    def _store_for_unpack(
        self, names: list[ast.Name], element: str, node: ast.AST
    ) -> None:
        raise NotImplementedError((names, element, node))

    def _emit_for_caught(
        self,
        node: ast.For | ast.AsyncFor,
        names: list[ast.Name],
        element: str,
        iterator: str,
        next_lines: tuple[str, ...],
        catch_type: str,
        *,
        auto_close: bool = False,
        emit_next: Callable[[], None] | None = None,
    ) -> None:
        raise NotImplementedError(
            (node, names, element, iterator, next_lines, catch_type, auto_close, emit_next)
        )

    def _subscript_store(self, target: ast.Subscript, value: ast.expr) -> None:
        raise NotImplementedError((target, value))

    def _yielded_result(self, owner: str, method_name: str, result: str) -> str:
        raise NotImplementedError((owner, method_name, result))

    def _dispatch_higher_order(self, node: ast.Call, *, emit: bool) -> str | None:
        raise NotImplementedError((node, emit))

    def _infer_lambda_result(
        self, node: ast.Lambda, param_types: tuple[str, ...]
    ) -> str:
        raise NotImplementedError((node, param_types))

    def _emit_list_unit(
        self,
        sequence: str,
        descriptor: str,
        element: str,
        result: str,
        add: _MethodSignature,
        source: str,
        _dest: str,
    ) -> None:
        raise NotImplementedError(
            (sequence, descriptor, element, result, add, source, _dest)
        )

    def _emit_comparator(
        self,
        node: ast.AST,
        element: str,
        key_local: str | None,
        key_descriptor: str | None,
        key_result: str | None,
        reverse_local: str | None,
    ) -> None:
        raise NotImplementedError(
            (node, element, key_local, key_descriptor, key_result, reverse_local)
        )


class _CompilerBase(_CompilerCore):
    """Shared compiler base exposed to the family mixins."""
