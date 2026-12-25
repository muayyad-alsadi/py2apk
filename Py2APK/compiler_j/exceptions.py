"""try, except, raise, with, and suppress."""

from __future__ import annotations

import ast
from collections.abc import Callable, Generator
from contextlib import contextmanager
from typing import Any, ClassVar

from Py2APK.compiler_j.base import _CompilerBase, _Region
from Py2APK.compiler_j.generators import (
    _SUPPRESS,
)
from Py2APK.compiler_j.generic import _OBJECT
from Py2APK.compiler_j.types import (
    _EXIT_ARG,
    _descriptor,
    _ExcArg,
    _ExitTrue,
    _internal_name,
    _MethodSignature,
)

_LOOKUP_ERROR = "py2apk/LookupError"
_INDEX_ERROR = "java/lang/IndexOutOfBoundsException"


def _expand_catch(catch_type: str) -> list[str]:
    """Expand ``LookupError`` to catch both ``KeyError`` and ``IndexError``."""
    if catch_type == _LOOKUP_ERROR:
        return [catch_type, _INDEX_ERROR]
    return [catch_type]


def _node_has_await(node: ast.AST) -> bool:
    if isinstance(node, ast.Await):
        return True
    if isinstance(
        node, (ast.FunctionDef, ast.AsyncFunctionDef, ast.ClassDef, ast.Lambda)
    ):
        return False
    return any(_node_has_await(child) for child in ast.iter_child_nodes(node))


def _stmts_have_await(stmts: list[ast.stmt]) -> bool:
    return any(_node_has_await(stmt) for stmt in stmts)


def _proved_after(statement: ast.stmt) -> ast.expr | None:
    """Return the test that is true after ``if not <test>: <leave>``."""
    if not isinstance(statement, ast.If) or statement.orelse:
        return None
    if not isinstance(
        statement.body[-1], ast.Return | ast.Raise | ast.Continue | ast.Break
    ):
        return None
    test = statement.test
    either = isinstance(test, ast.BoolOp) and isinstance(test.op, ast.Or)
    parts = test.values if isinstance(test, ast.BoolOp) and either else [test]
    proved = [
        part.operand
        for part in parts
        if isinstance(part, ast.UnaryOp) and isinstance(part.op, ast.Not)
    ]
    return ast.BoolOp(ast.And(), proved) if proved else None


class _ExceptionsMixin(_CompilerBase):
    STMT_HANDLERS: ClassVar[dict[type[Any], str]] = {
        ast.Try: "_try_statement",
        ast.Raise: "_raise_statement",
        ast.With: "_with_statement",
    }
    EXPR_HANDLERS: ClassVar[dict[type[Any], str]] = {
        _ExitTrue: "_exit_true_value",
        _ExcArg: "_exc_arg_value",
    }
    TYPE_HANDLERS: ClassVar[dict[type[Any], str]] = {
        _ExitTrue: "_exit_true_type",
        _ExcArg: "_exc_arg_type",
    }

    def _open_region(self, label: str, cleanup: Callable[[], None] | None) -> _Region:
        """Start a range of code that ``.catch`` protects."""
        region = _Region(
            cleanup, len(self.loops), len(self.handlers), self._label(label)
        )
        self.regions.append(region)
        self._instruction(f"{region.start}:", indented=False)
        return region

    def _end_span(self, region: _Region) -> None:
        """End the open range. Java rejects a range that has no instruction."""
        for line in reversed(self.instructions):
            if line == f"{region.start}:":
                return
            if line.startswith(" "):
                break
        end = self._label("tryend")
        self._instruction(f"{end}:", indented=False)
        region.spans.append((region.start, end))

    def _close_region(self, catches: list[tuple[str, str]]) -> None:
        """End the innermost region, and write its ``.catch`` lines.

        Java takes the first line that matches. An inner region closes first,
        so its lines come before the lines of the outer region.
        """
        region = self.regions.pop()
        self._end_span(region)
        for catch_type, handler in catches:
            for start, end in region.spans:
                self._instruction(
                    f".catch {catch_type} from {start} to {end} using {handler}",
                    indented=False,
                )

    @contextmanager
    def _leaving(self, depth: int) -> Generator[None, None, None]:
        """Emit a jump out of the regions from ``depth``. Run their cleanup first.

        The cleanup and the jump are outside the protected ranges. An error in
        a ``finally`` must not run the same ``finally`` again.
        """
        saved = (self.regions, self.loops, self.handlers)
        left = self.regions[depth:]
        for index in range(len(saved[0]) - 1, depth - 1, -1):
            region = saved[0][index]
            self._end_span(region)
            self.regions = saved[0][:index]
            self.loops = saved[1][: region.loops]
            self.handlers = saved[2][: region.handlers]
            if region.cleanup is not None:
                region.cleanup()
        self.regions, self.loops, self.handlers = saved
        yield
        for region in left:
            region.start = self._label("try")
            self._instruction(f"{region.start}:", indented=False)

    def _run_body(self, body: Callable[[], None]) -> None:
        self._stmt_depth += 1
        try:
            body()
        finally:
            self._stmt_depth -= 1

    def _statements(self, statements: list[ast.stmt]) -> None:
        for index, statement in enumerate(statements, 1):
            self._statement(statement)
            proved = _proved_after(statement)
            if proved is None:
                continue
            rest = statements[index:]
            with self._narrowed(proved, list(rest), emit=True):
                self._statements(rest)
            return

    def _try_statement(self, node: ast.Try) -> None:
        if not node.finalbody:
            self._try_except(node)
            return
        final_label = self._label("finally")
        catchall = self._label("catchall")
        _ = self._open_region(
            "try", lambda: self._run_body(lambda: self._statements(node.finalbody))
        )
        self._run_body(lambda: self._try_except(node))
        self._close_region([("java/lang/Throwable", catchall)])
        self._instruction(f"goto {final_label}")
        self._emit_rethrow(catchall, node.finalbody)
        self._instruction(f"{final_label}:", indented=False)
        self._run_body(lambda: self._statements(node.finalbody))

    def _try_except(self, node: ast.Try) -> None:
        """Emit the body, the handlers, and ``else``, without ``finally``."""
        if not node.handlers:
            self._statements(node.body)
            return
        after = self._label("aftertry")
        else_label = self._label("tryelse") if node.orelse else after
        bound = [
            (handler, self._label("catch"), self._except_types(handler))
            for handler in node.handlers
        ]
        _ = self._open_region("try", None)
        self._run_body(lambda: self._statements(node.body))
        self._close_region(
            [(kind, label) for _handler, label, types in bound for kind in types]
        )
        self._instruction(f"goto {else_label}")
        for handler, label, types in bound:
            self._emit_handler(handler, label, after, types)
        if node.orelse:
            self._instruction(f"{else_label}:", indented=False)
            self._run_body(lambda: self._statements(node.orelse))
        self._instruction(f"{after}:", indented=False)

    def _except_types(self, handler: ast.ExceptHandler) -> list[str]:
        if handler.type is None:
            return ["java/lang/Throwable"]
        if not isinstance(handler.type, ast.Tuple):
            return _expand_catch(self._resolve_type_name(handler.type))
        if not handler.type.elts:
            raise self.error(handler.type, "except tuple is empty")
        found: list[str] = []
        for item in handler.type.elts:
            if isinstance(item, ast.Tuple | ast.Starred):
                raise self.error(item, "except tuple entries must be type names")
            for catch_type in _expand_catch(self._resolve_type_name(item)):
                if catch_type not in found:
                    found.append(catch_type)
        return found

    def _emit_handler(
        self,
        handler: ast.ExceptHandler,
        label: str,
        resume: str,
        types: list[str],
    ) -> None:
        self._instruction(f"{label}:", indented=False)
        stored = types[0] if len(types) == 1 else "java/lang/Throwable"
        descriptor = _descriptor(stored)
        caught = handler.name if handler.name else self._cursor_name("exc")
        # Python unbinds the name after the handler, so each handler has its own.
        _ = self.locals.pop(caught, None)
        self._keep(caught, descriptor, handler)
        self.handlers.append(caught)
        self._run_body(lambda: self._statements(handler.body))
        self.handlers.pop()
        _ = self.locals.pop(caught, None)
        self._instruction(f"goto {resume}")

    def _emit_rethrow(self, label: str, statements: list[ast.stmt]) -> None:
        self._instruction(f"{label}:", indented=False)
        caught = self._cursor_name("exc")
        self._keep(caught, "Ljava/lang/Throwable;", statements[0])
        self.handlers.append(caught)
        self._run_body(lambda: self._statements(statements))
        self.handlers.pop()
        self._load_local(caught)
        _ = self.locals.pop(caught, None)
        self._instruction("athrow")

    def _raise_statement(self, node: ast.Raise) -> None:
        if node.exc is None:
            if node.cause is not None:
                raise self.error(node, "bare raise cannot have a cause")
            if not self.handlers:
                raise self.error(node, "bare raise outside a handler")
            self._load_local(self.handlers[-1])
            self._instruction("athrow")
            return
        raised = node.exc
        named = isinstance(raised, ast.Name) and raised.id not in self.locals
        if named and self._is_type_reference(raised):
            raised = ast.copy_location(ast.Call(raised, [], []), raised)
        descriptor = self._expression(raised)
        if not self._is_throwable(descriptor):
            raise self.error(node.exc, "raise needs a throwable")
        if node.cause is not None:
            self._put_cause(node, descriptor)
        self._instruction("athrow")

    def _put_cause(self, node: ast.Raise, descriptor: str) -> None:
        cause_node = node.cause
        if cause_node is None:
            raise self.error(node, "raise cause is missing")
        owner = _internal_name(descriptor)
        typed = self.project.get(owner)
        field_type = typed.fields.get("cause") if typed is not None else None
        self._instruction("dup")
        cause = self._expression(cause_node)
        if field_type is None:
            if cause != "null" and not self._is_throwable(cause):
                raise self.error(cause_node, f"a cause must be an error, got {cause}")
            self._instruction(
                "invokevirtual java/lang/Throwable/initCause"
                "(Ljava/lang/Throwable;)Ljava/lang/Throwable;"
            )
            self._instruction("pop")
            return
        if not self._compatible(cause, field_type):
            raise self.error(cause_node, f"cause expects {field_type}, got {cause}")
        self._instruction(f"putfield {owner}/cause {field_type}")

    def _with_statement(self, node: ast.With) -> None:
        self._with_items(node.items, node.body)

    def _with_items(self, items: list[ast.withitem], body: list[ast.stmt]) -> None:
        item = items[0]
        catches = self._suppress_catches(item.context_expr)
        if catches is not None:
            self._with_suppress(catches, items, body)
            return
        descriptor = self._expression(item.context_expr)
        if not descriptor.startswith("L"):
            raise self.error(item.context_expr, "with needs an object")
        manager = self._cursor_name("with")
        self._keep(manager, descriptor, item.context_expr)
        owner = _internal_name(descriptor)
        if (
            self.in_async
            and (
                owner == "java/util/concurrent/locks/Lock"
                or self._related(owner, "java/util/concurrent/locks/Lock", set())
            )
            and _stmts_have_await(body)
        ):
            raise self.error(
                item.context_expr,
                "cannot await inside a with block on java.util.concurrent.locks.Lock; "
                "use asyncio.Lock",
            )
        enter = self._protocol(owner, "__enter__", item.context_expr)
        if enter.parameters:
            raise self.error(item.context_expr, "__enter__ takes no arguments")
        self._load_local(manager)
        self._instruction(f"invokevirtual {enter.owner}/__enter__{enter.descriptor}")
        entered_type = enter.result
        if (
            item.optional_vars is not None
            and owner == "contextlib/closing"
            and isinstance(item.context_expr, ast.Call)
            and len(item.context_expr.args) == 1
            and not item.context_expr.keywords
        ):
            arg_type = self._type_of(item.context_expr.args[0])
            if (
                arg_type != entered_type
                and arg_type.startswith("L")
                and self._compatible(arg_type, entered_type)
            ):
                self._instruction(f"checkcast {_internal_name(arg_type)}")
                entered_type = arg_type
        if item.optional_vars is None:
            self._pop_result(enter.result)
        elif isinstance(item.optional_vars, ast.Name):
            self._keep(item.optional_vars.id, entered_type, item.optional_vars)
        else:
            raise self.error(item.optional_vars, "with target must be a name")
        leave = self._protocol(owner, "__exit__", item.context_expr)
        handler = self._label("withexc")
        after = self._label("withafter")
        _ = self._open_region(
            "with", lambda: self._emit_exit(manager, leave, None, item.context_expr)
        )
        self._run_body(lambda: self._with_body(items, body))
        self._close_region([("java/lang/Throwable", handler)])
        self._emit_exit(manager, leave, None, item.context_expr)
        self._instruction(f"goto {after}")
        self._instruction(f"{handler}:", indented=False)
        caught = self._cursor_name("exc")
        self._keep(caught, "Ljava/lang/Throwable;", item.context_expr)
        self.handlers.append(caught)
        self._emit_exit(manager, leave, caught, item.context_expr)
        self.handlers.pop()
        self._instruction(f"{after}:", indented=False)

    def _with_body(self, items: list[ast.withitem], body: list[ast.stmt]) -> None:
        if len(items) > 1:
            self._with_items(items[1:], body)
            return
        self._statements(body)

    def _suppress_catches(self, node: ast.expr) -> list[str] | None:
        if not isinstance(node, ast.Call) or not self._names_imported(
            node.func, _SUPPRESS
        ):
            return None
        if node.keywords:
            raise self.error(node, "keyword arguments are unsupported")
        catches: list[str] = []
        for argument in node.args:
            if not self._is_type_reference(argument):
                raise self.error(argument, "suppress expects a type name")
            for catch_type in _expand_catch(self._resolve_type_name(argument)):
                if catch_type not in catches:
                    catches.append(catch_type)
        return catches

    def _with_suppress(
        self, catches: list[str], items: list[ast.withitem], body: list[ast.stmt]
    ) -> None:
        handler = self._label("suppressed")
        after = self._label("suppressafter")
        _ = self._open_region("suppress", None)
        self._run_body(lambda: self._with_body(items, body))
        self._close_region([(catch_type, handler) for catch_type in catches])
        self._instruction(f"goto {after}")
        if catches:
            self._instruction(f"{handler}:", indented=False)
            self._instruction("pop")
            self._instruction(f"goto {after}")
        self._instruction(f"{after}:", indented=False)

    def _emit_exit(
        self,
        manager: str,
        method: _MethodSignature,
        thrown: str | None,
        node: ast.AST,
    ) -> None:
        self._validate_exit_params(method, "__exit__", node)
        self._load_local(manager)
        if method.vararg is not None and method.regular_count == 0:
            elem = method.vararg[1]
            elem_internal = elem[1:-1] if elem.startswith("L") else "java/lang/Object"
            self._instruction("iconst_3")
            self._instruction(f"anewarray {elem_internal}")
            if thrown is not None:
                self._instruction("dup")
                self._instruction("iconst_0")
                self._emit_exit_arg0(elem, lambda: self._load_local(thrown), node)
                self._instruction("aastore")
                self._instruction("dup")
                self._instruction("iconst_1")
                self._load_local(thrown)
                self._instruction("aastore")
                self._instruction("dup")
                self._instruction("iconst_2")
                self._load_local(thrown)
                self._instruction("aastore")
        elif thrown is None:
            for _parameter in method.parameters:
                self._instruction("aconst_null")
        else:
            self._emit_exit_arg0(
                method.parameters[0], lambda: self._load_local(thrown), node
            )
            self._load_local(thrown)
            self._load_local(thrown)
        self._instruction(f"invokevirtual {method.owner}/__exit__{method.descriptor}")
        if thrown is None:
            self._pop_result(method.result)
            return
        if method.result == "V":
            self._load_local(thrown)
            self._instruction("athrow")
            return
        skip = self._label("suppress")
        self._emit_exit_suppress_jump(method.result, skip)
        self._load_local(thrown)
        self._instruction("athrow")
        self._instruction(f"{skip}:", indented=False)

    def _emit_exit_suppress_jump(self, descriptor: str, skip: str) -> None:
        if descriptor == "Z":
            self._instruction(f"ifne {skip}")
            return
        if descriptor.startswith(("L", "[")):
            self._instruction(f"invokestatic py2apk/truth({_OBJECT})Z")
            self._instruction(f"ifne {skip}")
            return
        if descriptor == "J":
            self._instruction("lconst_0")
            self._instruction("lcmp")
            self._instruction(f"ifne {skip}")
            return
        if descriptor in {"F", "D"}:
            self._instruction("fconst_0" if descriptor == "F" else "dconst_0")
            self._instruction("fcmpl" if descriptor == "F" else "dcmpl")
            self._instruction(f"ifne {skip}")
            return
        self._instruction(f"ifne {skip}")

    def _exit_true_type(self, node: _ExitTrue) -> str:
        _ = node
        return "Z"

    def _exit_true_value(self, node: _ExitTrue) -> str:
        descriptor = self._type_of(node.value)
        if descriptor == "V":
            _ = self._expression(node.value)
            self._instruction("iconst_0")
            return "Z"
        if descriptor == "Z":
            _ = self._expression(node.value)
            return "Z"
        if descriptor.startswith(("L", "[")):
            _ = self._expression(node.value)
            self._instruction(f"invokestatic py2apk/truth({_OBJECT})Z")
            return "Z"
        return self._condition_as_bool(node.value)

    def _exc_arg_type(self, node: _ExcArg) -> str:
        _ = node
        return _EXIT_ARG

    def _exc_arg_value(self, node: _ExcArg) -> str:
        return self._expression(node.value)

    def _pop_result(self, descriptor: str) -> None:
        if descriptor == "V":
            return
        self._instruction("pop2" if descriptor in {"D", "J"} else "pop")
