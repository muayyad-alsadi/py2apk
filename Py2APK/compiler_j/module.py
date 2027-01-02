"""Module, class, method, import, and assignment lowering."""

from __future__ import annotations

import ast
import copy
import json
import math
import warnings
from collections import deque
from typing import TYPE_CHECKING, Any, ClassVar

import Py2APK.compiler_j.ast_util
import Py2APK.compiler_j.list_promotion
from Py2APK.compiler_j.base import _BodyScanState, _CompilerBase
from Py2APK.compiler_j.call_forms import (
    all_parameters,
    collect_module_constants,
    regular_parameters,
)
from Py2APK.compiler_j.comprehensions import _Run
from Py2APK.compiler_j.generators import (
    _async_iterator_slice,
    _context_manager_type,
    _has_yield,
    _is_contextmanager_def,
    _iterator_slice,
)
from Py2APK.compiler_j.generic import (
    _OBJECT,
    _conflict,
    _grown_list,
    _is_empty_container,
    _items_of,
    _map_items,
    _map_type,
    _mark_of,
    _tuple_items,
    _tuple_of,
)
from Py2APK.compiler_j.indexer import (
    _in_stdlib,
    _index_class,
    _indexed_module_name,
)
from Py2APK.compiler_j.infer import InferredField
from Py2APK.compiler_j.passes.facts import get_function_facts
from Py2APK.compiler_j.runtime import RUNTIME_METHODS
from Py2APK.compiler_j.types import (
    _ARRAY_LOAD,
    _ARRAY_STORE,
    _ASYNC_ITERATOR_DESCRIPTOR,
    _BOX_METHODS,
    _BOXED,
    _BUILTIN_TYPES,
    _DATACLASS_DECORATOR,
    _DATACLASS_FIELD_TYPES,
    _DATACLASS_MODULE,
    _HASH_SET,
    _JAVA_ITERATOR,
    _JSON_DUMPS,
    _JSON_MODULE,
    _JSON_OBJECT,
    _PY2APK_ASYNC_ITERABLE,
    _PY2APK_ASYNC_ITERATOR,
    _PY2APK_CALLABLE,
    _PY2APK_PROMISE,
    _STRING,
    _SUPER_INIT_PLACEMENT,
    _TYPE_LABELS,
    ORDER_METHODS,
    JasminCompilerError,
    LocalType,
    _await_generator_return,
    _constant_annotation_descriptor,
    _dataclass_default_message,
    _dataclass_options,
    _DataclassOptions,
    _DefaultField,
    _descriptor,
    _field_default,
    _function_type,
    _internal_name,
    _is_function_type,
    _is_literal_node,
    _is_mutable_literal,
    _is_none,
    _jvm_descriptor,
    _list_element,
    _MethodSignature,
    _module_constant_literal,
    _optional_member,
    _parameter_defaults,
    _project_constructor,
    _promise_type,
    _return_opcode,
    _super_receiver,
    _unboxed,
    math_method,
)


def _super_init_receiver(node: ast.AST) -> ast.Call | None:
    """Return the ``super(...)`` part of a ``super(...).__init__(...)`` call."""
    if not isinstance(node, ast.Call) or not isinstance(node.func, ast.Attribute):
        return None
    if node.func.attr != "__init__":
        return None
    return _super_receiver(node.func.value)


def _is_docstring(node: ast.stmt) -> bool:
    return (
        isinstance(node, ast.Expr)
        and isinstance(node.value, ast.Constant)
        and isinstance(node.value.value, str)
    )


def _first_super_init(body: list[ast.stmt]) -> ast.Call | None:
    """Return the call when it is the first statement after any docstring."""
    start = 1 if body and _is_docstring(body[0]) else 0
    first = body[start] if len(body) > start else None
    if not isinstance(first, ast.Expr):
        return None
    call = first.value
    if not isinstance(call, ast.Call) or _super_init_receiver(call) is None:
        return None
    return call


def _super_init_error(
    node: ast.AST, allowed: ast.Call | None
) -> tuple[ast.AST, str] | None:
    """Find a ``super().__init__`` call in ``node`` that cannot compile.

    ``allowed`` is the one call in a valid position. A nested class has its
    own constructors, so the search does not enter it.
    """
    pending = deque(ast.iter_child_nodes(node))
    while pending:
        child = pending.popleft()
        if isinstance(child, ast.ClassDef):
            continue
        pending.extend(ast.iter_child_nodes(child))
        receiver = _super_init_receiver(child)
        if receiver is None:
            continue
        if receiver.args or receiver.keywords:
            return child, (
                "super() with arguments is unsupported; call super().__init__(...)"
            )
        if child is not allowed:
            return child, _SUPER_INIT_PLACEMENT
    return None


def _optional_fields(node: ast.ClassDef) -> set[str]:
    """Return the names of the fields that have the type ``T | None``."""
    return {
        item.target.id
        for item in node.body
        if isinstance(item, ast.AnnAssign)
        and isinstance(item.target, ast.Name)
        and _optional_member(item.annotation) is not None
    }


_JSON_GETTERS = {
    _STRING: ("getString", _STRING),
    "I": ("getInt", "I"),
    "J": ("getLong", "J"),
    "F": ("getDouble", "D"),
    "D": ("getDouble", "D"),
    "Z": ("getBoolean", "Z"),
}
"""The method of ``org.json.JSONObject`` that reads each type, and its result."""


def _default_clinit_entries(
    signature: _MethodSignature,
) -> list[tuple[str, str, ast.expr, bool]]:
    return [
        (df.field_name, df.descriptor, df.expr, False)
        for df in signature.default_fields.values()
    ]


def _is_empty_dict_expr(node: ast.expr) -> bool:
    if isinstance(node, ast.Dict):
        return not node.keys
    return (
        isinstance(node, ast.Call)
        and isinstance(node.func, ast.Name)
        and node.func.id == "dict"
        and not node.args
        and not node.keywords
    )


def _rebind_signature_return(
    signature: _MethodSignature,
    result: str,
    *,
    owner: str | None = None,
) -> _MethodSignature:
    return _MethodSignature(
        signature.parameters,
        result,
        opcode=signature.opcode,
        owner=signature.owner if owner is None else owner,
        parameter_names=signature.parameter_names,
        parameter_defaults=dict(signature.parameter_defaults),
        posonly_count=signature.posonly_count,
        kwonly_count=signature.kwonly_count,
        vararg=signature.vararg,
        kwarg=signature.kwarg,
        default_fields=dict(signature.default_fields),
    )


class _ModuleBaseMixin(_CompilerBase):
    def _require_self_param(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> None:
        leading = (
            node.args.posonlyargs[0]
            if node.args.posonlyargs
            else (node.args.args[0] if node.args.args else None)
        )
        if leading is None or leading.arg != "self":
            raise self.error(node, "instance methods must begin with self")

    def _annotated_param_descriptor(
        self, argument: ast.arg, *, promoted: bool = False
    ) -> str:
        if argument.annotation is None:
            raise self.error(
                argument, f"parameter {argument.arg!r} requires a type annotation"
            )
        ann = (
            Py2APK.compiler_j.list_promotion.promote_list_annotation(argument.annotation)
            if promoted
            else argument.annotation
        )
        return self._annotation(ann)

    def _callable_return_descriptor(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef, *, has_self: bool
    ) -> str:
        if node.returns is None:
            kind_label = "methods" if has_self else "functions"
            raise self.error(node, f"{kind_label} require a return annotation")
        ret_ann = (
            Py2APK.compiler_j.list_promotion.promote_list_annotation(node.returns)
            if Py2APK.compiler_j.list_promotion.has_promoted_list_return(node)
            else node.returns
        )
        awaited = (
            _await_generator_return(node.returns, self.imports)
            if node.name == "__await__" and not _has_yield(node)
            else None
        )
        if awaited is not None:
            return _promise_type(self._annotation(awaited))
        return self._annotation(ret_ann)

    def _build_callable_signature(
        self,
        node: ast.FunctionDef | ast.AsyncFunctionDef,
        *,
        has_self: bool,
        opcode: str,
        owner: str,
    ) -> _MethodSignature:
        if has_self:
            self._require_self_param(node)
        regular, posonly_count, kwonly_count = regular_parameters(
            node.args, has_self=has_self
        )
        promoted = Py2APK.compiler_j.list_promotion.promoted_list_params_of(node)
        reg_params = [
            self._annotated_param_descriptor(arg, promoted=arg.arg in promoted)
            for arg in regular
        ]
        reg_names = [arg.arg for arg in regular]
        params = list(reg_params)
        names = list(reg_names)
        vararg: tuple[str, str] | None = None
        if node.args.vararg is not None:
            elem = self._annotated_param_descriptor(node.args.vararg)
            vararg = (node.args.vararg.arg, elem)
            params.append(_tuple_of(elem))
            names.append(node.args.vararg.arg)
        kwarg: tuple[str, str] | None = None
        if node.args.kwarg is not None:
            val = self._annotated_param_descriptor(node.args.kwarg)
            kwarg = (node.args.kwarg.arg, val)
            params.append(_map_type(_STRING, val))
            names.append(node.args.kwarg.arg)
        ret_descriptor = self._callable_return_descriptor(node, has_self=has_self)
        defaults, default_fields = _parameter_defaults(
            node,
            dict(zip(reg_names, reg_params, strict=True)),
            has_self=has_self,
            owner=self.class_internal,
            constants=getattr(self, "_module_constants", None),
            allow_non_literal=True,
        )
        return _MethodSignature(
            tuple(params),
            ret_descriptor,
            opcode=opcode,
            owner=owner,
            parameter_names=tuple(names),
            parameter_defaults=defaults,
            posonly_count=posonly_count,
            kwonly_count=kwonly_count,
            vararg=vararg,
            kwarg=kwarg,
            default_fields=default_fields,
        )

    def _method_signature(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> _MethodSignature:
        kind = Py2APK.compiler_j.ast_util.method_kind(node)
        if (
            node.decorator_list
            and not kind
            and not _is_contextmanager_def(node, self.imports)
        ):
            raise self.error(
                node,
                "the method decorators are @property, @<name>.setter, "
                "@<name>.deleter, @staticmethod, and @contextmanager",
            )
        if kind == "staticmethod":
            return self._parameter_signature(node)
        return self._build_callable_signature(
            node, has_self=True, opcode="invokevirtual", owner=""
        )

    def _function_signature(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> _MethodSignature:
        if node.decorator_list and not _is_contextmanager_def(node, self.imports):
            raise self.error(node, "function decorators are unsupported")
        return self._parameter_signature(node)

    def _parameter_signature(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> _MethodSignature:
        """Return the signature of a function that has no ``self``."""
        return self._build_callable_signature(
            node, has_self=False, opcode="invokestatic", owner=self.class_internal
        )

    def _constructor_signature(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> _MethodSignature:
        signature = self._method_signature(node)
        if signature.result != "V":
            raise self.error(node, "constructors must return None")
        return signature

    def _record_async_iter_return(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> None:
        if isinstance(node, ast.AsyncFunctionDef):
            return
        sliced = _async_iterator_slice(node.returns, self.imports)
        if sliced is not None:
            self.async_iter_returns[node.name] = self._annotation(sliced)

    def _validate_async_definition(
        self,
        node: ast.FunctionDef | ast.AsyncFunctionDef,
        *,
        method: bool,
    ) -> None:
        if node.decorator_list:
            raise self.error(node, "decorated async def is unsupported")
        if method and node.name == "__init__":
            raise self.error(node, "async def __init__ is unsupported")
        self._reject_bad_yields(node)
        self._reject_nested_async(node)

    def _reject_nested_async(self, node: ast.AST) -> None:
        for child in ast.walk(node):
            if child is not node and isinstance(child, ast.AsyncFunctionDef):
                raise self.error(child, "nested async def is unsupported")

    def _async_function_signature(
        self, node: ast.AsyncFunctionDef
    ) -> tuple[_MethodSignature, str]:
        return self._promise_signature(self._function_signature(node))

    def _async_method_signature(
        self, node: ast.AsyncFunctionDef
    ) -> tuple[_MethodSignature, str]:
        return self._promise_signature(self._method_signature(node))

    def _async_generator_element(self, node: ast.AsyncFunctionDef) -> str:
        if node.returns is None:
            raise self.error(node, "functions require a return annotation")
        _ = self._annotation(node.returns)
        sliced = _async_iterator_slice(node.returns, self.imports)
        element = (
            self._annotation(sliced)
            if sliced is not None
            else self._annotation(node.returns)
        )
        if element == "V":
            raise self.error(node, "async generator requires an element type")
        return element

    def _async_generator_signature(
        self, node: ast.AsyncFunctionDef, *, method: bool
    ) -> tuple[_MethodSignature, str]:
        base = (
            self._method_signature(node)
            if method
            else self._function_signature(node)
        )
        return base, self._async_generator_element(node)

    def _bind_async_generators(
        self, functions: list[ast.FunctionDef | ast.AsyncFunctionDef]
    ) -> None:
        serial = 0
        for function in functions:
            if not isinstance(function, ast.AsyncFunctionDef) or not _has_yield(
                function
            ):
                continue
            element = self._async_generator_element(function)
            serial += 1
            synthetic = f"{self.class_internal}$agen${serial}"
            self.async_generator_names[function.name] = synthetic
            self.async_generator_defs[synthetic] = element
            self.async_generator_elements[synthetic] = element
            current = self.methods[function.name]
            self.methods[function.name] = _rebind_signature_return(
                current,
                _descriptor(synthetic),
                owner=current.owner or self.class_internal,
            )

    def _promise_signature(
        self, base: _MethodSignature
    ) -> tuple[_MethodSignature, str]:
        return (
            _rebind_signature_return(
                base,
                _promise_type(base.result),
                owner=self.class_internal,
            ),
            base.result,
        )

    def _compile_executor_intrinsic(
        self, _node: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> None:
        signature = self.methods["executor"]
        self.method_result = signature.result
        self.instructions = []
        self._instruction(
            "getstatic py2apk$ExecutorHolder/instance "
            "Ljava/util/concurrent/ExecutorService;"
        )
        self._instruction("areturn")
        self.lines.append(f".method public static executor{signature.descriptor}")
        self.lines.append("    .limit stack 32")
        self.lines.append("    .limit locals 0")
        self.lines.extend(self.instructions)
        self.lines.append(".end method")
        self.lines.append("")
        self.extra_classes.extend(
            (
                ("py2apk$PoolThread.j", _POOL_THREAD_JASMIN),
                ("py2apk$DaemonFactory.j", _DAEMON_FACTORY_JASMIN),
                ("py2apk$PoolQueue.j", _POOL_QUEUE_JASMIN),
                ("py2apk$PoolReject.j", _POOL_REJECT_JASMIN),
                ("py2apk$PoolHelp.j", _POOL_HELP_JASMIN),
                ("py2apk$WarmUp.j", _WARM_UP_JASMIN),
                ("py2apk$ExecutorHolder.j", _EXECUTOR_HOLDER_JASMIN),
                *_IO_POOL_CLASSES,
                ("py2apk$LooperHolder.j", _LOOPER_HOLDER_JASMIN),
                ("py2apk$ErrorRef.j", _ERROR_REF_JASMIN),
                ("py2apk$ErrorReaper.j", _ERROR_REAPER_JASMIN),
                ("py2apk$TimerFactory.j", _TIMER_FACTORY_JASMIN),
                ("py2apk$TimerHolder.j", _TIMER_HOLDER_JASMIN),
                ("py2apk$Suspend.j", _SUSPEND_MARK_JASMIN),
                ("py2apk$Slots.j", _SLOTS_JASMIN),
                (
                    "AsyncIterator.j",
                    _async_interface_class("AsyncIterator", "__anext__()Lpy2apk/Promise;"),
                ),
                (
                    "AsyncIterable.j",
                    _async_interface_class("AsyncIterable", "__aiter__()Lpy2apk/AsyncIterator;"),
                ),
                (
                    "Ordered.j",
                    _async_interface_class("Ordered", "order_with(ILjava/lang/Object;)I"),
                ),
            )
        )


class _ModuleCoreMixin(_ModuleBaseMixin):
    STMT_HANDLERS: ClassVar[dict[type[Any], str]] = {
        ast.Assign: "_assign_statement",
        ast.AnnAssign: "_ann_assign",
        ast.AugAssign: "_augmented_assign",
        ast.Return: "_emit_return",
        ast.Import: "_import_statement",
        ast.ImportFrom: "_import_statement",
    }
    EXPR_HANDLERS: ClassVar[dict[type[Any], str]] = {
        ast.Name: "_load_name",
        ast.NamedExpr: "_named_value",
    }
    TYPE_HANDLERS: ClassVar[dict[type[Any], str]] = {
        ast.Name: "_type_of_name",
        ast.NamedExpr: "_type_of_named",
    }

    def _named_value(self, node: ast.NamedExpr) -> str:
        """Store the value of ``name := value``, and leave it on the stack."""
        target = node.target
        sink = self.list_sink
        descriptor = self._assigned_value(
            target, node.value, self._held_number(target)
        )
        self.list_sink = sink
        self._record_promise_store(target, node.value, descriptor, None)
        self._record_async_store(target, node.value, descriptor, None)
        self._store(target, descriptor)
        return self._load_name(ast.copy_location(ast.Name(target.id), target))

    def _type_of_named(self, node: ast.NamedExpr) -> str:
        """Return the type, and reserve the local for the code that reads it."""
        target = node.target
        grows = isinstance(node.value, ast.List) and target.id in self.mutable_lists
        descriptor = self._type_of(node.value)
        if target.id in self.locals:
            return self._type_of_name(target)
        if descriptor in {"V", "lambda"}:
            raise self.error(node, "the value of := needs a value type")
        self._check_new_local(target)
        if grows and descriptor.startswith("["):
            descriptor = _grown_list(self._sequence_element(descriptor) or "")
        self._track_local_list(target, descriptor)
        _ = self._new_local(target.id, _jvm_descriptor(descriptor))
        return descriptor

    def _check_new_local(self, target: ast.Name) -> None:
        if target.id not in self.locals and target.id in self.imported_constants:
            raise self.error(target, f"cannot reassign constant {target.id!r}")

    def _new_local(self, name: str, stored: str) -> tuple[int, str]:
        local = (self.next_local, stored)
        self.locals[name] = local
        self.next_local += 2 if stored in {"D", "J"} else 1
        if (
            self._stmt_depth > 0
            and self.generator_fields is None
            and local[0] not in self._born_slots
        ):
            self._born_slots.add(local[0])
            saved = self.instructions
            self.instructions = []
            self._emit_default(stored)
            self._instruction(f"{self._store_opcode(stored)} {local[0]}")
            self._born_inits.extend(self.instructions)
            self.instructions = saved
        return local

    def _import_statement(self, _node: ast.Import | ast.ImportFrom) -> None:
        """An import statement emits no instructions; names bind at module level."""

    def _assign_statement(self, node: ast.Assign) -> None:
        if len(node.targets) != 1:
            self._chained_assign(node.targets, node.value)
            return
        self._assign(node.targets[0], node.value)

    def _augmented_assign(self, node: ast.AugAssign) -> None:
        """Lower ``target op= value`` (in place for containers, assign otherwise)."""
        if self._container_augmented_assign(node):
            return
        if isinstance(node.target, ast.Name):
            load_target = ast.copy_location(
                ast.Name(node.target.id, ast.Load()), node.target
            )
            self._assign_augmented_value(node, node.target, load_target)
            return
        self._place_augmented_assign(node)

    def _assign_augmented_value(
        self, node: ast.AugAssign, store_target: ast.expr, load_target: ast.expr
    ) -> None:
        if isinstance(node.op, ast.BitOr) and not _is_empty_container(node.value):
            call = self._dunder_call(load_target, "__ior__", [node.value])
            if call is not None:
                if self._type_of(call) == "V":
                    _ = self._expression(call)
                else:
                    self._assign(store_target, call)
                return
        value = ast.copy_location(ast.BinOp(load_target, node.op, node.value), node)
        self._assign(store_target, value)

    if TYPE_CHECKING:
        def _property_access(
            self, target: ast.Attribute
        ) -> tuple[_MethodSignature, _MethodSignature] | None: ...

        def _emit_property_get(
            self, target: ast.Attribute, getter: _MethodSignature
        ) -> tuple[str | None, str]: ...

        def _emit_property_set(
            self,
            target: ast.Attribute,
            setter: _MethodSignature,
            recv_local: str | None,
            descriptor: str,
        ) -> None: ...

    def _container_augmented_assign(self, node: ast.AugAssign) -> bool:
        """Mutate growable ``ArrayList``, ``HashSet``, or ``Map`` in place."""
        read_target = copy.deepcopy(node.target)
        read_target.ctx = ast.Load()
        target_type = self._type_of(read_target)
        if _list_element(target_type) is not None and isinstance(
            node.op, (ast.Add, ast.Mult)
        ):
            self._list_augmented_assign(node, read_target)
            return True
        frozen = _mark_of(target_type) == "frozen"
        if target_type == _HASH_SET and not frozen and self._is_set_update(node):
            self._set_augmented_assign(node, read_target, target_type)
            return True
        if self._is_map(target_type):
            self._dict_augmented_assign(node, read_target, target_type)
            return True
        return False

    def _is_set_update(self, node: ast.AugAssign) -> bool:
        """Return whether ``s op= value`` changes the set ``s`` in place.

        Python does this only for another set. ``s |= d.keys()`` gives ``s`` a
        new set, so another name keeps the old one.
        """
        if not isinstance(node.op, ast.BitOr | ast.BitAnd | ast.Sub | ast.BitXor):
            return False
        if _is_empty_container(node.value):
            return ast.unparse(node.value) == "set()"
        return self._type_of(node.value) in {_HASH_SET, _OBJECT}

    def _emit_inplace_target(
        self, target: ast.expr, read_target: ast.expr, *, duplicate: bool
    ) -> tuple[str, tuple[ast.Attribute, _MethodSignature, str | None] | None]:
        """Evaluate ``target`` once and return ``(type, property_info)``."""
        if isinstance(target, ast.Attribute):
            prop = self._property_access(target)
            if prop is not None:
                getter, setter = prop
                recv_local, got_type = self._emit_property_get(target, getter)
                if duplicate:
                    self._instruction("dup")
                return got_type, (target, setter, recv_local)
        got_type = self._expression(read_target)
        return got_type, None

    def _finish_inplace_target(
        self,
        target_type: str,
        prop_info: tuple[ast.Attribute, _MethodSignature, str | None] | None,
    ) -> None:
        if prop_info is None:
            return
        attr_target, setter, recv_local = prop_info
        self._emit_property_set(attr_target, setter, recv_local, target_type)

    def _noop_inplace_target(
        self, target: ast.expr, read_target: ast.expr
    ) -> None:
        if isinstance(target, ast.Name):
            return
        target_type, prop_info = self._emit_inplace_target(
            target, read_target, duplicate=False
        )
        if prop_info is not None:
            self._finish_inplace_target(target_type, prop_info)
            return
        self._instruction("pop")

    def _list_augmented_assign(
        self, node: ast.AugAssign, read_target: ast.expr
    ) -> None:
        """Mutate a growable ``ArrayList`` in place for ``+=`` and ``*=``."""
        if isinstance(node.op, ast.Add):
            if _is_empty_container(node.value):
                self._noop_inplace_target(node.target, read_target)
                return
            emitted_type, prop_info = self._emit_inplace_target(
                node.target, read_target, duplicate=True
            )
            self._emit_collection(node.value, emitted_type)
            self._instruction(
                "invokevirtual java/util/ArrayList/addAll(Ljava/util/Collection;)Z"
            )
            self._instruction("pop")
            self._finish_inplace_target(emitted_type, prop_info)
            return
        count_type = self._type_of(node.value)
        if count_type not in {"I", "Z"}:
            raise self.error(node.value, "list *= requires an int count")
        emitted_type, prop_info = self._emit_inplace_target(
            node.target, read_target, duplicate=True
        )
        _ = self._expression(node.value)
        self._instruction(
            "invokestatic py2apk/list_irepeat(Ljava/util/ArrayList;I)V"
        )
        self._finish_inplace_target(emitted_type, prop_info)

    def _set_augmented_assign(
        self, node: ast.AugAssign, read_target: ast.expr, target_type: str
    ) -> None:
        """Mutate a ``HashSet`` in place for ``|=``, ``&=``, ``-=``, and ``^=``."""
        emitted_type, prop_info = self._emit_inplace_target(
            node.target, read_target, duplicate=True
        )
        self._emit_as(node.value, target_type)
        if self._item_of(target_type) == _OBJECT:
            self._emit_align(target_type)
        if isinstance(node.op, ast.BitOr):
            self._instruction(
                "invokevirtual java/util/HashSet/addAll(Ljava/util/Collection;)Z"
            )
            self._instruction("pop")
        elif isinstance(node.op, ast.BitAnd):
            self._instruction(
                "invokevirtual java/util/HashSet/retainAll(Ljava/util/Collection;)Z"
            )
            self._instruction("pop")
        elif isinstance(node.op, ast.Sub):
            self._instruction(
                "invokevirtual java/util/HashSet/removeAll(Ljava/util/Collection;)Z"
            )
            self._instruction("pop")
        else:
            self._instruction(
                "invokestatic py2apk/set_xor_update"
                "(Ljava/util/HashSet;Ljava/util/Collection;)V"
            )
        self._finish_inplace_target(emitted_type, prop_info)

    def _dict_augmented_assign(
        self, node: ast.AugAssign, read_target: ast.expr, target_type: str
    ) -> None:
        """Mutate a ``Map`` in place for ``|=``."""
        if not isinstance(node.op, ast.BitOr):
            raise self.error(node, "a dict only supports the |= merge operator")
        if _is_empty_dict_expr(node.value):
            self._noop_inplace_target(node.target, read_target)
            return
        rhs_type = self._type_of(node.value)
        if not self._is_map(rhs_type):
            raise self.error(
                node,
                f"cannot merge {target_type} and {rhs_type}; |= on dict needs a dict",
            )
        dst_key, dst_val = _map_items(target_type)
        src_key, src_val = _map_items(rhs_type)
        if (
            dst_key != _OBJECT
            and src_key != dst_key
            and not self._compatible(src_key, dst_key)
        ):
            raise self.error(
                node, f"dict |= key type {src_key} does not match {dst_key}"
            )
        if (
            dst_val != _OBJECT
            and src_val != dst_val
            and not self._compatible(src_val, dst_val)
        ):
            raise self.error(
                node, f"dict |= value type {src_val} does not match {dst_val}"
            )
        emitted_type, prop_info = self._emit_inplace_target(
            node.target, read_target, duplicate=True
        )
        _ = self._expression(node.value)
        if dst_key == _OBJECT:
            self._emit_align(target_type)
        self._instruction("invokeinterface java/util/Map/putAll(Ljava/util/Map;)V 2")
        self._finish_inplace_target(emitted_type, prop_info)

    def _place_augmented_assign(self, node: ast.AugAssign) -> None:
        """Lower non-set attribute/subscript augmented assignment with single eval."""
        target = node.target
        if isinstance(target, ast.Attribute):
            if isinstance(target.value, ast.Name):
                recv_name = target.value.id
            else:
                recv_name = self._hold_temp(self._expression(target.value))
            recv_store = ast.copy_location(ast.Name(recv_name, ast.Load()), target.value)
            recv_load = ast.copy_location(ast.Name(recv_name, ast.Load()), target.value)
            store_target: ast.expr = ast.copy_location(
                ast.Attribute(recv_store, target.attr, ast.Store()), target
            )
            load_target: ast.expr = ast.copy_location(
                ast.Attribute(recv_load, target.attr, ast.Load()), target
            )
        elif isinstance(target, ast.Subscript):
            if isinstance(target.value, ast.Name):
                recv_name = target.value.id
            else:
                recv_name = self._hold_temp(self._expression(target.value))
            if isinstance(target.slice, (ast.Name, ast.Constant)):
                idx_store: ast.expr = target.slice
                idx_load: ast.expr = copy.deepcopy(target.slice)
            else:
                idx_name = self._hold_temp(self._expression(target.slice))
                idx_store = ast.copy_location(ast.Name(idx_name, ast.Load()), target.slice)
                idx_load = ast.copy_location(ast.Name(idx_name, ast.Load()), target.slice)
            recv_store = ast.copy_location(ast.Name(recv_name, ast.Load()), target.value)
            recv_load = ast.copy_location(ast.Name(recv_name, ast.Load()), target.value)
            store_target = ast.copy_location(
                ast.Subscript(recv_store, idx_store, ast.Store()), target
            )
            load_target = ast.copy_location(
                ast.Subscript(recv_load, idx_load, ast.Load()), target
            )
        else:
            load_target = copy.deepcopy(target)
            load_target.ctx = ast.Load()
            self._assign_augmented_value(node, target, load_target)
            return
        self._assign_augmented_value(node, store_target, load_target)

    def _ann_assign(self, node: ast.AnnAssign) -> None:
        if node.value is None:
            self._declared_local(node)
            return
        descriptor = self._annotated_value(node.target, node.value, node)
        self._record_promise_store(
            node.target, node.value, descriptor, node.annotation
        )
        self._record_async_store(node.target, node.value, descriptor, node.annotation)
        self._store(node.target, descriptor)

    def _declared_local(self, node: ast.AnnAssign) -> None:
        """Lower ``name: T``. The local has its type before its first value."""
        declared = self._annotation(node.annotation)
        if not isinstance(node.target, ast.Name) or declared == "V":
            raise self.error(node, "an annotation with no value needs a name and a type")
        if node.target.id in self.locals:
            raise self.error(node, f"{node.target.id!r} already has a type")
        self._emit_default(declared)
        self._store(node.target, declared)

    def _annotated_value(
        self, target: ast.expr, value: ast.expr, node: ast.AnnAssign
    ) -> str:
        declared = self._annotation(node.annotation)
        if isinstance(value, ast.Lambda) and _is_function_type(declared):
            return self._emit_function_lambda(value, declared)
        declared = self._declared_list(target, declared)
        descriptor = self._assigned_value(target, value, declared)
        jvm = _jvm_descriptor(descriptor)
        if jvm == _jvm_descriptor(declared):
            if _conflict(jvm, _jvm_descriptor(declared)):
                raise self.error(node, f"the items of {jvm} do not match the annotation")
            return declared if _items_of(declared) else descriptor
        if jvm == "null" and declared.startswith(("L", "[")):
            return declared
        if jvm.startswith("L") and declared.startswith("L"):
            self._instruction(f"checkcast {_internal_name(declared)}")
            return declared
        raise self.error(
            node,
            f"assignment type {descriptor} does not match {declared}",
        )

    def _declared_list(self, target: ast.expr, declared: str) -> str:
        """Return the type of a list that the function changes."""
        if isinstance(target, ast.Attribute):
            _, field_type = self._field_place(target)
            element = _list_element(field_type)
            if element is not None and _tuple_items(declared) is None:
                return _grown_list(element)
            return declared
        if not isinstance(target, ast.Name) or target.id not in self.mutable_lists:
            return declared
        element = self._sequence_element(declared)
        if element is None or _tuple_items(declared) is not None:
            return declared
        return _grown_list(element)

    def _load_name(self, node: ast.Name) -> str:
        local = self.locals.get(node.id)
        if local is None:
            constant = self.imported_constants.get(node.id)
            if constant is not None:
                owner, field_name, descriptor = constant
                return self._load_static_field(owner, field_name, descriptor)
            math_value = self._math_constants.get(node.id)
            if math_value is not None:
                return self._expression(
                    ast.copy_location(ast.Constant(math_value), node)
                )
            return self._emit_function_ref(node)
        self._instruction(f"{self._load_opcode(local[1])} {local[0]}")
        element = self.list_elements.get(node.id)
        if element is not None:
            return _grown_list(element)
        return local[1]

    def _type_of_name(self, node: ast.Name) -> str:
        local = self.locals.get(node.id)
        if local is None:
            constant = self.imported_constants.get(node.id)
            if constant is not None:
                return constant[2]
            if node.id in self._math_constants:
                return "F"
            return _descriptor_of_function_ref(self, node)
        element = self.list_elements.get(node.id)
        if element is not None:
            return _grown_list(element)
        return local[1]

    def _module_constant(
        self,
        statement: ast.AnnAssign,
    ) -> tuple[str, str, ast.expr, bool] | None:
        if statement.value is None or not isinstance(statement.target, ast.Name):
            return None
        descriptor = _constant_annotation_descriptor(statement.annotation)
        if descriptor is None:
            descriptor = self._annotation(statement.annotation)
            if descriptor == "V":
                return None
            self._reject_module_await(statement)
            return statement.target.id, descriptor, statement.value, False
        resolved_value = self._resolve_math_const(statement.value)
        literal = _module_constant_literal(
            resolved_value, descriptor, self._module_constants
        )
        if literal is not None:
            return statement.target.id, descriptor, literal, True
        if _is_literal_node(statement.value) or _is_mutable_literal(statement.value):
            return None
        self._reject_module_await(statement)
        return statement.target.id, descriptor, statement.value, False

    @staticmethod
    def _is_ignored_module_stmt(statement: ast.stmt) -> bool:
        if isinstance(statement, ast.Pass):
            return True
        if isinstance(statement, ast.If):
            # An app has no ``__main__`` module, so this block never runs.
            return ast.unparse(statement.test) in {
                "__name__ == '__main__'",
                "'__main__' == __name__",
            }
        if isinstance(statement, ast.Expr) and isinstance(
            statement.value, ast.Constant
        ):
            return True
        if (
            isinstance(statement, ast.AnnAssign)
            and statement.value is None
            and isinstance(statement.target, ast.Name)
            and statement.target.id in _BUILTIN_TYPES
        ):
            return True
        return (
            isinstance(statement, ast.Assign)
            and len(statement.targets) == 1
            and isinstance(statement.targets[0], ast.Name)
            and statement.targets[0].id in _BUILTIN_TYPES
            and isinstance(statement.value, ast.Name)
        )

    def _collect_type_checking(self, body: list[ast.stmt]) -> None:
        for nested in body:
            if isinstance(nested, ast.Import | ast.ImportFrom):
                self._record_import(nested)
                continue
            if (
                isinstance(nested, ast.AnnAssign)
                and nested.value is None
                and isinstance(nested.target, ast.Name)
                and nested.target.id in _BUILTIN_TYPES
            ):
                continue
            raise self.error(
                nested,
                "TYPE_CHECKING blocks may contain only imports and builtin annotations",
            )

    def _collect_function_imports(self, node: ast.AST) -> None:
        for child in ast.iter_child_nodes(node):
            if isinstance(child, ast.Import | ast.ImportFrom):
                self._record_import(child)
            else:
                self._collect_function_imports(child)

    def _collect_class_imports(self, node: ast.ClassDef) -> None:
        self._collect_function_imports(node)

    def _prebind_local_classes(self) -> None:
        """Register module-local class names before resolving module statics."""
        has_module = any(
            isinstance(
                s,
                ast.FunctionDef | ast.AsyncFunctionDef | ast.AnnAssign,
            )
            for s in self.tree.body
        )
        if not has_module:
            return
        module_stem = (
            self.source.parent.name
            if self.source.name == "__init__.py"
            else self.source.stem
        )
        class_package = "/".join(filter(None, (self.package, module_stem)))
        for s in self.tree.body:
            if isinstance(s, ast.ClassDef):
                self.imports.setdefault(
                    s.name, "/".join(filter(None, (class_package, s.name)))
                )

    def _collect_module_members(
        self,
    ) -> tuple[
        list[ast.ClassDef],
        list[ast.FunctionDef | ast.AsyncFunctionDef],
        list[tuple[str, str, ast.expr, bool]],
    ]:
        self._prebind_local_classes()
        classes: list[ast.ClassDef] = []
        functions: list[ast.FunctionDef | ast.AsyncFunctionDef] = []
        constants: list[tuple[str, str, ast.expr, bool]] = []
        seen_constants: set[str] = set()
        for statement in self.tree.body:
            self._collect_module_statement(
                statement, classes, functions, constants, seen_constants
            )
        return classes, functions, constants

    def _collect_module_statement(
        self,
        statement: ast.stmt,
        classes: list[ast.ClassDef],
        functions: list[ast.FunctionDef | ast.AsyncFunctionDef],
        constants: list[tuple[str, str, ast.expr, bool]],
        seen_constants: set[str],
    ) -> None:
        if isinstance(statement, ast.Import | ast.ImportFrom):
            self._record_import(statement)
            return
        if isinstance(statement, ast.If) and self._is_type_checking(statement.test):
            self._collect_type_checking(statement.body)
            return
        if isinstance(statement, ast.ClassDef):
            classes.append(statement)
            self._collect_class_imports(statement)
            return
        if isinstance(statement, ast.FunctionDef | ast.AsyncFunctionDef):
            functions.append(statement)
            self._collect_function_imports(statement)
            return
        if isinstance(statement, ast.AnnAssign) and statement.value is not None:
            self._collect_module_constant(statement, constants, seen_constants)
            return
        if not self._is_ignored_module_stmt(statement):
            self._reject_module_await(statement)
            raise self.error(
                statement,
                f"unsupported module statement {type(statement).__name__}",
            )

    def _collect_module_constant(
        self,
        statement: ast.AnnAssign,
        constants: list[tuple[str, str, ast.expr, bool]],
        seen_constants: set[str],
    ) -> None:
        parsed = self._module_constant(statement)
        if parsed is None:
            self._reject_module_await(statement)
            raise self.error(
                statement,
                f"unsupported module statement {type(statement).__name__}",
            )
        if parsed[0] in seen_constants:
            raise self.error(statement, f"duplicate module constant {parsed[0]!r}")
        seen_constants.add(parsed[0])
        constants.append(parsed)

    def _reject_module_await(self, statement: ast.stmt) -> None:
        node = statement.value if isinstance(statement, ast.Expr) else statement
        for child in ast.walk(statement):
            if not isinstance(child, ast.Await):
                continue
            if not isinstance(child, _Run):
                raise self.error(node, "await is only supported inside async def")
            if self._uses_own_code(child):
                raise self.error(
                    node,
                    "asyncio.run at module level cannot run a coroutine of the"
                    " same module, because the module is not ready; call it in"
                    " a function",
                )

    def _uses_own_code(self, node: ast.AST) -> bool:
        """Return whether ``node`` names a function or a class of this module."""
        own = {
            item.name
            for item in self.tree.body
            if isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef)
        }
        return any(
            isinstance(child, ast.Lambda)
            or (isinstance(child, ast.Name) and child.id in own)
            for child in ast.walk(node)
        )

    def emit(self) -> str:
        self._math_constants: dict[str, float] = {}
        self._module_constants: dict[str, object] = collect_module_constants(
            self.tree
        )
        classes, functions, constants = self._collect_module_members()
        mod_stem = (
            self.source.parent.name
            if self.source.name == "__init__.py"
            else self.source.stem
        )
        Py2APK.compiler_j.list_promotion.compute_promoted_list_params(
            self.tree,
            project=self.project,
            catalog=self.catalog,
            owner="/".join(filter(None, (self.package, mod_stem))),
            imports=self.imports,
        )
        has_module = bool(functions or constants)
        if len(classes) == 1 and not has_module:
            self._compile_class(classes[0])
            return self._take_text()
        if not classes and not has_module:
            raise JasminCompilerError(f"{self.source}: expected a class or a function")
        saved_package = self.package
        _, is_multi_stdlib = self._prepare_emitted_classes(
            classes, constants, has_module, saved_package
        )
        primary = self._compile_module_text(functions, constants, has_module)
        if has_module:
            self.package = self.class_internal
        elif is_multi_stdlib:
            self.package = _indexed_module_name(self.source)
        primary = self._emit_extra_classes(classes, primary)
        self.package = saved_package
        return primary

    def _prepare_emitted_classes(
        self,
        classes: list[ast.ClassDef],
        constants: list[tuple[str, str, ast.expr, bool]],
        has_module: bool,
        saved_package: str,
    ) -> tuple[str, bool]:
        is_multi_stdlib = len(classes) != 1 and _in_stdlib(self.source)
        class_package = saved_package
        if has_module:
            module_stem = (
                self.source.parent.name
                if self.source.name == "__init__.py"
                else self.source.stem
            )
            class_package = "/".join(filter(None, (saved_package, module_stem)))
            for name, descriptor, _literal, _is_final in constants:
                self.imported_constants[name] = (class_package, name, descriptor)
        elif is_multi_stdlib:
            class_package = _indexed_module_name(self.source)
        for node in classes:
            self.imports.setdefault(
                node.name, "/".join(filter(None, (class_package, node.name)))
            )
        local_classes: dict[str, LocalType] = {}
        for node in classes:
            _index_class(node, class_package, self.imports, local_classes)
        for internal, local_type in local_classes.items():
            self.project.setdefault(internal, local_type)
            self.generator_elements.update(local_type.generators)
            self.async_generator_elements.update(local_type.async_generators)
        return class_package, is_multi_stdlib

    def _compile_module_text(
        self,
        functions: list[ast.FunctionDef | ast.AsyncFunctionDef],
        constants: list[tuple[str, str, ast.expr, bool]],
        has_module: bool,
    ) -> str:
        if not has_module:
            return ""
        self._compile_module(functions, constants)
        return self._take_text()

    def _emit_extra_classes(self, classes: list[ast.ClassDef], primary: str) -> str:
        for node in classes:
            self._compile_class(node)
            text = self._take_text()
            if not primary:
                primary = text
                continue
            self.extra_classes.append((self._class_output_filename(node), text))
        return primary

    def _class_output_filename(self, node: ast.ClassDef) -> str:
        filename = f"{node.name}.j"
        class_internal = "/".join(filter(None, (self.package, node.name)))
        sibling_module = self.source.with_name(f"{node.name}.py")
        if (
            filename == self.output.name
            or sibling_module.is_file()
            or node.name in self.colliding_class_names
            or any(name == filename for name, _text in self.extra_classes)
        ):
            return class_internal.replace("/", "$") + ".j"
        return filename

    def _take_text(self) -> str:
        text = "\n".join(self.lines)
        self.lines = []
        if text and not text.endswith("\n"):
            text += "\n"
        return text

    def _emit_clinit(
        self,
        entries: list[tuple[str, str, ast.expr, bool]],
        *,
        warm_pool: bool = False,
    ) -> None:
        """Write static fields for constants/defaults and emit ``<clinit>``."""
        if not entries and not warm_pool:
            return
        self.instructions = []
        self.locals = {}
        self.list_elements = {}
        self.promise_elements = {}
        self.async_elements = {}
        self.loops = []
        self.handlers = []
        self.regions = []
        self._born_inits = []
        self._born_slots = set()
        self._stmt_depth = 0
        self.next_local = 0
        for name, descriptor, value, is_final in entries:
            jvm_desc = _jvm_descriptor(descriptor)
            modifiers = "public static final" if is_final else "public static"
            self.lines.append(
                f".field {modifiers} {json.dumps(name)} {jvm_desc}"
            )
            self._emit_as(value, descriptor)
            self._instruction(
                f"putstatic {self.class_internal}/{name} {jvm_desc}"
            )
        if self._born_inits:
            self.instructions[:0] = self._born_inits
        if entries:
            self.lines.append("")
        if warm_pool:
            self._instruction("invokestatic py2apk/warm_pool()V")
        self._instruction("return")
        simple = all(
            is_final and isinstance(value, ast.Constant)
            for _name, _desc, value, is_final in entries
        )
        has_bytes = any(
            _jvm_descriptor(descriptor) == "[B"
            for _name, descriptor, _value, _is_final in entries
        )
        stack_limit = (4 if has_bytes else 2) if simple else 32
        self.lines.extend(
            (
                ".method static <clinit>()V",
                f"    .limit stack {stack_limit}",
                f"    .limit locals {self.next_local}",
                *self.instructions,
                ".end method",
                "",
            )
        )

    def _module_clinit_entries(
        self,
        functions: list[ast.FunctionDef | ast.AsyncFunctionDef],
        constants: list[tuple[str, str, ast.expr, bool]],
    ) -> list[tuple[str, str, ast.expr, bool]]:
        const_by_name = {entry[0]: entry for entry in constants}
        func_by_id = {id(fn): self.methods[fn.name] for fn in functions}
        entries: list[tuple[str, str, ast.expr, bool]] = []
        for stmt in self.tree.body:
            if (
                isinstance(stmt, ast.AnnAssign)
                and isinstance(stmt.target, ast.Name)
                and stmt.target.id in const_by_name
            ):
                entries.append(const_by_name.pop(stmt.target.id))
            elif (
                isinstance(stmt, ast.FunctionDef | ast.AsyncFunctionDef)
                and id(stmt) in func_by_id
            ):
                entries.extend(_default_clinit_entries(func_by_id[id(stmt)]))
        entries.extend(const_by_name.values())
        return entries

    def _compile_module(
        self,
        functions: list[ast.FunctionDef | ast.AsyncFunctionDef],
        constants: list[tuple[str, str, ast.expr, bool]],
    ) -> None:
        self._begin_type()
        self.class_name = (
            self.source.parent.name
            if self.source.name == "__init__.py"
            else self.source.stem
        )
        self.class_internal = "/".join(filter(None, (self.package, self.class_name)))
        for function in functions:
            if isinstance(function, ast.AsyncFunctionDef):
                self._validate_async_definition(function, method=False)
                if _has_yield(function):
                    signature, _element = self._async_generator_signature(
                        function, method=False
                    )
                else:
                    signature, element = self._async_function_signature(function)
                    self.promises[function.name] = element
                    self.async_defs.add(function.name)
            else:
                signature = self._function_signature(function)
                self._record_async_iter_return(function)
                self._record_promise_return(function.name, signature.result)
            self.methods[function.name] = signature
        self.project.setdefault(
            self.class_internal,
            LocalType(
                self.class_internal,
                None,
                (),
                dict(self.methods),
                static_fields={
                    name: descriptor for name, descriptor, _val, _fin in constants
                },
                promises=dict(self.promises),
                async_defs=set(self.async_defs),
                async_iter_returns=dict(self.async_iter_returns),
            ),
        )
        self._emit_type_header()
        warm = any(
            isinstance(f, ast.AsyncFunctionDef) for f in functions
        ) and not _in_stdlib(self.source)
        self._emit_clinit(
            self._module_clinit_entries(functions, constants), warm_pool=warm
        )
        self._emit_default_constructor(self.tree)
        self._bind_generators(functions)
        self._bind_context_managers(functions)
        self._bind_async_generators(functions)
        module_type = self.project.get(self.class_internal)
        if module_type is not None:
            module_type.methods = dict(self.methods)
            module_type.promises = dict(self.promises)
            module_type.async_defs = set(self.async_defs)
            module_type.async_generators = dict(self.async_generator_defs)
            module_type.async_iter_returns = dict(self.async_iter_returns)
        for function in functions:
            self._compile_method(function, constructor=False)

    @staticmethod
    def _is_type_checking(node: ast.expr) -> bool:
        return isinstance(node, ast.Name) and node.id == "TYPE_CHECKING"

    def _record_import(self, node: ast.Import | ast.ImportFrom) -> None:
        if isinstance(node, ast.ImportFrom):
            self._record_from_import(node)
            return
        for alias in node.names:
            if alias.name == "typing":
                continue
            dotted = "." in alias.name and alias.asname is None
            local_name = (
                alias.name.rsplit(".", 1)[-1]
                if dotted
                else alias.asname or alias.name.split(".", 1)[0]
            )
            if not self._bind_module(alias.name, local_name, node):
                raise self.error(node, self._missing_import(alias.name))
            if dotted:
                self.dotted_modules[alias.name] = self.imports[local_name]

    def _record_from_import(self, node: ast.ImportFrom) -> None:
        if node.module == "__future__":
            if any(alias.name != "annotations" for alias in node.names):
                raise self.error(node, "only __future__.annotations is supported")
            return
        if node.module in {"typing", "collections.abc"}:
            self._record_type_alias_import(node)
            return
        if node.module == "dataclasses":
            self._record_dataclass_import(node)
            return
        if node.module == _JSON_MODULE:
            self._record_json_import(node)
            return
        if any(alias.name == "*" for alias in node.names):
            raise self.error(node, "wildcard imports are unsupported")

        if node.level:
            if node.level != 1 or not node.module:
                raise self.error(
                    node, "only same-package relative imports are supported"
                )
            self._record_relative_import(node, node.module)
            return
        if not node.module:
            raise self.error(node, "import must name a module")

        if node.module == "math" and "math" not in self.project:
            self._bind_math_from_import(node)
            return

        if self._bind_module_names(node):
            return
        module_internal = node.module.replace(".", "/")
        for alias in node.names:
            local_name = alias.asname or alias.name
            self.imports[local_name] = f"{module_internal}/{alias.name}"

    def _record_dataclass_import(self, node: ast.ImportFrom) -> None:
        for alias in node.names:
            if alias.name in {"asdict", "field"}:
                continue
            if alias.name != "dataclass":
                raise self.error(
                    node,
                    "only dataclasses.dataclass, field, and asdict are supported",
                )
            self.imports[alias.asname or alias.name] = _DATACLASS_DECORATOR

    def _record_json_import(self, node: ast.ImportFrom) -> None:
        for alias in node.names:
            name = alias.asname or alias.name
            if alias.name == "dumps":
                self.imports[name] = _JSON_DUMPS
            elif alias.name == "loads":
                self.imported_functions[name] = (_JSON_MODULE, alias.name)
            elif alias.name == "JSONDecodeError":
                self.imports[name] = f"{_JSON_MODULE}/{alias.name}"
            else:
                raise self.error(node, f"unsupported import json.{alias.name}")

    def _record_type_alias_import(self, node: ast.ImportFrom) -> None:
        if node.module == "typing":
            self._record_typing_import(node)
            return
        self._record_abc_import(node)

    def _record_typing_import(self, node: ast.ImportFrom) -> None:
        allowed = {"TYPE_CHECKING", "cast", "Callable", "Any"}
        for alias in node.names:
            if alias.name not in allowed:
                raise self.error(
                    node,
                    "only typing.TYPE_CHECKING, typing.cast, typing.Any, and "
                    "typing.Callable are supported",
                )
            if alias.name != "Callable":
                continue
            self.imports[alias.asname or alias.name] = _PY2APK_CALLABLE

    def _record_abc_import(self, node: ast.ImportFrom) -> None:
        for alias in node.names:
            local_name = alias.asname or alias.name
            if alias.name in {"Iterator", "Generator"}:
                self.imports[local_name] = _JAVA_ITERATOR
                continue
            if alias.name == "AsyncIterator":
                self.imports[local_name] = _PY2APK_ASYNC_ITERATOR
                continue
            if alias.name == "AsyncIterable":
                self.imports[local_name] = _PY2APK_ASYNC_ITERABLE
                continue
            if alias.name == "Callable":
                self.imports[local_name] = _PY2APK_CALLABLE
                continue
            raise self.error(
                node,
                "only collections.abc.Iterator, Generator, AsyncIterator, "
                "AsyncIterable, and Callable are supported",
            )

    def _resolve_math_const(self, expr: ast.expr) -> ast.expr:
        """Resolve imported or aliased math float constants to ``ast.Constant``."""
        math_values = {
            "pi": math.pi,
            "e": math.e,
            "tau": math.tau,
            "inf": math.inf,
            "nan": math.nan,
        }
        target = expr.operand if (
            isinstance(expr, ast.UnaryOp) and isinstance(expr.op, ast.USub)
        ) else expr
        negate = target is not expr
        value: float | None = None
        if isinstance(target, ast.Name) and target.id in self._math_constants:
            value = self._math_constants[target.id]
        elif (
            isinstance(target, ast.Attribute)
            and isinstance(target.value, ast.Name)
            and self.imports.get(target.value.id) == "java/lang/Math"
            and target.attr in math_values
        ):
            value = math_values[target.attr]
        if value is None:
            return expr
        return ast.copy_location(ast.Constant(-value if negate else value), expr)

    def _bind_math_from_import(self, node: ast.ImportFrom) -> None:
        math_constants = {
            "pi": math.pi,
            "e": math.e,
            "tau": math.tau,
            "inf": math.inf,
            "nan": math.nan,
        }
        math_predicates = {"isinf", "isnan", "isfinite"}
        for alias in node.names:
            local = alias.asname or alias.name
            if alias.name in math_constants:
                self._math_constants[local] = math_constants[alias.name]
                continue
            if alias.name in math_predicates:
                self.imported_functions[local] = ("math", alias.name)
                continue
            row = math_method(alias.name)
            if row is None:
                raise self.error(node, f"unsupported import math.{alias.name}")
            self.imported_functions[local] = ("java/lang/Math", row[0])
            if row[2]:
                self.math_force_double.add(local)

    def _bind_module(self, module: str, local_name: str, node: ast.AST) -> bool:
        _ = node
        if module == "dataclasses":
            self.imports[local_name] = _DATACLASS_MODULE
            return True
        if module == _JSON_MODULE:
            self.imports[local_name] = _JSON_MODULE
            return True
        internal = module.replace(".", "/")
        if module == "math" and "math" not in self.project:
            self.imports[local_name] = "java/lang/Math"
            return True
        if internal not in self.project:
            return False
        self.imports[local_name] = internal
        return True

    def _record_relative_import(self, node: ast.ImportFrom, module: str) -> None:
        """Bind the classes, functions, and constants of a sibling module."""
        *folders, stem = module.split(".")
        holder = "/".join(filter(None, (self.package, *folders)))
        internal = "/".join(filter(None, (holder, stem)))
        members: list[ast.alias] = []
        for alias in node.names:
            direct = "/".join(filter(None, (holder, alias.name)))
            if f"{internal}/{alias.name}" not in self.project and (
                direct in self.project or alias.name == stem
            ):
                self.imports[alias.asname or alias.name] = direct
                continue
            members.append(alias)
        if not members:
            return
        absolute = ast.ImportFrom(internal.replace("/", "."), members, 0)
        if not self._bind_module_names(ast.copy_location(absolute, node)):
            raise self.error(node, f"unsupported import .{module}.{members[0].name}")

    def _bind_module_names(self, node: ast.ImportFrom) -> bool:
        if node.module is None:
            return False
        internal = node.module.replace(".", "/")
        found = self.project.get(internal)
        if found is None:
            return False
        for alias in node.names:
            local_name = alias.asname or alias.name
            if node.module == "asyncio" and alias.name in {
                "to_thread",
                "create_task",
                "run",
                "ensure_future",
                "gather",
            }:
                continue
            method = found.methods.get(alias.name)
            if method is not None and method.opcode == "invokestatic":
                self.imported_functions[local_name] = (internal, alias.name)
                continue
            field_descriptor = found.static_fields.get(alias.name)
            if field_descriptor is not None:
                self.imported_constants[local_name] = (
                    internal,
                    alias.name,
                    field_descriptor,
                )
                continue
            class_internal = self._imported_class_target(internal, alias.name)
            if class_internal is None:
                raise self.error(node, f"unsupported import {node.module}.{alias.name}")
            self.imports[local_name] = class_internal
        return True

    def _imported_class_target(self, internal: str, name: str) -> str | None:
        reexported = self._reexported_type(internal, name)
        if reexported is not None:
            return reexported
        qualified = f"{internal}/{name}"
        if qualified in self.project:
            return qualified
        return name if name in self.project else None

    def _missing_import(self, name: str) -> str:
        from Py2APK.module_resolve import describe_search

        return f"unsupported import {name!r}; looked in {describe_search(name, self.project_root)}"

    def _begin_type(self) -> None:
        self.fields = {}
        self.methods = {}
        self.promises = {}
        self.async_defs = set()
        self.async_serial = 0
        self.async_generator_names = {}
        self.async_generator_defs = {}
        self.async_elements = {}
        self.async_iter_returns = {}
        self.super_bridges = {}
        self.generator_names = {}
        self.context_names = {}
        self.context_elements = {}
        self.lines = []
        self.super_internal = "java/lang/Object"

    def _emit_type_header(self) -> None:
        self.lines.extend(
            (f".source {self.source.name}", f".class public {self.class_internal}")
        )
        self.lines.append(f".super {self.super_internal}")

    def _bind_base(self, node: ast.ClassDef) -> list[str]:
        """Set the base class, or return the interface that the class names."""
        if len(node.bases) > 1:
            raise self.error(node, "multiple base declarations are unsupported")
        if not node.bases:
            return []
        base = self._resolve_type_name(node.bases[0])
        if base in self._interface_bases(base):
            return [base]
        self.super_internal = base
        return []

    def _validate_class_header(
        self, node: ast.ClassDef
    ) -> _DataclassOptions | None:
        dc_options = _dataclass_options(node, self.imports)
        if node.keywords or (node.decorator_list and dc_options is None):
            raise self.error(
                node, "class decorators and class keywords are unsupported"
            )
        if dc_options is not None and node.bases:
            raise self.error(node, "dataclass inheritance is unsupported")
        return dc_options

    def _collect_class_ann_assign(
        self,
        item: ast.AnnAssign,
        *,
        is_dataclass: bool,
        constants: list[tuple[str, str, ast.expr, bool]],
        dc_defaults: dict[str, ast.Constant],
        seen_default: bool,
    ) -> bool:
        if not isinstance(item.target, ast.Name):
            raise self.error(item, "fields must be uninitialized annotated names")
        if is_dataclass:
            return self._record_dataclass_field(item, dc_defaults, seen_default)
        if item.value is not None:
            kind = self._annotation(item.annotation)
            constants.append((item.target.id, kind, item.value, True))
            return seen_default
        self._declare_field(item, item.target.id)
        return seen_default

    def _register_class_function(
        self,
        item: ast.FunctionDef | ast.AsyncFunctionDef,
        constants: list[tuple[str, str, ast.expr, bool]],
    ) -> None:
        signature = self._class_member_signature(item)
        constants.extend(_default_clinit_entries(signature))
        if item.name == "__init__":
            return
        kind = Py2APK.compiler_j.ast_util.method_kind(item)
        if kind == "setter":
            if len(signature.parameters) != 1 or signature.result != "V":
                raise self.error(
                    item, "a property setter takes one value and returns None"
                )
            key = f"$set${item.name}"
        elif kind == "deleter":
            if signature.parameters or signature.result != "V":
                raise self.error(
                    item,
                    "a property deleter takes no arguments and returns None",
                )
            key = f"$del${item.name}"
        else:
            key = item.name
        self.methods[key] = signature

    def _collect_class_members(
        self, node: ast.ClassDef, *, is_dataclass: bool
    ) -> tuple[
        list[ast.FunctionDef | ast.AsyncFunctionDef],
        list[tuple[str, str, ast.expr, bool]],
        dict[str, ast.Constant],
    ]:
        functions: list[ast.FunctionDef | ast.AsyncFunctionDef] = []
        constants: list[tuple[str, str, ast.expr, bool]] = []
        dc_defaults: dict[str, ast.Constant] = {}
        seen_default = False
        for item in node.body:
            if isinstance(item, ast.AnnAssign):
                seen_default = self._collect_class_ann_assign(
                    item,
                    is_dataclass=is_dataclass,
                    constants=constants,
                    dc_defaults=dc_defaults,
                    seen_default=seen_default,
                )
            elif isinstance(item, ast.FunctionDef | ast.AsyncFunctionDef):
                functions.append(item)
                self._register_class_function(item, constants)
            elif isinstance(item, ast.Pass) or (
                isinstance(item, ast.Expr) and isinstance(item.value, ast.Constant)
            ):
                continue
            else:
                raise self.error(
                    item, f"unsupported class member {type(item).__name__}"
                )
        return functions, constants, dc_defaults

    def _emit_class_header_and_fields(self, interfaces: list[str]) -> None:
        self._emit_type_header()
        for interface in interfaces:
            self.lines.append(f".implements {interface}")
        self.lines.append("")
        for name, descriptor in self.fields.items():
            # Jasmin 3.0.3's grammar requires field declarations to use a
            # quoted string token for the field name.
            self.lines.append(f".field public {json.dumps(name)} {descriptor}")
        if self.fields:
            self.lines.append("")

    def _compile_class(self, node: ast.ClassDef) -> None:
        dc_options = self._validate_class_header(node)
        is_dataclass = dc_options is not None
        self._begin_type()
        self.class_name = node.name
        self.class_internal = "/".join(filter(None, (self.package, node.name)))

        interfaces = self._bind_base(node)
        functions, constants, dc_defaults = self._collect_class_members(
            node, is_dataclass=is_dataclass
        )

        self._add_implicit_async_interfaces(interfaces)
        if self._has_own_order():
            interfaces.append("py2apk/Ordered")
        self._emit_class_header_and_fields(interfaces)
        warm = any(
            isinstance(f, ast.AsyncFunctionDef) for f in functions
        ) and not _in_stdlib(self.source)
        self._emit_clinit(constants, warm_pool=warm)

        self._emit_class_constructors(node, functions, dc_options, dc_defaults)
        self._bind_generators(functions)
        self._bind_context_managers(functions)
        self._bind_async_generators(functions)
        for function in functions:
            if function.name != "__init__":
                self._compile_method(function, constructor=False)
        self._emit_async_aiter_bridge()
        self._emit_object_bridges()
        self._emit_order_bridge()

    def _has_property(self, owner: str, name: str) -> bool:
        seen: set[str] = set()
        current = owner
        while current and current not in seen:
            seen.add(current)
            local = self.project.get(current)
            if local is None:
                return False
            if name in local.properties:
                return True
            current = local.base or ""
        return False

    def _declare_field(self, item: ast.AnnAssign, name: str) -> None:
        """Add a field. A base class can own a field that the code only sets."""
        if isinstance(item, InferredField):
            inherited = self._instance_field(self.super_internal, name)
            if inherited is not None or self._has_property(self.class_internal, name):
                local = self.project.get(self.class_internal)
                if local is not None:
                    _ = local.fields.pop(name, None)
                return
        self.fields[name] = self._annotation(item.annotation)

    def _emit_object_bridges(self) -> None:
        """Let Java call ``__str__``, ``__eq__``, and ``__hash__``."""
        text = "__str__" if "__str__" in self.methods else "__repr__"
        bridges = (
            (text, "toString", "", _STRING, "areturn"),
            ("__hash__", "hashCode", "", "I", "ireturn"),
            ("__eq__", "equals", "Ljava/lang/Object;", "Z", "ireturn"),
        )
        for name, java_name, parameters, result, opcode in bridges:
            method = self.methods.get(name)
            if method is None or method.result != result or java_name in self.methods:
                continue
            if len(method.parameters) != len(parameters[:1]):
                continue
            self.lines.append(f".method public {java_name}({parameters}){result}")
            self.lines.append("    .limit stack 2")
            self.lines.append("    .limit locals 2")
            if parameters and method.parameters != (parameters,):
                wanted = _internal_name(method.parameters[0])
                self.lines.extend(
                    (
                        "    aload_1",
                        f"    instanceof {wanted}",
                        "    ifne L_same",
                        "    iconst_0",
                        "    ireturn",
                        "L_same:",
                    )
                )
            self.lines.append("    aload_0")
            if parameters:
                self.lines.append("    aload_1")
                self.lines.append(
                    f"    checkcast {_internal_name(method.parameters[0])}"
                )
            self.lines.append(
                f"    invokevirtual {self.class_internal}/{name}{method.descriptor}"
            )
            self.lines.append(f"    {opcode}")
            self.lines.append(".end method")
            self.lines.append("")

    def _has_own_order(self) -> bool:
        return any(name in self.methods for name in ORDER_METHODS)

    def _emit_order_bridge(self) -> None:
        """Let ``py2apk`` call ``__lt__`` and the other order methods.

        The result is 1 for true, 0 for false, and 2 for ``NotImplemented``.
        """
        if not self._has_own_order():
            return
        self.lines.extend(
            (
                ".method public order_with(ILjava/lang/Object;)I",
                "    .limit stack 5",
                "    .limit locals 3",
            )
        )
        for index, name in enumerate(ORDER_METHODS):
            method = self._order_method(self.class_internal, name)
            if method is None or len(method.parameters) != 1:
                continue
            if method.result not in {"Z", _BOXED["Z"]}:
                continue
            self.lines.extend(
                (
                    "    iload_1",
                    f"    iconst_{index}",
                    f"    if_icmpne L_next{index}",
                    *_checked_other(method.parameters[0]),
                    f"    invokevirtual {self.class_internal}/{name}{method.descriptor}",
                )
            )
            if method.result != "Z":
                self.lines.extend(
                    (
                        "    dup",
                        "    ifnull L_none",
                        "    invokevirtual java/lang/Boolean/booleanValue()Z",
                    )
                )
            self.lines.extend(("    ireturn", f"L_next{index}:"))
        self.lines.extend(
            (
                "    aconst_null",
                "L_none:",
                "    pop",
                "    iconst_2",
                "    ireturn",
                ".end method",
                "",
            )
        )

    def _implicit_async_interfaces(self) -> list[str]:
        interfaces: list[str] = []
        if self._async_iterator_element(self.class_internal) is not None:
            interfaces.append(_PY2APK_ASYNC_ITERATOR)
        if self._async_protocol(self.class_internal) is not None:
            interfaces.append(_PY2APK_ASYNC_ITERABLE)
        return interfaces

    def _add_implicit_async_interfaces(self, interfaces: list[str]) -> None:
        for interface in self._implicit_async_interfaces():
            if interface not in interfaces:
                interfaces.append(interface)

    def _emit_async_aiter_bridge(self) -> None:
        info = self._async_protocol(self.class_internal)
        if info is None:
            return
        aiter_method = self.methods.get("__aiter__")
        if aiter_method is None:
            if self._async_iterator_element(self.class_internal) is None:
                return
            self.lines.extend(
                (
                    ".method public __aiter__()Lpy2apk/AsyncIterator;",
                    "    .limit stack 1",
                    "    .limit locals 1",
                    "    aload_0",
                    "    areturn",
                    ".end method",
                    "",
                )
            )
            return
        if aiter_method.result == _ASYNC_ITERATOR_DESCRIPTOR:
            return
        self.lines.extend(
            (
                ".method public __aiter__()Lpy2apk/AsyncIterator;",
                "    .limit stack 1",
                "    .limit locals 1",
                "    aload_0",
                f"    invokevirtual {self.class_internal}/__aiter__(){aiter_method.result}",
                "    checkcast py2apk/AsyncIterator",
                "    areturn",
                ".end method",
                "",
            )
        )

    def _class_member_signature(
        self, item: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> _MethodSignature:
        if isinstance(item, ast.AsyncFunctionDef):
            self._validate_async_definition(item, method=True)
            if _has_yield(item):
                signature, _element = self._async_generator_signature(item, method=True)
            else:
                signature, element = self._async_method_signature(item)
                self.promises[item.name] = element
                self.async_defs.add(item.name)
        else:
            signature = self._method_signature(item)
            self._record_async_iter_return(item)
            self._record_promise_return(item.name, signature.result)
        return _rebind_signature_return(
            signature, signature.result, owner=self.class_internal
        )

    def _record_promise_return(self, name: str, result: str) -> None:
        if result == _descriptor(_PY2APK_PROMISE):
            items = _items_of(result)
            if items:
                self.promises[name] = items[0]

    def _emit_class_constructors(
        self,
        node: ast.ClassDef,
        functions: list[ast.FunctionDef | ast.AsyncFunctionDef],
        dc_options: _DataclassOptions | None,
        dc_defaults: dict[str, ast.Constant],
    ) -> None:
        constructors = [
            function
            for function in functions
            if isinstance(function, ast.FunctionDef) and function.name == "__init__"
        ]
        if dc_options is not None and dc_options.init:
            self._emit_dataclass(node, functions, dc_defaults)
            return
        if len(constructors) > 1:
            raise self.error(node, "multiple constructors are unsupported")
        if not constructors:
            self._emit_default_constructor(node)
            return
        if _has_yield(constructors[0]):
            raise self.error(constructors[0], "yield is unsupported in a constructor")
        ctor_signature = self._constructor_signature(constructors[0])
        local = self.project.get(self.class_internal)
        if local is not None:
            local.constructor = ctor_signature.parameters
            local.constructor_names = ctor_signature.parameter_names
            local.constructor_defaults = dict(ctor_signature.parameter_defaults)
            local.constructor_posonly_count = ctor_signature.posonly_count
            local.constructor_kwonly_count = ctor_signature.kwonly_count
            local.constructor_vararg = ctor_signature.vararg
            local.constructor_kwarg = ctor_signature.kwarg
            local.constructor_default_fields = dict(ctor_signature.default_fields)
        self._compile_method(constructors[0], constructor=True)

    def _record_dataclass_field(
        self,
        item: ast.AnnAssign,
        dc_defaults: dict[str, ast.Constant],
        seen_default: bool,
    ) -> bool:
        if not isinstance(item.target, ast.Name):
            raise self.error(item, "fields must be uninitialized annotated names")
        name = item.target.id
        if name in self.fields:
            raise self.error(item, f"duplicate dataclass field {name!r}")
        descriptor = self._annotation(item.annotation)
        if descriptor == "V":
            raise self.error(item.annotation, "a dataclass field cannot be None")
        if item.value is None:
            if seen_default:
                raise self.error(
                    item, f"non-default dataclass field {name!r} follows default field"
                )
            self.fields[name] = descriptor
            return seen_default
        resolved = self._resolve_math_const(item.value)
        if resolved is not item.value:
            item = copy.copy(item)
            item.value = resolved
        default = _field_default(item, descriptor)
        if default is None:
            raise self.error(item.value, _dataclass_default_message(name))
        self.fields[name] = descriptor
        dc_defaults[name] = default
        return True

    def _emit_dataclass(
        self,
        node: ast.ClassDef,
        functions: list[ast.FunctionDef | ast.AsyncFunctionDef],
        dc_defaults: dict[str, ast.Constant],
    ) -> None:
        """Write the constructor and ``from_json``, and record the class."""
        for function in functions:
            if function.name in {"__init__", "from_json"}:
                raise self.error(function, f"dataclass cannot define {function.name}")
        dc_fields = list(self.fields.items())
        self._emit_dataclass_constructor(node, dc_fields)
        if all(_unboxed(kind) in _DATACLASS_FIELD_TYPES for _, kind in dc_fields):
            self.methods["from_json"] = _MethodSignature(
                (_STRING,),
                f"L{self.class_internal};",
                opcode="invokestatic",
                owner=self.class_internal,
                parameter_names=("text",),
            )
            self._emit_dataclass_from_json(
                dc_fields, dc_defaults, _optional_fields(node)
            )
        known = self.project.get(self.class_internal)
        self.project[self.class_internal] = LocalType(
            self.class_internal,
            None,
            tuple(descriptor for _, descriptor in dc_fields),
            dict(self.methods),
            {},
            dict(self.fields),
            constructor_names=tuple(name for name, _ in dc_fields),
            constructor_defaults=dc_defaults,
            is_dataclass=True,
            promises=dict(self.promises),
            async_defs=set(self.async_defs),
            async_iter_returns=dict(self.async_iter_returns),
            properties=known.properties if known is not None else set(),
            setters=known.setters if known is not None else set(),
            deleters=known.deleters if known is not None else set(),
        )

    def _emit_dataclass_constructor(
        self, node: ast.ClassDef, dc_fields: list[tuple[str, str]]
    ) -> None:
        params = "".join(descriptor for _, descriptor in dc_fields)
        base_call = self._implicit_super_init(node)
        self.lines.append(f".method public <init>({params})V")
        self.lines.append(f"    .limit stack {max(4, len(base_call) - 1)}")
        wide = sum(descriptor in {"D", "J"} for _, descriptor in dc_fields)
        self.lines.append(f"    .limit locals {1 + len(dc_fields) + wide}")
        self.lines.extend(base_call)
        slot = 1
        for name, descriptor in dc_fields:
            self.lines.append("    aload_0")
            self.lines.append(f"    {self._load_opcode(descriptor)} {slot}")
            self.lines.append(
                f"    putfield {self.class_internal}/{name} {descriptor}"
            )
            slot += 2 if descriptor in {"D", "J"} else 1
        after = self.methods.get("__post_init__")
        if after is not None:
            self.lines.append("    aload_0")
            self.lines.append(
                f"    invokevirtual {self.class_internal}/__post_init__"
                f"{after.descriptor}"
            )
        self.lines.append("    return")
        self.lines.append(".end method")
        self.lines.append("")

    def _emit_dataclass_from_json(
        self,
        dc_fields: list[tuple[str, str]],
        dc_defaults: dict[str, ast.Constant],
        optional: set[str],
    ) -> None:
        params = "".join(descriptor for _, descriptor in dc_fields)
        words = sum(2 if kind in {"D", "J"} else 1 for _, kind in dc_fields)
        stack_limit = words + 4
        self.lines.append(
            f".method public static from_json({_STRING})L{self.class_internal};"
        )
        self.lines.append(f"    .limit stack {stack_limit}")
        self.lines.append("    .limit locals 2")
        self.lines.append(f"    new {_JSON_OBJECT}")
        self.lines.append("    dup")
        self.lines.append("    aload_0")
        self.lines.append(
            f"    invokespecial {_JSON_OBJECT}/<init>({_STRING})V"
        )
        self.lines.append("    astore_1")
        self.lines.append(f"    new {self.class_internal}")
        self.lines.append("    dup")
        for name, descriptor in dc_fields:
            saved = self.instructions
            self.instructions = []
            self._emit_json_field_read(
                name, descriptor, dc_defaults.get(name), name in optional
            )
            self.lines.extend(self.instructions)
            self.instructions = saved
        self.lines.append(
            f"    invokespecial {self.class_internal}/<init>({params})V"
        )
        self.lines.append("    areturn")
        self.lines.append(".end method")
        self.lines.append("")

    def _emit_json_call(self, name: str, method: str, result: str) -> None:
        self._instruction("aload_1")
        self._instruction(f"ldc {json.dumps(name)}")
        self._instruction(f"invokevirtual {_JSON_OBJECT}/{method}({_STRING}){result}")

    def _emit_json_get(self, name: str, descriptor: str) -> None:
        """Push the value of a key. Java raises an error when it is missing."""
        number = _unboxed(descriptor)
        getter, result = _JSON_GETTERS[number]
        self._emit_json_call(name, getter, result)
        if number == "F":
            self._instruction("d2f")
        _ = self._widen(number, descriptor)

    def _emit_json_field_read(
        self,
        name: str,
        descriptor: str,
        default: ast.Constant | None,
        optional: bool,
    ) -> None:
        """Push the value of a key, its default, or ``None`` for ``T | None``."""
        if default is None and not optional:
            self._emit_json_get(name, descriptor)
            return
        value = self._label("json_value")
        missing = self._label("json_default")
        null = self._label("json_null")
        done = self._label("json_done")
        self._emit_json_call(name, "has", "Z")
        self._instruction(f"ifeq {value if default is None else missing}")
        self._emit_json_call(name, "isNull", "Z")
        self._instruction(f"ifne {null if optional else missing}")
        self._instruction(f"{value}:", indented=False)
        self._emit_json_get(name, descriptor)
        self._instruction(f"goto {done}")
        if default is not None:
            self._instruction(f"{missing}:", indented=False)
            _ = self._expression_as(default, descriptor)
            self._instruction(f"goto {done}")
        if optional:
            self._instruction(f"{null}:", indented=False)
            self._instruction("aconst_null")
        self._instruction(f"{done}:", indented=False)

    def _bind_generators(
        self, functions: list[ast.FunctionDef | ast.AsyncFunctionDef]
    ) -> None:
        serial = 0
        for function in functions:
            if isinstance(function, ast.AsyncFunctionDef):
                continue
            if function.name == "__init__" or not _has_yield(function):
                continue
            if _is_contextmanager_def(function, self.imports):
                continue
            element = self.methods[function.name].result
            yielded = _iterator_slice(function.returns, self.imports)
            if yielded is not None:
                element = self._annotation(yielded)
            if element == "V":
                raise self.error(function, "a generator requires an element type")
            serial += 1
            synthetic = f"{self.class_internal}$gen${serial}"
            self.generator_names[function.name] = synthetic
            self.generator_elements[synthetic] = element
            self.methods[function.name] = _rebind_signature_return(
                self.methods[function.name], _descriptor(synthetic)
            )

    def _bind_context_managers(
        self, functions: list[ast.FunctionDef | ast.AsyncFunctionDef]
    ) -> None:
        serial = 0
        for function in functions:
            if isinstance(function, ast.AsyncFunctionDef):
                continue
            if function.name == "__init__" or not _is_contextmanager_def(
                function, self.imports
            ):
                continue
            yielded = _iterator_slice(function.returns, self.imports)
            element = (
                self.methods[function.name].result
                if yielded is None
                else self._annotation(yielded)
            )
            if element == "V":
                raise self.error(function, "contextmanager requires a yielded type")
            serial += 1
            synthetic = f"{self.class_internal}$cm${serial}"
            self.context_names[function.name] = synthetic
            self.context_elements[synthetic] = element
            self.methods[function.name] = _rebind_signature_return(
                self.methods[function.name], _descriptor(synthetic)
            )
            self.project[synthetic] = _context_manager_type(synthetic, element)

    def _compile_special_method(
        self,
        node: ast.FunctionDef | ast.AsyncFunctionDef,
        *,
        constructor: bool,
    ) -> bool:
        self._reject_nested_async(node)
        if constructor:
            return False
        if isinstance(node, ast.AsyncFunctionDef):
            if node.name in self.async_generator_names:
                self._compile_async_generator_method(node)
            else:
                self._compile_async_method(node)
            return True
        if node.name in self.context_names or node.name in self.generator_names:
            if node.name in self.context_names:
                self._compile_context_method(node)
            else:
                self._compile_generator_method(node)
            return True
        if self.class_internal != "py2apk":
            return False
        if node.name == "chr":
            self._compile_chr_intrinsic(node)
            return True
        if node.name == "executor":
            self._compile_executor_intrinsic(node)
            return True
        if node.name in RUNTIME_METHODS:
            self.lines.append(RUNTIME_METHODS[node.name])
            return True
        return False

    def _compile_method(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef, *, constructor: bool
    ) -> None:
        super_init = _first_super_init(node.body) if constructor else None
        misplaced = _super_init_error(node, super_init)
        if misplaced is not None:
            raise self.error(*misplaced)
        facts = get_function_facts(node)
        for name, lineno in facts.maybe_unassigned:
            warnings.warn(
                f"{self.source}:{lineno}: local {name!r} may be read before assignment",
                UserWarning,
                stacklevel=2,
            )
        previous_function = self._current_function
        previous_scan = self._body_scan
        previous_depth = self._stmt_depth
        self._current_function = node
        self._body_scan = _BodyScanState()
        self._stmt_depth = 0
        try:
            if self._compile_special_method(node, constructor=constructor):
                return
            kind = Py2APK.compiler_j.ast_util.method_kind(node)
            if kind == "setter":
                method_key = f"$set${node.name}"
            elif kind == "deleter":
                method_key = f"$del${node.name}"
            else:
                method_key = node.name
            signature = (
                self._constructor_signature(node)
                if constructor
                else self.methods[method_key]
            )
            self.method_result = signature.result
            self._bind_parameters(
                node, signature, static=signature.opcode == "invokestatic"
            )
            self._classify_lists(node)

            if constructor and super_init is None:
                self.instructions.extend(self._implicit_super_init(node))
            previous = self._pending_super_init
            self._pending_super_init = super_init
            try:
                self._statements(node.body)
            finally:
                self._pending_super_init = previous
        finally:
            self._current_function = previous_function
            self._body_scan = previous_scan
            self._stmt_depth = previous_depth
        if self._born_inits:
            self.instructions[:0] = self._born_inits
        if signature.result == "V":
            self._instruction("return")
        else:
            self._emit_default(signature.result)
            self._instruction(_return_opcode(signature.result))

        method_name = "<init>" if constructor else method_key
        access = "public static" if signature.opcode == "invokestatic" else "public"
        self.lines.append(f".method {access} {method_name}{signature.descriptor}")
        self.lines.append("    .limit stack 32")
        self.lines.append(f"    .limit locals {max(self.next_local, 1)}")
        self.lines.extend(self.instructions)
        self.lines.append(".end method")
        self.lines.append("")
        self._maybe_emit_async_override_enter(node, signature, constructor)

    def _maybe_emit_async_override_enter(
        self,
        node: ast.FunctionDef | ast.AsyncFunctionDef,
        signature: Any,
        constructor: bool,
    ) -> None:
        if (
            constructor
            or not isinstance(node, ast.FunctionDef)
            or signature.opcode == "invokestatic"
            or self.super_internal == "java/lang/Object"
            or signature.result != "Lpy2apk/Promise;"
            or not self._is_async_def(self.super_internal, node.name)
        ):
            return
        element = self._promises_for_owner(self.super_internal, node.name)
        if element is not None:
            self._emit_async_override_enter(node, signature)

    def _compile_chr_intrinsic(
        self, node: ast.FunctionDef | ast.AsyncFunctionDef
    ) -> None:
        signature = self.methods[node.name]
        self.method_result = signature.result
        self._bind_parameters(node, signature, static=True)
        self._load_local(node.args.args[0].arg)
        self._emit_char_string()
        self._instruction("areturn")
        self.lines.append(f".method public static chr{signature.descriptor}")
        self.lines.append("    .limit stack 32")
        self.lines.append(f"    .limit locals {max(self.next_local, 1)}")
        self.lines.extend(self.instructions)
        self.lines.append(".end method")
        self.lines.append("")

    def _emit_default_constructor(self, node: ast.AST) -> None:
        base_call = self._implicit_super_init(node)
        self.lines.extend(
            (
                ".method public <init>()V",
                f"    .limit stack {max(1, len(base_call) - 1)}",
                "    .limit locals 1",
                *base_call,
                "    return",
                ".end method",
                "",
            )
        )

    def _implicit_super_init(self, node: ast.AST) -> list[str]:
        """Return the base constructor call of a source with no explicit one.

        A project base receives its own default values. A base parameter
        with no default is an error at ``node``.
        """
        owner = self.super_internal
        signature = _project_constructor(self.project, owner)
        if signature is None:
            self._validate_implicit_super_init(node)
            return ["    aload_0", f"    invokespecial {owner}/<init>()V"]
        regular_names = signature.parameter_names[: signature.regular_count]
        values: list[ast.Constant | _DefaultField | None] = [
            signature.parameter_defaults.get(name)
            or signature.default_fields.get(name)
            for name in regular_names
        ]
        if len(values) != signature.regular_count or None in values:
            missing = [
                name
                for name in regular_names
                if name not in signature.parameter_defaults
                and name not in signature.default_fields
            ]
            needed = repr(missing[0]) if missing else "values"
            raise self.error(
                node,
                f"base class {owner} requires constructor argument {needed}; "
                "call super().__init__(...)",
            )
        saved = self.instructions
        self.instructions = []
        self._instruction("aload_0")
        for value in values:
            if isinstance(value, _DefaultField):
                self._instruction(
                    f"getstatic {value.owner}/{value.field_name} "
                    f"{_jvm_descriptor(value.descriptor)}"
                )
            elif value is not None:
                _ = self._constant(value)
        if signature.vararg is not None:
            empty_tuple = ast.copy_location(
                ast.Tuple(elts=[], ctx=ast.Load()), node
            )
            self._emit_as(empty_tuple, _tuple_of(signature.vararg[1]))
        if signature.kwarg is not None:
            self._instruction("new java/util/LinkedHashMap")
            self._instruction("dup")
            self._instruction("invokespecial java/util/LinkedHashMap/<init>()V")
        self._instruction(f"invokespecial {owner}/<init>{signature.descriptor}")
        emitted, self.instructions = self.instructions, saved
        return emitted

    def _protocol(self, owner: str, name: str, node: ast.AST) -> _MethodSignature:
        typed = self.project.get(owner)
        method = typed.methods.get(name) if typed is not None else None
        if method is None:
            hint = ""
            if typed is not None and (
                (name == "__enter__" and "__aenter__" in typed.methods)
                or (name == "__exit__" and "__aexit__" in typed.methods)
            ):
                hint = "; use async with"
            raise self.error(node, f"{owner} has no {name}{hint}")
        return method

    def _bind_parameters(
        self,
        node: ast.FunctionDef | ast.AsyncFunctionDef,
        signature: _MethodSignature,
        *,
        static: bool,
    ) -> None:
        self.instructions = []
        self.list_elements = {}
        self.promise_elements = {}
        self.async_elements = {}
        self.loops = []
        self.handlers = []
        self.regions = []
        self._born_inits = []
        self._born_slots = set()
        self._stmt_depth = 0
        if static:
            self.locals = {}
            self.next_local = 0
            self.preview_locals = {}
            arguments = all_parameters(node.args, has_self=False)
            regular, _, _ = regular_parameters(node.args, has_self=False)
        else:
            self.locals = {"self": (0, _descriptor(self.class_internal))}
            self.next_local = 1
            self.preview_locals = {"self": _descriptor(self.class_internal)}
            arguments = all_parameters(node.args, has_self=True)
            regular, _, _ = regular_parameters(node.args, has_self=True)
        for argument, descriptor in zip(arguments, signature.parameters, strict=True):
            local_desc = descriptor
            if signature.kwarg is not None and argument.arg == signature.kwarg[0]:
                local_desc = _map_type(_STRING, signature.kwarg[1])
            elif signature.vararg is not None and argument.arg == signature.vararg[0]:
                local_desc = _tuple_of(signature.vararg[1])
            self.locals[argument.arg] = (self.next_local, local_desc)
            self.preview_locals[argument.arg] = local_desc
            self.next_local += 2 if descriptor in {"D", "J"} else 1
        self._note_parameter_annotations(regular)

    def _emit_default(self, descriptor: str) -> None:
        if descriptor in {"I", "Z"}:
            self._instruction("iconst_0")
            return
        if descriptor == "F":
            self._instruction("fconst_0")
            return
        if descriptor == "D":
            self._instruction("dconst_0")
            return
        if descriptor == "J":
            self._instruction("lconst_0")
            return
        self._instruction("aconst_null")

    def _emit_return(self, node: ast.Return) -> None:
        if self.generator_internal is not None:
            self._emit_generator_return(node)
            return
        if self.suspend_internal is not None:
            self._emit_suspend_return(node)
            return
        self._emit_plain_return(node)

    def _emit_generator_return(self, node: ast.Return) -> None:
        if node.value is not None and not (
            isinstance(node.value, ast.Constant) and node.value.value is None
        ):
            raise self.error(node, "a generator return cannot carry a value")
        if self.generator_exhausted is None:
            raise self.error(node, "yield is only supported in a generator method")
        with self._leaving(0):
            self._instruction(f"goto {self.generator_exhausted}")

    def _emit_plain_return(self, node: ast.Return) -> None:
        if node.value is None and self.method_result != "V":
            raise self.error(node, "this return needs a value")
        if node.value is None or (self.method_result == "V" and _is_none(node.value)):
            with self._leaving(0):
                self._instruction("return")
            return
        if isinstance(node.value, ast.Lambda) and _is_function_type(self.method_result):
            _ = self._emit_function_lambda(node.value, self.method_result)
            self._return_value()
            return
        actual = self._expression_as(node.value, self.method_result)
        if actual == "null" and self.method_result in _BOX_METHODS:
            name = _TYPE_LABELS[self.method_result]
            raise self.error(
                node, f"the result type {name} has no None; write {name} | None"
            )
        if actual != self.method_result and not self._compatible(
            actual, self.method_result
        ):
            raise self.error(
                node, f"return type {actual} does not match {self.method_result}"
            )
        self._return_value()

    def _return_value(self) -> None:
        """Return the value on the stack. The cleanup code runs after it."""
        opcode = _return_opcode(self.method_result)
        if all(region.cleanup is None for region in self.regions):
            self._instruction(opcode)
            return
        held = self._hold_temp(self.method_result)
        with self._leaving(0):
            self._load_local(held)
            self._instruction(opcode)

    def _load_static_field(self, owner: str, name: str, descriptor: str) -> str:
        """Load a static field, unboxing ``$glob_<name>`` for mutable globals."""
        local = self.project.get(owner)
        box_field = f"$glob_{name}"
        box_desc = local.static_fields.get(box_field) if local is not None else None
        if box_desc is not None:
            jvm_box = _jvm_descriptor(box_desc)
            self._instruction(f"getstatic {owner}/{box_field} {jvm_box}")
            if box_desc.startswith("["):
                self._instruction("iconst_0")
                self._instruction(_ARRAY_LOAD.get(descriptor, "aaload"))
                return descriptor
            jvm_val = _jvm_descriptor(descriptor)
            self._instruction(f"getfield {box_desc[1:-1]}/v {jvm_val}")
            return descriptor
        self._instruction(f"getstatic {owner}/{name} {_jvm_descriptor(descriptor)}")
        return descriptor

    def _store_mutable_global(self, target: ast.Attribute, value: ast.expr) -> bool:
        """Store into ``other.<name>`` when ``other`` exports ``$glob_<name>``."""
        constant = self._constant_owner(target)
        if constant is None:
            return False
        owner, val_desc = constant
        local = self.project.get(owner)
        box_field = f"$glob_{target.attr}"
        box_desc = local.static_fields.get(box_field) if local is not None else None
        if box_desc is None:
            return False
        jvm_box = _jvm_descriptor(box_desc)
        self._instruction(f"getstatic {owner}/{box_field} {jvm_box}")
        if box_desc.startswith("["):
            self._instruction("iconst_0")
            self._emit_as(value, val_desc)
            self._instruction(_ARRAY_STORE.get(val_desc, "aastore"))
            return True
        self._emit_as(value, val_desc)
        self._instruction(f"putfield {box_desc[1:-1]}/v {_jvm_descriptor(val_desc)}")
        return True

    def _assign(self, target: ast.expr, value: ast.expr) -> None:
        if isinstance(target, ast.Tuple | ast.List):
            self._unpack_assign(target, value)
            return
        if isinstance(target, ast.Subscript):
            self._subscript_store(target, value)
            return
        if isinstance(target, ast.Attribute) and self._store_mutable_global(
            target, value
        ):
            return
        descriptor = self._assigned_value(target, value, self._held_number(target))
        self._record_promise_store(target, value, descriptor, None)
        self._record_async_store(target, value, descriptor, None)
        self._store(target, descriptor)

    def _assigned_value(
        self, target: ast.expr, value: ast.expr, expected: str | None = None
    ) -> str:
        self.list_sink = target.id if isinstance(target, ast.Name) else None
        try:
            if expected is None:
                return self._expression(value)
            return self._expression_as(value, expected)
        finally:
            self.list_sink = None

    def _held_number(self, target: ast.expr) -> str | None:
        """Return the type that ``target`` already has, if any."""
        if isinstance(target, ast.Attribute):
            return self._field_place(target)[1]
        if not isinstance(target, ast.Name):
            return None
        if target.id in self.locals:
            return self._type_of_name(target)
        return self.local_hints.get(target.id)

    def _store(self, target: ast.expr, descriptor: str) -> None:
        stored = _jvm_descriptor(descriptor)
        if stored == "V":
            raise self.error(
                target,
                "cannot store a void value; if the call has a result, write "
                "the return type of the method",
            )
        if isinstance(target, ast.Name):
            self._store_name(target, descriptor, stored)
            return
        if isinstance(target, ast.Attribute):
            self._store_attribute(target, descriptor)
            return
        raise self.error(
            target, f"unsupported assignment target {type(target).__name__}"
        )

    def _store_name(self, target: ast.Name, descriptor: str, stored: str) -> None:
        self._check_new_local(target)
        local = self.locals.get(target.id)
        descriptor = self._local_value(target, descriptor)
        stored = _jvm_descriptor(descriptor)
        self._track_local_list(target, descriptor)
        if local is not None:
            stored = self._widen(stored, local[1])
            if stored == "null" and local[1].startswith(("L", "[")):
                stored = local[1]
        if local is None:
            local = self._new_local(target.id, stored)
        elif local[1] != stored or _conflict(local[1], stored):
            raise self.error(
                target,
                f"cannot change local {target.id!r} from {local[1]} to {stored}",
            )
        self._track_generator_local(target, stored)
        if stored != _descriptor(_PY2APK_PROMISE):
            self.promise_elements.pop(target.id, None)
        self._instruction(f"{self._store_opcode(stored)} {local[0]}")

    def _local_value(self, target: ast.Name, descriptor: str) -> str:
        """Change the value on the stack to the list type that a local needs."""
        if target.id in self.locals:
            if descriptor == "null":
                return descriptor
            return self._fit_list(target, descriptor, self._type_of_name(target))
        if descriptor == "null":
            return self.local_hints.get(target.id, descriptor)
        element = self._sequence_element(descriptor)
        if target.id not in self.mutable_lists or element is None or (
            descriptor == "[B" or _tuple_items(descriptor) is not None
        ):
            return descriptor
        return self._fit_list(target, descriptor, _grown_list(element))

    def _track_local_list(self, target: ast.Name, descriptor: str) -> None:
        if descriptor == "null":
            return
        element = _list_element(descriptor)
        if element is None:
            self.list_elements.pop(target.id, None)
            return
        previous = self.list_elements.get(target.id)
        if previous not in {None, element}:
            raise self.error(
                target, f"cannot change the element type of {target.id!r}"
            )
        self.list_elements[target.id] = element

    def _track_generator_local(self, target: ast.Name, stored: str) -> None:
        if self.generator_fields is None or target.id == "$yield":
            return
        slot = self.locals[target.id][0]
        existing = self.generator_fields.get(slot)
        if existing is not None:
            if existing[1] != stored:
                raise self.error(
                    target,
                    f"cannot change local {target.id!r} from {existing[1]} to {stored}",
                )
            return
        used_names = {
            field_name for field_name, _descriptor in self.generator_fields.values()
        }
        field_name = (
            target.id if target.id not in used_names else f"{target.id}${slot}"
        )
        self.generator_fields[slot] = (field_name, stored)


class _ModuleMixin(_ModuleCoreMixin):
    """Module lowering mixin; core methods live on the base mixin."""


def _descriptor_of_function_ref(compiler: _ModuleCoreMixin, node: ast.Name) -> str:
    binding = compiler._function_ref_binding(node.id, node)
    if binding is None:
        raise compiler.error(node, f"unknown local {node.id!r}")
    _owner, _method, signature = binding
    return _function_type(signature.parameters, signature.result)


ASYNC_POOL_READY = 4
ASYNC_POOL_MAX = 16
ASYNC_POOL_IDLE_MS = 60000
ASYNC_POOL_STACK_BYTES = 8 * 1024 * 1024
IO_POOL_READY = 4
IO_POOL_MAX = 64
IO_POOL_IDLE_MS = 60000

_POOL_THREAD_JASMIN = """.source py2apk.py
.class public py2apk$PoolThread
.super java/lang/Thread

.field public "current_task" Lpy2apk/Promise;

.method public <init>(Ljava/lang/ThreadGroup;Ljava/lang/Runnable;Ljava/lang/String;J)V
    .limit stack 6
    .limit locals 6
    aload_0
    aload_1
    aload_2
    aload_3
    lload 4
    invokespecial java/lang/Thread/<init>(Ljava/lang/ThreadGroup;Ljava/lang/Runnable;Ljava/lang/String;J)V
    aload_0
    iconst_1
    invokevirtual java/lang/Thread/setDaemon(Z)V
    return
.end method
"""

_DAEMON_FACTORY_JASMIN = f""".source py2apk.py
.class public py2apk$DaemonFactory
.super java/lang/Object
.implements java/util/concurrent/ThreadFactory

.field private final "nextId" Ljava/util/concurrent/atomic/AtomicInteger;

.method public <init>()V
    .limit stack 8
    .limit locals 1
    aload_0
    invokespecial java/lang/Object/<init>()V
    aload_0
    new java/util/concurrent/atomic/AtomicInteger
    dup
    iconst_0
    invokespecial java/util/concurrent/atomic/AtomicInteger/<init>(I)V
    putfield py2apk$DaemonFactory/nextId Ljava/util/concurrent/atomic/AtomicInteger;
    return
.end method

.method public newThread(Ljava/lang/Runnable;)Ljava/lang/Thread;
    .limit stack 16
    .limit locals 2
    new py2apk$PoolThread
    dup
    aconst_null
    aload_1
    new java/lang/StringBuilder
    dup
    ldc "py2apk-"
    invokespecial java/lang/StringBuilder/<init>(Ljava/lang/String;)V
    aload_0
    getfield py2apk$DaemonFactory/nextId Ljava/util/concurrent/atomic/AtomicInteger;
    invokevirtual java/util/concurrent/atomic/AtomicInteger/incrementAndGet()I
    invokevirtual java/lang/StringBuilder/append(I)Ljava/lang/StringBuilder;
    invokevirtual java/lang/StringBuilder/toString()Ljava/lang/String;
    ldc2_w {ASYNC_POOL_STACK_BYTES}
    invokespecial py2apk$PoolThread/<init>(Ljava/lang/ThreadGroup;Ljava/lang/Runnable;Ljava/lang/String;J)V
    areturn
.end method
"""

_SUSPEND_MARK_JASMIN = """.source py2apk.py
.class public py2apk$Suspend
.super java/lang/Object

.field public static final "TOKEN" Ljava/lang/Object;

.method static <clinit>()V
    .limit stack 2
    .limit locals 0
    new java/lang/Object
    dup
    invokespecial java/lang/Object/<init>()V
    putstatic py2apk$Suspend/TOKEN Ljava/lang/Object;
    return
.end method
"""

_TIMER_FACTORY_JASMIN = """.source py2apk.py
.class public py2apk$TimerFactory
.super java/lang/Object
.implements java/util/concurrent/ThreadFactory

.method public <init>()V
    .limit stack 1
    .limit locals 1
    aload_0
    invokespecial java/lang/Object/<init>()V
    return
.end method

.method public newThread(Ljava/lang/Runnable;)Ljava/lang/Thread;
    .limit stack 4
    .limit locals 3
    new java/lang/Thread
    dup
    aload_1
    ldc "asyncio-timer"
    invokespecial java/lang/Thread/<init>(Ljava/lang/Runnable;Ljava/lang/String;)V
    astore_2
    aload_2
    iconst_1
    invokevirtual java/lang/Thread/setDaemon(Z)V
    aload_2
    areturn
.end method
"""

_TIMER_HOLDER_JASMIN = """.source py2apk.py
.class public py2apk$TimerHolder
.super java/lang/Object

.field public static final "TIMER" Ljava/util/concurrent/ScheduledThreadPoolExecutor;

.method static <clinit>()V
    .limit stack 5
    .limit locals 0
    new java/util/concurrent/ScheduledThreadPoolExecutor
    dup
    iconst_1
    new py2apk$TimerFactory
    dup
    invokespecial py2apk$TimerFactory/<init>()V
    invokespecial java/util/concurrent/ScheduledThreadPoolExecutor/<init>(ILjava/util/concurrent/ThreadFactory;)V
    dup
    iconst_1
    invokevirtual java/util/concurrent/ScheduledThreadPoolExecutor/setRemoveOnCancelPolicy(Z)V
    putstatic py2apk$TimerHolder/TIMER Ljava/util/concurrent/ScheduledThreadPoolExecutor;
    return
.end method
"""

_POOL_QUEUE_JASMIN = """.source py2apk.py
.class public py2apk$PoolQueue
.super java/util/concurrent/LinkedTransferQueue

.method public <init>()V
    .limit stack 1
    .limit locals 1
    aload_0
    invokespecial java/util/concurrent/LinkedTransferQueue/<init>()V
    return
.end method

.method public offer(Ljava/lang/Object;)Z
    .limit stack 2
    .limit locals 2
    aload_0
    aload_1
    invokevirtual py2apk$PoolQueue/tryTransfer(Ljava/lang/Object;)Z
    ireturn
.end method
"""

_POOL_REJECT_JASMIN = """.source py2apk.py
.class public py2apk$PoolReject
.super java/lang/Object
.implements java/util/concurrent/RejectedExecutionHandler

.method public <init>()V
    .limit stack 1
    .limit locals 1
    aload_0
    invokespecial java/lang/Object/<init>()V
    return
.end method

.method public rejectedExecution(Ljava/lang/Runnable;Ljava/util/concurrent/ThreadPoolExecutor;)V
    .limit stack 2
    .limit locals 3
    aload_2
    invokevirtual java/util/concurrent/ThreadPoolExecutor/isShutdown()Z
    ifne L_done
    aload_2
    invokevirtual java/util/concurrent/ThreadPoolExecutor/getQueue()Ljava/util/concurrent/BlockingQueue;
    checkcast java/util/concurrent/LinkedTransferQueue
    aload_1
    invokevirtual java/util/concurrent/LinkedTransferQueue/put(Ljava/lang/Object;)V
    invokestatic py2apk$PoolHelp/signal()V
L_done:
    return
.end method
"""

# The meeting point of the pool threads that wait in ``Promise.get``. A writer
# changes its state first and then calls ``signal``. A waiter counts itself in
# ``WATCHERS``, reads ``epoch``, looks for work, and then calls ``take``. So a
# change after the look always ends the wait. ``parked`` is guarded by ``LOCK``.
# The last thread to park takes a task of the queue, because no other can.
_POOL_HELP_JASMIN = """.source py2apk.py
.class public py2apk$PoolHelp
.super java/lang/Object

.field public static final "LOCK" Ljava/util/concurrent/locks/ReentrantLock;
.field public static final "CHANGED" Ljava/util/concurrent/locks/Condition;
.field public static final "WATCHERS" Ljava/util/concurrent/atomic/AtomicInteger;
.field public static volatile "epoch" I
.field private static "parked" I

.method static <clinit>()V
    .limit stack 3
    .limit locals 0
    new java/util/concurrent/locks/ReentrantLock
    dup
    invokespecial java/util/concurrent/locks/ReentrantLock/<init>()V
    putstatic py2apk$PoolHelp/LOCK Ljava/util/concurrent/locks/ReentrantLock;
    getstatic py2apk$PoolHelp/LOCK Ljava/util/concurrent/locks/ReentrantLock;
    invokevirtual java/util/concurrent/locks/ReentrantLock/newCondition()Ljava/util/concurrent/locks/Condition;
    putstatic py2apk$PoolHelp/CHANGED Ljava/util/concurrent/locks/Condition;
    new java/util/concurrent/atomic/AtomicInteger
    dup
    iconst_0
    invokespecial java/util/concurrent/atomic/AtomicInteger/<init>(I)V
    putstatic py2apk$PoolHelp/WATCHERS Ljava/util/concurrent/atomic/AtomicInteger;
    return
.end method

.method public static signal()V
    .limit stack 2
    .limit locals 0
    getstatic py2apk$PoolHelp/WATCHERS Ljava/util/concurrent/atomic/AtomicInteger;
    invokevirtual java/util/concurrent/atomic/AtomicInteger/get()I
    ifle L_signal_done
    getstatic py2apk$PoolHelp/LOCK Ljava/util/concurrent/locks/ReentrantLock;
    invokevirtual java/util/concurrent/locks/ReentrantLock/lock()V
    getstatic py2apk$PoolHelp/epoch I
    iconst_1
    iadd
    putstatic py2apk$PoolHelp/epoch I
    getstatic py2apk$PoolHelp/CHANGED Ljava/util/concurrent/locks/Condition;
    invokeinterface java/util/concurrent/locks/Condition/signalAll()V 1
    getstatic py2apk$PoolHelp/LOCK Ljava/util/concurrent/locks/ReentrantLock;
    invokevirtual java/util/concurrent/locks/ReentrantLock/unlock()V
L_signal_done:
    return
.end method

.method public static take(I)Ljava/lang/Runnable;
    .limit stack 2
    .limit locals 3
    aconst_null
    astore_1
    getstatic py2apk$ExecutorHolder/instance Ljava/util/concurrent/ExecutorService;
    checkcast java/util/concurrent/ThreadPoolExecutor
    astore_2
    getstatic py2apk$PoolHelp/LOCK Ljava/util/concurrent/locks/ReentrantLock;
    invokevirtual java/util/concurrent/locks/ReentrantLock/lock()V
    getstatic py2apk$PoolHelp/parked I
    iconst_1
    iadd
    putstatic py2apk$PoolHelp/parked I
L_check:
    getstatic py2apk$PoolHelp/epoch I
    iload_0
    if_icmpne L_leave
    getstatic py2apk$PoolHelp/parked I
    aload_2
    invokevirtual java/util/concurrent/ThreadPoolExecutor/getPoolSize()I
    if_icmplt L_park
    aload_2
    invokevirtual java/util/concurrent/ThreadPoolExecutor/getQueue()Ljava/util/concurrent/BlockingQueue;
    invokeinterface java/util/Queue/poll()Ljava/lang/Object; 1
    astore_1
    aload_1
    ifnonnull L_leave
L_park:
    getstatic py2apk$PoolHelp/CHANGED Ljava/util/concurrent/locks/Condition;
    invokeinterface java/util/concurrent/locks/Condition/awaitUninterruptibly()V 1
    goto L_check
L_leave:
    getstatic py2apk$PoolHelp/parked I
    iconst_1
    isub
    putstatic py2apk$PoolHelp/parked I
    getstatic py2apk$PoolHelp/LOCK Ljava/util/concurrent/locks/ReentrantLock;
    invokevirtual java/util/concurrent/locks/ReentrantLock/unlock()V
    aload_1
    checkcast java/lang/Runnable
    areturn
.end method
"""

_WARM_UP_JASMIN = """.source py2apk.py
.class public py2apk$WarmUp
.super java/lang/Object
.implements java/lang/Runnable

.field private final "pool" Ljava/util/concurrent/ThreadPoolExecutor;

.method public <init>(Ljava/util/concurrent/ThreadPoolExecutor;)V
    .limit stack 2
    .limit locals 2
    aload_0
    invokespecial java/lang/Object/<init>()V
    aload_0
    aload_1
    putfield py2apk$WarmUp/pool Ljava/util/concurrent/ThreadPoolExecutor;
    return
.end method

.method public run()V
    .limit stack 1
    .limit locals 1
    aload_0
    getfield py2apk$WarmUp/pool Ljava/util/concurrent/ThreadPoolExecutor;
    invokevirtual java/util/concurrent/ThreadPoolExecutor/prestartAllCoreThreads()I
    pop
    return
.end method
"""

_EXECUTOR_HOLDER_JASMIN = f""".source py2apk.py
.class public py2apk$ExecutorHolder
.super java/lang/Object

.field public static final "instance" Ljava/util/concurrent/ExecutorService;

.method public static readInt(Ljava/lang/String;I)I
    .limit stack 4
    .limit locals 3
.catch java/lang/Throwable from L_try to L_end using L_catch
L_try:
    aload_0
    invokestatic java/lang/System/getProperty(Ljava/lang/String;)Ljava/lang/String;
    astore_2
    aload_2
    ifnull L_fallback
    aload_2
    invokestatic java/lang/Integer/parseInt(Ljava/lang/String;)I
    dup
    iconst_1
    if_icmplt L_pop_fallback
    ireturn
L_pop_fallback:
    pop
L_end:
    goto L_fallback
L_catch:
    pop
L_fallback:
    iload_1
    ireturn
.end method

.method public static readLong(Ljava/lang/String;J)J
    .limit stack 6
    .limit locals 4
.catch java/lang/Throwable from L_try to L_end using L_catch
L_try:
    aload_0
    invokestatic java/lang/System/getProperty(Ljava/lang/String;)Ljava/lang/String;
    astore_3
    aload_3
    ifnull L_fallback
    aload_3
    invokestatic java/lang/Long/parseLong(Ljava/lang/String;)J
    dup2
    lconst_1
    lcmp
    iflt L_pop_fallback
    lreturn
L_pop_fallback:
    pop2
L_end:
    goto L_fallback
L_catch:
    pop
L_fallback:
    lload_1
    lreturn
.end method

.method static <clinit>()V
    .limit stack 12
    .limit locals 5
    ldc "py2apk.pool.max"
    bipush {ASYNC_POOL_MAX}
    invokestatic py2apk$ExecutorHolder/readInt(Ljava/lang/String;I)I
    istore_0
    ldc "py2apk.pool.idle_ms"
    ldc2_w {ASYNC_POOL_IDLE_MS}
    invokestatic py2apk$ExecutorHolder/readLong(Ljava/lang/String;J)J
    lstore_1
    bipush {ASYNC_POOL_READY}
    iload_0
    invokestatic java/lang/Math/min(II)I
    istore_3
    new java/util/concurrent/ThreadPoolExecutor
    dup
    iload_3
    iload_0
    lload_1
    getstatic java/util/concurrent/TimeUnit/MILLISECONDS Ljava/util/concurrent/TimeUnit;
    new py2apk$PoolQueue
    dup
    invokespecial py2apk$PoolQueue/<init>()V
    new py2apk$DaemonFactory
    dup
    invokespecial py2apk$DaemonFactory/<init>()V
    new py2apk$PoolReject
    dup
    invokespecial py2apk$PoolReject/<init>()V
    invokespecial java/util/concurrent/ThreadPoolExecutor/<init>(IIJLjava/util/concurrent/TimeUnit;Ljava/util/concurrent/BlockingQueue;Ljava/util/concurrent/ThreadFactory;Ljava/util/concurrent/RejectedExecutionHandler;)V
    astore 4
    aload 4
    putstatic py2apk$ExecutorHolder/instance Ljava/util/concurrent/ExecutorService;
    aload 4
    new py2apk$WarmUp
    dup
    aload 4
    invokespecial py2apk$WarmUp/<init>(Ljava/util/concurrent/ThreadPoolExecutor;)V
    invokevirtual java/util/concurrent/ThreadPoolExecutor/execute(Ljava/lang/Runnable;)V
    return
.end method

.method public static warmUp()V
    .limit stack 0
    .limit locals 0
    return
.end method
"""


def _io_pool_classes(
    name: str, threads: str, setting: str, ready: int, ceiling: int
) -> tuple[tuple[str, str], tuple[str, str]]:
    """Return the thread factory and the holder of one pool for blocking calls.

    The pool starts when the holder class loads, so on the first use.
    """
    factory = f"py2apk${name}DaemonFactory"
    holder = f"py2apk${name}ExecutorHolder"
    factory_text = f""".source py2apk.py
.class public {factory}
.super java/lang/Object
.implements java/util/concurrent/ThreadFactory

.field private final "nextId" Ljava/util/concurrent/atomic/AtomicInteger;

.method public <init>()V
    .limit stack 8
    .limit locals 1
    aload_0
    invokespecial java/lang/Object/<init>()V
    aload_0
    new java/util/concurrent/atomic/AtomicInteger
    dup
    iconst_0
    invokespecial java/util/concurrent/atomic/AtomicInteger/<init>(I)V
    putfield {factory}/nextId Ljava/util/concurrent/atomic/AtomicInteger;
    return
.end method

.method public newThread(Ljava/lang/Runnable;)Ljava/lang/Thread;
    .limit stack 8
    .limit locals 3
    new java/lang/Thread
    dup
    aload_1
    new java/lang/StringBuilder
    dup
    ldc "{threads}"
    invokespecial java/lang/StringBuilder/<init>(Ljava/lang/String;)V
    aload_0
    getfield {factory}/nextId Ljava/util/concurrent/atomic/AtomicInteger;
    invokevirtual java/util/concurrent/atomic/AtomicInteger/incrementAndGet()I
    invokevirtual java/lang/StringBuilder/append(I)Ljava/lang/StringBuilder;
    invokevirtual java/lang/StringBuilder/toString()Ljava/lang/String;
    invokespecial java/lang/Thread/<init>(Ljava/lang/Runnable;Ljava/lang/String;)V
    astore_2
    aload_2
    iconst_1
    invokevirtual java/lang/Thread/setDaemon(Z)V
    aload_2
    areturn
.end method
"""
    holder_text = f""".source py2apk.py
.class public {holder}
.super java/lang/Object

.field public static final "instance" Ljava/util/concurrent/ExecutorService;

.method static <clinit>()V
    .limit stack 12
    .limit locals 5
    ldc "{setting}.max"
    bipush {ceiling}
    invokestatic py2apk$ExecutorHolder/readInt(Ljava/lang/String;I)I
    istore_0
    ldc "{setting}.idle_ms"
    ldc2_w {IO_POOL_IDLE_MS}
    invokestatic py2apk$ExecutorHolder/readLong(Ljava/lang/String;J)J
    lstore_1
    bipush {ready}
    iload_0
    invokestatic java/lang/Math/min(II)I
    istore_3
    new java/util/concurrent/ThreadPoolExecutor
    dup
    iload_3
    iload_0
    lload_1
    getstatic java/util/concurrent/TimeUnit/MILLISECONDS Ljava/util/concurrent/TimeUnit;
    new py2apk$PoolQueue
    dup
    invokespecial py2apk$PoolQueue/<init>()V
    new {factory}
    dup
    invokespecial {factory}/<init>()V
    new py2apk$PoolReject
    dup
    invokespecial py2apk$PoolReject/<init>()V
    invokespecial java/util/concurrent/ThreadPoolExecutor/<init>(IIJLjava/util/concurrent/TimeUnit;Ljava/util/concurrent/BlockingQueue;Ljava/util/concurrent/ThreadFactory;Ljava/util/concurrent/RejectedExecutionHandler;)V
    astore 4
    aload 4
    putstatic {holder}/instance Ljava/util/concurrent/ExecutorService;
    aload 4
    new py2apk$WarmUp
    dup
    aload 4
    invokespecial py2apk$WarmUp/<init>(Ljava/util/concurrent/ThreadPoolExecutor;)V
    invokevirtual java/util/concurrent/ThreadPoolExecutor/execute(Ljava/lang/Runnable;)V
    return
.end method
"""
    return (f"{factory}.j", factory_text), (f"{holder}.j", holder_text)


# Blocking calls (to_thread, DNS lookups) run on this pool.
_IO_POOL_CLASSES = (
    *_io_pool_classes(
        "Io", "asyncio-io-", "py2apk.io", IO_POOL_READY, IO_POOL_MAX
    ),
)

_SLOTS_JASMIN = """.source py2apk.py
.class public py2apk$Slots
.super java/lang/Object

.field private static final "VALUES" Ljava/util/HashMap;
.field private static final "LOCKS" Ljava/util/HashMap;

.method static <clinit>()V
    .limit stack 2
    .limit locals 0
    new java/util/HashMap
    dup
    invokespecial java/util/HashMap/<init>()V
    putstatic py2apk$Slots/VALUES Ljava/util/HashMap;
    new java/util/HashMap
    dup
    invokespecial java/util/HashMap/<init>()V
    putstatic py2apk$Slots/LOCKS Ljava/util/HashMap;
    return
.end method

.method public static synchronized get(Ljava/lang/String;)Ljava/lang/Object;
    .limit stack 2
    .limit locals 1
    getstatic py2apk$Slots/VALUES Ljava/util/HashMap;
    aload_0
    invokevirtual java/util/HashMap/get(Ljava/lang/Object;)Ljava/lang/Object;
    areturn
.end method

.method public static synchronized set(Ljava/lang/String;Ljava/lang/Object;)V
    .limit stack 3
    .limit locals 2
    getstatic py2apk$Slots/VALUES Ljava/util/HashMap;
    aload_0
    aload_1
    invokevirtual java/util/HashMap/put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;
    pop
    return
.end method

.method public static synchronized lock(Ljava/lang/String;)Ljava/util/concurrent/Semaphore;
    .limit stack 4
    .limit locals 2
    getstatic py2apk$Slots/LOCKS Ljava/util/HashMap;
    aload_0
    invokevirtual java/util/HashMap/get(Ljava/lang/Object;)Ljava/lang/Object;
    checkcast java/util/concurrent/Semaphore
    astore_1
    aload_1
    ifnonnull done
    new java/util/concurrent/Semaphore
    dup
    iconst_1
    iconst_1
    invokespecial java/util/concurrent/Semaphore/<init>(IZ)V
    astore_1
    getstatic py2apk$Slots/LOCKS Ljava/util/HashMap;
    aload_0
    aload_1
    invokevirtual java/util/HashMap/put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;
    pop
done:
    aload_1
    areturn
.end method
"""

_ERROR_REF_JASMIN = """.source py2apk.py
.class public py2apk$ErrorRef
.super java/lang/ref/PhantomReference

.field public final "error" Ljava/lang/Throwable;
.field public final "observed" Ljava/util/concurrent/atomic/AtomicBoolean;
.field public final "reported" Ljava/util/concurrent/atomic/AtomicBoolean;

.method public <init>(Ljava/lang/Object;Ljava/lang/ref/ReferenceQueue;Ljava/lang/Throwable;Ljava/util/concurrent/atomic/AtomicBoolean;Ljava/util/concurrent/atomic/AtomicBoolean;)V
    .limit stack 3
    .limit locals 6
    aload_0
    aload_1
    aload_2
    invokespecial java/lang/ref/PhantomReference/<init>(Ljava/lang/Object;Ljava/lang/ref/ReferenceQueue;)V
    aload_0
    aload_3
    putfield py2apk$ErrorRef/error Ljava/lang/Throwable;
    aload_0
    aload 4
    putfield py2apk$ErrorRef/observed Ljava/util/concurrent/atomic/AtomicBoolean;
    aload_0
    aload 5
    putfield py2apk$ErrorRef/reported Ljava/util/concurrent/atomic/AtomicBoolean;
    return
.end method
"""

_ERROR_REAPER_JASMIN = """.source py2apk.py
.class public py2apk$ErrorReaper
.super java/lang/Object
.implements java/lang/Runnable

.field private static final "queue" Ljava/lang/ref/ReferenceQueue;
.field private static final "live" Ljava/util/Set;

.method static <clinit>()V
    .limit stack 8
    .limit locals 1
    new java/lang/ref/ReferenceQueue
    dup
    invokespecial java/lang/ref/ReferenceQueue/<init>()V
    putstatic py2apk$ErrorReaper/queue Ljava/lang/ref/ReferenceQueue;
    new java/util/HashSet
    dup
    invokespecial java/util/HashSet/<init>()V
    invokestatic java/util/Collections/synchronizedSet(Ljava/util/Set;)Ljava/util/Set;
    putstatic py2apk$ErrorReaper/live Ljava/util/Set;
    new java/lang/Thread
    dup
    new py2apk$ErrorReaper
    dup
    invokespecial py2apk$ErrorReaper/<init>()V
    ldc "py2apk-reaper"
    invokespecial java/lang/Thread/<init>(Ljava/lang/Runnable;Ljava/lang/String;)V
    astore_0
    aload_0
    iconst_1
    invokevirtual java/lang/Thread/setDaemon(Z)V
    aload_0
    invokevirtual java/lang/Thread/start()V
    return
.end method

.method public <init>()V
    .limit stack 1
    .limit locals 1
    aload_0
    invokespecial java/lang/Object/<init>()V
    return
.end method

.method public static watch(Ljava/lang/Object;Ljava/lang/Throwable;Ljava/util/concurrent/atomic/AtomicBoolean;Ljava/util/concurrent/atomic/AtomicBoolean;)V
    .limit stack 12
    .limit locals 5
    new py2apk$ErrorRef
    dup
    aload_0
    getstatic py2apk$ErrorReaper/queue Ljava/lang/ref/ReferenceQueue;
    aload_1
    aload_2
    aload_3
    invokespecial py2apk$ErrorRef/<init>(Ljava/lang/Object;Ljava/lang/ref/ReferenceQueue;Ljava/lang/Throwable;Ljava/util/concurrent/atomic/AtomicBoolean;Ljava/util/concurrent/atomic/AtomicBoolean;)V
    astore 4
    getstatic py2apk$ErrorReaper/live Ljava/util/Set;
    aload 4
    invokeinterface java/util/Set/add(Ljava/lang/Object;)Z 2
    pop
    return
.end method

.method public run()V
    .limit stack 8
    .limit locals 2
.catch java/lang/Throwable from L_loop to L_end using L_catch
L_loop:
    getstatic py2apk$ErrorReaper/queue Ljava/lang/ref/ReferenceQueue;
    invokevirtual java/lang/ref/ReferenceQueue/remove()Ljava/lang/ref/Reference;
    checkcast py2apk$ErrorRef
    astore_1
    getstatic py2apk$ErrorReaper/live Ljava/util/Set;
    aload_1
    invokeinterface java/util/Set/remove(Ljava/lang/Object;)Z 2
    pop
    aload_1
    getfield py2apk$ErrorRef/observed Ljava/util/concurrent/atomic/AtomicBoolean;
    invokevirtual java/util/concurrent/atomic/AtomicBoolean/get()Z
    ifne L_loop
    aload_1
    getfield py2apk$ErrorRef/reported Ljava/util/concurrent/atomic/AtomicBoolean;
    iconst_0
    iconst_1
    invokevirtual java/util/concurrent/atomic/AtomicBoolean/compareAndSet(ZZ)Z
    ifeq L_loop
    aload_1
    getfield py2apk$ErrorRef/error Ljava/lang/Throwable;
    getstatic java/lang/System/err Ljava/io/PrintStream;
    invokevirtual java/lang/Throwable/printStackTrace(Ljava/io/PrintStream;)V
L_end:
    goto L_loop
L_catch:
    pop
    goto L_loop
.end method
"""

_LOOPER_HOLDER_JASMIN = """.source py2apk.py
.class public py2apk$LooperHolder
.super java/lang/Object

.field private static final "getMain" Ljava/lang/reflect/Method;
.field private static final "myLooper" Ljava/lang/reflect/Method;

.method static <clinit>()V
    .limit stack 4
    .limit locals 3
.catch java/lang/Throwable from L_try to L_end using L_catch
    aconst_null
    astore_0
    aconst_null
    astore_1
L_try:
    ldc "android.os.Looper"
    invokestatic java/lang/Class/forName(Ljava/lang/String;)Ljava/lang/Class;
    astore_2
    aload_2
    ldc "getMainLooper"
    aconst_null
    invokevirtual java/lang/Class/getMethod(Ljava/lang/String;[Ljava/lang/Class;)Ljava/lang/reflect/Method;
    astore_0
    aload_2
    ldc "myLooper"
    aconst_null
    invokevirtual java/lang/Class/getMethod(Ljava/lang/String;[Ljava/lang/Class;)Ljava/lang/reflect/Method;
    astore_1
L_end:
    goto L_store
L_catch:
    pop
    aconst_null
    astore_0
    aconst_null
    astore_1
L_store:
    aload_0
    putstatic py2apk$LooperHolder/getMain Ljava/lang/reflect/Method;
    aload_1
    putstatic py2apk$LooperHolder/myLooper Ljava/lang/reflect/Method;
    return
.end method

.method public static isUiThread()Z
    .limit stack 3
    .limit locals 2
.catch java/lang/Throwable from L_try to L_end using L_catch
    getstatic py2apk$LooperHolder/getMain Ljava/lang/reflect/Method;
    astore_0
    aload_0
    ifnull L_false
    getstatic py2apk$LooperHolder/myLooper Ljava/lang/reflect/Method;
    astore_1
    aload_1
    ifnull L_false
L_try:
    aload_0
    aconst_null
    aconst_null
    invokevirtual java/lang/reflect/Method/invoke(Ljava/lang/Object;[Ljava/lang/Object;)Ljava/lang/Object;
    astore_0
    aload_0
    ifnull L_false
    aload_1
    aconst_null
    aconst_null
    invokevirtual java/lang/reflect/Method/invoke(Ljava/lang/Object;[Ljava/lang/Object;)Ljava/lang/Object;
    aload_0
    if_acmpne L_false
    iconst_1
    ireturn
L_end:
L_catch:
    pop
L_false:
    iconst_0
    ireturn
.end method
"""


def _checked_other(parameter: str) -> tuple[str, ...]:
    """Push ``this`` and the other operand. A wrong type is ``NotImplemented``."""
    jvm = _jvm_descriptor(parameter)
    unbox = _NUMBER_VALUES.get(jvm)
    wanted = unbox[0] if unbox else (jvm if jvm[0] == "[" else _internal_name(jvm))
    lines = [
        "    aconst_null",
        "    aload_2",
        f"    instanceof {wanted}",
        "    ifeq L_none",
        "    pop",
        "    aload_0",
        "    aload_2",
        f"    checkcast {wanted}",
    ]
    if unbox:
        lines.append(f"    invokevirtual {wanted}/{unbox[1]}(){jvm}")
    return tuple(lines)


_NUMBER_VALUES = {
    "Z": ("java/lang/Boolean", "booleanValue"),
    "I": ("java/lang/Integer", "intValue"),
    "J": ("java/lang/Number", "longValue"),
    "F": ("java/lang/Number", "floatValue"),
    "D": ("java/lang/Number", "doubleValue"),
}


def _async_interface_class(
internal: str, method: str) -> str:
    return (
        f".source py2apk.py\n"
        f".interface public abstract py2apk/{internal}\n"
        ".super java/lang/Object\n\n"
        f".method public abstract {method}\n"
        ".end method\n"
    )
