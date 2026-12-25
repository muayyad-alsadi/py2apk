"""Python builtins, ``isinstance``, ``match``, ``assert``, and ``str()`` text."""

from __future__ import annotations

import ast
from collections.abc import Callable, Generator
from contextlib import contextmanager
from typing import Any, ClassVar, cast

from Py2APK.compiler_j.base import _CompilerBase
from Py2APK.compiler_j.comprehensions import _Emit, _InnerFor, _listed
from Py2APK.compiler_j.generic import (
    _OBJECT,
    _is_empty_container,
    _is_tuple,
    _items_of,
    _set_type,
    _tuple_of,
    _tuple_type,
    _Typed,
    _view_name,
)
from Py2APK.compiler_j.types import (
    _BOX_METHODS,
    _BOXED,
    _STRING,
    _UNBOXED,
    BUILTIN_CLASSES,
    _descriptor,
    _internal_name,
    _TextOf,
    _wider_number,
)

_NUMBER_UNBOX_METHODS = {
    "I": "intValue()I",
    "J": "longValue()J",
    "F": "floatValue()F",
    "D": "doubleValue()D",
}

_FLOAT_CLASS = "float"
"""A Python float is a ``Float`` or a ``Double``."""
_INSTANCE_CLASSES = {
    "str": "java/lang/String",
    "int": "java/lang/Integer",
    "float": _FLOAT_CLASS,
    "bool": "java/lang/Boolean",
    "list": "list",
    "tuple": "tuple",
    "dict": "java/util/Map",
    "set": "set",
    "frozenset": "py2apk/FrozenSet",
}
_VALUE_OF = {"I": "I", "J": "J", "C": "C", "B": "I", "S": "I"}
"""The parameter of ``String.valueOf`` for each number type."""
_RUNTIME_CLASSES = {
    "set": ("is_set", "java/util/Set"),
    "list": ("is_list", "java/util/List"),
    "tuple": ("is_tuple", ""),
}
"""The Python types that ``instanceof`` cannot test: the function and the class.

A tuple has no class here, because its items have no known type.
"""


def _call_name(name: str, *arguments: ast.expr) -> ast.Call:
    return ast.Call(ast.Name(name, ast.Load()), list(arguments), [])


def _placed(made: ast.AST, origin: ast.AST) -> Any:
    """Give each new node of ``made`` the place of ``origin``."""
    return ast.fix_missing_locations(ast.copy_location(made, origin))


class _BuiltinsMixin(_CompilerBase):
    STMT_HANDLERS: ClassVar[dict[type[Any], str]] = {
        ast.Delete: "_delete_statement",
    }
    EXPR_HANDLERS: ClassVar[dict[type[Any], str]] = {_TextOf: "_text_value"}
    TYPE_HANDLERS: ClassVar[dict[type[Any], str]] = {_TextOf: "_type_of_text"}

    _BUILTINS: ClassVar[dict[str, str]] = {
        "sum": "_sum_call",
        "any": "_any_call",
        "all": "_all_call",
        "len": "_len_of_range",
        "pow": "_mod_pow_call",
        "frozenset": "_frozenset_call",
        "tuple": "_tuple_call",
        "min": "_extreme_call",
        "max": "_extreme_call",
        "round": "_round_call",
        "ord": "_ord_call",
        "bool": "_bool_call",
        "str": "_str_call",
        "repr": "_repr_call",
        "zip": "_zip_call",
        "next": "_next_call",
        "isinstance": "_isinstance_call",
    }

    def _is_shadowed(self, name: str) -> bool:
        """Return whether the program gives ``name`` a meaning of its own."""
        module = self.class_internal.rpartition("/")[0]
        typed = self.project.get(module)
        return (
            name in self.locals
            or name in self.imports
            or name in self.methods
            or name in self.imported_functions
            or (typed is not None and name in typed.methods)
        )

    def _python_builtin(self, node: ast.Call, *, emit: bool) -> str | None:
        name = node.func.id if isinstance(node.func, ast.Name) else ""
        method = self._BUILTINS.get(name)
        if method is None or self._is_shadowed(name):
            return None
        lower: Callable[[ast.Call, bool], str | None] = getattr(self, method)
        return lower(node, emit)

    def _one_argument(self, node: ast.Call, name: str) -> ast.expr:
        if len(node.args) != 1 or node.keywords:
            raise self.error(node, f"{name}() accepts one argument")
        return node.args[0]

    # Text

    def _type_of_text(self, _node: _TextOf) -> str:
        return _STRING

    def _needs_text(self, descriptor: str) -> bool:
        """Return whether the Java text of a value is not the Python text."""
        if descriptor in {"Z", "F", "D", "null", _OBJECT} or descriptor in _UNBOXED:
            return True
        if self._sequence_element(descriptor) is not None or _is_tuple(descriptor):
            return True
        if not descriptor.startswith("L"):
            return False
        owner = _internal_name(descriptor)
        return any(
            self._related(owner, base, set())
            for base in ("java/lang/Throwable", "java/util/Collection", "java/util/Map")
        )

    def _text_value(self, node: _TextOf) -> str:
        """Leave ``str(value)`` or ``repr(value)`` on the stack."""
        descriptor = self._expression(node.value)
        if descriptor == "V":
            raise self.error(node, "this call has no value")
        if descriptor == _STRING:
            if node.quoted:
                self._emit_int(0)
                self._instruction(
                    "invokestatic py2apk/fmt_repr_str(Ljava/lang/String;Z)Ljava/lang/String;"
                )
            elif not isinstance(node.value, ast.Constant | ast.JoinedStr | _TextOf):
                self._replace_null('ldc "None"')
            return _STRING
        if descriptor == "[B":
            self._instruction("invokestatic py2apk/bytes_text([B)Ljava/lang/String;")
            return _STRING
        if descriptor in {"F", "D"}:
            if descriptor == "F":
                self._instruction("invokestatic py2apk/fmt_f2d(F)D")
            self._instruction(f"invokestatic py2apk/float_text(D){_STRING}")
            return _STRING
        number = _VALUE_OF.get(descriptor)
        if number is not None:
            self._instruction(f"invokestatic java/lang/String/valueOf({number}){_STRING}")
            return _STRING
        if descriptor == "Z":
            self._instruction(f"invokestatic py2apk/fmt_bool(Z){_STRING}")
            return _STRING
        if (
            node.quoted
            and descriptor.startswith("L")
            and self._related(_internal_name(descriptor), "java/lang/Throwable", set())
        ):
            self._instruction(f"invokestatic py2apk/exception_repr({_OBJECT}){_STRING}")
            return _STRING
        if self._view_text(descriptor):
            return _STRING
        self._box(descriptor)
        name = "represent" if node.quoted else "text"
        self._instruction(f"invokestatic py2apk/{name}({_OBJECT}){_STRING}")
        return _STRING

    def _view_text(self, descriptor: str) -> bool:
        """Change a view of a dict on the stack to its text, such as ``dict_keys``."""
        name = _view_name(descriptor)
        if not name:
            return False
        self._instruction(f'ldc "{name}"')
        self._instruction(f"invokestatic py2apk/view_text({_OBJECT}{_STRING}){_STRING}")
        return True

    def _str_call(self, node: ast.Call, emit: bool) -> str:
        if not node.args:
            return self._result(_placed(ast.Constant(""), node), emit)
        return self._result(_TextOf(self._one_argument(node, "str")), emit)

    def _repr_call(self, node: ast.Call, emit: bool) -> str:
        made = _TextOf(self._one_argument(node, "repr"), quoted=True)
        return self._result(made, emit)

    def _result(self, node: ast.expr, emit: bool) -> str:
        return self._expression(node) if emit else self._type_of(node)

    # Numbers

    def _ord_call(self, node: ast.Call, emit: bool) -> str:
        value = self._one_argument(node, "ord")
        if self._type_of(value) != _STRING:
            raise self.error(node, "ord() needs a str of one character")
        if emit:
            _ = self._expression(value)
            self._instruction("invokestatic py2apk/str_ord(Ljava/lang/String;)I")
        return "I"

    def _bool_call(self, node: ast.Call, emit: bool) -> str:
        value = self._one_argument(node, "bool")
        return self._condition_as_bool(value) if emit else self._condition_type(value)

    def _round_call(self, node: ast.Call, emit: bool) -> str:
        if not 1 <= len(node.args) <= 2 or node.keywords:
            raise self.error(node, "round() accepts a number and the digits")
        kind = self._number_type(node.args[0]).replace(_OBJECT, "D")
        if kind in {"I", "J"} and len(node.args) == 1:
            return self._number(node.args[0]) if emit else kind
        if kind not in {"I", "J", "F", "D"}:
            raise self.error(node, "round() needs a number")
        digits = len(node.args) == 2
        result = ("D" if kind == "D" else "F") if digits else "I"
        if not emit:
            return result
        self._emit_double(node.args[0])
        if not digits:
            self._instruction("invokestatic py2apk/round_whole(D)I")
            return result
        self._emit_as(node.args[1], "I")
        self._instruction("invokestatic py2apk/round_digits(DI)D")
        if result == "F":
            self._instruction("d2f")
        return result

    def _emit_double(self, node: ast.expr) -> None:
        """Push a number as ``double``, with the digits that Python shows."""
        kind = self._number(node)
        if kind == _OBJECT:
            self._instruction(f"invokestatic py2apk/wide({_OBJECT})D")
            return
        if kind == "F":
            self._instruction("invokestatic py2apk/fmt_f2d(F)D")
            return
        _ = self._widen(kind, "D")


    # Loops

    def _each_value(
        self, node: ast.AST, source: ast.expr, body: Callable[[ast.expr], list[ast.stmt]]
    ) -> None:
        """Run the statements of ``body`` for each value of ``source``."""
        statements: list[ast.stmt]
        if isinstance(source, ast.GeneratorExp):
            statements = body(source.elt)
            generators = source.generators
        else:
            self.temp_serial += 1
            item = f"$each{self.temp_serial}"
            statements = body(ast.Name(item, ast.Load()))
            generators = [ast.comprehension(ast.Name(item, ast.Store()), source, [], 0)]
        for clause in reversed(generators):
            for test in reversed(clause.ifs):
                statements = [ast.If(test, statements, [])]
            statements = [_InnerFor(clause.target, clause.iter, statements, [])]
        for made in statements:
            _ = _placed(made, node)
        with self._inner_scope():
            for made in statements:
                self._statement(made)

    def _value_type(self, source: ast.expr) -> str:
        """Return the type of each value of ``source``."""
        if isinstance(source, ast.GeneratorExp):
            return self._item_of(self._type_of(_listed(source)))
        return self._iterated_type(source)

    def _sum_call(self, node: ast.Call, emit: bool) -> str:
        if not 1 <= len(node.args) <= 2 or node.keywords:
            raise self.error(node, "sum() accepts the values and a start")
        start = node.args[1] if len(node.args) == 2 else ast.Constant(0)
        kind = self._value_type(node.args[0])
        kind = {"Z": "I", "B": "I"}.get(kind, kind)
        result = self._common_type(node, kind, self._type_of(start))
        if result not in {"I", "J", "F", "D", _OBJECT}:
            raise self.error(node, "sum() needs numbers")
        if not emit:
            return result
        self._emit_as(start, result)
        total = self._hold_temp(result)

        def add(value: ast.expr) -> list[ast.stmt]:
            target = ast.Name(total, ast.Store())
            return [ast.AugAssign(target, ast.Add(), value)]

        self._each_value(node, node.args[0], add)
        self._load_local(total)
        return result

    def _any_call(self, node: ast.Call, emit: bool) -> str:
        return self._search_call(node, emit, "any")

    def _all_call(self, node: ast.Call, emit: bool) -> str:
        return self._search_call(node, emit, "all")

    def _jump_node(self, label: str, node: ast.AST) -> ast.stmt:
        return _Emit(lambda: self._instruction(f"goto {label}"), node)

    def _search_call(self, node: ast.Call, emit: bool, name: str) -> str:
        source = self._one_argument(node, name)
        if not emit:
            _ = self._value_type(source)
            return "Z"
        found = self._label("found")
        done = self._label("searched")

        def check(value: ast.expr) -> list[ast.stmt]:
            test = value if name == "any" else ast.UnaryOp(ast.Not(), value)
            return [ast.If(test, [self._jump_node(found, node)], [])]

        self._each_value(node, source, check)
        self._emit_int(0 if name == "any" else 1)
        self._instruction(f"goto {done}")
        self._instruction(f"{found}:", indented=False)
        self._emit_int(1 if name == "any" else 0)
        self._instruction(f"{done}:", indented=False)
        return "Z"

    def _len_of_range(self, node: ast.Call, emit: bool) -> str | None:
        """Lower ``len(range(...))`` to a number, with no list."""
        source = node.args[0] if len(node.args) == 1 and not node.keywords else None
        if not isinstance(source, ast.Call) or not isinstance(source.func, ast.Name):
            return None
        if source.func.id != "range" or self._is_shadowed("range"):
            return None
        if self._type_of(source) != "Lpy2apk$gen$1;":
            return None
        if emit:
            start, step = ast.Constant(0), ast.Constant(1)
            bounds = [start, *source.args] if len(source.args) == 1 else source.args
            for bound in [*bounds, step][:3]:
                self._emit_as(_placed(bound, node), "I")
            self._instruction("invokestatic py2apk/range_len(III)I")
        return "I"

    def _frozenset_call(self, node: ast.Call, emit: bool) -> str:
        """Lower ``frozenset(items)`` and ``frozenset()``."""
        if len(node.args) > 1 or node.keywords:
            raise self.error(node, "frozenset() accepts one argument")
        empty = not node.args or _is_empty_container(node.args[0])
        item = _OBJECT if empty else self._side_item(node.args[0])
        if emit:
            blank = _placed(ast.List([], ast.Load()), node)
            source = blank if empty else node.args[0]
            self._emit_collection(source, _set_type(_OBJECT), any_type=True)
            self._freeze()
        return _set_type(item, "frozen")

    def _mod_pow_call(self, node: ast.Call, emit: bool) -> str:
        """Lower ``pow(a, b, m)``. A processor lowers ``pow(a, b)``."""
        if len(node.args) != 3 or node.keywords:
            raise self.error(node, "pow() accepts two or three values")
        kinds = [self._number_type(item) for item in node.args]
        if not set(kinds) <= {"I", "J"}:
            raise self.error(node, "pow() with three arguments needs int")
        if emit:
            for item in node.args:
                self._emit_as(item, "J")
            self._instruction("invokestatic py2apk/mod_pow(JJJ)J")
            if kinds[2] == "I":
                self._instruction("l2i")
        return kinds[2]

    def _extreme_or_default(self, node: ast.Call, emit: bool) -> str:
        """Lower ``min(xs, default=d)``. ``d`` is only for an empty ``xs``."""
        name = cast("ast.Name", node.func).id
        if len(node.args) != 1 or [item.arg for item in node.keywords] != ["default"]:
            raise self.error(node, f"{name}() accepts default= only with one iterable")
        default = node.keywords[0].value
        values = _listed(node.args[0])
        item = self._item_of(self._type_of(values))
        result = self._unify_default_type(item, self._type_of(default), node)
        if not emit:
            return result
        held = self._hold_value(values)
        self._emit_as(default, result)
        best = self._named_temp(result, node).id
        found = _call_name(name, held)
        keep = ast.Assign([ast.Name(best, ast.Store())], found)
        self._statement(_placed(ast.If(_call_name("len", held), [keep], []), node))
        self._load_local(best)
        return result

    def _extreme_call(self, node: ast.Call, emit: bool) -> str | None:
        """Lower ``min`` and ``max``. Two numbers use the Java method."""
        if node.keywords:
            return self._extreme_or_default(node, emit)
        name = cast("ast.Name", node.func).id
        if len(node.args) == 2:
            kinds = [self._number_type(item) for item in node.args]
            if all(kind in _BOX_METHODS for kind in kinds):
                return None
        source = node.args[0]
        if len(node.args) > 1:
            source = _placed(ast.List(list(node.args), ast.Load()), node)
        values = _listed(source)
        result = self._item_of(self._type_of(values))
        if not emit:
            return result
        held = self._hold_value(values)
        _ = self._expression(held)
        self._instruction("iconst_0")
        self._instruction(
            f"invokestatic py2apk/list_first(Ljava/util/ArrayList;I){_OBJECT}"
        )
        self._restore(result)
        best = self._named_temp(result, node).id
        order = ast.Lt() if name == "min" else ast.Gt()

        def keep(value: ast.expr) -> list[ast.stmt]:
            test = ast.Compare(value, [order], [ast.Name(best, ast.Load())])
            return [ast.If(test, [ast.Assign([ast.Name(best, ast.Store())], value)], [])]

        self._each_value(node, held, keep)
        self._load_local(best)
        return result

    def _tuple_call(self, node: ast.Call, emit: bool) -> str:
        """Lower ``tuple(items)``. A pass changed ``items`` to a comprehension."""
        source = self._one_argument(node, "tuple")
        element = self._item_of(self._type_of(source))
        if emit:
            _ = self._expression(source)
            self._emit_to_array(element)
        return _tuple_of(element)

    def _zip_call(self, node: ast.Call, emit: bool) -> str:
        if len(node.args) < 2 or node.keywords:
            raise self.error(node, "zip() needs two or more sequences")
        kinds = tuple(self._iterated_type(item) for item in node.args)
        pair = _tuple_type(kinds)
        result = _Typed(f"arraylist:{pair}", (pair,))
        if not emit:
            return result
        held = [self._hold_value(_listed(item)) for item in node.args]
        size: ast.expr = _call_name("len", held[0])
        for item in held[1:]:
            size = _call_name("min", size, _call_name("len", item))
        index = ast.Name("$at", ast.Load())
        items: list[ast.expr] = [
            ast.Subscript(item, index, ast.Load()) for item in held
        ]
        loop = ast.comprehension(
            ast.Name("$at", ast.Store()), _call_name("range", size), [], 0
        )
        listed = ast.ListComp(ast.Tuple(items, ast.Load()), [loop])
        return self._expression(_placed(listed, node))

    def _unify_default_type(
        self, item_desc: str, default_desc: str, node: ast.AST
    ) -> str:
        """Unify an iterator item descriptor with a default value descriptor."""
        if item_desc == "V":
            return _OBJECT if default_desc == "null" else default_desc
        if item_desc == default_desc:
            return _OBJECT if item_desc == "null" else item_desc
        if default_desc == "null":
            if item_desc.startswith(("L", "[")):
                return item_desc
            boxed = _BOXED.get(item_desc)
            if boxed is not None:
                return boxed
            raise self.error(
                node, f"default has type {default_desc}, expected {item_desc}"
            )
        if item_desc == "null":
            if default_desc.startswith(("L", "[")):
                return default_desc
            boxed = _BOXED.get(default_desc)
            if boxed is not None:
                return boxed
            raise self.error(
                node, f"default has type {default_desc}, expected {item_desc}"
            )
        tuples = _is_tuple(item_desc) and _is_tuple(default_desc)
        if tuples or _OBJECT in {item_desc, default_desc}:
            return _OBJECT
        wider = _wider_number(item_desc, default_desc)
        if wider is not None:
            return wider
        if item_desc in _UNBOXED and _UNBOXED[item_desc] == default_desc:
            return item_desc
        if default_desc in _UNBOXED and _UNBOXED[default_desc] == item_desc:
            return default_desc
        if self._compatible(default_desc, item_desc):
            return item_desc
        if self._compatible(item_desc, default_desc):
            return default_desc
        raise self.error(
            node, f"default has type {default_desc}, expected {item_desc}"
        )

    def _resolve_next_iterator(self, node: ast.Call) -> tuple[str, str]:
        if node.keywords:
            raise self.error(node, "next() does not accept keyword arguments")
        if any(isinstance(arg, ast.Starred) for arg in node.args):
            raise self.error(node, "next() does not accept starred arguments")
        if not 1 <= len(node.args) <= 2:
            raise self.error(node, "next() expects 1 or 2 arguments")
        iter_desc = self._type_of(node.args[0])
        if iter_desc == "Lpy2apk/AsyncIterator;" or (
            iter_desc.startswith("L")
            and _internal_name(iter_desc) in self.async_generator_elements
        ):
            raise self.error(
                node, "next() does not accept an async iterator; use anext()"
            )
        if iter_desc.startswith("L") and iter_desc.endswith(";"):
            owner = _internal_name(iter_desc)
            if owner != "java/util/Iterator" and owner in self.generator_elements:
                return iter_desc, self.generator_elements[owner]
            if owner == "java/util/Iterator":
                items = _items_of(iter_desc)
                if items:
                    return iter_desc, items[0]
                return iter_desc, self.generator_elements.get(owner, _OBJECT)
        raise self.error(
            node,
            f"next() expects an iterator, got {iter_desc}; wrap an iterable with iter()",
        )

    def _next_call(self, node: ast.Call, emit: bool) -> str:
        iter_desc, item_desc = self._resolve_next_iterator(node)
        if len(node.args) == 1:
            if not emit:
                return item_desc
            _ = self._expression(node.args[0])
            owner = _internal_name(iter_desc)
            if owner == "java/util/Iterator":
                self._instruction(
                    "invokeinterface java/util/Iterator/next()Ljava/lang/Object; 1"
                )
            else:
                self._instruction(f"invokevirtual {owner}/next()Ljava/lang/Object;")
            return self._restore_yield_type(item_desc)
        default_desc = self._type_of(node.args[1])
        result_desc = self._unify_default_type(item_desc, default_desc, node.args[1])
        if not emit:
            return result_desc
        _ = self._expression(node.args[0])
        actual_default = self._expression(node.args[1])
        self._box(actual_default)
        self._instruction(
            "invokestatic py2apk/next_or"
            "(Ljava/util/Iterator;Ljava/lang/Object;)Ljava/lang/Object;"
        )
        if result_desc in _NUMBER_UNBOX_METHODS and item_desc != result_desc:
            self._instruction("checkcast java/lang/Number")
            self._instruction(
                f"invokevirtual java/lang/Number/{_NUMBER_UNBOX_METHODS[result_desc]}"
            )
            return result_desc
        return self._restore_yield_type(result_desc)

    # isinstance

    def _instance_classes(self, node: ast.expr) -> list[str]:
        if isinstance(node, ast.Tuple):
            return [name for item in node.elts for name in self._instance_classes(item)]
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
            return self._instance_classes(node.left) + self._instance_classes(node.right)
        if isinstance(node, ast.Name) and not self._is_shadowed(node.id):
            known = _INSTANCE_CLASSES.get(node.id) or BUILTIN_CLASSES.get(node.id)
            if known is not None:
                return [known]
        return [self._resolve_type_name(node)]

    def _isinstance_call(self, node: ast.Call, emit: bool) -> str:
        if len(node.args) != 2 or node.keywords:
            raise self.error(node, "isinstance() accepts a value and a class")
        classes = self._instance_classes(node.args[1])
        if not emit:
            return "Z"
        if _FLOAT_CLASS in classes:
            classes.remove(_FLOAT_CLASS)
            classes += ["java/lang/Double", "java/lang/Float"]
        if "py2apk/LookupError" in classes and (
            "java/lang/IndexOutOfBoundsException" not in classes
        ):
            classes.append("java/lang/IndexOutOfBoundsException")
        kind = self._expression(node.args[0])
        self._box(kind)
        held = self._hold_temp(_OBJECT)
        done = self._label("instance")
        for internal in classes:
            self._load_local(held)
            tested = _RUNTIME_CLASSES.get(internal)
            if tested is None:
                self._instruction(f"instanceof {internal}")
            else:
                self._instruction(f"invokestatic py2apk/{tested[0]}({_OBJECT})Z")
            if internal != classes[-1]:
                self._instruction("dup")
                self._instruction(f"ifne {done}")
                self._instruction("pop")
        self._instruction(f"{done}:", indented=False)
        return "Z"

    def _checked_class(self, test: ast.expr) -> tuple[str, str] | None:
        """Return the name and the type that ``isinstance(name, T)`` proves."""
        if (
            not isinstance(test, ast.Call)
            or not isinstance(test.func, ast.Name)
            or test.func.id != "isinstance"
            or len(test.args) != 2
            or not isinstance(test.args[0], ast.Name)
        ):
            return None
        name = test.args[0].id
        classes = self._instance_classes(test.args[1])
        local = self.locals.get(name)
        if local is None or len(classes) != 1:
            return None
        proved = _RUNTIME_CLASSES.get(classes[0], ("", classes[0]))[1]
        if not proved:
            return None
        wanted = "D" if proved == _FLOAT_CLASS else _descriptor(proved)
        listed = name in self.list_elements or not local[1].startswith("L")
        return None if listed or local[1] == wanted else (name, wanted)

    def _proved_place(self, name: str, wanted: str) -> tuple[int, str]:
        """Convert the local ``name`` to ``wanted``, and return its new place."""
        self._load_local(name)
        if wanted == "D":
            self._instruction("checkcast java/lang/Number")
            self._instruction("invokevirtual java/lang/Number/doubleValue()D")
        elif wanted == "Ljava/util/List;":
            self._instruction(f"invokestatic py2apk/as_list({_OBJECT}){wanted}")
        else:
            self._instruction(f"checkcast {_internal_name(wanted)}")
        return self.locals[self._hold_temp(wanted)]

    @contextmanager
    def _narrowed(
        self, test: ast.expr, users: list[ast.AST], *, emit: bool
    ) -> Generator[None, None, None]:
        """Give a name the type that ``isinstance`` proved, inside the block."""
        tests = test.values if isinstance(test, ast.BoolOp) else [test]
        if isinstance(test, ast.BoolOp) and isinstance(test.op, ast.Or):
            tests = []
        stored = {
            item.id
            for user in users
            for item in ast.walk(user)
            if isinstance(item, ast.Name) and isinstance(item.ctx, ast.Store)
        }
        saved: dict[str, tuple[int, str]] = {}
        for item in tests:
            found = self._checked_class(item)
            if found is None or found[0] in stored or self.generator_fields is not None:
                continue
            name, wanted = found
            saved.setdefault(name, self.locals[name])
            held = (self.locals[name][0], wanted)
            self.locals[name] = self._proved_place(name, wanted) if emit else held
        try:
            yield
        finally:
            self.locals.update(saved)

    # Statements


