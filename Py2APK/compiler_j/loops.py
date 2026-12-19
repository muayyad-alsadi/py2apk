"""if, while, for, range, and loop control."""

from __future__ import annotations

import ast
from typing import Any, ClassVar

from Py2APK.compiler_j.base import _CompilerBase
from Py2APK.compiler_j.comprehensions import _Emit, _InnerFor, enumerate_call
from Py2APK.compiler_j.generic import (
    _MAP_ENTRY,
    _OBJECT,
    _OBJECT_ARRAY,
    _items_of,
    _tuple_items,
)
from Py2APK.compiler_j.types import (
    _ARRAY_LOAD,
    _JAVA_ITERATOR,
    _STRING,
    _array_descriptor,
    _internal_name,
    _list_element,
    _literal_int,
)


class _LoopsMixin(_CompilerBase):
    STMT_HANDLERS: ClassVar[dict[type[Any], str]] = {
        ast.If: "_if_statement",
        ast.While: "_while_statement",
        ast.For: "_for_statement",
        _InnerFor: "_for_statement",
        ast.Pass: "_pass_statement",
        ast.Break: "_break_statement",
        ast.Continue: "_continue_statement",
        ast.Expr: "_expr_statement",
    }

    def _pass_statement(self, _node: ast.Pass) -> None:
        """A pass statement emits no instructions."""

    def _break_statement(self, node: ast.Break) -> None:
        self._jump_loop(node, breaking=True)

    def _continue_statement(self, node: ast.Continue) -> None:
        self._jump_loop(node, breaking=False)

    def _expr_statement(self, node: ast.Expr) -> None:
        if isinstance(node.value, ast.Yield):
            self._emit_yield(node.value)
            return
        self.discard_expression = isinstance(node.value, ast.Await)
        try:
            descriptor = self._expression(node.value)
        finally:
            self.discard_expression = False
        if descriptor != "V":
            self._instruction("pop2" if descriptor in {"D", "J"} else "pop")

    def _jump_loop(self, node: ast.AST, *, breaking: bool) -> None:
        if not self.loops:
            name = "break" if breaking else "continue"
            raise self.error(node, f"{name} outside a loop")
        continue_label, break_label = self.loops[-1]
        outside = sum(region.loops < len(self.loops) for region in self.regions)
        with self._leaving(outside):
            self._instruction(f"goto {break_label if breaking else continue_label}")

    def _if_statement(self, node: ast.If) -> None:
        else_label = self._label("else")
        end_label = self._label("endif")
        self._condition_jump_false(node.test, else_label)
        with self._narrowed(node.test, list(node.body), emit=True):
            self._statements(node.body)
        self._instruction(f"goto {end_label}")
        self._instruction(f"{else_label}:", indented=False)
        self._statements(node.orelse)
        self._instruction(f"{end_label}:", indented=False)

    def _while_statement(self, node: ast.While) -> None:
        test_label = self._label("while")
        end_label = self._label("endwhile")
        break_label = self._label("break") if node.orelse else end_label
        self._instruction(f"{test_label}:", indented=False)
        self._condition_jump_false(node.test, end_label)
        self.loops.append((test_label, break_label))
        self._statements(node.body)
        self.loops.pop()
        self._instruction(f"goto {test_label}")
        self._instruction(f"{end_label}:", indented=False)
        self._statements(node.orelse)
        if node.orelse:
            self._instruction(f"{break_label}:", indented=False)

    def _for_target_names(self, target: ast.expr) -> list[ast.Name]:
        if isinstance(target, ast.Name):
            return [target]
        if not isinstance(target, ast.Tuple | ast.List):
            raise self.error(
                target, "for target must be a name or a tuple of names"
            )
        names: list[ast.Name] = []
        for element in target.elts:
            if not isinstance(element, ast.Name):
                raise self.error(
                    target, "for target must be a name or a tuple of names"
                )
            names.append(element)
        if not names:
            raise self.error(
                target, "for target must be a name or a tuple of names"
            )
        return names

    def _reject_for_unpack_length(
        self, names: list[ast.Name], node: ast.AST
    ) -> None:
        if not isinstance(node, ast.For):
            return
        iterable = node.iter
        if isinstance(iterable, ast.Subscript):
            return
        if not isinstance(iterable, ast.List | ast.Tuple):
            return
        sequences: list[ast.List | ast.Tuple] = []
        for item in iterable.elts:
            if not isinstance(item, ast.List | ast.Tuple):
                return
            sequences.append(item)
        for item in sequences:
            if len(item.elts) != len(names):
                raise self.error(item, "for unpack length does not match")

    def _store_for_unpack(
        self,
        names: list[ast.Name],
        element: str,
        node: ast.AST,
    ) -> None:
        self._reject_for_unpack_length(names, node)
        where = node.iter if isinstance(node, ast.For) else node
        if _tuple_items(element) is not None:
            self._store_tuple(names, element, where)
            return
        listed = _list_element(element)
        if listed is not None:
            self._emit_to_array(listed)
            element = _array_descriptor(listed)
        if not element.startswith("["):
            raise self.error(where, "for unpack requires an array element")
        slot = self._sequence_element(element)
        if slot is None:
            raise self.error(where, "for unpack requires an array element")
        pair = self._cursor_name("pair")
        self._keep(pair, element, node)
        ok = self._label("unpack")
        self._load_local(pair)
        self._instruction("arraylength")
        self._emit_int(len(names))
        self._instruction(f"if_icmpeq {ok}")
        self._instruction("new java/lang/IllegalArgumentException")
        self._instruction("dup")
        self._instruction(
            "invokespecial java/lang/IllegalArgumentException/<init>()V"
        )
        self._instruction("athrow")
        self._instruction(f"{ok}:", indented=False)
        load = _ARRAY_LOAD.get(slot, "aaload")
        for index, name in enumerate(names):
            self._load_local(pair)
            self._emit_int(index)
            self._instruction(load)
            self._store(name, slot)

    def _store_tuple(
        self, names: list[ast.Name], element: str, node: ast.AST
    ) -> None:
        """Unpack a tuple, or one item of ``dict.items()``."""
        items = _tuple_items(element) or ()
        if len(items) != len(names):
            raise self.error(node, "for unpack length does not match")
        if element != _MAP_ENTRY:
            self._instruction(f"checkcast {_OBJECT_ARRAY}")
        pair = self._hold_temp(element)
        for index, name in enumerate(names):
            self._load_local(pair)
            self._store(name, self._emit_tuple_item(element, index))

    def _enumerate_targets(
        self, target: ast.expr, call: ast.Call
    ) -> tuple[ast.Name, ast.expr]:
        """Return the index name and the item target of ``enumerate``."""
        named = [keyword.arg for keyword in call.keywords]
        if not call.args or len(call.args) + len(named) > 2 or named not in ([], ["start"]):
            raise self.error(call, "enumerate() accepts one sequence and a start")
        if not isinstance(target, ast.Tuple) or len(target.elts) != 2:
            raise self.error(target, "enumerate() needs two names: the index and the item")
        index, item = target.elts
        if not isinstance(index, ast.Name):
            raise self.error(target, "the index of enumerate() must be a name")
        return index, item

    def _for_enumerate(self, node: ast.For, call: ast.Call) -> None:
        """Loop over the sequence, and count the items in a local."""
        index, item = self._enumerate_targets(node.target, call)
        starts = [*call.args[1:], *(keyword.value for keyword in call.keywords)]
        counter = self._cursor_name("count")
        if starts:
            self._emit_int_expr(starts[0])
        else:
            self._emit_int(0)
        self._emit_int(1)
        self._instruction("isub")
        self._keep(counter, "I", node)

        def count_item() -> None:
            self._load_local(counter)
            self._emit_int(1)
            self._instruction("iadd")
            self._keep(counter, "I", node)
            self._load_local(counter)
            self._store_for_target(node, index, "I")

        loop = type(node)(item, call.args[0], [_Emit(count_item, node), *node.body], node.orelse)
        self._for_statement(ast.copy_location(loop, node))

    def _store_for_target(self, node: ast.AST, target: ast.expr, element: str) -> None:
        """Store one item of the loop ``node``."""
        if isinstance(node, _InnerFor):
            for name in self._for_target_names(target):
                self.locals.pop(name.id, None)
                self.list_elements.pop(name.id, None)
        if isinstance(target, ast.Name):
            self._store(target, element)
            return
        self._store_for_unpack(self._for_target_names(target), element, node)

    def _for_unpacked(self, node: ast.For, target: ast.Tuple | ast.List) -> None:
        """Lower ``for a, (b, *c) in rows`` as an assignment in the loop."""
        name = self._cursor_name("row")
        if isinstance(node, _InnerFor):
            for inner in ast.walk(target):
                if isinstance(inner, ast.Name):
                    self.locals.pop(inner.id, None)
                    self.list_elements.pop(inner.id, None)
        row = ast.Name(name, ast.Store())
        unpack = ast.Assign([target], ast.Name(name, ast.Load()))
        loop = type(node)(row, node.iter, [unpack, *node.body], node.orelse)
        self._for_statement(
            ast.fix_missing_locations(ast.copy_location(loop, node))
        )

    def _for_statement(self, node: ast.For) -> None:
        counted = enumerate_call(node.iter)
        if counted is not None:
            self._for_enumerate(node, counted)
            return
        if isinstance(node.target, ast.Tuple | ast.List) and not all(
            isinstance(element, ast.Name) for element in node.target.elts
        ):
            self._for_unpacked(node, node.target)
            return
        self._for_values(node)

    def _for_values(self, node: ast.For) -> None:
        """Lower a loop that stores each item in one name, or in some names."""
        _ = self._for_target_names(node.target)
        iterable = node.iter
        bounds = iterable.slice if isinstance(iterable, ast.Subscript) else None
        if isinstance(iterable, ast.Subscript) and isinstance(bounds, ast.Slice):
            iterable = iterable.value
        else:
            bounds = None
            iterable = self._iterated_call(iterable)
        descriptor = self._expression(iterable)
        if descriptor == _OBJECT:
            self._instruction(
                f"invokestatic py2apk/as_array({_OBJECT}){_OBJECT_ARRAY}"
            )
            descriptor = _OBJECT_ARRAY
        self._note_iterator(descriptor)
        if self._is_generator_type(descriptor):
            if isinstance(node.iter, ast.Subscript):
                raise self.error(node.iter, "a slice of a generator is unsupported")
            self._for_generator(node, descriptor)
            return
        element = self._iterable_item(descriptor)
        if element is not None and bounds is None:
            self._for_iterable(node, descriptor, element)
            return
        counted = {_STRING: _STRING, "[B": "I"}
        element = counted.get(descriptor) or self._sequence_element(descriptor)
        if element is None:
            raise self.error(
                node.iter, "for needs a list, a str, a dict, a set, or a generator"
            )
        self._for_index(
            node, descriptor, element, bounds if isinstance(bounds, ast.Slice) else None
        )

    def _note_iterator(self, descriptor: str) -> None:
        """Record the item type of an ``Iterator[T]``."""
        if descriptor == f"L{_JAVA_ITERATOR};":
            items = _items_of(descriptor)
            self.generator_elements[_JAVA_ITERATOR] = items[0] if items else "I"

    def _for_generator(self, node: ast.For, descriptor: str) -> None:
        names = self._for_target_names(node.target)
        owner = _internal_name(descriptor)
        element = self.generator_elements[owner]
        iterator = self._cursor_name("it")
        self._keep(iterator, descriptor, node)
        if isinstance(node, _InnerFor):
            self._for_inner_generator(node, element, iterator)
            return
        following = f"invokevirtual {owner}/next()Ljava/lang/Object;"
        if owner == _JAVA_ITERATOR:
            following = f"invokeinterface {owner}/next()Ljava/lang/Object; 1"
        self._emit_for_caught(
            node,
            names,
            element,
            iterator,
            (following,),
            "java/util/NoSuchElementException",
        )

    def _for_inner_generator(
        self, node: _InnerFor, element: str, iterator: str
    ) -> None:
        """Loop with no handler. ``next_or`` returns the iterator at the end."""
        test_label = self._label("for")
        item_label = self._label("foritem")
        end_label = self._label("endfor")
        self._instruction(f"{test_label}:", indented=False)
        self._load_local(iterator)
        self._load_local(iterator)
        self._instruction(
            "invokestatic py2apk/next_or"
            "(Ljava/util/Iterator;Ljava/lang/Object;)Ljava/lang/Object;"
        )
        self._instruction("dup")
        self._load_local(iterator)
        self._instruction(f"if_acmpne {item_label}")
        self._instruction("pop")
        self._instruction(f"goto {end_label}")
        self._instruction(f"{item_label}:", indented=False)
        self._store_for_target(node, node.target, self._restore_yield_type(element))
        self._statements(node.body)
        self._instruction(f"goto {test_label}")
        self._instruction(f"{end_label}:", indented=False)

    def _emit_for_caught(
        self,
        node: ast.For | ast.AsyncFor,
        names: list[ast.Name],
        element: str,
        iterator: str,
        next_lines: tuple[str, ...],
        catch_type: str,
    ) -> None:
        test_label = self._label("for")
        next_label = self._label("fornext")
        got_label = self._label("forgot")
        handler_label = self._label("endfor")
        break_label = self._label("break")
        self._instruction(
            f".catch {catch_type} from {next_label} to {got_label} using {handler_label}",
            indented=False,
        )
        self._instruction(f"{test_label}:", indented=False)
        self._load_local(iterator)
        self._instruction(f"{next_label}:", indented=False)
        for line in next_lines:
            self._instruction(line)
        self._instruction(f"{got_label}:", indented=False)
        _ = self._restore_yield_type(element)
        if isinstance(node.target, ast.Name):
            self._store(node.target, element)
        if isinstance(node.target, ast.Tuple):
            self._store_for_unpack(names, element, node)
        self.loops.append((test_label, break_label))
        self._statements(node.body)
        self.loops.pop()
        self._instruction(f"goto {test_label}")
        self._instruction(f"{handler_label}:", indented=False)
        self._instruction("pop")
        self._statements(node.orelse)
        self._instruction(f"{break_label}:", indented=False)

    def _for_index(
        self,
        node: ast.For,
        descriptor: str,
        element: str,
        bounds: ast.Slice | None,
    ) -> None:
        sequence = self._cursor_name("seq")
        length = self._cursor_name("len")
        step = self._cursor_name("step")
        start = self._cursor_name("start")
        stop = self._cursor_name("stop")
        index = self._cursor_name("idx")
        self._keep(sequence, descriptor, node)
        self._emit_sequence_length(sequence, descriptor)
        self._keep(length, "I", node)
        self._emit_slice_step(bounds, node)
        self._keep(step, "I", node)
        self._reject_zero_step(bounds, step, node)
        self._emit_slice_bound(
            None if bounds is None else bounds.lower,
            is_start=True,
            length=length,
            step=step,
        )
        self._keep(start, "I", node)
        self._emit_slice_bound(
            None if bounds is None else bounds.upper,
            is_start=False,
            length=length,
            step=step,
        )
        self._keep(stop, "I", node)
        self._load_local(start)
        self._keep(index, "I", node)
        test_label = self._label("for")
        down_label = self._label("fordown")
        body_label = self._label("forbody")
        continue_label = self._label("forcont")
        end_label = self._label("endfor")
        break_label = self._label("break") if node.orelse else end_label
        self._instruction(f"{test_label}:", indented=False)
        self._load_local(step)
        self._instruction(f"ifle {down_label}")
        self._load_local(index)
        self._load_local(stop)
        self._instruction(f"if_icmpge {end_label}")
        self._instruction(f"goto {body_label}")
        self._instruction(f"{down_label}:", indented=False)
        self._load_local(index)
        self._load_local(stop)
        self._instruction(f"if_icmple {end_label}")
        self._instruction(f"{body_label}:", indented=False)
        self._emit_element(sequence, descriptor, index, element)
        self._store_for_target(node, node.target, element)
        self.loops.append((continue_label, break_label))
        self._statements(node.body)
        self.loops.pop()
        self._instruction(f"{continue_label}:", indented=False)
        self._load_local(index)
        self._load_local(step)
        self._instruction("iadd")
        self._keep(index, "I", node)
        self._instruction(f"goto {test_label}")
        self._instruction(f"{end_label}:", indented=False)
        self._statements(node.orelse)
        if node.orelse:
            self._instruction(f"{break_label}:", indented=False)

    def _emit_range(self, node: ast.Call) -> str:
        count = len(node.args)
        if count == 1:
            self._emit_int(0)
            _ = self._expression(node.args[0])
            self._emit_int(1)
        elif count == 2:
            _ = self._expression(node.args[0])
            _ = self._expression(node.args[1])
            self._emit_int(1)
        else:
            _ = self._expression(node.args[0])
            _ = self._expression(node.args[1])
            self._emit_range_step(node.args[2])
        self.generator_elements["py2apk$gen$1"] = "I"
        self._instruction("invokestatic py2apk/range(III)Lpy2apk$gen$1;")
        return "Lpy2apk$gen$1;"

    def _emit_range_step(self, step: ast.expr) -> None:
        literal = _literal_int(step)
        if literal is not None:
            if literal == 0:
                raise self.error(step, "range step cannot be zero")
            self._emit_int(literal)
            return
        self._emit_int_expr(step)
        ok = self._label("rangestep")
        self._instruction("dup")
        self._instruction(f"ifne {ok}")
        self._instruction("pop")
        self._instruction("new java/lang/IllegalArgumentException")
        self._instruction("dup")
        self._instruction("invokespecial java/lang/IllegalArgumentException/<init>()V")
        self._instruction("athrow")
        self._instruction(f"{ok}:", indented=False)
