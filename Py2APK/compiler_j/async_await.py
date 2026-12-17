"""Async def and await lowering with Promise metadata."""

from __future__ import annotations

import ast
import json
from typing import Any, ClassVar

from Py2APK.compiler_j.base import _CompilerBase
from Py2APK.compiler_j.lambdas import _non_final_names
from Py2APK.compiler_j.types import (
    _ASYNC_ITERABLE_DESCRIPTOR,
    _ASYNC_ITERATOR_DESCRIPTOR,
    _BOX_METHODS,
    _PY2APK_PROMISE,
    _UNBOX_METHODS,
    JasminCompilerError,
    _async_interface_ref,
    _descriptor,
    _internal_name,
    _is_promise_ref,
    _jvm_descriptor,
    _return_opcode,
)

_PROMISE_DESCRIPTOR = _descriptor(_PY2APK_PROMISE)
_OBJECT_DESCRIPTOR = "Ljava/lang/Object;"
_AWAIT_UNKNOWN = "await:unknown"


class _AsyncIteratorMixin(_CompilerBase):
    def _record_async_store(
        self,
        target: ast.expr,
        value: ast.expr,
        descriptor: str,
        annotation: ast.expr | None,
    ) -> None:
        if not isinstance(target, ast.Name):
            return
        stored = _jvm_descriptor(descriptor)
        if stored not in {_ASYNC_ITERATOR_DESCRIPTOR, _ASYNC_ITERABLE_DESCRIPTOR}:
            self.async_elements.pop(target.id, None)
            return
        element = (
            self._async_annotation_element(annotation)
            if annotation is not None
            else None
        )
        if element is None and isinstance(value, ast.Name):
            element = self.async_elements.get(value.id)
        if element is None:
            self.async_elements.pop(target.id, None)
            return
        self._set_mapped_element(
            self.async_elements, target, element, "async iterator element type"
        )

    def _promise_element(self, node: ast.expr) -> str | None:
        if isinstance(node, ast.Name):
            if node.id in self.locals or node.id in self.promise_elements:
                return self.promise_elements.get(node.id)
            return None
        if not isinstance(node, ast.Call):
            return None
        if self._is_anext_call(node):
            _descriptor, element, _needs_aiter = self._resolve_anext_call(node)
            return element
        py2apk_name = self._py2apk_call_name(node)
        if py2apk_name == "resolved":
            argument: ast.expr | None = None
            if len(node.args) == 1 and not node.keywords:
                argument = node.args[0]
            elif (
                not node.args
                and len(node.keywords) == 1
                and node.keywords[0].arg == "value"
            ):
                argument = node.keywords[0].value
            if argument is not None:
                arg_type = self._type_of(argument)
                return "V" if arg_type == "null" else arg_type
            return None
        if py2apk_name == "rejected":
            return None
        binding = self._call_owner_name(node)
        if binding is None:
            return None
        owner, name = binding
        return self._promises_for_owner(owner, name)

    def _promises_for_owner(self, owner: str, name: str) -> str | None:
        if owner == self.class_internal:
            found = self.promises.get(name)
            if found is not None:
                return found
        typed = self.project.get(owner)
        if typed is not None:
            return typed.promises.get(name)
        return None

    def _call_owner_name(self, node: ast.Call) -> tuple[str, str] | None:
        func = node.func
        if isinstance(func, ast.Name):
            if func.id in self.locals:
                return None
            imported = self.imported_functions.get(func.id)
            if imported is not None:
                return imported
            if func.id in self.promises:
                return self.class_internal, func.id
            if "/" in self.class_internal:
                parent = self.class_internal.rsplit("/", 1)[0]
                parent_type = self.project.get(parent)
                if parent_type is not None and func.id in parent_type.promises:
                    return parent, func.id
            return None
        if not isinstance(func, ast.Attribute):
            return None
        value = func.value
        if isinstance(value, ast.Name) and value.id == "self" and value.id in self.locals:
            return self.class_internal, func.attr
        if self._is_type_reference(value):
            try:
                owner = self._resolve_type_name(value)
            except JasminCompilerError:
                return None
            return owner, func.attr
        try:
            receiver = self._type_of(value)
        except JasminCompilerError:
            return None
        if not receiver.startswith("L"):
            return None
        return _internal_name(receiver), func.attr

    def _py2apk_call_name(self, node: ast.Call) -> str | None:
        func = node.func
        if isinstance(func, ast.Name):
            if func.id in self.locals:
                return None
            imported = self.imported_functions.get(func.id)
            if imported is not None and imported[0] == "py2apk":
                return imported[1]
            return None
        if isinstance(func, ast.Attribute):
            if isinstance(func.value, ast.Name) and func.value.id in self.locals:
                return None
            try:
                owner = self._resolve_type_name(func.value)
            except JasminCompilerError:
                return None
            if owner == "py2apk":
                return func.attr
        return None

    def _is_rejected_expression(self, node: ast.expr) -> bool:
        return isinstance(node, ast.Call) and self._py2apk_call_name(node) == "rejected"

    def _is_anext_call(self, node: ast.Call) -> bool:
        return (
            isinstance(node.func, ast.Name)
            and node.func.id == "anext"
            and node.func.id not in self.locals
        )

    def _resolve_anext_call(
        self, node: ast.Call
    ) -> tuple[str, str, bool]:
        if not self.in_async:
            raise self.error(node, "anext() is only supported inside async def")
        if node.keywords:
            raise self.error(node, "anext() does not accept keyword arguments")
        if len(node.args) > 1:
            raise self.error(node, "anext() default values are unsupported")
        if len(node.args) != 1:
            raise self.error(node, "anext() takes exactly one argument")
        return self._resolve_async_iterable(node.args[0])

    def _resolve_async_iterable(
        self, node: ast.expr
    ) -> tuple[str, str, bool]:
        descriptor = self._type_of(node)
        if self._is_async_generator_type(descriptor):
            owner = _internal_name(descriptor)
            element = self.async_generator_elements.get(owner)
            if element is None:
                raise self.error(node, "async generator has no element type")
            return descriptor, element, False
        if descriptor in {
            _ASYNC_ITERATOR_DESCRIPTOR,
            _ASYNC_ITERABLE_DESCRIPTOR,
        }:
            element = None
            if isinstance(node, ast.Name):
                element = self.async_elements.get(node.id)
            if element is None:
                raise self.error(
                    node, "async iterator annotation requires a known element type"
                )
            return descriptor, element, descriptor == _ASYNC_ITERABLE_DESCRIPTOR
        if descriptor.startswith("L") and descriptor.endswith(";"):
            owner = _internal_name(descriptor)
            info = self._async_protocol(owner)
            if info is not None and self._async_protocol_ok(owner):
                return descriptor, info[0], True
        raise self.error(node, "expected an async iterator or async iterable")

    def _emit_anext_call(self, node: ast.Call) -> str:
        _descriptor, _element, needs_aiter = self._resolve_anext_call(node)
        produced = self._expression(node.args[0])
        if needs_aiter:
            self._instruction(
                "invokeinterface py2apk/AsyncIterable/__aiter__"
                "()Lpy2apk/AsyncIterator; 1"
            )
        elif produced != _ASYNC_ITERATOR_DESCRIPTOR:
            self._instruction("checkcast py2apk/AsyncIterator")
        self._instruction(
            "invokeinterface py2apk/AsyncIterator/__anext__()Lpy2apk/Promise; 1"
        )
        return _PROMISE_DESCRIPTOR

    def _type_anext_call(self, node: ast.Call) -> str:
        _ = self._resolve_anext_call(node)
        return _PROMISE_DESCRIPTOR

    def _async_for_statement(self, node: ast.AsyncFor) -> None:
        if not self.in_async:
            raise self.error(node, "async for is only supported inside async def")
        names = self._for_target_names(node.target)
        _descriptor, element, needs_aiter = self._resolve_async_iterable(node.iter)
        produced = self._expression(node.iter)
        if needs_aiter:
            self._instruction(
                "invokeinterface py2apk/AsyncIterable/__aiter__"
                "()Lpy2apk/AsyncIterator; 1"
            )
        elif produced != _ASYNC_ITERATOR_DESCRIPTOR:
            self._instruction("checkcast py2apk/AsyncIterator")
        iterator = self._cursor_name("ait")
        self._keep(iterator, _ASYNC_ITERATOR_DESCRIPTOR, node)
        self._emit_for_caught(
            node,
            names,
            element,
            iterator,
            (
                "invokeinterface py2apk/AsyncIterator/__anext__()Lpy2apk/Promise; 1",
                "invokevirtual py2apk/Promise/get()Ljava/lang/Object;",
            ),
            "java/util/NoSuchElementException",
        )


class _AsyncMixin(_AsyncIteratorMixin):
    STMT_HANDLERS: ClassVar[dict[type[Any], str]] = {
        ast.AsyncFor: "_async_for_statement",
    }
    EXPR_HANDLERS: ClassVar[dict[type[Any], str]] = {
        ast.Await: "_await_handler",
    }
    TYPE_HANDLERS: ClassVar[dict[type[Any], str]] = {
        ast.Await: "_type_of_await",
    }

    def _await_handler(self, node: ast.Await) -> str:
        return self._await_expression(node, None)

    def _expression_expected(self, node: ast.expr, wanted: str) -> str:
        if isinstance(node, ast.Await):
            return self._await_expression(node, wanted)
        return self._expression(node)

    def _argument_type(self, node: ast.expr) -> str:
        if isinstance(node, ast.Await):
            actual = self._type_of(node.value)
            if self._is_future_type(actual):
                return _AWAIT_UNKNOWN
            if actual == _PROMISE_DESCRIPTOR and self._is_rejected_expression(node.value):
                return _AWAIT_UNKNOWN
            return self._type_of_awaited(node, None)
        return self._type_of(node)

    def _argument_compatible(self, actual: str, wanted: str) -> bool:
        if actual == _AWAIT_UNKNOWN:
            return True
        return super()._argument_compatible(actual, wanted)

    def _type_expected(self, node: ast.expr, wanted: str) -> str:
        if isinstance(node, ast.Await):
            return self._type_of_awaited(node, wanted)
        return self._type_of(node)

    def _type_of_await(self, node: ast.Await) -> str:
        return self._type_of_awaited(node, None)

    def _type_of_awaited(self, node: ast.Await, expected: str | None) -> str:
        expr = node.value
        actual = self._type_of(expr)
        if actual == _PROMISE_DESCRIPTOR:
            element = self._promise_element(expr)
            if element is not None:
                return element
            if self._is_rejected_expression(expr):
                if expected is not None:
                    return expected
                if self.discard_expression:
                    return _OBJECT_DESCRIPTOR
                return _OBJECT_DESCRIPTOR
            raise self.error(
                node, "await requires a Promise with known element type"
            )
        if self._is_future_type(actual):
            if expected is not None:
                if expected == "V":
                    raise self.error(
                        node, "Future await cannot be used as a void value"
                    )
                return expected
            return _OBJECT_DESCRIPTOR
        raise self.error(node, "await requires a Promise or Future")

    def _await_expression(self, node: ast.Await, expected: str | None) -> str:
        if not self.in_async:
            raise self.error(node, "await is only supported inside async def")
        expr = node.value
        actual = self._type_of(expr)
        if actual == _PROMISE_DESCRIPTOR:
            element = self._promise_element(expr)
            if element is not None:
                _ = self._expression(expr)
                self._instruction(
                    "invokevirtual py2apk/Promise/get()Ljava/lang/Object;"
                )
                return self._restore_awaited_type(element, node)
            if self._is_rejected_expression(expr):
                _ = self._expression(expr)
                self._instruction(
                    "invokevirtual py2apk/Promise/get()Ljava/lang/Object;"
                )
                if expected is not None:
                    if expected == "V":
                        self._instruction("pop")
                        return "V"
                    return self._coerce_from_object(expected, node)
                if self.discard_expression:
                    return _OBJECT_DESCRIPTOR
                raise self.error(
                    node,
                    "await of rejected(...) needs an annotation, cast, or statement discard",
                )
            raise self.error(
                node, "await requires a Promise with known element type"
            )
        if self._is_future_type(actual):
            if expected == "V":
                raise self.error(
                    node, "Future await cannot be used as a void value"
                )
            _ = self._expression(expr)
            self._instruction(
                "invokeinterface java/util/concurrent/Future/get()Ljava/lang/Object; 1"
            )
            if expected is None:
                return _OBJECT_DESCRIPTOR
            return self._coerce_from_object(expected, node)
        raise self.error(node, "await requires a Promise or Future")

    def _restore_awaited_type(self, element: str, node: ast.AST) -> str:
        if element == "V":
            self._instruction("pop")
            return "V"
        return self._coerce_from_object(element, node)

    def _coerce_from_object(self, wanted: str, node: ast.AST) -> str:
        if wanted in _UNBOX_METHODS:
            owner, name, descriptor = _UNBOX_METHODS[wanted]
            self._instruction(f"checkcast {owner}")
            self._instruction(f"invokevirtual {owner}/{name}{descriptor}")
            return wanted
        if wanted.startswith("["):
            self._instruction(f"checkcast {wanted}")
            return wanted
        if wanted.startswith("L"):
            if wanted != _OBJECT_DESCRIPTOR:
                self._instruction(f"checkcast {_internal_name(wanted)}")
            return wanted
        if wanted == "V":
            self._instruction("pop")
            return "V"
        raise self.error(node, f"cannot restore awaited type {wanted}")

    def _is_future_type(self, actual: str) -> bool:
        if not (actual.startswith("L") and actual.endswith(";")):
            return False
        internal = _internal_name(actual)
        if internal == "java/util/concurrent/Future":
            return True
        return self._related(internal, "java/util/concurrent/Future", set())

    def _note_parameter_annotations(self, arguments: list[ast.arg]) -> None:
        for argument in arguments:
            if argument.annotation is None:
                continue
            element = self._promise_annotation_element(argument.annotation)
            if element is not None:
                self.promise_elements[argument.arg] = element
                continue
            async_element = self._async_annotation_element(argument.annotation)
            if async_element is not None:
                self.async_elements[argument.arg] = async_element

    def _subscript_annotation_element(
        self, annotation: ast.expr | None, kind: str
    ) -> str | None:
        if annotation is None:
            return None
        if isinstance(annotation, ast.Constant) and isinstance(annotation.value, str):
            try:
                parsed = ast.parse(annotation.value, mode="eval").body
            except SyntaxError as exc:
                raise self.error(
                    annotation, f"invalid string annotation {annotation.value!r}"
                ) from exc
            if not isinstance(parsed, ast.expr):
                raise self.error(
                    annotation, f"invalid string annotation {annotation.value!r}"
                )
            return self._subscript_annotation_element(parsed, kind)
        if not isinstance(annotation, ast.Subscript):
            return None
        if kind == "promise":
            if not _is_promise_ref(annotation.value, self.imports):
                return None
            message = "Promise accepts one type argument"
        else:
            if _async_interface_ref(annotation.value, self.imports) is None:
                return None
            message = "async iterator annotations accept one type argument"
        if isinstance(annotation.slice, ast.Tuple):
            raise self.error(annotation, message)
        return self._annotation(annotation.slice)

    def _async_annotation_element(
        self, annotation: ast.expr | None
    ) -> str | None:
        return self._subscript_annotation_element(annotation, "async")

    def _promise_annotation_element(self, annotation: ast.expr | None) -> str | None:
        return self._subscript_annotation_element(annotation, "promise")

    def _record_promise_store(
        self,
        target: ast.expr,
        value: ast.expr,
        descriptor: str,
        annotation: ast.expr | None,
    ) -> None:
        if not isinstance(target, ast.Name):
            return
        if _jvm_descriptor(descriptor) != _PROMISE_DESCRIPTOR:
            self.promise_elements.pop(target.id, None)
            return
        if annotation is not None:
            element = self._promise_annotation_element(annotation)
            if element is None:
                self.promise_elements.pop(target.id, None)
                return
            value_element = self._promise_element(value)
            if value_element is not None and value_element != element:
                raise self.error(
                    value,
                    f"promise element type {value_element} does not match {element}",
                )
            self._set_mapped_element(
                self.promise_elements, target, element, "promise element type"
            )
            return
        element = self._promise_element(value)
        if element is None:
            self.promise_elements.pop(target.id, None)
            return
        self._set_mapped_element(
            self.promise_elements, target, element, "promise element type"
        )

    def _compile_async_method(self, node: ast.AsyncFunctionDef) -> None:
        signature = self.methods[node.name]
        element = self.promises.get(node.name)
        if element is None:
            raise self.error(node, "async def is missing return metadata")
        is_static = signature.opcode == "invokestatic"
        capture_defs: list[tuple[str, str, str]] = []
        if not is_static:
            capture_defs.append(("$self", "self", _descriptor(self.class_internal)))
        arguments = node.args.args if is_static else node.args.args[1:]
        for argument, descriptor in zip(arguments, signature.parameters, strict=True):
            capture_defs.append((argument.arg, argument.arg, descriptor))
        self.async_serial += 1
        serial = self.async_serial
        task_internal = f"{self.class_internal}$async${serial}"
        simple = self.class_internal.rsplit("/", 1)[-1]
        self.non_final_locals = _non_final_names(node)
        saved = (
            self.instructions,
            self.locals,
            self.next_local,
            self.preview_locals,
            self.lambda_body,
            self.list_elements,
            self.promise_elements,
            self.async_elements,
            self.loops,
            self.handlers,
            self.method_result,
            self.in_async,
            self.discard_expression,
            self.mutable_lists,
            self.field_list_ids,
            self.generator_internal,
            self.generator_element,
            self.generator_fields,
            self.generator_exhausted,
            self.resume_labels,
            self.yield_cursor,
        )
        try:
            # Compile the public scheduling wrapper in the owner class.
            self._bind_parameters(node, signature, static=is_static)
            self.method_result = signature.result
            self._instruction("new py2apk/Promise")
            self._instruction("dup")
            self._instruction("invokespecial py2apk/Promise/<init>()V")
            promise_slot = self.next_local
            self.next_local += 1
            self._instruction(f"astore {promise_slot}")
            self._instruction(f"new {task_internal}")
            self._instruction("dup")
            self._instruction(f"aload {promise_slot}")
            for _field_name, local_name, _capture_descriptor in capture_defs:
                self._load_local(local_name)
            ctor_params = "Lpy2apk/Promise;" + "".join(
                descriptor for _field_name, _local_name, descriptor in capture_defs
            )
            self._instruction(f"invokespecial {task_internal}/<init>({ctor_params})V")
            self._instruction("invokestatic py2apk/submit(Ljava/lang/Runnable;)V")
            self._instruction(f"aload {promise_slot}")
            self._instruction("areturn")
            wrapper = list(self.instructions)
            wrapper_limit = self.next_local

            # Compile the body in the task class context.
            self.instructions = []
            self.locals = {}
            self.next_local = 1
            self.preview_locals = {}
            self.list_elements = {}
            self.promise_elements = {}
            self.async_elements = {}
            self.loops = []
            self.handlers = []
            self.method_result = element
            self.in_async = True
            self.discard_expression = False
            self.mutable_lists = set()
            self.field_list_ids = set()
            self.generator_internal = None
            self.generator_element = None
            self.generator_fields = None
            self.generator_exhausted = None
            self.resume_labels = []
            self.yield_cursor = 0
            slot = 1
            for _field_name, local_name, descriptor in capture_defs:
                self.locals[local_name] = (slot, descriptor)
                self.preview_locals[local_name] = descriptor
                slot += 2 if descriptor in {"D", "J"} else 1
            self.next_local = slot
            self.lambda_body = "self" in self.locals
            self._note_parameter_annotations(arguments)
            self._classify_lists(node.body)
            for field_name, local_name, descriptor in capture_defs:
                self._instruction("aload_0")
                self._instruction(
                    f"getfield {task_internal}/{field_name} {descriptor}"
                )
                self._instruction(
                    f"{self._store_opcode(descriptor)} {self.locals[local_name][0]}"
                )
            for statement in node.body:
                self._statement(statement)
            if element == "V":
                self._instruction("return")
            else:
                self._emit_default(element)
                self._instruction(_return_opcode(element))
            body = list(self.instructions)
            body_limit = self.next_local
        finally:
            (
                self.instructions,
                self.locals,
                self.next_local,
                self.preview_locals,
                self.lambda_body,
                self.list_elements,
                self.promise_elements,
                self.async_elements,
                self.loops,
                self.handlers,
                self.method_result,
                self.in_async,
                self.discard_expression,
                self.mutable_lists,
                self.field_list_ids,
                self.generator_internal,
                self.generator_element,
                self.generator_fields,
                self.generator_exhausted,
                self.resume_labels,
                self.yield_cursor,
            ) = saved

        access = "public static" if is_static else "public"
        self.lines.append(f".method {access} {node.name}{signature.descriptor}")
        self.lines.append("    .limit stack 32")
        self.lines.append(f"    .limit locals {max(wrapper_limit, 1)}")
        self.lines.extend(wrapper)
        self.lines.append(".end method")
        self.lines.append("")

        lines = [
            f".source {self.source.name}",
            f".class public {task_internal}",
            ".super java/lang/Object",
            ".implements java/lang/Runnable",
            "",
            '.field private "$promise" Lpy2apk/Promise;',
        ]
        for field_name, _local_name, descriptor in capture_defs:
            lines.append(f".field private {json.dumps(field_name)} {descriptor}")
        lines.append("")
        lines.append(f".method public <init>({ctor_params})V")
        lines.append("    .limit stack 32")
        ctor_locals = 1
        for descriptor in ["Lpy2apk/Promise;"] + [
            descriptor for _field_name, _local_name, descriptor in capture_defs
        ]:
            ctor_locals += 2 if descriptor in {"D", "J"} else 1
        lines.append(f"    .limit locals {max(ctor_locals, 1)}")
        lines.append("    aload_0")
        lines.append("    invokespecial java/lang/Object/<init>()V")
        ctor_slot = 1
        field_rows = [("$promise", "Lpy2apk/Promise;")] + [
            (field_name, descriptor)
            for field_name, _local_name, descriptor in capture_defs
        ]
        for field_name, descriptor in field_rows:
            lines.append("    aload_0")
            lines.append(f"    {self._load_opcode(descriptor)} {ctor_slot}")
            lines.append(f"    putfield {task_internal}/{field_name} {descriptor}")
            ctor_slot += 2 if descriptor in {"D", "J"} else 1
        lines.extend(("    return", ".end method", ""))
        lines.append(f".method private $body(){element}")
        lines.append("    .limit stack 32")
        lines.append(f"    .limit locals {max(body_limit, 1)}")
        lines.extend(body)
        lines.extend((".end method", ""))
        start = self._label("async_start")
        end = self._label("async_end")
        fail = self._label("async_fail")
        lines.extend(
            (
                ".method public run()V",
                "    .limit stack 32",
                "    .limit locals 2",
                f".catch java/lang/Throwable from {start} to {end} using {fail}",
                f"{start}:",
                "    aload_0",
                f"    getfield {task_internal}/$promise Lpy2apk/Promise;",
                "    aload_0",
                f"    invokespecial {task_internal}/$body(){element}",
            )
        )
        if element == "V":
            lines.append("    aconst_null")
        elif element in _BOX_METHODS:
            owner, name = _BOX_METHODS[element]
            lines.append(
                f"    invokestatic {owner}/{name}({element})L{owner};"
            )
        lines.extend(
            (
                "    invokevirtual py2apk/Promise/complete(Ljava/lang/Object;)V",
                f"{end}:",
                "    return",
                f"{fail}:",
                "    astore_1",
                "    aload_0",
                f"    getfield {task_internal}/$promise Lpy2apk/Promise;",
                "    aload_1",
                "    invokevirtual py2apk/Promise/fail(Ljava/lang/Throwable;)V",
                "    return",
                ".end method",
                "",
            )
        )
        filename = f"{simple}$async${serial}.j"
        if any(name == filename for name, _text in self.extra_classes):
            filename = (
                self.class_internal.replace("/", "$") + f"$async${serial}.j"
            )
        self.extra_classes.append((filename, "\n".join(lines) + "\n"))
