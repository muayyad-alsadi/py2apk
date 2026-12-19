"""JSON text to Python values, and back.

``json.loads`` gives ``dict``, ``list``, ``str``, ``int``, ``float``, ``bool``,
and ``None``. The compiler writes ``json.dumps`` of a dataclass itself.
"""

from __future__ import annotations

from java.lang import (
    ClassCastException,
    Double,
    Integer,
    Long,
    Object,
    StringBuilder,
)
from java.util import ArrayList, Collection, LinkedHashMap, Map
from py2apk import as_array, is_array, text


class JSONDecodeError(ValueError):
    msg: str
    doc: str
    pos: int
    lineno: int
    colno: int

    def __init__(self, msg: str, doc: str, pos: int) -> None:
        super().__init__(_place(msg, doc, pos))
        self.msg = msg
        self.doc = doc
        self.pos = pos
        self.lineno = _line(doc, pos)
        self.colno = _column(doc, pos)


def _line(doc: str, pos: int) -> int:
    return doc[:pos].count("\n") + 1


def _column(doc: str, pos: int) -> int:
    return pos - doc[:pos].rfind("\n")


def _place(msg: str, doc: str, pos: int) -> str:
    line = _line(doc, pos)
    return f"{msg}: line {line} column {_column(doc, pos)} (char {pos})"


class _Reader:
    doc: str
    size: int
    at: int

    def __init__(self, doc: str) -> None:
        self.doc = doc
        self.size = len(doc)
        self.at = 0

    def peek(self) -> int:
        """Return the code of the next character, or -1 at the end."""
        return self.doc.charAt(self.at) if self.at < self.size else -1

    def skip(self) -> int:
        """Move past the blanks, then return the next character."""
        code = self.peek()
        while code == 32 or code == 10 or code == 13 or code == 9:
            self.at += 1
            code = self.peek()
        return code

    def value(self) -> Object:
        code = self.skip()
        if code == 123:
            return self.record()
        if code == 91:
            return self.sequence()
        if code == 34:
            return self.string()
        if code == 45 or self.is_digit(code):
            return self.number()
        return self.word()

    def is_digit(self, code: int) -> bool:
        return 48 <= code <= 57

    def word(self) -> Object:
        if self.accept("true"):
            return True
        if self.accept("false"):
            return False
        if self.accept("null"):
            return None
        if self.accept("NaN"):
            return Double.parseDouble("NaN")
        if self.accept("Infinity"):
            return Double.parseDouble("Infinity")
        raise JSONDecodeError("Expecting value", self.doc, self.at)

    def accept(self, name: str) -> bool:
        if not self.doc.startsWith(name, self.at):
            return False
        self.at += len(name)
        return True

    def digits(self) -> None:
        while self.is_digit(self.peek()):
            self.at += 1

    def number(self) -> Object:
        start = self.at
        if self.peek() == 45:
            self.at += 1
        if self.accept("Infinity"):
            return Double.parseDouble("-Infinity")
        if not self.is_digit(self.peek()):
            raise JSONDecodeError("Expecting value", self.doc, start)
        if self.peek() == 48:
            self.at += 1
        else:
            self.digits()
        whole = self.at
        self.fraction()
        self.exponent()
        found = self.doc[start : self.at]
        if self.at > whole or self.at - start > 18:
            return Double.parseDouble(found)
        number = Long.parseLong(found)
        if -2147483648 <= number <= 2147483647:
            return Integer.parseInt(found)
        return number

    def fraction(self) -> None:
        mark = self.at
        if self.peek() != 46:
            return
        self.at += 1
        self.digits()
        if self.at == mark + 1:
            self.at = mark

    def exponent(self) -> None:
        mark = self.at
        code = self.peek()
        if code != 69 and code != 101:
            return
        self.at += 1
        code = self.peek()
        if code == 43 or code == 45:
            self.at += 1
        first = self.at
        self.digits()
        if self.at == first:
            self.at = mark

    def string(self) -> str:
        begin = self.at
        self.at += 1
        built = StringBuilder()
        start = self.at
        while True:
            code = self.peek()
            if code < 0:
                raise JSONDecodeError(
                    "Unterminated string starting at", self.doc, begin
                )
            if code < 32:
                raise JSONDecodeError("Invalid control character at", self.doc, self.at)
            self.at += 1
            if code != 34 and code != 92:
                continue
            built.append(self.doc[start : self.at - 1])
            if code == 34:
                return built.toString()
            self.escape(built, begin)
            start = self.at

    def escape(self, out: StringBuilder, begin: int) -> None:
        code = self.peek()
        if code < 0:
            raise JSONDecodeError("Unterminated string starting at", self.doc, begin)
        self.at += 1
        if code == 117:
            out.append(self.unicode())
            return
        found = '"\\/bfnrt'.find(chr(code))
        if found < 0:
            raise JSONDecodeError("Invalid \\escape", self.doc, self.at - 2)
        out.append('"\\/\b\f\n\r\t'[found])

    def unicode(self) -> str:
        start = self.at
        self.at += 4
        if self.at > self.size:
            raise JSONDecodeError("Invalid \\uXXXX escape", self.doc, start)
        code = 0
        for mark in self.doc[start : self.at]:
            digit = "0123456789abcdef".find(mark.lower())
            if digit < 0:
                raise JSONDecodeError("Invalid \\uXXXX escape", self.doc, start)
            code = code * 16 + digit
        return chr(code)

    def sequence(self) -> Object:
        self.at += 1
        items = ArrayList()
        if self.skip() == 93:
            self.at += 1
            return items
        while True:
            items.add(self.value())
            if self.ended(93):
                return items

    def ended(self, close: int) -> bool:
        code = self.skip()
        if code != 44 and code != close:
            raise JSONDecodeError("Expecting ',' delimiter", self.doc, self.at)
        self.at += 1
        return code == close

    def record(self) -> Object:
        self.at += 1
        items = LinkedHashMap()
        if self.skip() == 125:
            self.at += 1
            return items
        while True:
            if self.skip() != 34:
                raise JSONDecodeError(
                    "Expecting property name enclosed in double quotes",
                    self.doc,
                    self.at,
                )
            key = self.string()
            if self.skip() != 58:
                raise JSONDecodeError("Expecting ':' delimiter", self.doc, self.at)
            self.at += 1
            items.put(key, self.value())
            if self.ended(125):
                return items


def loads(s: str) -> Object:
    reader = _Reader(s)
    found = reader.value()
    if reader.skip() >= 0:
        raise JSONDecodeError("Extra data", s, reader.at)
    return found


def _quote(out: StringBuilder, value: str) -> None:
    out.append('"')
    index = 0
    while index < len(value):
        code: int = value.charAt(index)
        index += 1
        found = '"\\\b\f\n\r\t'.find(chr(code))
        if found >= 0:
            out.append("\\").append('"\\bfnrt'[found])
        elif 32 <= code <= 126:
            out.append(chr(code))
        else:
            out.append("\\u").append(f"{code:04x}")
    out.append('"')


def _scalar(value: Object) -> str:
    """Return the JSON text of None, a bool, or a number."""
    if value is None:
        return "null"
    if isinstance(value, bool):
        return "true" if value else "false"
    if isinstance(value, float):
        if Double.isNaN(value):
            return "NaN"
        if Double.isInfinite(value):
            return "Infinity" if value > 0 else "-Infinity"
    elif not isinstance(value, Integer) and not isinstance(value, Long):
        name = value.getClass().getSimpleName()
        raise ClassCastException(
            "Object of type " + name + " is not JSON serializable"
        )
    return text(value)


def _break(out: StringBuilder, indent: int | None, level: int) -> None:
    if indent is None:
        return
    out.append("\n")
    out.append(" " * (indent * level))


def _write(out: StringBuilder, value: Object, indent: int | None, level: int) -> None:
    if isinstance(value, str):
        _quote(out, value)
    elif isinstance(value, Map):
        _write_record(out, value, indent, level)
    elif isinstance(value, Collection) or is_array(value):
        _write_sequence(out, as_array(value), indent, level)
    else:
        out.append(_scalar(value))


def _comma(out: StringBuilder, first: bool, indent: int | None, level: int) -> None:
    if not first:
        out.append("," if indent is not None else ", ")
    _break(out, indent, level + 1)


def _write_sequence(
    out: StringBuilder, items: list[Object], indent: int | None, level: int
) -> None:
    if len(items) == 0:
        out.append("[]")
        return
    out.append("[")
    first = True
    for item in items:
        _comma(out, first, indent, level)
        first = False
        _write(out, item, indent, level + 1)
    _break(out, indent, level)
    out.append("]")


def _write_record(out: StringBuilder, items: Map, indent: int | None, level: int) -> None:
    if items.size() == 0:
        out.append("{}")
        return
    out.append("{")
    first = True
    for key in items.keySet().toArray():
        _comma(out, first, indent, level)
        first = False
        _quote(out, key if isinstance(key, str) else _scalar(key))
        out.append(": ")
        _write(out, items.get(key), indent, level + 1)
    _break(out, indent, level)
    out.append("}")


def dumps(obj: Object, indent: int | None = None) -> str:
    out = StringBuilder()
    _write(out, obj, indent, 0)
    return out.toString()
