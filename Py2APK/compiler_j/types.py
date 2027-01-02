"""Compiler errors, JVM descriptors, and pure helpers."""

from __future__ import annotations

import ast
import math
from collections.abc import Mapping
from dataclasses import dataclass, field
from pathlib import Path
from typing import cast

from Py2APK.compiler_j.call_forms import (
    fold_constant_expr,
    parameter_default_pairs,
)
from Py2APK.compiler_j.generic import (
    _HASH_SET,
    _LINKED_HASH_MAP,
    _array_of,
    _container_type,
    _is_empty_container,
    _is_tuple,
    _items_of,
    _tuple_items,
    _Typed,
    is_constant_value,
)

__all__ = ("_HASH_SET", "_LINKED_HASH_MAP")

_SUPER_INIT_PLACEMENT = (
    "super().__init__() is only allowed as the first statement of __init__"
)


class JasminCompilerError(Exception):
    """Raised when source cannot be represented by the supported JVM subset."""

    source: Path | None = None

    def of(self, source: Path) -> JasminCompilerError:
        """Record the file that has the error."""
        self.source = source
        return self


@dataclass(frozen=True)
class _DefaultField:
    """A non-literal parameter default stored in a ``<clinit>`` static field."""

    owner: str
    field_name: str
    descriptor: str
    expr: ast.expr


def _default_field_name(owner_func: str, param_name: str) -> str:
    """Return the synthetic static field name for a non-literal default."""
    return f"$def${owner_func}${param_name}"


@dataclass(frozen=True)
class _MethodSignature:
    parameters: tuple[str, ...]
    result: str
    opcode: str = "invokevirtual"
    owner: str = ""
    parameter_names: tuple[str, ...] = ()
    parameter_defaults: dict[str, ast.Constant] = field(default_factory=dict)
    posonly_count: int = 0
    kwonly_count: int = 0
    vararg: tuple[str, str] | None = None
    kwarg: tuple[str, str] | None = None
    default_fields: dict[str, _DefaultField] = field(default_factory=dict)

    @property
    def descriptor(self) -> str:
        return f"({''.join(self.parameters)}){self.result}"

    @property
    def regular_count(self) -> int:
        return len(self.parameters) - int(self.vararg is not None) - int(
            self.kwarg is not None
        )

    @property
    def positional_count(self) -> int:
        return self.regular_count - self.kwonly_count

    @property
    def kwonly_names(self) -> tuple[str, ...]:
        return self.parameter_names[self.positional_count : self.regular_count]


@dataclass
class LocalType:
    internal: str
    base: str | None
    constructor: tuple[str, ...]
    methods: dict[str, _MethodSignature] = field(default_factory=dict)
    # Synthetic ``Class$gen$N`` internal name -> yielded JVM element type.
    generators: dict[str, str] = field(default_factory=dict)
    fields: dict[str, str] = field(default_factory=dict)
    static_fields: dict[str, str] = field(default_factory=dict)
    constructor_names: tuple[str, ...] = ()
    constructor_defaults: dict[str, ast.Constant] = field(default_factory=dict)
    constructor_posonly_count: int = 0
    constructor_kwonly_count: int = 0
    constructor_vararg: tuple[str, str] | None = None
    constructor_kwarg: tuple[str, str] | None = None
    constructor_default_fields: dict[str, _DefaultField] = field(
        default_factory=dict
    )
    is_dataclass: bool = False
    promises: dict[str, str] = field(default_factory=dict)
    async_defs: set[str] = field(default_factory=set)
    # Synthetic ``Class$agen$N`` internal name -> yielded JVM element type.
    async_generators: dict[str, str] = field(default_factory=dict)
    # Sync method name -> element type for AsyncIterator[T]/AsyncIterable[T].
    async_iter_returns: dict[str, str] = field(default_factory=dict)
    # Re-exported module attribute name -> target internal class name.
    reexports: dict[str, str] = field(default_factory=dict)
    # The names of the methods that ``@property`` marks.
    properties: set[str] = field(default_factory=set)
    # The names of the properties that ``@<name>.setter`` marks.
    setters: set[str] = field(default_factory=set)
    # The names of the properties that ``@<name>.deleter`` marks.
    deleters: set[str] = field(default_factory=set)
    # Fields that only an assignment shows. A base class can own one.
    inferred: set[str] = field(default_factory=set)


_STRING = "Ljava/lang/String;"

_DATACLASS_MODULE = "dataclasses"

_DATACLASS_DECORATOR = "dataclasses/dataclass"

ORDER_METHODS = ("__lt__", "__le__", "__gt__", "__ge__")
"""The order methods. The position of a name is its number in ``py2apk/Ordered``."""

_DATACLASS_FIELD_TYPES = frozenset({_STRING, "I", "J", "F", "D", "Z"})

_MODULE_CONSTANT_TYPES = frozenset({_STRING, "I", "J", "F", "D", "Z", "[B"})

_JSON_MODULE = "json"

_JSON_DUMPS = "json/dumps"

_JSON_OBJECT = "org/json/JSONObject"


_DATACLASS_OPTION_NAMES = frozenset(
    {"init", "repr", "eq", "order", "frozen", "slots"}
)


@dataclass(frozen=True)
class _DataclassOptions:
    init: bool = True
    repr: bool = True
    eq: bool = True
    order: bool = False
    frozen: bool = False
    slots: bool = False


def _parse_dataclass_options(decorator: ast.expr) -> _DataclassOptions:
    """Validate and parse keyword arguments on ``@dataclass(...)``."""
    if not isinstance(decorator, ast.Call):
        return _DataclassOptions()
    if decorator.args:
        raise _NodeError(decorator, "dataclass accepts only keyword arguments")
    values: dict[str, bool] = {}
    for keyword in decorator.keywords:
        arg = keyword.arg
        if arg is None or arg not in _DATACLASS_OPTION_NAMES:
            raise _NodeError(
                keyword, f"unsupported dataclass option {arg!r}"
            )
        if not (
            isinstance(keyword.value, ast.Constant)
            and isinstance(keyword.value.value, bool)
        ):
            raise _NodeError(
                keyword.value,
                f"dataclass option {arg!r} requires a boolean literal",
            )
        values[arg] = keyword.value.value
    options = _DataclassOptions(**values)
    if options.order and not options.eq:
        raise _NodeError(decorator, "eq must be True if order is True")
    return options


def _is_dataclass_target(target: ast.expr, imports: dict[str, str]) -> bool:
    if isinstance(target, ast.Name):
        return imports.get(target.id) == _DATACLASS_DECORATOR
    if isinstance(target, ast.Attribute) and isinstance(target.value, ast.Name):
        return (
            target.attr == "dataclass"
            and imports.get(target.value.id) == _DATACLASS_MODULE
        )
    return False


def _dataclass_options(
    node: ast.ClassDef, imports: dict[str, str]
) -> _DataclassOptions | None:
    if len(node.decorator_list) != 1:
        return None
    decorator = node.decorator_list[0]
    target = decorator.func if isinstance(decorator, ast.Call) else decorator
    if not _is_dataclass_target(target, imports):
        return None
    return _parse_dataclass_options(decorator)


def _match_numeric_literal(
    raw: object, descriptor: str, *, negate: bool
) -> ast.Constant | None:
    if isinstance(raw, bool):
        return None
    if descriptor in {"I", "J"} and isinstance(raw, int):
        return ast.Constant(-raw if negate else raw)
    if descriptor in {"F", "D"} and isinstance(raw, int | float):
        number = float(raw)
        return ast.Constant(-number if negate else number)
    return None


# Descriptors whose default must be a literal of one exact Python type.
_NAMED_DEFAULT_TYPES: dict[str, tuple[type, str]] = {
    "Z": (bool, "bool"),
    _STRING: (str, "str"),
}


class _NodeError(JasminCompilerError):
    """An error with the AST node of its line, for code that has no source path."""

    def __init__(self, node: ast.AST, reason: str) -> None:
        super().__init__(reason)
        self.node = node
        self.reason = reason

    def located(self, source: Path) -> JasminCompilerError:
        """Return the same error with the ``source:line`` prefix."""
        line = getattr(self.node, "lineno", "?")
        return JasminCompilerError(f"{source}:{line}: {self.reason}")


def _typed_literal(
    raw: object, descriptor: str, *, negate: bool
) -> tuple[ast.Constant | None, str]:
    if raw is None:
        return None, "None default parameter values are unsupported"
    if isinstance(raw, bytes):
        return None, "bytes default parameter values are unsupported"
    named = _NAMED_DEFAULT_TYPES.get(descriptor)
    if named is not None and not negate:
        expected, label = named
        if isinstance(raw, expected) and isinstance(raw, bool | str):
            return ast.Constant(raw), ""
        return None, f"default value for {label} parameter must be a {label} literal"
    if isinstance(raw, bool):
        return None, f"bool literal does not match parameter type {descriptor}"
    matched = _match_numeric_literal(raw, descriptor, negate=negate)
    if matched is None:
        return None, f"default literal does not match parameter type {descriptor}"
    return matched, ""


def _default_literal(
    value: ast.expr, descriptor: str
) -> tuple[ast.Constant | None, str | None]:
    """Return the literal default for ``descriptor``, or ``None`` and a reason.

    This is the one literal rule for parameter and dataclass field defaults.
    """
    if descriptor == "Ljava/lang/Object;" and isinstance(value, ast.Constant):
        return value, None
    if descriptor not in _DATACLASS_FIELD_TYPES:
        return None, f"unsupported default parameter type {descriptor}"
    literal = value
    negate = False
    if isinstance(value, ast.UnaryOp) and isinstance(value.op, ast.USub):
        literal = value.operand
        negate = True
    if (
        descriptor in {"F", "D"}
        and isinstance(literal, ast.Attribute)
        and literal.attr in {"inf", "nan"}
    ):
        raw = math.inf if literal.attr == "inf" else math.nan
        return ast.copy_location(ast.Constant(-raw if negate else raw), value), None
    if (
        descriptor in {"F", "D"}
        and isinstance(literal, ast.Name)
        and literal.id in {"inf", "nan"}
    ):
        raw = math.inf if literal.id == "inf" else math.nan
        return ast.copy_location(ast.Constant(-raw if negate else raw), value), None
    if not isinstance(literal, ast.Constant):
        return None, "default parameter value must be a literal constant"
    matched, reason = _typed_literal(literal.value, descriptor, negate=negate)
    if matched is None:
        return None, reason
    return ast.copy_location(matched, value), None


def _dataclass_default_constant(
    value: ast.expr, descriptor: str
) -> ast.Constant | None:
    constant, _reason = _default_literal(value, descriptor)
    return constant


def _field_default(item: ast.AnnAssign, descriptor: str) -> ast.Constant | None:
    """Return the literal default of a dataclass field, or ``None``."""
    if item.value is None:
        return None
    if _is_empty_container(item.value) or (
        _items_of(descriptor) or descriptor.startswith("[")
    ):
        # Each call of the constructor makes a new container.
        ready = _is_empty_container(item.value) or is_constant_value(item.value)
        return cast("ast.Constant", item.value) if ready else None
    if _is_none(item.value) and _optional_member(item.annotation) is not None:
        return ast.copy_location(ast.Constant(None), item.value)
    return _dataclass_default_constant(item.value, _unboxed(descriptor))


def _dataclass_default_message(name: str) -> str:
    """Return the error text for a dataclass field default that is not valid."""
    return f"dataclass default for {name!r} must be a matching literal"


def _unwrap_annotation(annotation: ast.expr | None) -> ast.expr | None:
    if isinstance(annotation, ast.Constant) and isinstance(annotation.value, str):
        try:
            annotation = ast.parse(annotation.value, mode="eval").body
        except SyntaxError:
            return None
    optional = _optional_member(annotation)
    return optional if optional is not None else annotation


def _tuple_annotation_arity(annotation: ast.expr | None) -> int | None:
    """Return fixed tuple arity, ``-1`` for variadic/bare ``tuple``, or ``None``."""
    unwrapped = _unwrap_annotation(annotation)
    if isinstance(unwrapped, ast.Name) and unwrapped.id == "tuple":
        return -1
    if not isinstance(unwrapped, ast.Subscript) or not isinstance(
        unwrapped.value, ast.Name
    ):
        return None
    if unwrapped.value.id != "tuple":
        return None
    inner = (
        unwrapped.slice.elts
        if isinstance(unwrapped.slice, ast.Tuple)
        else [unwrapped.slice]
    )
    if (
        len(inner) == 2
        and isinstance(inner[1], ast.Constant)
        and inner[1].value is Ellipsis
    ):
        return -1
    return len(inner)


def _tuple_default_literal(
    value: ast.Tuple,
    annotation: ast.expr | None,
    descriptor: str,
) -> tuple[ast.Constant | None, str | None]:
    arity = _tuple_annotation_arity(annotation)
    if arity is None:
        return None, "default parameter value must be a literal constant"
    if arity >= 0 and len(value.elts) != arity:
        return (
            None,
            f"tuple default length {len(value.elts)} does not match {arity}",
        )
    fixed_items = _tuple_items(descriptor)
    if fixed_items is not None:
        if len(value.elts) != len(fixed_items):
            return (
                None,
                f"tuple default length {len(value.elts)} does not match {len(fixed_items)}",
            )
        elem_descriptors = fixed_items
    elif descriptor.startswith("["):
        elem_descriptors = (descriptor[1:],) * len(value.elts)
    else:
        return None, f"unsupported default parameter type {descriptor}"
    matched_elts: list[ast.expr] = []
    for elt, elem_desc in zip(value.elts, elem_descriptors, strict=True):
        constant, reason = _default_literal(elt, _unboxed(elem_desc))
        if constant is None:
            return None, reason
        matched_elts.append(constant)
    built = ast.copy_location(
        ast.Tuple(elts=matched_elts, ctx=ast.Load()), value
    )
    return cast("ast.Constant", built), None


def _is_mutable_literal(expr: ast.expr) -> bool:
    return isinstance(expr, ast.List | ast.Dict | ast.Set)


def _is_literal_node(expr: ast.expr) -> bool:
    if isinstance(expr, ast.Constant | ast.Tuple):
        return True
    return (
        isinstance(expr, ast.UnaryOp)
        and isinstance(expr.op, ast.USub | ast.UAdd)
        and isinstance(expr.operand, ast.Constant)
    )


def _parameter_defaults(
    function: ast.FunctionDef | ast.AsyncFunctionDef,
    descriptors: dict[str, str],
    *,
    has_self: bool,
    owner: str = "",
    constants: Mapping[str, object] | None = None,
    allow_non_literal: bool = False,
) -> tuple[dict[str, ast.Constant], dict[str, _DefaultField]]:
    """Return ``(literal_defaults, default_fields)`` keyed by parameter name.

    Handles positional-only, positional, and keyword-only parameters, folds
    constant expressions and module constants, accepts literal tuples for
    tuple-typed parameters, and optionally records non-literal defaults as
    ``_DefaultField`` entries for ``<clinit>`` emission.
    """
    pairs, self_default = parameter_default_pairs(
        function.args, has_self=has_self
    )
    if self_default is not None:
        raise _NodeError(
            self_default, "default value on 'self' is unsupported"
        )
    if not pairs:
        return {}, {}
    defaults: dict[str, ast.Constant] = {}
    default_fields: dict[str, _DefaultField] = {}
    for argument, expr in pairs:
        descriptor = descriptors.get(argument.arg)
        if descriptor is None:
            continue
        folded = fold_constant_expr(expr, constants)
        candidate = folded if folded is not None else expr
        if _is_none(candidate) and _optional_member(argument.annotation) is not None:
            defaults[argument.arg] = ast.copy_location(
                ast.Constant(None), candidate
            )
            continue
        if isinstance(candidate, ast.Tuple):
            matched, reason = _tuple_default_literal(
                candidate, argument.annotation, descriptor
            )
            if matched is None:
                raise _NodeError(
                    expr, f"default for parameter {argument.arg!r}: {reason}"
                )
            defaults[argument.arg] = matched
            continue
        if (
            allow_non_literal
            and not _is_mutable_literal(candidate)
            and not _is_literal_node(candidate)
        ):
            default_fields[argument.arg] = _DefaultField(
                owner=owner,
                field_name=_default_field_name(function.name, argument.arg),
                descriptor=descriptor,
                expr=candidate,
            )
            continue
        constant, reason = _default_literal(candidate, _unboxed(descriptor))
        if constant is None:
            raise _NodeError(
                expr, f"default for parameter {argument.arg!r}: {reason}"
            )
        defaults[argument.arg] = constant
    return defaults, default_fields


def _parameter_default_map(
    function: ast.FunctionDef | ast.AsyncFunctionDef,
    descriptors: dict[str, str],
    *,
    has_self: bool,
    constants: Mapping[str, object] | None = None,
) -> dict[str, ast.Constant]:
    """Return the checked defaults of ``function`` by parameter name.

    ``descriptors`` maps each annotated parameter name to its JVM descriptor.
    Raise ``_DefaultValueError`` for a default the compiler cannot record.
    """
    defaults, _fields = _parameter_defaults(
        function,
        descriptors,
        has_self=has_self,
        constants=constants,
        allow_non_literal=False,
    )
    return defaults


def _project_constructor(
    project: dict[str, LocalType], owner: str
) -> _MethodSignature | None:
    """Return the own constructor of project class ``owner``, with defaults.

    Return ``None`` when ``owner`` is not a project class.
    """
    local = project.get(owner)
    if local is None:
        return None
    return _MethodSignature(
        local.constructor,
        "V",
        "invokespecial",
        owner,
        local.constructor_names,
        dict(local.constructor_defaults),
        posonly_count=local.constructor_posonly_count,
        kwonly_count=local.constructor_kwonly_count,
        vararg=local.constructor_vararg,
        kwarg=local.constructor_kwarg,
        default_fields=dict(local.constructor_default_fields),
    )


def _module_constant_literal(
    value: ast.expr,
    descriptor: str,
    constants: Mapping[str, object] | None = None,
) -> ast.expr | None:
    folded = fold_constant_expr(value, constants)
    if folded is not None:
        value = folded
    if descriptor not in _MODULE_CONSTANT_TYPES:
        return value if is_constant_value(value) else None
    if descriptor == "[B":
        if isinstance(value, ast.Constant) and isinstance(value.value, bytes):
            return ast.Constant(value.value)
        return None
    return _dataclass_default_constant(value, descriptor)


def _constant_annotation_descriptor(node: ast.expr) -> str | None:
    """Return the type of a module constant, or ``None`` for another type."""
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        node = ast.Name(node.value, ast.Load())
    if isinstance(node, ast.Name) and node.id in _BUILTIN_TYPES:
        found = _BUILTIN_TYPES[node.id]
        return found if found in _MODULE_CONSTANT_TYPES else None

    def read(item: ast.expr) -> str:
        inner = _constant_annotation_descriptor(item)
        if inner is None:
            raise JasminCompilerError(f"unsupported constant {ast.unparse(item)}")
        return inner

    try:
        return _container_type(node, read)
    except JasminCompilerError:
        return None


_BUILTIN_TYPES = {
    "int": "I",
    "bool": "Z",
    "float": "F",
    "double": "D",
    "long": "J",
    "str": _STRING,
    "bytes": "[B",
    "slice": "Lpy2apk/Slice;",
    "type": "Ljava/lang/Class;",
    "None": "V",
}

_STRING_BUILDER = "java/lang/StringBuilder"

_OBJECT_ARRAY = "[Ljava/lang/Object;"

_STRING_ARRAY = "[Ljava/lang/String;"

_ARRAY_LIST = "Ljava/util/ArrayList;"

_ARRAY_LIST_OWNER = "java/util/ArrayList"

_LINKED_HASH_MAP_OWNER = "java/util/LinkedHashMap"

_HASH_SET_OWNER = "java/util/HashSet"

_NEWARRAY = {"Z": "boolean", "B": "byte", "I": "int", "F": "float", "D": "double", "J": "long"}

_ARRAY_STORE = {
    "Z": "bastore",
    "B": "bastore",
    "I": "iastore",
    "F": "fastore",
    "D": "dastore",
    "J": "lastore",
}

_ARRAY_LOAD = {
    "Z": "baload",
    "B": "baload",
    "I": "iaload",
    "F": "faload",
    "D": "daload",
    "J": "laload",
}

_STRING_METHOD_ALIASES = {
    "upper": "toUpperCase",
    "lower": "toLowerCase",
    "strip": "trim",
    "startswith": "startsWith",
    "endswith": "endsWith",
    "find": "indexOf",
    "replace": "replace",
}

# Python math name -> (Java name, arity, force double signature).
_MATH_METHOD_ALIASES: dict[str, tuple[str, int, bool]] = {
    "sqrt": ("sqrt", 1, False),
    "sin": ("sin", 1, False),
    "cos": ("cos", 1, False),
    "tan": ("tan", 1, False),
    "asin": ("asin", 1, False),
    "acos": ("acos", 1, False),
    "atan": ("atan", 1, False),
    "exp": ("exp", 1, False),
    "log": ("log", 1, False),
    "log10": ("log10", 1, False),
    "floor": ("floor", 1, False),
    "ceil": ("ceil", 1, False),
    "atan2": ("atan2", 2, False),
    "hypot": ("hypot", 2, False),
    "pow": ("pow", 2, False),
    "radians": ("toRadians", 1, False),
    "degrees": ("toDegrees", 1, False),
    "fabs": ("abs", 1, True),
}

_BOX_METHODS = {
    "I": ("java/lang/Integer", "valueOf"),
    "Z": ("java/lang/Boolean", "valueOf"),
    "F": ("java/lang/Float", "valueOf"),
    "D": ("java/lang/Double", "valueOf"),
    "J": ("java/lang/Long", "valueOf"),
}

_UNBOX_METHODS = {
    "I": ("java/lang/Integer", "intValue", "()I"),
    "Z": ("java/lang/Boolean", "booleanValue", "()Z"),
    "F": ("java/lang/Float", "floatValue", "()F"),
    "D": ("java/lang/Double", "doubleValue", "()D"),
    "J": ("java/lang/Long", "longValue", "()J"),
}


def _boxes(descriptor: str) -> bool:
    """Return whether a value changes when it becomes an ``object``."""
    return descriptor in _BOX_METHODS or _is_tuple(descriptor)


_BOXED = {kind: f"L{owner};" for kind, (owner, _name) in _BOX_METHODS.items()}
_UNBOXED = {boxed: kind for kind, boxed in _BOXED.items()}


def _unboxed(descriptor: str) -> str:
    """Return ``I`` for ``Integer``, and the same type for a type of no number."""
    return _UNBOXED.get(descriptor, descriptor)


def _converts_box(actual: str, wanted: str) -> bool:
    """Return whether ``int`` to ``int | None``, or the reverse, joins the types."""
    if (actual in _BOXED) == (wanted in _BOXED):
        return False
    source, target = _unboxed(actual), _unboxed(wanted)
    if source not in _BOXED or target not in _BOXED:
        return False
    return source == target or (source, target) in _WIDEN


_NUMERIC_CASTS = {
    ("I", "I"): "",
    ("Z", "I"): "",
    ("F", "I"): "f2i",
    ("D", "I"): "d2i",
    ("J", "I"): "l2i",
    ("I", "F"): "i2f",
    ("Z", "F"): "i2f",
    ("F", "F"): "",
    ("D", "F"): "d2f",
    ("J", "F"): "l2f",
    ("I", "D"): "i2d",
    ("Z", "D"): "i2d",
    ("F", "D"): "f2d",
    ("D", "D"): "",
    ("J", "D"): "l2d",
}

_PARSE_METHODS = {
    "int": ("java/lang/Integer", "parseInt", "I"),
    "float": ("java/lang/Float", "parseFloat", "F"),
    "double": ("java/lang/Double", "parseDouble", "D"),
}


def _super_receiver(node: ast.AST) -> ast.Call | None:
    """Return ``node`` when it is a ``super(...)`` call."""
    if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Name):
        return None
    return node if node.func.id == "super" else None


def math_method(name: str) -> tuple[str, int, bool] | None:
    """Return ``(java_name, arity, force_double)`` for one math name."""
    return _MATH_METHOD_ALIASES.get(name)


def _java_method_name(owner: str, name: str) -> str:
    if owner == "java/lang/String":
        return _STRING_METHOD_ALIASES.get(name, name)
    if owner == "java/lang/Math":
        row = _MATH_METHOD_ALIASES.get(name)
        if row is None:
            return name
        return row[0]
    return name


def _return_opcode(descriptor: str) -> str:
    if descriptor in {"I", "Z"}:
        return "ireturn"
    if descriptor == "F":
        return "freturn"
    if descriptor == "D":
        return "dreturn"
    if descriptor == "J":
        return "lreturn"
    if descriptor == "V":
        return "return"
    return "areturn"


def _immediate_return(descriptor: str) -> tuple[str, ...]:
    if descriptor == "V":
        return ("    return",)
    if descriptor in {"I", "Z", "B", "C", "S"}:
        return ("    iconst_0", "    ireturn")
    if descriptor == "J":
        return ("    lconst_0", "    lreturn")
    if descriptor == "F":
        return ("    fconst_0", "    freturn")
    if descriptor == "D":
        return ("    dconst_0", "    dreturn")
    return ("    aconst_null", "    areturn")


# The number conversions Java applies without a cast, and their opcodes.
# byte, char, and short are already int on the JVM stack.
_WIDEN = {
    ("B", "S"): "",
    **{
        (source, target): opcode
        for source in "BCSI"
        for target, opcode in (("I", ""), ("J", "i2l"), ("F", "i2f"), ("D", "i2d"))
        if source != target
    },
    ("J", "F"): "l2f",
    ("J", "D"): "l2d",
    ("F", "D"): "f2d",
}

_TYPE_LABELS = {
    "B": "byte",
    "C": "char",
    "D": "double",
    "F": "float",
    "I": "int",
    "J": "long",
    "S": "short",
    "Z": "bool",
    "null": "None",
    _STRING: "str",
}


def _wider_number(left: str, right: str) -> str | None:
    """Return the type that holds both numbers, or ``None`` when there is none."""
    if left == right or (right, left) in _WIDEN:
        return left
    return right if (left, right) in _WIDEN else None


def _float_text(value: float) -> str:
    """Return ``value`` as Jasmin reads it. Jasmin rejects ``1e-07``."""
    if not math.isfinite(value):
        raise JasminCompilerError(
            f"non-finite float literal {value!r} cannot use ldc"
        )
    text = repr(value)
    return text if "." in text else text.replace("e", ".0e")


@dataclass(frozen=True)
class Target:
    """What a project asks of the compiler.

    ``min_api`` is the project ``minSdkVersion``; ``None`` disables the check.
    With ``checked_int``, an ``int`` or a ``long`` that overflows raises
    ``OverflowError``.
    """

    min_api: int | None = None
    checked_int: bool = False


def _fits_int(value: int) -> bool:
    return -(2**31) <= value < 2**31


def _fits_long(value: int) -> bool:
    return -(2**63) <= value < 2**63


def _negated_literal(node: ast.expr) -> ast.Constant | None:
    """Return the constant ``-n`` for the literal ``-n``."""
    if not isinstance(node, ast.UnaryOp) or not isinstance(node.op, ast.USub):
        return None
    inner = node.operand
    if not isinstance(inner, ast.Constant) or isinstance(inner.value, bool):
        return None
    if not isinstance(inner.value, int | float):
        return None
    return ast.copy_location(ast.Constant(-inner.value), node)


def _wide_literal(node: ast.expr, wanted: str) -> str | None:
    """Return the ``ldc2_w`` operand of a literal for a ``long`` or ``double`` place.

    A literal that becomes ``float`` first loses digits that ``double`` can hold.
    """
    node = _negated_literal(node) or node
    if not isinstance(node, ast.Constant) or isinstance(node.value, bool):
        return None
    if wanted == "J" and isinstance(node.value, int) and _fits_long(node.value):
        return str(node.value)
    if wanted == "D" and isinstance(node.value, int | float):
        value = float(node.value)
        if not math.isfinite(value):
            return None
        return _float_text(value)
    return None


def _type_label(descriptor: str) -> str:
    """Return the name that a source file uses for ``descriptor``."""
    element = _list_element(descriptor)
    if element is not None or descriptor.startswith("["):
        return f"{_type_label(element or descriptor[1:])}[]"
    if descriptor.startswith("L"):
        simple = descriptor[1:-1].rsplit("/", 1)[-1].replace("$", ".")
        return _TYPE_LABELS.get(descriptor, simple)
    return _TYPE_LABELS.get(descriptor, descriptor)


def _parameters_label(parameters: tuple[str, ...]) -> str:
    return f"({', '.join(_type_label(item) for item in parameters)})"


def _numeric(descriptor: str) -> bool:
    return descriptor in {"I", "Z", "J", "F", "D"}


def _reference(descriptor: str) -> bool:
    return descriptor == "null" or _jvm_descriptor(descriptor).startswith(("L", "["))


def _equality_width(left: str, right: str) -> str:
    kinds = {"I" if item in {"I", "Z"} else item for item in (left, right)}
    if "D" in kinds or kinds == {"J", "F"}:
        return "D"
    if "F" in kinds:
        return "F"
    if "J" in kinds:
        return "J"
    return "I"


def _literal_int(node: ast.expr) -> int | None:
    """Fold a constant int, including ``-n`` and ``+n``."""
    if isinstance(node, ast.Constant) and isinstance(node.value, bool):
        return int(node.value)
    if isinstance(node, ast.Constant) and isinstance(node.value, int):
        return node.value
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.USub):
        inner = _literal_int(node.operand)
        if inner is None:
            return None
        return -inner
    if isinstance(node, ast.UnaryOp) and isinstance(node.op, ast.UAdd):
        return _literal_int(node.operand)
    return None


_JAVA_ITERATOR = "java/util/Iterator"

_PY2APK_CALLABLE = "py2apk/Callable"

_PY2APK_PROMISE = "py2apk/Promise"

_PY2APK_ASYNC_ITERATOR = "py2apk/AsyncIterator"

_PY2APK_ASYNC_ITERABLE = "py2apk/AsyncIterable"

_ASYNC_ITERATOR_DESCRIPTOR = "Lpy2apk/AsyncIterator;"

_ASYNC_ITERABLE_DESCRIPTOR = "Lpy2apk/AsyncIterable;"

_FN_PREFIX = "py2apk$fn$"

_DESCRIPTOR_PRIMITIVES = frozenset("ZIFDJVBCS")

_ESCAPE = str.maketrans({"_": "_u", "$": "_d", "/": "_s"})

_UNESCAPE = {"u": "_", "d": "$", "s": "/"}


_LOCALE = "Ljava/util/Locale;"
_FORMAT_ALIGN = frozenset("<>=^")
_FORMAT_SIGN = frozenset("+- ")
_FORMAT_GROUPING = frozenset(",_")
_FORMAT_INT_TYPES = frozenset({"", "d", "b", "o", "x", "X"})
_FORMAT_FLOAT_TYPES = frozenset({"e", "E", "f", "F", "g", "G", "%"})
_FORMAT_ALL_TYPES = _FORMAT_INT_TYPES | _FORMAT_FLOAT_TYPES | frozenset({"s", "c"})
_PERCENT_FLAGS = frozenset("#0- +")
_PERCENT_CONVERSIONS = frozenset("sradiuoxXeEfFgGc")
_PERCENT_LENGTH_MODIFIERS = frozenset("hlL")
FORMAT_SIZE_LIMIT = 1_000_000
"""Largest width or precision a format spec or ``%`` template may use.

``py2apk.fmt_nonneg`` checks nested values against the same bound at run time.
"""


def _spec_size(digits: str, label: str) -> int:
    significant = digits.lstrip("0")
    if (
        len(significant) > len(str(FORMAT_SIZE_LIMIT))
        or int(digits) > FORMAT_SIZE_LIMIT
    ):
        raise ValueError(f"format {label} exceeds the limit of {FORMAT_SIZE_LIMIT}")
    return int(digits)


@dataclass(frozen=True)
class FormatSpec:
    fill: str = " "
    fill_explicit: bool = False
    align: str = ""
    sign: str = ""
    coerce_zero: bool = False
    alt: bool = False
    zero: bool = False
    width: int | None = None
    width_expr: ast.expr | None = None
    grouping: str = ""
    precision: int | None = None
    precision_expr: ast.expr | None = None
    type_code: str = ""


@dataclass(frozen=True)
class FormatPlan:
    kind: str
    java_pattern: str | None = None
    spec: FormatSpec = FormatSpec()


@dataclass(frozen=True)
class PercentSpec:
    flags: str
    width: int | None
    precision: int | None
    conversion: str
    key: str | None = None
    star_width: bool = False
    star_precision: bool = False


@dataclass(frozen=True)
class PercentPart:
    literal: str | None = None
    spec: PercentSpec | None = None


def _merge_spec_tokens(
    tokens: list[str | ast.FormattedValue] | tuple[str | ast.FormattedValue, ...],
) -> list[str | ast.FormattedValue]:
    merged: list[str | ast.FormattedValue] = []
    for token in tokens:
        if isinstance(token, str):
            if not token:
                continue
            if merged and isinstance(merged[-1], str):
                merged[-1] = merged[-1] + token
            else:
                merged.append(token)
        else:
            merged.append(token)
    return merged


def _nested_field_expr(field: ast.FormattedValue) -> ast.expr:
    if field.conversion != -1 or field.format_spec is not None:
        raise ValueError(
            "nested format fields cannot have conversions or format specs"
        )
    return field.value


class _SpecCursor:
    def __init__(self, items: list[str | ast.FormattedValue]) -> None:
        self.items = items
        self.tok_idx = 0
        self.pos = 0

    def at_end(self) -> bool:
        return self.tok_idx >= len(self.items)

    def cur_str(self) -> str:
        if self.tok_idx < len(self.items):
            item = self.items[self.tok_idx]
            if isinstance(item, str):
                return item
        return ""

    def peek(self, offset: int = 0) -> str:
        text = self.cur_str()
        if self.pos + offset < len(text):
            return text[self.pos + offset]
        return ""

    def advance(self, count: int) -> None:
        self.pos += count
        if self.pos >= len(self.cur_str()):
            self.tok_idx += 1
            self.pos = 0

    def at_nested(self) -> bool:
        return self.tok_idx < len(self.items) and isinstance(
            self.items[self.tok_idx], ast.FormattedValue
        )

    def take_nested(self) -> ast.expr:
        field = self.items[self.tok_idx]
        if not isinstance(field, ast.FormattedValue):
            raise TypeError("expected nested format field")
        self.tok_idx += 1
        self.pos = 0
        return _nested_field_expr(field)

    def take_digits(self) -> str:
        start = self.pos
        text = self.cur_str()
        end = start
        while end < len(text) and text[end].isascii() and text[end].isdigit():
            end += 1
        if end == start:
            return ""
        digits = text[start:end]
        self.advance(end - start)
        return digits

    def take_int_or_nested(
        self, label: str, *, required: bool
    ) -> tuple[int | None, ast.expr | None]:
        if self.at_nested():
            expr = self.take_nested()
            if self.peek(0).isascii() and self.peek(0).isdigit():
                raise ValueError(
                    f"nested {label} cannot be combined with literal digits"
                )
            return None, expr
        digits = self.take_digits()
        if not digits:
            if required:
                raise ValueError(f"format spec missing {label} after '.'")
            return None, None
        if self.at_nested():
            raise ValueError(f"nested {label} cannot be combined with literal digits")
        return _spec_size(digits, label), None


def _parse_fill_align(cursor: _SpecCursor) -> tuple[str, bool, str]:
    if cursor.at_nested():
        return " ", False, ""
    c0 = cursor.peek(0)
    c1 = cursor.peek(1)
    if c0 and c1 in _FORMAT_ALIGN:
        cursor.advance(2)
        return c0, True, c1
    if c0 in _FORMAT_ALIGN:
        cursor.advance(1)
        return " ", False, c0
    return " ", False, ""


def _parse_format_spec(
    tokens: list[str | ast.FormattedValue] | tuple[str | ast.FormattedValue, ...],
) -> FormatSpec:
    """Parse Python's format spec mini-language with optional nested width/precision."""
    items = _merge_spec_tokens(tokens)
    if not items:
        return FormatSpec()
    cursor = _SpecCursor(items)
    fill, fill_explicit, align = _parse_fill_align(cursor)
    sign = cursor.peek(0) if cursor.peek(0) in _FORMAT_SIGN else ""
    if sign:
        cursor.advance(1)
    coerce_zero = cursor.peek(0) == "z"
    if coerce_zero:
        cursor.advance(1)
    alt = cursor.peek(0) == "#"
    if alt:
        cursor.advance(1)
    zero = cursor.peek(0) == "0"
    if zero:
        cursor.advance(1)
    width, width_expr = cursor.take_int_or_nested("width", required=False)
    grouping = cursor.peek(0) if cursor.peek(0) in _FORMAT_GROUPING else ""
    if grouping:
        cursor.advance(1)
    precision: int | None = None
    precision_expr: ast.expr | None = None
    if cursor.peek(0) == ".":
        cursor.advance(1)
        precision, precision_expr = cursor.take_int_or_nested(
            "precision", required=True
        )
    type_code = ""
    if not cursor.at_end():
        if cursor.at_nested():
            raise ValueError(
                "nested format fields are only supported for width and precision"
            )
        ch = cursor.peek(0)
        if ch == "n" or ch in _FORMAT_ALL_TYPES:
            type_code = ch
            cursor.advance(1)
    if not cursor.at_end():
        if cursor.at_nested():
            raise ValueError(
                "nested format fields are only supported for width and precision"
            )
        rest = cursor.cur_str()[cursor.pos :]
        raise ValueError(f"invalid format spec near {rest!r}")
    if zero and not fill_explicit:
        fill = "0"
    return FormatSpec(
        fill=fill,
        fill_explicit=fill_explicit,
        align=align,
        sign=sign,
        coerce_zero=coerce_zero,
        alt=alt,
        zero=zero,
        width=width,
        width_expr=width_expr,
        grouping=grouping,
        precision=precision,
        precision_expr=precision_expr,
        type_code=type_code,
    )


def _plan_str_spec(spec: FormatSpec) -> FormatPlan:
    if spec.type_code not in {"", "s"}:
        raise ValueError(f"unknown format code {spec.type_code!r} for str")
    if spec.sign:
        raise ValueError("sign not allowed in string format specifier")
    if spec.alt:
        raise ValueError("alternate form (#) not allowed in string format specifier")
    if spec.grouping:
        raise ValueError(f"cannot specify {spec.grouping!r} with str")
    if spec.align == "=":
        raise ValueError("'=' alignment not allowed in string format specifier")
    if (
        not spec.fill_explicit
        and not spec.align
        and not spec.zero
        and spec.width is None
        and spec.width_expr is None
        and spec.precision is None
        and spec.precision_expr is None
    ):
        return FormatPlan(kind="java", java_pattern="%s", spec=spec)
    return FormatPlan(kind="fmt_str", spec=spec)


def _plan_int_spec(spec: FormatSpec, descriptor: str) -> FormatPlan:
    if spec.type_code == "c":
        if spec.sign:
            raise ValueError("sign not allowed with integer format specifier 'c'")
        if spec.alt:
            raise ValueError("alternate form (#) not allowed with 'c'")
        if spec.grouping:
            raise ValueError(f"cannot specify {spec.grouping!r} with 'c'")
        if spec.precision is not None or spec.precision_expr is not None:
            raise ValueError("precision not allowed with 'c'")
        return FormatPlan(kind="fmt_char", spec=spec)
    if spec.type_code in _FORMAT_FLOAT_TYPES:
        return FormatPlan(kind="fmt_float", spec=spec)
    if spec.type_code not in _FORMAT_INT_TYPES:
        raise ValueError(f"unknown format code {spec.type_code!r} for int")
    if spec.precision is not None or spec.precision_expr is not None:
        raise ValueError("precision not allowed in integer format specifier")
    if spec.grouping == "," and spec.type_code in {"b", "o", "x", "X"}:
        raise ValueError(f"cannot specify ',' with {spec.type_code!r}")
    if (
        descriptor == "I"
        and spec.type_code in {"", "d"}
        and spec.width_expr is None
        and not spec.alt
        and not spec.grouping
        and not spec.fill_explicit
        and spec.align in {"", ">", "<"}
        and not (spec.zero and spec.align)
    ):
        has_width = spec.width is not None and spec.width > 0
        flags = ""
        if spec.align == "<" and has_width:
            flags += "-"
        if spec.sign in {"+", " "}:
            flags += spec.sign
        if spec.zero and not spec.align and has_width:
            flags += "0"
        width_text = str(spec.width) if has_width else ""
        return FormatPlan(kind="java", java_pattern=f"%{flags}{width_text}d", spec=spec)
    return FormatPlan(kind="fmt_int", spec=spec)


def _plan_float_spec(spec: FormatSpec) -> FormatPlan:
    if spec.type_code not in (_FORMAT_FLOAT_TYPES | {""}):
        raise ValueError(f"unknown format code {spec.type_code!r} for float")
    return FormatPlan(kind="fmt_float", spec=spec)


def _plan_format_spec(spec: FormatSpec, descriptor: str) -> FormatPlan:
    """Validate a parsed FormatSpec against a JVM descriptor and return a lowering plan."""
    if (
        spec.coerce_zero
        or spec.type_code == "n"
        or descriptor in {"J", "Ljava/lang/Object;"}
    ):
        return FormatPlan(kind="dynamic", spec=spec)
    if descriptor == _STRING:
        return _plan_str_spec(spec)
    if descriptor in {"I", "Z"}:
        return _plan_int_spec(spec, descriptor)
    if descriptor in {"F", "D"}:
        return _plan_float_spec(spec)
    if descriptor == "null":
        raise ValueError("non-empty format spec is not supported for None")
    raise ValueError(f"format spec is not supported for type {descriptor}")


def _parse_percent_template(
    template: str, *, allow_extended: bool = False, bytes_mode: bool = False
) -> list[PercentPart]:
    """Parse a Python literal '%' formatting template into literal and spec parts."""
    parts: list[PercentPart] = []
    literal_buf: list[str] = []
    index = 0
    length = len(template)

    def flush_literal() -> None:
        if literal_buf:
            parts.append(PercentPart(literal="".join(literal_buf)))
            literal_buf.clear()

    while index < length:
        ch = template[index]
        if ch != "%":
            literal_buf.append(ch)
            index += 1
            continue
        index += 1
        if index >= length:
            raise ValueError("incomplete format at end of template")
        if template[index] == "%":
            literal_buf.append("%")
            index += 1
            continue
        flush_literal()
        spec, index = _parse_percent_spec(
            template, index, allow_extended=allow_extended, bytes_mode=bytes_mode
        )
        parts.append(PercentPart(spec=spec))
    flush_literal()
    return parts


def _percent_mapping_key(template: str, index: int) -> tuple[str, int]:
    """Read a balanced ``(key)`` mapping name starting at ``(``."""
    length = len(template)
    depth = 1
    end = index + 1
    while end < length and depth > 0:
        if template[end] == "(":
            depth += 1
        elif template[end] == ")":
            depth -= 1
        end += 1
    if depth != 0:
        raise ValueError("incomplete format key")
    return template[index + 1 : end - 1], end


def _percent_number(
    template: str, index: int, label: str, *, allow_star: bool = False
) -> tuple[int | None, bool, int]:
    """Read a ``%`` width or precision; return (value, is_star, next_index)."""
    if index < len(template) and template[index] == "*":
        if not allow_star:
            raise ValueError(f"'*' {label} in percent formatting is not supported")
        return None, True, index + 1
    end = index
    while end < len(template) and template[end].isascii() and template[end].isdigit():
        end += 1
    if end == index:
        return None, False, end
    return _spec_size(template[index:end], label), False, end


def _validate_percent_conversion(conv: str, *, bytes_mode: bool) -> None:
    if conv == "b" and not bytes_mode:
        raise ValueError("'%b' is not supported in percent formatting")
    if conv != "b" and conv not in _PERCENT_CONVERSIONS:
        raise ValueError(f"unsupported percent format conversion {conv!r}")


def _parse_percent_spec(
    template: str,
    index: int,
    *,
    allow_extended: bool = False,
    bytes_mode: bool = False,
) -> tuple[PercentSpec, int]:
    """Parse one placeholder that starts after its ``%``; return it and the next index."""
    length = len(template)
    key: str | None = None
    if template[index] == "(":
        if not allow_extended:
            raise ValueError("mapping keys in percent formatting are not supported")
        key, index = _percent_mapping_key(template, index)
    flags_end = index
    while flags_end < length and template[flags_end] in _PERCENT_FLAGS:
        flags_end += 1
    flags = template[index:flags_end]
    width, star_width, index = _percent_number(
        template, flags_end, "width", allow_star=allow_extended
    )
    precision: int | None = None
    star_precision = False
    if index < length and template[index] == ".":
        precision, star_precision, index = _percent_number(
            template, index + 1, "precision", allow_star=allow_extended
        )
        if not star_precision and precision is None:
            precision = 0
    if index < length and template[index] in _PERCENT_LENGTH_MODIFIERS:
        index += 1
    if index >= length:
        raise ValueError("incomplete format at end of template")
    conv = template[index]
    _validate_percent_conversion(conv, bytes_mode=bytes_mode)
    spec = PercentSpec(
        flags=flags,
        width=width,
        precision=precision,
        conversion=conv,
        key=key,
        star_width=star_width,
        star_precision=star_precision,
    )
    return spec, index + 1




BUILTIN_CLASSES = {
    "BaseException": "java/lang/Throwable",
    "Exception": "java/lang/Exception",
    "ValueError": "java/lang/IllegalArgumentException",
    "RuntimeError": "java/lang/RuntimeException",
    "LookupError": "py2apk/LookupError",
    "KeyError": "py2apk/KeyError",
    "IndexError": "java/lang/IndexOutOfBoundsException",
    "TypeError": "java/lang/ClassCastException",
    "ZeroDivisionError": "java/lang/ArithmeticException",
    "OverflowError": "java/lang/ArithmeticException",
    "NotImplementedError": "java/lang/UnsupportedOperationException",
    "AssertionError": "java/lang/AssertionError",
    "OSError": "java/io/IOException",
    "FileNotFoundError": "java/io/FileNotFoundException",
    "AttributeError": "java/lang/NullPointerException",
    "StopIteration": "java/util/NoSuchElementException",
    "StopAsyncIteration": "java/util/NoSuchElementException",
    "GeneratorExit": "py2apk/GeneratorExit",
    "UnicodeDecodeError": "java/nio/charset/CharacterCodingException",
    "ConnectionError": "java/net/SocketException",
    "TimeoutError": "java/net/SocketTimeoutException",
    "ExceptionGroup": "py2apk/ExceptionGroup",
    "EOFError": "java/io/EOFException",
}
"""The Java class that each Python exception is at run time."""


def _optional_member(node: ast.expr | None) -> ast.expr | None:
    """Return ``T`` from ``T | None``. A Java reference can always be null."""
    if not isinstance(node, ast.BinOp) or not isinstance(node.op, ast.BitOr):
        return None
    sides = [node.left, node.right]
    members = [side for side in sides if not _is_none(side)]
    return members[0] if len(members) == 1 else None


def _optional_descriptor(descriptor: str) -> str:
    """Return the type of ``T | None``. For ``int`` that is ``Integer``."""
    if descriptor.startswith(("L", "[")):
        return descriptor
    boxed = _BOXED.get(descriptor)
    if boxed is None:
        raise JasminCompilerError("this type cannot be None")
    return boxed


class _Number(ast.expr):
    """The number in ``value``, also when its type is ``int | None``."""

    _fields = ("value",)

    def __init__(self, value: ast.expr) -> None:
        super().__init__()
        self.value = value
        ast.copy_location(self, value)


class _TextOf(ast.expr):
    """The Python text of ``value``: ``str(value)``, or ``repr(value)``."""

    _fields = ("value",)

    def __init__(self, value: ast.expr, *, quoted: bool = False) -> None:
        super().__init__()
        self.value = value
        self.quoted = quoted
        ast.copy_location(self, value)


_EXIT_ARG = "exit:arg"
"""The type of the first argument of an async exit call."""


class _ExitTrue(ast.expr):
    """The truth of an exit result, where a void result is ``False``."""

    value: ast.expr
    _fields = ("value",)
    _attributes = ("lineno", "col_offset", "end_lineno", "end_col_offset")


class _ExcArg(ast.expr):
    """The error argument of an exit call, as a class or an error."""

    value: ast.expr
    _fields = ("value",)
    _attributes = ("lineno", "col_offset", "end_lineno", "end_col_offset")


class _Suspend(ast.Await):
    """One suspension point emitted by ``await_suspend`` inside ``async def``."""


def _is_none(node: ast.expr) -> bool:
    return isinstance(node, ast.Constant) and node.value is None


def _yielded_type(node: ast.Subscript) -> ast.expr | None:
    """Return ``T`` from ``Iterator[T]`` or ``Generator[T, None, None]``."""
    if not isinstance(node.slice, ast.Tuple):
        return node.slice
    items = node.slice.elts
    if len(items) != 3 or not all(_is_none(item) for item in items[1:]):
        return None
    return items[0]


def _await_generator_return(
    node: ast.expr | None, imports: dict[str, str]
) -> ast.expr | None:
    """Return ``T`` from ``Generator[Any, None, T]`` for ``__await__``."""
    if node is None:
        return None
    if isinstance(node, ast.Constant) and isinstance(node.value, str):
        try:
            parsed = ast.parse(node.value, mode="eval").body
        except SyntaxError:
            return None
        if not isinstance(parsed, ast.expr):
            return None
        return _await_generator_return(parsed, imports)
    if (
        not isinstance(node, ast.Subscript)
        or not isinstance(node.value, ast.Name)
        or imports.get(node.value.id) != _JAVA_ITERATOR
        or not isinstance(node.slice, ast.Tuple)
        or len(node.slice.elts) != 3
        or not _is_none(node.slice.elts[1])
    ):
        return None
    return node.slice.elts[2]


def _static_matches(signature: _MethodSignature, static: bool) -> bool:
    return (signature.opcode == "invokestatic") == static


def _bare_lines(descriptor: str) -> list[str]:
    """Return the code that gets the array of the tuple on the stack."""
    if not _is_tuple(descriptor):
        return []
    call = "bare(Ljava/lang/Object;)Ljava/lang/Object;"
    return [f"    invokestatic py2apk/{call}"]


def _descriptor(internal_name: str) -> str:
    return f"L{internal_name};"


def _list_element(descriptor: str) -> str | None:
    prefix = "arraylist:"
    items = _items_of(descriptor)
    if items and descriptor == _ARRAY_LIST:
        return items[0]
    if not descriptor.startswith(prefix):
        return None
    return items[0] if items else descriptor[len(prefix) :]


def _jvm_descriptor(descriptor: str) -> str:
    element = _list_element(descriptor)
    if element is None or descriptor == _ARRAY_LIST:
        return descriptor
    return _Typed(_ARRAY_LIST, (element,))


def _array_descriptor(element: str) -> str:
    return _array_of(element)


def _internal_name(descriptor: str) -> str:
    if not (descriptor.startswith("L") and descriptor.endswith(";")):
        raise ValueError(f"not a reference descriptor: {descriptor}")
    return descriptor[1:-1]


def _package_for(source: Path, output: Path) -> str:
    """Infer the JVM package from the conventional src/ or .py2apk/j layout."""
    from Py2APK.module_resolve import module_internal

    packaged = module_internal(source)
    if packaged:
        return packaged.rpartition("/")[0]

    source_parts = source.resolve().parts
    src_positions = [index for index, part in enumerate(source_parts) if part == "src"]
    if src_positions:
        return "/".join(source_parts[src_positions[-1] + 1 : -1])

    output_parts = output.resolve().parts
    j_positions = [index for index, part in enumerate(output_parts) if part == "j"]
    if j_positions:
        return "/".join(output_parts[j_positions[-1] + 1 : -1])

    return ""


def _project_root(source: Path) -> Path:
    parts = source.resolve().parts
    if "src" in parts:
        index = max(position for position, part in enumerate(parts) if part == "src")
        return Path(*parts[:index])
    return source.resolve().parent


def _mangle_descriptor(descriptor: str) -> str:
    """Encode one JVM descriptor so it can sit inside a class name."""
    if descriptor == "...":
        return "var"
    if descriptor in _DESCRIPTOR_PRIMITIVES:
        return descriptor
    if descriptor.startswith("["):
        return "A" + _mangle_descriptor(descriptor[1:])
    if descriptor.startswith("L") and descriptor.endswith(";"):
        return f"L{descriptor[1:-1].translate(_ESCAPE)}_e"
    raise JasminCompilerError(f"cannot encode descriptor {descriptor}")


def _unmangle_descriptor(encoded: str) -> str | None:
    """Invert :func:`_mangle_descriptor`, or return None when it does not."""
    if encoded == "var":
        return "..."
    if encoded in _DESCRIPTOR_PRIMITIVES:
        return encoded
    if encoded.startswith("A"):
        rest = _unmangle_descriptor(encoded[1:])
        if rest is None:
            return None
        return f"[{rest}"
    if not (encoded.startswith("L") and encoded.endswith("_e")):
        return None
    internal = _unescape_internal(encoded[1:-2])
    if internal is None:
        return None
    return f"L{internal};"


def _unescape_internal(encoded: str) -> str | None:
    pieces: list[str] = []
    index = 0
    while index < len(encoded):
        if encoded[index] != "_":
            pieces.append(encoded[index])
            index += 1
            continue
        if index + 1 >= len(encoded):
            return None
        decoded = _UNESCAPE.get(encoded[index + 1])
        if decoded is None:
            return None
        pieces.append(decoded)
        index += 2
    return "".join(pieces)


def _function_internal(parameters: tuple[str, ...], result: str) -> str:
    """Return the internal name of the canonical function base class."""
    encoded = "_p_".join(_mangle_descriptor(item) for item in parameters)
    return f"{_FN_PREFIX}{encoded}_r_{_mangle_descriptor(result)}"


def _function_type(parameters: tuple[str, ...], result: str) -> str:
    """Return the JVM descriptor of one canonical function base class."""
    return _descriptor(_function_internal(parameters, result))


def _parse_function_type(
    descriptor: str,
) -> tuple[str, tuple[str, ...], str] | None:
    """Return ``(internal, parameters, result)`` for a function descriptor."""
    if not (descriptor.startswith("L") and descriptor.endswith(";")):
        return None
    internal = descriptor[1:-1]
    if not internal.startswith(_FN_PREFIX):
        return None
    body = internal[len(_FN_PREFIX) :]
    marker = body.find("_r_")
    if marker < 0 or "_r_" in body[marker + 3 :]:
        return None
    result = _unmangle_descriptor(body[marker + 3 :])
    if result is None:
        return None
    encoded = body[:marker]
    if not encoded:
        return internal, (), result
    parameters: list[str] = []
    for part in encoded.split("_p_"):
        item = _unmangle_descriptor(part)
        if item is None:
            return None
        parameters.append(item)
    return internal, tuple(parameters), result


def _is_function_type(descriptor: str) -> bool:
    """Return whether ``descriptor`` names a canonical function base class."""
    return _parse_function_type(descriptor) is not None


def _matches_imported_ref(
    node: ast.expr, imports: dict[str, str], internal: str
) -> bool:
    if isinstance(node, ast.Name):
        return imports.get(node.id) == internal
    if isinstance(node, ast.Attribute):
        dotted = imports.get(ast.unparse(node))
        if dotted is not None:
            return dotted == internal
        owner = ast.unparse(node.value)
        module_owner = imports.get(f"__mod__:{owner}") or imports.get(owner)
        if module_owner is not None:
            return f"{module_owner}/{node.attr}" == internal
    return False


def _promise_type(element: str) -> str:
    """Return the type of a ``Promise`` whose ``await`` gives ``element``."""
    return _Typed(f"L{_PY2APK_PROMISE};", (element,))


_ASYNCIO_QUEUE = "asyncio/Queue"


def _is_promise_ref(node: ast.expr, imports: dict[str, str]) -> bool:
    return _matches_imported_ref(node, imports, _PY2APK_PROMISE) or (
        _matches_imported_ref(node, imports, "asyncio/Task")
    )


def _is_asyncio_queue_ref(node: ast.expr, imports: dict[str, str]) -> bool:
    return _matches_imported_ref(node, imports, _ASYNCIO_QUEUE)


def _async_interface_ref(node: ast.expr, imports: dict[str, str]) -> str | None:
    if _matches_imported_ref(node, imports, _PY2APK_ASYNC_ITERATOR):
        return _PY2APK_ASYNC_ITERATOR
    if _matches_imported_ref(node, imports, _PY2APK_ASYNC_ITERABLE):
        return _PY2APK_ASYNC_ITERABLE
    return None


def _callable_parts(
    node: ast.expr, imports: dict[str, str]
) -> tuple[list[ast.expr] | None, ast.expr] | None:
    """Return ``Callable[[...], R]`` or ``Callable[..., R]`` parts, or None."""
    if not isinstance(node, ast.Subscript) or not isinstance(node.value, ast.Name):
        return None
    if imports.get(node.value.id) != _PY2APK_CALLABLE:
        return None
    sliced = node.slice
    if not isinstance(sliced, ast.Tuple) or len(sliced.elts) != 2:
        raise JasminCompilerError(
            "Callable[...] needs a parameter list and a result"
        )
    parameters, result = sliced.elts
    if isinstance(parameters, ast.Constant) and parameters.value is Ellipsis:
        return None, result
    if not isinstance(parameters, ast.List):
        raise JasminCompilerError(
            "Callable parameters must be a list, as in Callable[[int], int]"
        )
    return list(parameters.elts), result


