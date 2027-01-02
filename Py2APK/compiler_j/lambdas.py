"""Listener lambdas and method references."""

from __future__ import annotations

import ast
import copy
import json
from collections.abc import Callable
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
        prologue: Callable[[], None] | None = None,
    ) -> tuple[list[str], int]:
        body_locals, slot = self._lambda_body_locals(parameters, captures)
        saved = (
            self.instructions, self.locals, self.next_local, self.lambda_body,
            self.list_elements, self.in_async, self.promise_elements,
            self._stmt_depth, self._born_inits, self._born_slots,
        )
        self.instructions, self.locals, self.next_local = [], body_locals, slot
        self.lambda_body, self.in_async, self._stmt_depth = True, False, 0
        self._born_inits, self._born_slots = [], set()
        self.promise_elements = {
            n: self.promise_elements[n] for n, _ in captures if n in self.promise_elements
        }
        self.list_elements = {
            n: self.list_elements[n] for n, _ in captures if n in self.list_elements
        }
        try:
            self._load_captures(internal, captures, body_locals)
            if prologue is not None:
                prologue()
            produced = self._expression_as(node.body, result)
            self._finish_lambda_result(node, produced, result, mismatch)
            return [*self._born_inits, *self.instructions], self.next_local
        finally:
            (
                self.instructions, self.locals, self.next_local, self.lambda_body,
                self.list_elements, self.in_async, self.promise_elements,
                self._stmt_depth, self._born_inits, self._born_slots,
            ) = saved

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
        parsed = _parse_fn_type(expected)
        if parsed is None:
            raise self.error(node, "expected a Callable type")
        internal, parameters, result = parsed
        if _is_variadic_params(parameters):
            return _emit_variadic_lambda(self, node, internal, result, expected)
        if node.args.vararg is not None or node.args.kwarg is not None:
            return _emit_fixed_vararg_lambda(
                self, node, internal, parameters, result, expected
            )
        node = self._bind_lambda_defaults(node, len(parameters))
        if is_eager_call(node):
            node = self._save_call_parts(node)
        names = [arg.arg for arg in node.args.args]
        captures = self._function_captures(node, set(names))
        paired = tuple(zip(names, parameters, strict=True))
        return _emit_fn_subclass(
            self, node, internal, parameters, result, expected, paired, captures
        )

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
        has_vararg = node.args.vararg is not None
        has_kwarg = node.args.kwarg is not None
        if for_listener and (has_vararg or has_kwarg):
            raise self.error(node, "lambda arguments must be plain positional names")
        pos_args = list(node.args.posonlyargs) + list(node.args.args)
        defaults = node.args.defaults
        kwonlyargs = node.args.kwonlyargs
        label = "the listener method" if for_listener else "Callable"
        if not defaults and not kwonlyargs and not has_vararg and not has_kwarg:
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
        if has_vararg:
            if count < min_pos:
                raise self.error(
                    node,
                    f"lambda requires at least {min_pos} arguments, "
                    f"{label} has {count}",
                )
            return pos_args, min_pos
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
        bound = _substitute_fixed_defaults(self, node, pos_args, min_pos, count)
        new_args = ast.arguments(
            [], [ast.arg(a.arg) for a in pos_args[:count]], None, [], [], None, []
        )
        return ast.fix_missing_locations(
            ast.copy_location(ast.Lambda(new_args, bound.body), node)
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
        if _is_variadic_params(param_types):
            return _infer_variadic_lambda_result(self, node)
        return _infer_fixed_lambda_result(self, node, param_types)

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


_VARIADIC_PARAMS: tuple[str, ...] = ("...",)
_LINKED_HASH_MAP: str = "Ljava/util/LinkedHashMap;"
_VARIADIC_CALL_ARGS: str = f"[{_OBJECT}{_LINKED_HASH_MAP}"
_NUMERIC_BINOPS = (
    ast.Add,
    ast.Sub,
    ast.Mult,
    ast.FloorDiv,
    ast.Mod,
    ast.BitAnd,
    ast.BitOr,
    ast.BitXor,
    ast.LShift,
    ast.RShift,
)


def _is_variadic_params(parameters: tuple[str, ...]) -> bool:
    return parameters == _VARIADIC_PARAMS


def _parse_fn_type(descriptor: str) -> tuple[str, tuple[str, ...], str] | None:
    parsed = _parse_function_type(descriptor)
    if parsed is not None:
        return parsed
    prefix = "Lpy2apk$fn$var_r_"
    if not (descriptor.startswith(prefix) and descriptor.endswith(";")):
        return None
    tail = descriptor[len(prefix) :]
    probe = _parse_function_type(f"Lpy2apk$fn$_r_{tail}")
    if probe is None:
        return None
    return descriptor[1:-1], _VARIADIC_PARAMS, probe[2]


def _vararg_array_elem(extra: tuple[str, ...]) -> str:
    if extra and len(set(extra)) == 1:
        return extra[0]
    return _OBJECT


def _emit_fn_subclass(
    compiler: _LambdasMixin,
    node: ast.Lambda,
    internal: str,
    parameters: tuple[str, ...],
    result: str,
    expected: str,
    paired: tuple[tuple[str, str], ...],
    captures: list[tuple[str, str]],
    prologue: Callable[[], None] | None = None,
) -> str:
    compiler._ensure_function_base(internal, parameters, result)
    compiler.lambda_serial += 1
    owner = f"{compiler.class_internal}$fn${compiler.lambda_serial}"
    simple = compiler.class_internal.rsplit("/", 1)[-1]
    body, limit = compiler._compile_lambda_body(
        node,
        owner,
        paired,
        result,
        captures,
        "lambda has type {produced}, Callable returns {result}",
        prologue=prologue,
    )
    sig = _VARIADIC_CALL_ARGS if _is_variadic_params(parameters) else "".join(parameters)
    header = f".method public call({sig}){result}"
    text = compiler._emit_synthetic_class(
        compiler.source.name, owner, internal, None, captures, [(header, body, limit, 32)]
    )
    compiler._push_function_value(owner, captures)
    compiler.extra_classes.append((f"{simple}$fn${compiler.lambda_serial}.j", text))
    return expected


def _emit_fixed_vararg_lambda(
    compiler: _LambdasMixin,
    node: ast.Lambda,
    internal: str,
    parameters: tuple[str, ...],
    result: str,
    expected: str,
) -> str:
    pos_args, min_pos = compiler._check_lambda_arity(node, len(parameters))
    pos_bound = min(len(pos_args), len(parameters))
    body_node = _substitute_fixed_defaults(compiler, node, pos_args, min_pos, pos_bound)
    pos_names = [a.arg for a in pos_args[:pos_bound]]
    extra_params = parameters[pos_bound:]
    extra_names = [f"$varg{i}" for i in range(len(extra_params))]
    bound_set = set(pos_names)
    if node.args.vararg is not None:
        bound_set.add(node.args.vararg.arg)
    if node.args.kwarg is not None:
        bound_set.add(node.args.kwarg.arg)
    captures = compiler._function_captures(body_node, bound_set)
    paired = tuple(zip((*pos_names, *extra_names), parameters, strict=True))
    return _emit_fn_subclass(
        compiler,
        body_node,
        internal,
        parameters,
        result,
        expected,
        paired,
        captures,
        prologue=lambda: _emit_fixed_vararg_prologue(
            compiler, node, extra_names, extra_params
        ),
    )


def _substitute_fixed_defaults(
    compiler: _LambdasMixin,
    node: ast.Lambda,
    pos_args: list[ast.arg],
    min_pos: int,
    pos_bound: int,
) -> ast.Lambda:
    if not node.args.defaults and not node.args.kwonlyargs:
        return node
    subst: dict[str, ast.expr] = {}
    for idx, default_expr in enumerate(node.args.defaults, start=min_pos):
        saved = compiler._save_lambda_default(default_expr)
        if idx >= pos_bound:
            subst[pos_args[idx].arg] = saved
    for param, default_expr in zip(
        node.args.kwonlyargs, node.args.kw_defaults, strict=True
    ):
        if default_expr is not None:
            subst[param.arg] = compiler._save_lambda_default(default_expr)
    new_body = _SubstituteNames(subst).visit(copy.deepcopy(node.body))
    return ast.fix_missing_locations(
        ast.copy_location(ast.Lambda(node.args, new_body), node)
    )


def _emit_fixed_vararg_prologue(
    compiler: _LambdasMixin,
    node: ast.Lambda,
    extra_names: list[str],
    extra_params: tuple[str, ...],
) -> None:
    if node.args.vararg is not None:
        elem = _vararg_array_elem(extra_params)
        compiler._emit_int(len(extra_params))
        compiler._emit_blank_array(elem)
        for idx, (ename, edesc) in enumerate(
            zip(extra_names, extra_params, strict=True)
        ):
            compiler._instruction("dup")
            compiler._emit_int(idx)
            slot = compiler.locals[ename][0]
            compiler._instruction(f"{compiler._load_opcode(edesc)} {slot}")
            if elem == _OBJECT:
                compiler._box(edesc)
            compiler._store_item(elem)
        vslot = compiler.next_local
        compiler.next_local += 1
        compiler.locals[node.args.vararg.arg] = (vslot, f"[{elem}")
        compiler._instruction(f"astore {vslot}")
    if node.args.kwarg is not None:
        compiler._instruction("new java/util/LinkedHashMap")
        compiler._instruction("dup")
        compiler._instruction("invokespecial java/util/LinkedHashMap/<init>()V")
        kwslot = compiler.next_local
        compiler.next_local += 1
        compiler.locals[node.args.kwarg.arg] = (kwslot, _LINKED_HASH_MAP)
        compiler._instruction(f"astore {kwslot}")


def _emit_variadic_lambda(
    compiler: _LambdasMixin,
    node: ast.Lambda,
    internal: str,
    result: str,
    expected: str,
) -> str:
    pos_args = list(node.args.posonlyargs) + list(node.args.args)
    saved_defaults, default_types = _save_variadic_defaults(compiler, node, pos_args)
    param_types = _infer_variadic_param_types(
        compiler, node, pos_args, default_types, result
    )
    all_names = {a.arg for a in (*pos_args, *node.args.kwonlyargs)}
    if node.args.vararg is not None:
        all_names.add(node.args.vararg.arg)
    if node.args.kwarg is not None:
        all_names.add(node.args.kwarg.arg)
    captures = _variadic_captures(compiler, node, saved_defaults, all_names)
    paired = (("$vargs", f"[{_OBJECT}"), ("$vkwargs", _LINKED_HASH_MAP))
    return _emit_fn_subclass(
        compiler,
        node,
        internal,
        _VARIADIC_PARAMS,
        result,
        expected,
        paired,
        captures,
        prologue=lambda: _emit_variadic_prologue(
            compiler, node, pos_args, param_types, saved_defaults
        ),
    )


def _save_variadic_defaults(
    compiler: _LambdasMixin, node: ast.Lambda, pos_args: list[ast.arg]
) -> tuple[dict[str, ast.expr], dict[str, str]]:
    saved: dict[str, ast.expr] = {}
    types: dict[str, str] = {}
    min_pos = len(pos_args) - len(node.args.defaults)
    pairs = [
        (pos_args[idx].arg, expr)
        for idx, expr in enumerate(node.args.defaults, start=min_pos)
    ] + [
        (param.arg, expr)
        for param, expr in zip(node.args.kwonlyargs, node.args.kw_defaults, strict=True)
        if expr is not None
    ]
    for name, default_expr in pairs:
        saved_expr = compiler._save_lambda_default(default_expr)
        saved[name] = saved_expr
        inferred = compiler._type_of(saved_expr)
        types[name] = _OBJECT if inferred == "null" else _jvm_descriptor(inferred)
    return saved, types


def _variadic_captures(
    compiler: _LambdasMixin,
    node: ast.Lambda,
    saved_defaults: dict[str, ast.expr],
    bound: set[str],
) -> list[tuple[str, str]]:
    probe = ast.Tuple([node.body, *saved_defaults.values()], ast.Load())
    wrapped = ast.copy_location(ast.Lambda(node.args, probe), node)
    return compiler._function_captures(wrapped, bound)


def _infer_variadic_param_types(
    compiler: _LambdasMixin,
    node: ast.Lambda,
    pos_args: list[ast.arg],
    default_types: dict[str, str],
    result: str,
) -> dict[str, str]:
    types: dict[str, str] = dict(default_types)
    known_locals = {k: _jvm_descriptor(v[1]) for k, v in compiler.locals.items()}
    required = [
        a.arg for a in (*pos_args, *node.args.kwonlyargs) if a.arg not in types
    ]
    if not required:
        return types
    if (
        isinstance(node.body, ast.Name)
        and node.body.id in required
        and result != "V"
    ):
        types[node.body.id] = result
    for sub in ast.walk(node.body):
        _infer_param_from_node(sub, required, types, known_locals, result)
    for name in required:
        types.setdefault(name, _OBJECT)
    return types


def _emit_variadic_prologue(
    compiler: _LambdasMixin,
    node: ast.Lambda,
    pos_args: list[ast.arg],
    param_types: dict[str, str],
    saved_defaults: dict[str, ast.expr],
) -> None:
    posonly = len(node.args.posonlyargs)
    for idx, param in enumerate(pos_args):
        _emit_variadic_param(
            compiler,
            param.arg,
            param_types[param.arg],
            saved_defaults.get(param.arg),
            pos_index=idx,
            allow_kw=idx >= posonly,
        )
    for param in node.args.kwonlyargs:
        _emit_variadic_param(
            compiler,
            param.arg,
            param_types[param.arg],
            saved_defaults.get(param.arg),
            pos_index=None,
            allow_kw=True,
        )
    _emit_variadic_rest(compiler, node, pos_args, posonly)


def _emit_variadic_param(
    compiler: _LambdasMixin,
    name: str,
    desc: str,
    default_expr: ast.expr | None,
    *,
    pos_index: int | None,
    allow_kw: bool,
) -> None:
    slot = compiler.next_local
    compiler.next_local += 2 if desc in {"D", "J"} else 1
    compiler.locals[name] = (slot, desc)
    kw_lbl = compiler._label("vkw")
    def_lbl = compiler._label("vdef")
    done_lbl = compiler._label("vdone")
    store = f"{compiler._store_opcode(desc)} {slot}"
    if pos_index is not None:
        _emit_variadic_pos_branch(
            compiler, pos_index, desc, store, kw_lbl if allow_kw else def_lbl, done_lbl
        )
    if allow_kw:
        _emit_variadic_kw_branch(compiler, name, desc, store, kw_lbl, def_lbl, done_lbl)
    _emit_variadic_default(compiler, name, desc, default_expr, store, def_lbl, done_lbl)


def _emit_variadic_pos_branch(
    compiler: _LambdasMixin,
    pos_index: int,
    desc: str,
    store: str,
    miss_lbl: str,
    done_lbl: str,
) -> None:
    compiler._instruction("aload 1")
    compiler._instruction("arraylength")
    compiler._emit_int(pos_index)
    compiler._instruction(f"if_icmple {miss_lbl}")
    compiler._instruction("aload 1")
    compiler._emit_int(pos_index)
    compiler._instruction("aaload")
    if desc != _OBJECT:
        _ = compiler._from_object(desc)
    compiler._instruction(store)
    compiler._instruction(f"goto {done_lbl}")


def _emit_variadic_kw_branch(
    compiler: _LambdasMixin,
    name: str,
    desc: str,
    store: str,
    kw_lbl: str,
    def_lbl: str,
    done_lbl: str,
) -> None:
    compiler._instruction(f"{kw_lbl}:")
    compiler._instruction("aload 2")
    compiler._instruction(f"ifnull {def_lbl}")
    compiler._instruction("aload 2")
    compiler._instruction(f"ldc {json.dumps(name)}")
    compiler._instruction(
        "invokevirtual java/util/LinkedHashMap/containsKey(Ljava/lang/Object;)Z"
    )
    compiler._instruction(f"ifeq {def_lbl}")
    compiler._instruction("aload 2")
    compiler._instruction(f"ldc {json.dumps(name)}")
    compiler._instruction(
        "invokevirtual java/util/LinkedHashMap/get(Ljava/lang/Object;)Ljava/lang/Object;"
    )
    if desc != _OBJECT:
        _ = compiler._from_object(desc)
    compiler._instruction(store)
    compiler._instruction(f"goto {done_lbl}")


def _emit_variadic_default(
    compiler: _LambdasMixin,
    name: str,
    desc: str,
    default_expr: ast.expr | None,
    store: str,
    def_lbl: str,
    done_lbl: str,
) -> None:
    compiler._instruction(f"{def_lbl}:")
    if default_expr is not None:
        produced = compiler._expression_as(default_expr, desc)
        if desc == _OBJECT and produced != _OBJECT:
            compiler._box(produced)
        compiler._instruction(store)
    else:
        compiler._instruction("new java/lang/IllegalArgumentException")
        compiler._instruction("dup")
        compiler._instruction(f"ldc {json.dumps(f'missing argument {name!r}')}")
        compiler._instruction(
            "invokespecial java/lang/IllegalArgumentException/"
            "<init>(Ljava/lang/String;)V"
        )
        compiler._instruction("athrow")
    compiler._instruction(f"{done_lbl}:")


def _emit_variadic_rest(
    compiler: _LambdasMixin,
    node: ast.Lambda,
    pos_args: list[ast.arg],
    posonly: int,
) -> None:
    if node.args.vararg is not None:
        _emit_variadic_vararg_slot(compiler, node.args.vararg.arg, len(pos_args))
    if node.args.kwarg is not None:
        named = (*pos_args[posonly:], *node.args.kwonlyargs)
        _emit_variadic_kwarg_slot(compiler, node.args.kwarg.arg, named)


def _emit_variadic_vararg_slot(
    compiler: _LambdasMixin, vararg_name: str, pos_count: int
) -> None:
    vslot = compiler.next_local
    compiler.next_local += 1
    compiler.locals[vararg_name] = (vslot, f"[{_OBJECT}")
    if pos_count == 0:
        compiler._instruction("aload 1")
    else:
        empty_lbl = compiler._label("vempty")
        done_lbl = compiler._label("vslice")
        compiler._instruction("aload 1")
        compiler._instruction("arraylength")
        compiler._emit_int(pos_count)
        compiler._instruction(f"if_icmple {empty_lbl}")
        compiler._instruction("aload 1")
        compiler._emit_int(pos_count)
        compiler._instruction("aload 1")
        compiler._instruction("arraylength")
        compiler._instruction(
            "invokestatic java/util/Arrays/copyOfRange"
            "([Ljava/lang/Object;II)[Ljava/lang/Object;"
        )
        compiler._instruction(f"goto {done_lbl}")
        compiler._instruction(f"{empty_lbl}:")
        compiler._emit_int(0)
        compiler._emit_blank_array(_OBJECT)
        compiler._instruction(f"{done_lbl}:")
    compiler._instruction(f"astore {vslot}")


def _emit_variadic_kwarg_slot(
    compiler: _LambdasMixin, kwarg_name: str, named: tuple[ast.arg, ...]
) -> None:
    kwslot = compiler.next_local
    compiler.next_local += 1
    compiler.locals[kwarg_name] = (kwslot, _LINKED_HASH_MAP)
    empty_lbl = compiler._label("kwempty")
    done_lbl = compiler._label("kwdone")
    compiler._instruction("aload 2")
    compiler._instruction(f"ifnull {empty_lbl}")
    compiler._instruction("new java/util/LinkedHashMap")
    compiler._instruction("dup")
    compiler._instruction("aload 2")
    compiler._instruction(
        "invokespecial java/util/LinkedHashMap/<init>(Ljava/util/Map;)V"
    )
    for param in named:
        compiler._instruction("dup")
        compiler._instruction(f"ldc {json.dumps(param.arg)}")
        compiler._instruction(
            "invokevirtual java/util/LinkedHashMap/remove"
            "(Ljava/lang/Object;)Ljava/lang/Object;"
        )
        compiler._instruction("pop")
    compiler._instruction(f"goto {done_lbl}")
    compiler._instruction(f"{empty_lbl}:")
    compiler._instruction("new java/util/LinkedHashMap")
    compiler._instruction("dup")
    compiler._instruction("invokespecial java/util/LinkedHashMap/<init>()V")
    compiler._instruction(f"{done_lbl}:")
    compiler._instruction(f"astore {kwslot}")


def _infer_fixed_lambda_result(
    compiler: _LambdasMixin, node: ast.Lambda, param_types: tuple[str, ...]
) -> str:
    pos_args, min_pos = compiler._check_lambda_arity(node, len(param_types))
    pos_bound = min(len(pos_args), len(param_types))
    bindings: list[tuple[str, str]] = [
        (arg.arg, desc)
        for arg, desc in zip(
            pos_args[:pos_bound], param_types[:pos_bound], strict=True
        )
    ]
    if node.args.vararg is not None:
        elem = _vararg_array_elem(param_types[pos_bound:])
        bindings.append((node.args.vararg.arg, f"[{elem}"))
    if node.args.kwarg is not None:
        bindings.append((node.args.kwarg.arg, _LINKED_HASH_MAP))
    for idx, default_expr in enumerate(node.args.defaults, start=min_pos):
        if idx >= pos_bound:
            bindings.append((pos_args[idx].arg, compiler._type_of(default_expr)))
    for param, default_expr in zip(
        node.args.kwonlyargs, node.args.kw_defaults, strict=True
    ):
        if default_expr is not None:
            bindings.append((param.arg, compiler._type_of(default_expr)))
    return _infer_lambda_body_type(compiler, node, bindings)


def _infer_variadic_lambda_result(
    compiler: _LambdasMixin, node: ast.Lambda
) -> str:
    pos_args = list(node.args.posonlyargs) + list(node.args.args)
    min_pos = len(pos_args) - len(node.args.defaults)
    default_types: dict[str, str] = {}
    for idx, default_expr in enumerate(node.args.defaults, start=min_pos):
        inferred = compiler._type_of(default_expr)
        default_types[pos_args[idx].arg] = (
            _OBJECT if inferred == "null" else _jvm_descriptor(inferred)
        )
    for param, default_expr in zip(
        node.args.kwonlyargs, node.args.kw_defaults, strict=True
    ):
        if default_expr is not None:
            inferred = compiler._type_of(default_expr)
            default_types[param.arg] = (
                _OBJECT if inferred == "null" else _jvm_descriptor(inferred)
            )
    param_types = _infer_variadic_param_types(
        compiler, node, pos_args, default_types, _OBJECT
    )
    bindings: list[tuple[str, str]] = [
        (a.arg, param_types[a.arg]) for a in (*pos_args, *node.args.kwonlyargs)
    ]
    if node.args.vararg is not None:
        bindings.append((node.args.vararg.arg, f"[{_OBJECT}"))
    if node.args.kwarg is not None:
        bindings.append((node.args.kwarg.arg, _LINKED_HASH_MAP))
    return _infer_lambda_body_type(compiler, node, bindings)


def _infer_lambda_body_type(
    compiler: _LambdasMixin, node: ast.Lambda, bindings: list[tuple[str, str]]
) -> str:
    _ = compiler._function_captures(node, {name for name, _ in bindings})
    saved_locals = dict(compiler.locals)
    saved_lists = dict(compiler.list_elements)
    saved_async = compiler.in_async
    compiler.in_async = False
    for name in _named_targets(node.body):
        _ = compiler.locals.pop(name, None)
    try:
        for name, descriptor in bindings:
            compiler.locals[name] = (0, _jvm_descriptor(descriptor))
            compiler.list_elements.pop(name, None)
            element = _list_element(descriptor)
            if element is not None:
                compiler.list_elements[name] = element
        return _inferred_lambda_result(compiler._type_of(node.body))
    finally:
        compiler.locals = saved_locals
        compiler.list_elements = saved_lists
        compiler.in_async = saved_async


def _const_or_known_type(
    expr: ast.expr, known: dict[str, str], types: dict[str, str]
) -> str | None:
    if isinstance(expr, ast.Name):
        return types.get(expr.id) or known.get(expr.id)
    if isinstance(expr, ast.Constant):
        if isinstance(expr.value, bool):
            return "Z"
        if isinstance(expr.value, int):
            return "I"
        if isinstance(expr.value, float):
            return "D"
        if isinstance(expr.value, str):
            return _STRING
    return None


def _infer_param_from_node(
    sub: ast.AST,
    required: list[str],
    types: dict[str, str],
    known_locals: dict[str, str],
    result: str,
) -> None:
    if isinstance(sub, ast.BinOp):
        _infer_binop_param(sub, required, types, known_locals, result)
    elif isinstance(sub, ast.UnaryOp) and isinstance(
        sub.op, (ast.UAdd, ast.USub, ast.Invert)
    ):
        if (
            isinstance(sub.operand, ast.Name)
            and sub.operand.id in required
            and result in {"I", "J", "D"}
        ):
            types.setdefault(sub.operand.id, result)
    elif isinstance(sub, ast.Compare) and len(sub.comparators) == 1:
        _infer_pair_param(sub.left, sub.comparators[0], required, types, known_locals)


def _infer_binop_param(
    sub: ast.BinOp,
    required: list[str],
    types: dict[str, str],
    known_locals: dict[str, str],
    result: str,
) -> None:
    _infer_pair_param(sub.left, sub.right, required, types, known_locals)
    fallback: str | None = None
    if isinstance(sub.op, _NUMERIC_BINOPS) and result in {"I", "J", "D"}:
        fallback = result
    elif isinstance(sub.op, ast.Div) and result == "D":
        fallback = "D"
    if fallback is None:
        return
    for side in (sub.left, sub.right):
        if isinstance(side, ast.Name) and side.id in required:
            types.setdefault(side.id, fallback)


def _infer_pair_param(
    left: ast.expr,
    right: ast.expr,
    required: list[str],
    types: dict[str, str],
    known_locals: dict[str, str],
) -> None:
    if isinstance(left, ast.Name) and left.id in required:
        other = _const_or_known_type(right, known_locals, types)
        if other is not None and other != _OBJECT:
            types.setdefault(left.id, other)
    if isinstance(right, ast.Name) and right.id in required:
        other = _const_or_known_type(left, known_locals, types)
        if other is not None and other != _OBJECT:
            types.setdefault(right.id, other)


def _function_base_class(
    internal: str, parameters: tuple[str, ...], result: str
) -> str:
    descriptor = (
        _VARIADIC_CALL_ARGS
        if _is_variadic_params(parameters)
        else "".join(parameters)
    )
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


