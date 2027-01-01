"""Listener lambdas and method references."""

from __future__ import annotations

import ast
import copy
import json
from typing import Any, ClassVar

from Py2APK.classfile import parameter_descriptors
from Py2APK.compiler_j.base import _CompilerBase
from Py2APK.compiler_j.generators import (
    _loaded_names,
    _named_targets,
)
from Py2APK.compiler_j.generic import _OBJECT, _is_empty_container
from Py2APK.compiler_j.passes.facts import get_function_facts, is_eager_call
from Py2APK.compiler_j.types import (
    _STRING,
    _UNBOX_METHODS,
    JasminCompilerError,
    _bare_lines,
    _function_type,
    _immediate_return,
    _jvm_descriptor,
    _list_element,
    _MethodSignature,
    _parse_function_type,
    _return_opcode,
)


class _LambdasMixin(_CompilerBase):
    EXPR_HANDLERS: ClassVar[dict[type[Any], str]] = {
        ast.Lambda: "_emit_lambda_value"
    }
    TYPE_HANDLERS: ClassVar[dict[type[Any], str]] = {ast.Lambda: "_type_of_lambda"}

    def _type_of_lambda(self, _node: ast.Lambda) -> str:
        return "lambda"

    def _is_method_reference(self, node: ast.expr) -> bool:
        return (
            isinstance(node, ast.Attribute)
            and isinstance(node.value, ast.Name)
            and node.value.id == "self"
            and self._instance_field(self.class_internal, node.attr) is None
            and node.attr in self.methods
        )

    def _is_interface_type(self, descriptor: str) -> bool:
        if not (descriptor.startswith("L") and descriptor.endswith(";")):
            return False
        return self.catalog.is_interface(descriptor[1:-1])

    def _listener_methods(
        self, descriptor: str
    ) -> tuple[str, list[tuple[str, tuple[str, ...], str]]] | None:
        if not (descriptor.startswith("L") and descriptor.endswith(";")):
            return None
        internal = descriptor[1:-1]
        if not self.catalog.is_interface(internal):
            return None
        declared = [
            (name, parameter_descriptors(params), result)
            for name, params, result in self.catalog.interface_methods(internal)
        ]
        return internal, declared

    def _emit_listener(self, node: ast.expr, expected: str) -> None:
        found = self._listener_methods(expected)
        if found is None or not found[1]:
            raise self.error(
                node, "a lambda needs an interface with one method; write a class"
            )
        interface, declared = found
        if self._is_method_reference(node):
            if not isinstance(node, ast.Attribute):
                raise self.error(node, "a method reference must be an attribute")
            chosen, listener = self._method_reference_choice(node, declared)
        else:
            chosen = self._lambda_choice(node, declared)
            listener = node
        if not isinstance(listener, ast.Lambda):
            raise self.error(
                node, "a lambda needs an interface with one method; write a class"
            )
        method_name, parameters, result = chosen
        listener = self._bind_lambda_defaults(listener, len(parameters), for_listener=True)
        names = [arg.arg for arg in listener.args.args]
        stubs = [item for item in declared if item != chosen]
        self._emit_lambda(
            listener,
            interface,
            method_name,
            tuple(zip(names, parameters, strict=True)),
            result,
            stubs,
        )

    def _lambda_choice(
        self,
        node: ast.expr,
        declared: list[tuple[str, tuple[str, ...], str]],
    ) -> tuple[str, tuple[str, ...], str]:
        if not isinstance(node, ast.Lambda):
            raise self.error(
                node, "a lambda needs an interface with one method; write a class"
            )
        max_pos = len(node.args.posonlyargs) + len(node.args.args)
        min_pos = max_pos - len(node.args.defaults)
        if len(declared) == 1:
            _name, parameters, _result = declared[0]
            if not (min_pos <= len(parameters) <= max_pos):
                raise self.error(
                    node,
                    f"lambda has {max_pos} arguments, the listener method has {len(parameters)}",
                )
            return declared[0]
        matches = [item for item in declared if min_pos <= len(item[1]) <= max_pos]
        if not matches:
            raise self.error(
                node, "lambda matches no method of this interface; write a class"
            )
        if len(matches) > 1:
            raise self.error(node, "lambda matches more than one method; write a class")
        return matches[0]

    def _method_reference_choice(
        self,
        node: ast.Attribute,
        declared: list[tuple[str, tuple[str, ...], str]],
    ) -> tuple[tuple[str, tuple[str, ...], str], ast.Lambda]:
        method = self.methods[node.attr]
        matches = [
            item
            for item in declared
            if item[1] == method.parameters and item[2] == method.result
        ]
        if len(matches) != 1:
            raise self.error(
                node, f"{node.attr} does not match the listener method; write a lambda"
            )
        chosen = matches[0]
        return chosen, self._method_reference_lambda(node, chosen[1], chosen[2])

    def _method_reference_lambda(
        self,
        node: ast.Attribute,
        parameters: tuple[str, ...],
        result: str,
    ) -> ast.Lambda:
        method = self.methods[node.attr]
        if method.parameters != parameters or method.result != result:
            raise self.error(
                node, f"{node.attr} does not match the listener method; write a lambda"
            )
        arguments = ", ".join(f"a{index}" for index in range(len(parameters)))
        call = f"self.{node.attr}({arguments})" if arguments else f"self.{node.attr}()"
        header = f"lambda {arguments}: {call}" if arguments else f"lambda: {call}"
        parsed = ast.parse(header, mode="eval").body
        if not isinstance(parsed, ast.Lambda):
            raise self.error(
                node, f"{node.attr} does not match the listener method; write a lambda"
            )
        ast.copy_location(parsed, node)
        ast.fix_missing_locations(parsed)
        return parsed

    def _emit_lambda(
        self,
        node: ast.Lambda,
        interface: str,
        method_name: str,
        parameters: tuple[tuple[str, str], ...],
        result: str,
        stubs: list[tuple[str, tuple[str, ...], str]],
    ) -> None:
        bound = {name for name, _descriptor in parameters}
        captures = [
            (name, self.locals[name][1]) for name in self._captured_names(node, bound)
        ]
        self.lambda_serial += 1
        simple = self.class_internal.rsplit("/", 1)[-1]
        internal = f"{self.class_internal}$lambda${self.lambda_serial}"
        filename = f"{simple}$lambda${self.lambda_serial}.j"
        descriptor = "".join(
            _jvm_descriptor(descriptor) for _name, descriptor in captures
        )
        self._instruction(f"new {internal}")
        self._instruction("dup")
        for name, capture_type in captures:
            slot = self.locals[name][0]
            self._instruction(f"{self._load_opcode(capture_type)} {slot}")
        self._instruction(f"invokespecial {internal}/<init>({descriptor})V")
        self.extra_classes.append(
            (
                filename,
                self._lambda_class(
                    node,
                    internal,
                    interface,
                    method_name,
                    parameters,
                    result,
                    captures,
                    stubs,
                ),
            )
        )

    def _lambda_class(
        self,
        node: ast.Lambda,
        internal: str,
        interface: str,
        method_name: str,
        parameters: tuple[tuple[str, str], ...],
        result: str,
        captures: list[tuple[str, str]],
        stubs: list[tuple[str, tuple[str, ...], str]],
    ) -> str:
        body, limit = self._compile_lambda_body(
            node,
            internal,
            parameters,
            result,
            captures,
            "lambda has type {produced}, listener method returns {result}",
        )
        parameter_descriptor = "".join(descriptor for _name, descriptor in parameters)
        methods = [
            (
                f".method public {method_name}({parameter_descriptor}){result}",
                body,
                limit,
                32,
            )
        ]
        for stub_name, stub_parameters, stub_result in stubs:
            stub_descriptor = "".join(stub_parameters)
            stub_locals = 1 + sum(
                2 if descriptor in {"D", "J"} else 1 for descriptor in stub_parameters
            )
            methods.append(
                (
                    f".method public {stub_name}({stub_descriptor}){stub_result}",
                    list(_immediate_return(stub_result)),
                    stub_locals,
                    1,
                )
            )
        return self._emit_synthetic_class(
            self.source.name,
            internal,
            "java/lang/Object",
            interface,
            captures,
            methods,
        )

    def _lambda_body_locals(
        self,
        parameters: tuple[tuple[str, str], ...],
        captures: list[tuple[str, str]],
    ) -> tuple[dict[str, tuple[int, str]], int]:
        body_locals: dict[str, tuple[int, str]] = {}
        slot = 1
        for name, descriptor in (*parameters, *captures):
            body_locals[name] = (slot, descriptor)
            slot += 2 if descriptor in {"D", "J"} else 1
        return body_locals, slot

    def _compile_lambda_body(
        self,
        node: ast.Lambda,
        internal: str,
        parameters: tuple[tuple[str, str], ...],
        result: str,
        captures: list[tuple[str, str]],
        mismatch: str,
    ) -> tuple[list[str], int]:
        body_locals, slot = self._lambda_body_locals(parameters, captures)
        saved = (
            self.instructions,
            self.locals,
            self.next_local,
            self.lambda_body,
            self.list_elements,
            self.in_async,
            self.promise_elements,
            self._stmt_depth,
            self._born_inits,
            self._born_slots,
        )
        self.instructions = []
        self.locals = body_locals
        self.next_local = slot
        self.lambda_body = True
        self.in_async = False
        self._stmt_depth = 0
        self._born_inits = []
        self._born_slots = set()
        self.promise_elements = {
            name: self.promise_elements[name]
            for name, _descriptor in captures
            if name in self.promise_elements
        }
        self.list_elements = {
            name: self.list_elements[name]
            for name, _descriptor in captures
            if name in self.list_elements
        }
        try:
            self._load_captures(internal, captures, body_locals)
            produced = self._expression_as(node.body, result)
            self._finish_lambda_result(node, produced, result, mismatch)
            body = [*self._born_inits, *self.instructions]
            limit = self.next_local
        finally:
            (
                self.instructions,
                self.locals,
                self.next_local,
                self.lambda_body,
                self.list_elements,
                self.in_async,
                self.promise_elements,
                self._stmt_depth,
                self._born_inits,
                self._born_slots,
            ) = saved
        return body, limit

    def _load_captures(
        self,
        internal: str,
        captures: list[tuple[str, str]],
        body_locals: dict[str, tuple[int, str]],
    ) -> None:
        for name, descriptor in captures:
            self._instruction("aload_0")
            self._instruction(
                f"getfield {internal}/{name} {_jvm_descriptor(descriptor)}"
            )
            self._instruction(
                f"{self._store_opcode(descriptor)} {body_locals[name][0]}"
            )

    def _finish_lambda_result(
        self, node: ast.Lambda, produced: str, result: str, mismatch: str
    ) -> None:
        if result == "V":
            if produced != "V":
                self._instruction("pop2" if produced in {"D", "J"} else "pop")
            self._instruction("return")
            return
        if produced == "V" and result == "Ljava/lang/Object;":
            self._instruction("aconst_null")
            self._instruction("areturn")
            return
        if produced != result:
            raise self.error(node, mismatch.format(produced=produced, result=result))
        self._instruction(_return_opcode(result))

    def _emit_synthetic_class(
        self,
        source: str,
        internal: str,
        super_name: str,
        interface: str | None,
        captures: list[tuple[str, str]],
        methods: list[tuple[str, list[str], int, int]],
    ) -> str:
        lines = _synthetic_preamble(source, internal, super_name, interface)
        for name, descriptor in captures:
            lines.append(
                f".field private {json.dumps(name)} {_jvm_descriptor(descriptor)}"
            )
        if captures:
            lines.append("")
        lines.extend(self._synthetic_init(internal, super_name, captures))
        for header, body, limit, stack in methods:
            lines.extend(
                (
                    header,
                    f"    .limit stack {stack}",
                    f"    .limit locals {max(limit, 1)}",
                )
            )
            lines.extend(body)
            lines.extend((".end method", ""))
        return "\n".join(lines) + "\n"

    def _synthetic_init(
        self,
        internal: str,
        super_name: str,
        captures: list[tuple[str, str]],
    ) -> list[str]:
        capture_desc = "".join(
            _jvm_descriptor(descriptor) for _name, descriptor in captures
        )
        init_locals = 1 + sum(
            2 if descriptor in {"D", "J"} else 1 for _name, descriptor in captures
        )
        lines = [
            f".method public <init>({capture_desc})V",
            "    .limit stack 32",
            f"    .limit locals {init_locals}",
            "    aload_0",
            f"    invokespecial {super_name}/<init>()V",
        ]
        init_slot = 1
        for name, descriptor in captures:
            lines.append("    aload_0")
            lines.append(f"    {self._load_opcode(descriptor)} {init_slot}")
            lines.append(
                f"    putfield {internal}/{name} {_jvm_descriptor(descriptor)}"
            )
            init_slot += 2 if descriptor in {"D", "J"} else 1
        lines.extend(("    return", ".end method", ""))
        return lines

    def _emit_lambda_value(self, node: ast.Lambda) -> str:
        if _lambda_has_parameters(node):
            raise self.error(
                node,
                "a lambda with parameters requires a Callable annotation "
                "or function-typed parameter",
            )
        bound = self._bind_lambda_defaults(node, 0)
        result = _inferred_lambda_result(self._type_of(bound.body))
        return self._emit_function_lambda(bound, _function_type((), result))

    def _emit_function_lambda(self, node: ast.Lambda, expected: str) -> str:
        parsed = _parse_function_type(expected)
        if parsed is None:
            raise self.error(node, "expected a Callable type")
        internal, parameters, result = parsed
        node = self._bind_lambda_defaults(node, len(parameters))
        if is_eager_call(node):
            node = self._save_call_parts(node)
        names = [arg.arg for arg in node.args.args]
        captures = self._function_captures(node, set(names))
        self._ensure_function_base(internal, parameters, result)
        self.lambda_serial += 1
        owner = f"{self.class_internal}$fn${self.lambda_serial}"
        simple = self.class_internal.rsplit("/", 1)[-1]
        paired = tuple(zip(names, parameters, strict=True))
        body, limit = self._compile_lambda_body(
            node,
            owner,
            paired,
            result,
            captures,
            "lambda has type {produced}, Callable returns {result}",
        )
        header = f".method public call({''.join(parameters)}){result}"
        text = self._emit_synthetic_class(
            self.source.name,
            owner,
            internal,
            None,
            captures,
            [(header, body, limit, 32)],
        )
        self._push_function_value(owner, captures)
        self.extra_classes.append((f"{simple}$fn${self.lambda_serial}.j", text))
        return expected

    def _save_call_part(self, value: ast.expr) -> ast.expr:
        """Store ``value`` in a new local, and return the expression to read it."""
        if isinstance(value, ast.Starred):
            saved = self._save_call_part(value.value)
            return ast.copy_location(ast.Starred(saved, ast.Load()), value)
        if (
            isinstance(value, ast.Constant | ast.Lambda)
            or _is_empty_container(value)
            or self._is_type_reference(value)
            or (isinstance(value, ast.Name) and value.id not in self.locals)
        ):
            return value
        self.lambda_serial += 1
        name = f"$thread{self.lambda_serial}"
        self._assign(ast.copy_location(ast.Name(name, ast.Store()), value), value)
        return ast.copy_location(ast.Name(name, ast.Load()), value)

    def _save_call_parts(self, node: ast.Lambda) -> ast.Lambda:
        """Evaluate the function and the arguments of the call before the lambda."""
        call = node.body
        if not isinstance(call, ast.Call):
            return node
        func = call.func
        if isinstance(func, ast.Attribute) and not self._is_type_reference(func):
            owner = self._save_call_part(func.value)
            func = ast.copy_location(ast.Attribute(owner, func.attr, ast.Load()), func)
        elif not isinstance(func, ast.Attribute):
            func = self._save_call_part(func)
        args = [self._save_call_part(arg) for arg in call.args]
        keywords = [
            ast.copy_location(ast.keyword(k.arg, self._save_call_part(k.value)), k)
            for k in call.keywords
        ]
        made = ast.copy_location(ast.Call(func, args, keywords), call)
        return ast.copy_location(ast.Lambda(node.args, made), node)

    def _save_lambda_default(self, value: ast.expr) -> ast.expr:
        """Evaluate ``value`` once at lambda creation time into a fresh local."""
        if isinstance(value, ast.Constant):
            return copy.deepcopy(value)
        self.lambda_serial += 1
        name = f"$lamdef{self.lambda_serial}"
        self._assign(ast.copy_location(ast.Name(name, ast.Store()), value), value)
        return ast.copy_location(ast.Name(name, ast.Load()), value)

    def _check_lambda_arity(
        self, node: ast.Lambda, count: int, *, for_listener: bool = False
    ) -> tuple[list[ast.arg], int]:
        if node.args.vararg or node.args.kwarg:
            raise self.error(node, "lambda arguments must be plain positional names")
        pos_args = list(node.args.posonlyargs) + list(node.args.args)
        defaults = node.args.defaults
        kwonlyargs = node.args.kwonlyargs
        label = "the listener method" if for_listener else "Callable"
        if not defaults and not kwonlyargs:
            if len(pos_args) != count:
                raise self.error(
                    node,
                    f"lambda has {len(pos_args)} arguments, {label} has {count}",
                )
            return pos_args, len(pos_args)
        if any(d is None for d in node.args.kw_defaults):
            raise self.error(
                node, "lambda keyword-only arguments require default values"
            )
        min_pos = len(pos_args) - len(defaults)
        if not (min_pos <= count <= len(pos_args)):
            raise self.error(
                node,
                f"lambda accepts {min_pos} to {len(pos_args)} arguments, "
                f"{label} has {count}",
            )
        return pos_args, min_pos

    def _bind_lambda_defaults(
        self, node: ast.Lambda, count: int, *, for_listener: bool = False
    ) -> ast.Lambda:
        pos_args, min_pos = self._check_lambda_arity(
            node, count, for_listener=for_listener
        )
        if not node.args.defaults and not node.args.kwonlyargs:
            return node
        subst: dict[str, ast.expr] = {}
        for idx, default_expr in enumerate(node.args.defaults, start=min_pos):
            saved = self._save_lambda_default(default_expr)
            if idx >= count:
                subst[pos_args[idx].arg] = saved
        for param, default_expr in zip(
            node.args.kwonlyargs, node.args.kw_defaults, strict=True
        ):
            if default_expr is not None:
                subst[param.arg] = self._save_lambda_default(default_expr)
        new_body = _SubstituteNames(subst).visit(copy.deepcopy(node.body))
        new_args = ast.arguments(
            [], [ast.arg(a.arg) for a in pos_args[:count]], None, [], [], None, []
        )
        return ast.fix_missing_locations(
            ast.copy_location(ast.Lambda(new_args, new_body), node)
        )

    def _function_captures(
        self, node: ast.Lambda, bound: set[str]
    ) -> list[tuple[str, str]]:
        loaded = self._captured_names(node, bound)
        non_final = (
            get_function_facts(self._current_function).non_final
            if self._current_function is not None
            else frozenset()
        )
        captured = [name for name in loaded if name in non_final]
        if captured:
            raise self.error(
                node,
                f"captured local {captured[0]!r} is reassigned; "
                "only effectively final locals can be captured",
            )
        return [(name, self.locals[name][1]) for name in loaded]

    def _captured_names(self, node: ast.Lambda, bound: set[str]) -> list[str]:
        """Return the locals that the lambda reads.

        A function, a class, or a constant of a module is not a capture.
        """
        loaded = _loaded_names(node.body, bound | _named_targets(node.body))
        for name in loaded:
            if name not in self.locals and not self._is_module_name(name):
                raise self.error(node, f"unknown local {name!r}")
        return [name for name in loaded if name in self.locals]

    def _is_module_name(self, name: str) -> bool:
        if name in _BUILTIN_CALLS or name == self.class_name:
            return True
        if name in self.methods and self.methods[name].opcode == "invokestatic":
            return True
        if (
            name in self.imports
            or name in self.imported_functions
            or name in self.imported_constants
        ):
            return True
        if any(dotted.split(".")[0] == name for dotted in self.dotted_modules):
            return True
        module = self.project.get(self.class_internal.rpartition("/")[0])
        return module is not None and name in module.methods

    def _ensure_function_base(
        self, internal: str, parameters: tuple[str, ...], result: str
    ) -> None:
        if internal in self.emitted_function_bases:
            return
        self.emitted_function_bases.add(internal)
        self.extra_classes.append(
            (f"{internal}.j", _function_base_class(internal, parameters, result))
        )

    def _push_function_value(
        self, internal: str, captures: list[tuple[str, str]]
    ) -> None:
        descriptor = "".join(
            _jvm_descriptor(descriptor) for _name, descriptor in captures
        )
        self._instruction(f"new {internal}")
        self._instruction("dup")
        for name, capture_type in captures:
            slot = self.locals[name][0]
            self._instruction(f"{self._load_opcode(capture_type)} {slot}")
        self._instruction(f"invokespecial {internal}/<init>({descriptor})V")

    def _function_ref_binding(
        self, name: str, node: ast.AST
    ) -> tuple[str, str, _MethodSignature] | None:
        if name in self.locals:
            return None
        if name in self.methods and self.methods[name].opcode == "invokestatic":
            signature = self.methods[name]
            return signature.owner or self.class_internal, name, signature
        imported = self.imported_functions.get(name)
        if imported is None:
            return None
        owner, method = imported
        if owner == "java/lang/Math":
            raise self.error(
                node, "overloaded java.lang.Math function references are unsupported"
            )
        typed = self.project.get(owner)
        signature = typed.methods.get(method) if typed is not None else None
        if signature is None:
            raise self.error(node, f"unknown function {owner}.{method}")
        return owner, method, signature

    def _emit_function_ref(self, node: ast.Name) -> str:
        binding = self._function_ref_binding(node.id, node)
        if binding is None:
            raise self.error(node, f"unknown local {node.id!r}")
        owner, method, signature = binding
        expected = _function_type(signature.parameters, signature.result)
        parsed = _parse_function_type(expected)
        if parsed is None:
            raise self.error(node, "expected a Callable type")
        internal, parameters, result = parsed
        self._ensure_function_base(internal, parameters, result)
        self.lambda_serial += 1
        concrete = f"{self.class_internal}$fn${self.lambda_serial}"
        simple = self.class_internal.rsplit("/", 1)[-1]
        body = self._static_call_body(owner, method, parameters, result)
        header = f".method public call({''.join(parameters)}){result}"
        text = self._emit_synthetic_class(
            self.source.name,
            concrete,
            internal,
            None,
            [],
            [(header, body, _local_limit(parameters), 32)],
        )
        self._push_function_value(concrete, [])
        self.extra_classes.append((f"{simple}$fn${self.lambda_serial}.j", text))
        return expected

    def _static_call_body(
        self, owner: str, method: str, parameters: tuple[str, ...], result: str
    ) -> list[str]:
        lines: list[str] = []
        slot = 1
        for descriptor in parameters:
            lines.append(f"    {self._load_opcode(descriptor)} {slot}")
            slot += 2 if descriptor in {"D", "J"} else 1
        joined = "".join(parameters)
        lines.append(f"    invokestatic {owner}/{method}({joined}){result}")
        lines.append(f"    {_return_opcode(result)}")
        return lines

    def _infer_lambda_result(
        self, node: ast.Lambda, param_types: tuple[str, ...]
    ) -> str:
        pos_args, min_pos = self._check_lambda_arity(node, len(param_types))
        bound_names = [arg.arg for arg in pos_args[: len(param_types)]]
        omitted_defaults: list[tuple[str, str]] = []
        for idx, default_expr in enumerate(node.args.defaults, start=min_pos):
            if idx >= len(param_types):
                omitted_defaults.append(
                    (pos_args[idx].arg, self._type_of(default_expr))
                )
        for param, default_expr in zip(
            node.args.kwonlyargs, node.args.kw_defaults, strict=True
        ):
            if default_expr is not None:
                omitted_defaults.append((param.arg, self._type_of(default_expr)))
        all_param_names = set(bound_names) | {n for n, _ in omitted_defaults}
        _ = self._function_captures(node, all_param_names)
        saved_locals = dict(self.locals)
        saved_lists = dict(self.list_elements)
        saved_async = self.in_async
        self.in_async = False
        for name in _named_targets(node.body):
            _ = self.locals.pop(name, None)
        try:
            for name, descriptor in [
                *zip(bound_names, param_types, strict=True),
                *omitted_defaults,
            ]:
                self.locals[name] = (0, _jvm_descriptor(descriptor))
                self.list_elements.pop(name, None)
                element = _list_element(descriptor)
                if element is not None:
                    self.list_elements[name] = element
            return _inferred_lambda_result(self._type_of(node.body))
        finally:
            self.locals = saved_locals
            self.list_elements = saved_lists
            self.in_async = saved_async

    def _emit_comparator(
        self,
        node: ast.AST,
        element: str,
        key_local: str | None,
        key_descriptor: str | None,
        key_result: str | None,
        reverse_local: str | None,
    ) -> None:
        compare_type = element if key_result is None else key_result
        _require_ordering(self, node, compare_type)
        self.lambda_serial += 1
        simple = self.class_internal.rsplit("/", 1)[-1]
        internal = f"{self.class_internal}$cmp${self.lambda_serial}"
        captures: list[tuple[str, str]] = []
        if key_local is not None and key_descriptor is not None:
            captures.append(("key", key_descriptor))
        if reverse_local is not None:
            captures.append(("reverse", "Z"))
        body = _comparator_instructions(
            internal,
            element,
            key_descriptor,
            key_result,
            reverse_local is not None,
        )
        header = ".method public compare(Ljava/lang/Object;Ljava/lang/Object;)I"
        text = self._emit_synthetic_class(
            self.source.name,
            internal,
            "java/lang/Object",
            "java/util/Comparator",
            captures,
            [(header, body, _comparator_limit(compare_type), 8)],
        )
        self._push_comparator(internal, captures, key_local, reverse_local)
        self.extra_classes.append((f"{simple}$cmp${self.lambda_serial}.j", text))

    def _push_comparator(
        self,
        internal: str,
        captures: list[tuple[str, str]],
        key_local: str | None,
        reverse_local: str | None,
    ) -> None:
        sources = {"key": key_local, "reverse": reverse_local}
        descriptor = "".join(kind for _name, kind in captures)
        self._instruction(f"new {internal}")
        self._instruction("dup")
        for name, capture_type in captures:
            local = sources[name]
            if local is None:
                raise JasminCompilerError(f"missing comparator capture {name}")
            slot = self.locals[local][0]
            self._instruction(f"{self._load_opcode(capture_type)} {slot}")
        self._instruction(f"invokespecial {internal}/<init>({descriptor})V")


_BUILTIN_CALLS = {
    "abs",
    "all",
    "any",
    "bool",
    "cast",
    "chr",
    "dict",
    "double",
    "filter",
    "float",
    "frozenset",
    "int",
    "isinstance",
    "iter",
    "len",
    "list",
    "map",
    "max",
    "min",
    "next",
    "ord",
    "pow",
    "print",
    "range",
    "repr",
    "round",
    "set",
    "sorted",
    "str",
    "sum",
    "tuple",
}


def _synthetic_preamble(
    source: str, internal: str, super_name: str, interface: str | None
) -> list[str]:
    lines = [
        f".source {source}",
        f".class public {internal}",
        f".super {super_name}",
    ]
    if interface is not None:
        lines.append(f".implements {interface}")
    lines.append("")
    return lines


def _function_base_class(
    internal: str, parameters: tuple[str, ...], result: str
) -> str:
    descriptor = "".join(parameters)
    lines = [
        ".source py2apk$fn",
        f".class public abstract {internal}",
        ".super java/lang/Object",
        "",
        ".method public <init>()V",
        "    .limit stack 1",
        "    .limit locals 1",
        "    aload_0",
        "    invokespecial java/lang/Object/<init>()V",
        "    return",
        ".end method",
        "",
        f".method public abstract call({descriptor}){result}",
        ".end method",
        "",
    ]
    return "\n".join(lines) + "\n"


class _SubstituteNames(ast.NodeTransformer):
    """Replace unshadowed ``Load`` references to bound default parameter names."""

    def __init__(self, mapping: dict[str, ast.expr]) -> None:
        self.mapping = mapping

    def visit_Name(self, node: ast.Name) -> ast.AST:
        if isinstance(node.ctx, ast.Load) and node.id in self.mapping:
            return ast.copy_location(copy.deepcopy(self.mapping[node.id]), node)
        return node

    def visit_Lambda(self, node: ast.Lambda) -> ast.AST:
        node.args.defaults = [self.visit(d) for d in node.args.defaults]
        node.args.kw_defaults = [
            None if d is None else self.visit(d) for d in node.args.kw_defaults
        ]
        shadowed = {
            a.arg
            for a in (
                *node.args.posonlyargs,
                *node.args.args,
                *node.args.kwonlyargs,
            )
        }
        if node.args.vararg:
            shadowed.add(node.args.vararg.arg)
        if node.args.kwarg:
            shadowed.add(node.args.kwarg.arg)
        remaining = {k: v for k, v in self.mapping.items() if k not in shadowed}
        if remaining:
            node.body = _SubstituteNames(remaining).visit(node.body)
        return node


def _lambda_has_parameters(node: ast.Lambda) -> bool:
    if node.args.vararg or node.args.kwarg:
        return True
    if any(d is None for d in node.args.kw_defaults):
        return True
    pos_count = len(node.args.posonlyargs) + len(node.args.args)
    return pos_count > len(node.args.defaults)


def _inferred_lambda_result(produced: str) -> str:
    if produced == "null":
        return "V"
    if _list_element(produced) is not None:
        raise JasminCompilerError("a stored lambda cannot return a list")
    return produced


def _require_ordering(compiler: _CompilerBase, node: ast.AST, kind: str) -> None:
    if kind == "I":
        _ = compiler._require_method(
            "java/lang/Integer", "compare", ("I", "I"), static=True, node=node
        )


def _comparator_limit(kind: str) -> int:
    width = 2 if kind in {"D", "F", "J"} else 1
    return 3 + width + width


def _comparator_instructions(
    internal: str,
    element: str,
    key_descriptor: str | None,
    key_result: str | None,
    reverse: bool,
) -> list[str]:
    kind = element if key_result is None else key_result
    lines: list[str] = _reverse_swap(internal) if reverse else []
    left = 3
    width = 2 if kind in {"D", "J"} else 1
    right = left + width
    lines.extend(_ordered_value(internal, 1, element, key_descriptor, key_result))
    lines.extend(_store_kind(left, kind))
    lines.extend(_ordered_value(internal, 2, element, key_descriptor, key_result))
    lines.extend(_store_kind(right, kind))
    lines.extend(_compare_kind(kind, left, right))
    return lines


def _reverse_swap(internal: str) -> list[str]:
    return [
        "    aload_0",
        f"    getfield {internal}/reverse Z",
        "    ifeq L_rev",
        "    aload_1",
        "    aload_2",
        "    astore_1",
        "    astore_2",
        "L_rev:",
    ]


def _ordered_value(
    internal: str,
    arg: int,
    element: str,
    key_descriptor: str | None,
    key_result: str | None,
) -> list[str]:
    if key_descriptor is None or key_result is None:
        return [f"    aload_{arg}", *_cast_unbox(element)]
    parsed = _parse_function_type(key_descriptor)
    if parsed is None:
        raise JasminCompilerError("expected a Callable type")
    fn_internal, params, result = parsed
    call = f"invokevirtual {fn_internal}/call({''.join(params)}){result}"
    return [
        "    aload_0",
        f"    getfield {internal}/key {key_descriptor}",
        f"    aload_{arg}",
        *_cast_unbox(element),
        f"    {call}",
    ]


def _cast_unbox(descriptor: str) -> list[str]:
    unbox = _UNBOX_METHODS.get(descriptor)
    if unbox is not None:
        owner, name, signature = unbox
        return [
            f"    checkcast {owner}",
            f"    invokevirtual {owner}/{name}{signature}",
        ]
    if descriptor.startswith("["):
        return [*_bare_lines(descriptor), f"    checkcast {descriptor}"]
    if descriptor.startswith("L") and descriptor.endswith(";"):
        return [f"    checkcast {descriptor[1:-1]}"]
    raise JasminCompilerError(f"cannot unbox {descriptor}")


def _store_kind(slot: int, kind: str) -> list[str]:
    opcode = {
        "I": "istore",
        "Z": "istore",
        "F": "fstore",
        "D": "dstore",
        "J": "lstore",
    }.get(kind, "astore")
    return [f"    {opcode} {slot}"]


def _compare_kind(kind: str, left: int, right: int) -> list[str]:
    if kind == "I":
        return [
            f"    iload {left}",
            f"    iload {right}",
            "    invokestatic java/lang/Integer/compare(II)I",
            "    ireturn",
        ]
    if kind == "Z":
        return [f"    iload {left}", f"    iload {right}", "    isub", "    ireturn"]
    if kind == "F":
        return [
            f"    fload {left}",
            "    f2d",
            f"    fload {right}",
            "    f2d",
            "    invokestatic py2apk/real_sort_order(DD)I",
            "    ireturn",
        ]
    if kind == "D":
        return [
            f"    dload {left}",
            f"    dload {right}",
            "    invokestatic py2apk/real_sort_order(DD)I",
            "    ireturn",
        ]
    if kind == "J":
        return [
            f"    lload {left}",
            f"    lload {right}",
            "    lcmp",
            "    ireturn",
        ]
    text = kind == _STRING
    name = "text_order" if text else "sort_order"
    pair = (_STRING if text else _OBJECT) * 2
    return [
        f"    aload {left}",
        f"    aload {right}",
        f"    invokestatic py2apk/{name}({pair})I",
        "    ireturn",
    ]


def _local_limit(parameters: tuple[str, ...]) -> int:
    slot = 1
    for descriptor in parameters:
        slot += 2 if descriptor in {"D", "J"} else 1
    return slot


