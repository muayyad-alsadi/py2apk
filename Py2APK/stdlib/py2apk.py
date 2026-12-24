"""Helpers the compiler calls. This is not a CPython module.

``slice_start`` and ``slice_stop`` are ``slice.indices``. ``present`` is
``0`` when the bound was missing. ``chr`` is a stub: the compiler replaces
that method with the one-character ``String`` sequence. ``next_or``,
``truth``, ``floor_div``, and ``floor_mod`` are stubs too: the compiler
writes the methods of ``compiler_j/runtime.py``. ``Error`` is the
throwable ``raise`` builds. ``cause`` starts null. ``raise Error() from other``
is the only writer.
"""

from collections.abc import Iterator
from typing import cast

from java.io import ByteArrayOutputStream
from java.lang import (
    ArithmeticException,
    AutoCloseable,
    Boolean,
    Byte,
    Character,
    ClassCastException,
    Double,
    Exception,  # noqa: A004
    Float,
    IllegalArgumentException,
    IndexOutOfBoundsException,
    Integer,
    Long,
    Math,
    NullPointerException,
    Number,
    Object,
    Runnable,
    RuntimeException,
    String,
    StringBuilder,
    System,
    Throwable,
)
from java.lang.reflect import (
    Array,
    InvocationTargetException,  # ty: ignore[missing-module-member]
)
from java.math import BigDecimal, MathContext, RoundingMode
from java.util import (
    ArrayList,
    Collection,
    HashSet,
    LinkedHashMap,
    LinkedHashSet,  # ty: ignore[missing-module-member]
    List,
    Locale,
    Map,
    NoSuchElementException,
    Set,
)
from java.util.concurrent import ExecutorService, Semaphore
from java.util.concurrent.atomic import AtomicBoolean

double = float
long = int


class Error(Exception):
    cause: Exception


class GeneratorExit(Throwable):
    def __init__(self, message: str = "") -> None:
        super().__init__(message)


class GeneratorClosed(Throwable):
    def __init__(self) -> None:
        super().__init__()


class KeyError(RuntimeException):
    def __init__(self, message: str = "") -> None:
        super().__init__(message)


class Promise:
    value: Object
    error: Throwable
    sem: Semaphore
    settled: AtomicBoolean
    published: AtomicBoolean

    def __init__(self) -> None:
        self.value = cast(Object, None)
        self.error = cast(Throwable, None)
        self.sem = Semaphore(0)
        self.settled = AtomicBoolean(False)
        self.published = AtomicBoolean(False)

    def _claim(self) -> bool:
        return self.settled.compareAndSet(False, True)

    def _publish(self) -> None:
        self.published.set(True)
        self.sem.release()

    def complete(self, value: Object) -> None:
        if not self._claim():
            return
        self.value = value
        self._publish()

    def fail(self, error: Throwable) -> None:
        if error is None:
            raise NullPointerException(
                "Promise.fail requires a non-null Throwable"
            )
        if not self._claim():
            return
        self.error = error
        self._publish()

    def get(self) -> Object:
        self.sem.acquireUninterruptibly()
        self.sem.release()
        if self.error is not None:
            raise self.error
        return self.value

    def is_done(self) -> bool:
        return self.published.get()


class _AnextDefaultTask(Runnable):
    source: Promise
    default: Object
    target: Promise

    def __init__(self, source: Promise, default: Object, target: Promise) -> None:
        self.source = source
        self.default = default
        self.target = target

    def run(self) -> None:
        try:
            value = self.source.get()
        except NoSuchElementException:
            self.target.complete(self.default)
            return
        except Throwable as error:
            self.target.fail(error)
            return
        self.target.complete(value)


def slice_start(length: int, bound: int, step: int, present: int) -> int:
    if present == 0:
        if step < 0:
            return length - 1
        return 0
    return _adjust(length, bound, step)


def slice_stop(length: int, bound: int, step: int, present: int) -> int:
    if present == 0:
        if step < 0:
            return -1
        return length
    return _adjust(length, bound, step)


def _adjust(length: int, bound: int, step: int) -> int:
    if bound < 0:
        bound = bound + length
    if bound < 0:
        if step < 0:
            return -1
        return 0
    if bound >= length:
        if step < 0:
            return length - 1
        return length
    return bound


def chr(code: int) -> str:
    return ""


def str_join(sep: str, parts: list[str]) -> str:
    built = StringBuilder()
    index = 0
    size = len(parts)
    while index < size:
        if index > 0:
            built.append(sep)
        built.append(parts[index])
        index = index + 1
    return built.toString()


def next_or(_source: Iterator[Object], default: Object) -> Object:
    return default


def truth(value: Object) -> bool:
    return value is not None


def floor_div(left: int, _right: int) -> int:
    return left


def floor_mod(left: int, _right: int) -> int:
    return left


def list_first(items: ArrayList, index: int) -> Object:
    if items.size() == 0:
        raise IllegalArgumentException("iterable argument is empty")
    return items.get(index)


def list_pop(items: ArrayList, index: int) -> Object:
    if items.size() == 0:
        raise IndexOutOfBoundsException("pop from empty list")
    at = index + items.size() if index < 0 else index
    return items.remove(at)


def list_insert(items: ArrayList, index: int, value: Object) -> None:
    size = items.size()
    at = index + size if index < 0 else index
    if at < 0:
        at = 0
    if at > size:
        at = size
    items.add(at, value)


def list_slice_assign(
    items: ArrayList,
    start: int,
    has_start: int,
    stop: int,
    has_stop: int,
    values: Collection,
) -> None:
    copy = ArrayList(values)
    length = items.size()
    lo = slice_start(length, start, 1, has_start)
    hi = slice_stop(length, stop, 1, has_stop)
    if hi < lo:
        hi = lo
    tail = ArrayList()
    index = hi
    while index < length:
        tail.add(items.get(index))
        index = index + 1
    while items.size() > lo:
        items.remove(items.size() - 1)
    items.addAll(copy)
    items.addAll(tail)


def list_index(items: ArrayList, value: Object) -> int:
    found = items.indexOf(value)
    if found < 0:
        raise IllegalArgumentException(represent(value) + " is not in list")
    return found


def list_remove(items: ArrayList, value: Object) -> None:
    items.remove(list_index(items, value))


def list_count(items: ArrayList, value: Object) -> int:
    count = 0
    index = 0
    while index < items.size():
        if same(items.get(index), value):
            count += 1
        index += 1
    return count


def list_copy(items: ArrayList) -> ArrayList:
    return ArrayList(items)


def list_assign(items: ArrayList, other: ArrayList) -> None:
    items.clear()
    items.addAll(other)


def list_concat(left: ArrayList, right: ArrayList) -> ArrayList:
    joined = ArrayList(left)
    joined.addAll(right)
    return joined


def list_repeat(items: ArrayList, count: int) -> ArrayList:
    joined = ArrayList()
    while count > 0:
        joined.addAll(items)
        count -= 1
    return joined


def list_irepeat(items: ArrayList, count: int) -> None:
    if count <= 0:
        items.clear()
        return
    if count == 1:
        return
    chunk = ArrayList(items)
    while count > 1:
        items.addAll(chunk)
        count -= 1


def set_remove(items: HashSet, value: Object) -> None:
    if not items.remove(value):
        raise KeyError(represent(value))


def set_copy(items: HashSet) -> HashSet:
    return HashSet(items)


def set_union(left: HashSet, right: HashSet) -> HashSet:
    made = HashSet(left)
    made.addAll(right)
    return made


def set_both(left: HashSet, right: HashSet) -> HashSet:
    made = HashSet(left)
    made.retainAll(right)
    return made


def set_minus(left: HashSet, right: HashSet) -> HashSet:
    made = HashSet(left)
    made.removeAll(right)
    return made


def set_either(left: HashSet, right: HashSet) -> HashSet:
    made = HashSet(left)
    only_right = HashSet(right)
    only_right.removeAll(left)
    made.removeAll(right)
    made.addAll(only_right)
    return made


def set_xor_update(left: HashSet, right: Collection) -> None:
    if left is right:
        left.removeAll(HashSet(left))
        return
    other = HashSet(right)
    only_right = HashSet(other)
    only_right.removeAll(left)
    left.removeAll(other)
    left.addAll(only_right)


def set_issubset(left: HashSet, right: Collection) -> bool:
    missing = HashSet(left)
    missing.removeAll(right)
    return missing.size() == 0


def set_isdisjoint(left: HashSet, right: Collection) -> bool:
    common = HashSet(left)
    common.retainAll(right)
    return common.size() == 0


def dict_item(items: Map, key: Object) -> Object:
    if not items.containsKey(key):
        raise KeyError(represent(key))
    return items.get(key)


def dict_get(items: Map, key: Object, default: Object) -> Object:
    return items.get(key) if items.containsKey(key) else default


def dict_pop(items: Map, key: Object) -> Object:
    value = dict_item(items, key)
    items.remove(key)
    return value


def dict_take(items: Map, key: Object, default: Object) -> Object:
    return dict_pop(items, key) if items.containsKey(key) else default


def dict_setdefault(items: Map, key: Object, default: Object) -> Object:
    if not items.containsKey(key):
        items.put(key, default)
    return items.get(key)


def dict_copy(items: Map) -> LinkedHashMap:
    return LinkedHashMap(items)


def as_array(value: Object) -> list[Object]:
    """Return the items that a loop over an untyped value gives."""
    if isinstance(value, Collection):
        return value.toArray()
    if isinstance(value, Map):
        return value.keySet().toArray()
    made = ArrayList()
    if isinstance(value, String):
        for mark in value:
            made.add(mark)
        return made.toArray()
    if not is_array(value):
        raise ClassCastException("this value is not iterable")
    index = 0
    while index < Array.getLength(value):
        made.add(Array.get(value, index))
        index += 1
    return made.toArray()


def is_array(value: Object) -> bool:
    return value is not None and value.getClass().isArray()


def item(value: Object, key: Object) -> Object:
    """Return ``value[key]`` for a value that has no type at compile time."""
    if isinstance(value, Map):
        return dict_item(value, key)
    if not isinstance(key, Integer):
        raise ClassCastException("list indices must be integers")
    items = as_array(value)
    return items[key.intValue()]


def wide(value: Object) -> double:
    """Return an untyped number with the digits that Python shows."""
    if isinstance(value, Float):
        return fmt_f2d(value.floatValue())
    if isinstance(value, Number):
        return value.doubleValue()
    raise ClassCastException("a number is needed, not " + represent(value))


def to_double(value: Object) -> double:
    """Return ``float(value)``."""
    if isinstance(value, String):
        return Double.parseDouble(value.trim())
    return wide(_whole(value))


def to_int(value: Object) -> int:
    """Return ``int(value)``."""
    if isinstance(value, String):
        return Integer.parseInt(value.trim())
    return fmt_float_to_int(wide(_whole(value)))


def int_base(text: str, base: int) -> int:
    """Return ``int(text, base)``."""
    return Integer.parseInt(text.trim(), base)


def _whole(value: Object) -> Object:
    """Return 1 or 0 for a bool, and any other value as it is."""
    if isinstance(value, Boolean):
        return 1 if value.booleanValue() else 0
    return value


def order(left: Object, right: Object) -> int:
    """Return a number below, equal to, or above zero for ``left`` and ``right``."""
    if isinstance(left, String) and isinstance(right, String):
        return left.compareTo(right)
    return Double.compare(wide(_whole(left)), wide(_whole(right)))


def bitor(left: Object, right: Object) -> Object:
    """Return ``left | right`` for untyped maps or sets."""
    if isinstance(left, Map):
        if not isinstance(right, Map):
            raise ClassCastException("unsupported operand type(s) for |")
        merged = LinkedHashMap(left)
        merged.putAll(right)
        return merged
    if isinstance(left, Set):
        if not isinstance(right, Set):
            raise ClassCastException("unsupported operand type(s) for |")
        union = LinkedHashSet(left)
        union.addAll(right)
        return union
    raise ClassCastException("unsupported operand type(s) for |")


def _operate_container(left: Object, right: Object, name: str) -> Object | None:
    if name == "|":
        return bitor(left, right)
    if name == "+" and isinstance(left, String):
        if not isinstance(right, String):
            raise ClassCastException("can only concatenate str to str")
        return left.concat(right)
    if name == "+" and isinstance(left, Collection):
        joined = ArrayList(left)
        for value in as_array(right):
            joined.add(value)
        return joined
    if name == "*" and isinstance(left, String):
        return str_repeat(left, to_int(right))
    return None


def operate(left: Object, right: Object, name: str) -> Object:
    """Return ``left name right`` for values that have no type at compile time."""
    special = _operate_container(left, right, name)
    if special is not None:
        return special
    left = _whole(left)
    right = _whole(right)
    real = isinstance(left, float) or isinstance(right, float)
    if real or name == "/" or name == "**":
        return _operate_real(wide(left), wide(right), name)
    if not isinstance(left, Number) or not isinstance(right, Number):
        raise ClassCastException("arithmetic needs two numbers")
    return _operate_whole(left.longValue(), right.longValue(), name)


def _operate_real(left: double, right: double, name: str) -> Object:
    if name == "+":
        return left + right
    if name == "-":
        return left - right
    if name == "*":
        return left * right
    if name == "**":
        return Math.pow(left, right)
    if right == 0:
        raise ArithmeticException("division by zero")
    if name == "/":
        return left / right
    whole = Math.floor(left / right)
    return whole if name == "//" else left - whole * right


def _operate_whole(left: long, right: long, name: str) -> Object:
    found = left
    if name == "+":
        found = left + right
    elif name == "-":
        found = left - right
    elif name == "*":
        found = left * right
    elif right == 0:
        raise ArithmeticException("division by zero")
    else:
        rest = left % right
        found = (left - rest) // right if name == "//" else rest
    if -2147483648 <= found <= 2147483647:
        return Integer.valueOf(Long.toString(found))
    return found


def contains(value: Object, key: Object) -> bool:
    """Return ``key in value`` for a value that has no type at compile time."""
    if isinstance(value, Map):
        return value.containsKey(key)
    if isinstance(value, String):
        return value.contains(text(key))
    return any(same(found, key) for found in as_array(value))


def put_item(owner: Object, key: Object, value: Object) -> None:
    """Do ``owner[key] = value`` for a value with no type at compile time."""
    if isinstance(owner, Map):
        owner.put(key, value)
        return
    if not isinstance(owner, ArrayList):
        raise ClassCastException("this value does not support item assignment")
    index = to_int(key)
    owner.set(index + owner.size() if index < 0 else index, value)


def size(value: Object) -> int:
    if isinstance(value, String):
        return value.length()
    if isinstance(value, Collection):
        return value.size()
    if isinstance(value, Map):
        return value.size()
    if not is_array(value):
        raise ClassCastException("this value has no len()")
    return Array.getLength(value)


def same(left: Object, right: Object) -> bool:
    """Return ``left == right``. Python compares 1 and 1.0 by value."""
    if left is None or right is None:
        return left is None and right is None
    if isinstance(left, Number) and isinstance(right, Number):
        return left.doubleValue() == right.doubleValue()
    if isinstance(left, Map) and isinstance(right, Map):
        return _same_entries(left, right)
    if _is_sequence(left) and _is_sequence(right):
        return _same_items(as_array(left), as_array(right))
    return left.equals(right)


def _is_sequence(value: Object) -> bool:
    return is_array(value) or isinstance(value, List)


def _same_items(left: list[Object], right: list[Object]) -> bool:
    if len(left) != len(right):
        return False
    index = 0
    while index < len(left) and same(left[index], right[index]):
        index += 1
    return index == len(left)


def _same_entries(left: Map, right: Map) -> bool:
    if left.size() != right.size():
        return False
    for key in left:
        if not right.containsKey(key) or not same(left.get(key), right.get(key)):
            return False
    return True


def text(value: Object) -> str:
    """Return ``str(value)``."""
    if isinstance(value, String):
        return value
    if isinstance(value, Throwable):
        message = value.getMessage()
        return "" if message is None else message
    return represent(value)


def represent(value: Object) -> str:
    """Return ``repr(value)``."""
    if value is None:
        return "None"
    if isinstance(value, String):
        return fmt_repr_str(value, False)
    if isinstance(value, Boolean):
        return "True" if value.booleanValue() else "False"
    if isinstance(value, float):
        return _float_text(wide(value))
    if isinstance(value, Map):
        return _pairs_text(value)
    if isinstance(value, Set):
        if value.size() == 0:
            return "set()"
        return "{" + _items_text(value.toArray()) + "}"
    if isinstance(value, Collection):
        return "[" + _items_text(value.toArray()) + "]"
    if not is_array(value):
        return value.toString()
    if value.getClass().getComponentType() == Byte.TYPE:
        return bytes_text(cast(bytes, value))
    return "[" + _items_text(as_array(value)) + "]"


def _float_text(value: double) -> str:
    if Double.isNaN(value):
        return "nan"
    if Double.isInfinite(value):
        return "inf" if value > 0 else "-inf"
    mark = "-" if Double.toString(value).startsWith("-") else ""
    return mark + _format_double_repr(abs(value), False)


def _items_text(items: list[Object]) -> str:
    built = StringBuilder()
    for value in items:
        if built.length() > 0:
            built.append(", ")
        built.append(represent(value))
    return built.toString()


def _pairs_text(items: Map) -> str:
    built = StringBuilder()
    for key in items.keySet().toArray():
        if built.length() > 0:
            built.append(", ")
        built.append(represent(key)).append(": ")
        built.append(represent(items.get(key)))
    return "{" + built.toString() + "}"


def bytes_text(data: bytes) -> str:
    built = StringBuilder()
    index = 0
    while index < len(data):
        code = data[index]
        index += 1
        if code == 92 or code == 39:
            built.append("\\").append(chr(code))
        elif code == 10:
            built.append("\\n")
        elif code == 13:
            built.append("\\r")
        elif code == 9:
            built.append("\\t")
        elif code < 32 or code > 126:
            built.append("\\x")
            _append_byte(built, code)
        else:
            built.append(chr(code))
    return "b'" + built.toString() + "'"


def _append_byte(out: StringBuilder, code: int) -> None:
    if code < 16:
        out.append("0")
    out.append(Integer.toHexString(code))


def bytes_hex(data: bytes) -> str:
    built = StringBuilder()
    index = 0
    while index < len(data):
        _append_byte(built, data[index])
        index += 1
    return built.toString()


def _has_at(data: bytes, part: bytes, start: int) -> bool:
    if start < 0 or start + len(part) > len(data):
        return False
    index = 0
    while index < len(part):
        if data[start + index] != part[index]:
            return False
        index += 1
    return True


def bytes_find(data: bytes, part: bytes) -> int:
    start = 0
    while start + len(part) <= len(data):
        if _has_at(data, part, start):
            return start
        start += 1
    return -1


def bytes_startswith(data: bytes, part: bytes) -> bool:
    return _has_at(data, part, 0)


def bytes_endswith(data: bytes, part: bytes) -> bool:
    return _has_at(data, part, len(data) - len(part))


def bytes_partition(data: bytes, sep: bytes) -> list[bytes]:
    found = bytes_find(data, sep)
    if found < 0:
        return [data, b"", b""]
    return [data[:found], sep, data[found + len(sep) :]]


def bytes_concat(left: bytes, right: bytes) -> bytes:
    out = ByteArrayOutputStream()
    out.write(left, 0, len(left))
    out.write(right, 0, len(right))
    return out.toByteArray()


def round_digits(value: double, digits: int) -> double:
    """Return ``round(value, digits)``. A tie goes to the even digit."""
    if Double.isNaN(value) or Double.isInfinite(value):
        return value
    return BigDecimal(value).setScale(digits, RoundingMode.HALF_EVEN).doubleValue()


def round_whole(value: double) -> int:
    return fmt_float_to_int(round_digits(value, 0))


def str_ord(value: str) -> int:
    if value.codePointCount(0, len(value)) != 1:
        raise ClassCastException("ord() expected a character")
    return value.codePointAt(0)


def str_encode(value: str, encoding: str = "utf-8") -> bytes:
    return value.getBytes(encoding)


def str_repeat(value: str, count: int) -> str:
    built = StringBuilder()
    _append_repeat(built, value, count)
    return built.toString()


def _is_blank(code: int) -> bool:
    return Character.isWhitespace(code) or Character.isSpaceChar(code)


def str_words(value: str) -> list[str]:
    words: list[str] = []
    start = -1
    index = 0
    while index < len(value):
        if _is_blank(value.codePointAt(index)):
            if start >= 0:
                words.append(value[start:index])
            start = -1
        elif start < 0:
            start = index
        index += 1
    if start >= 0:
        words.append(value[start:])
    return words


def str_split(value: str, sep: str, most: int) -> list[str]:
    if len(sep) == 0:
        raise IllegalArgumentException("empty separator")
    parts: list[str] = []
    start = 0
    found = value.indexOf(sep)
    while found >= 0 and most != 0:
        parts.append(value[start:found])
        start = found + len(sep)
        found = value.indexOf(sep, start)
        most -= 1
    parts.append(value[start:])
    return parts


def str_lines(value: str) -> list[str]:
    parts = str_split(value.replace("\r\n", "\n").replace("\r", "\n"), "\n", -1)
    last = len(parts) - 1
    return parts[:last] if len(parts[last]) == 0 else parts


def _parted(value: str, sep: str, found: int) -> list[str]:
    return [value[:found], sep, value[found + len(sep) :]]


def str_partition(value: str, sep: str) -> list[str]:
    found = value.indexOf(sep)
    return [value, "", ""] if found < 0 else _parted(value, sep, found)


def str_rpartition(value: str, sep: str) -> list[str]:
    found = value.lastIndexOf(sep)
    return ["", "", value] if found < 0 else _parted(value, sep, found)


def _is_cut(value: str, index: int, marks: str) -> bool:
    """Return whether ``strip`` removes the character. A blank means all blanks."""
    if marks.equals(" "):
        return _is_blank(value.codePointAt(index))
    return marks.contains(value[index])


def str_lstrip(value: str, marks: str) -> str:
    start = 0
    while start < len(value) and _is_cut(value, start, marks):
        start += 1
    return value[start:]


def str_rstrip(value: str, marks: str) -> str:
    stop = len(value)
    while stop > 0 and _is_cut(value, stop - 1, marks):
        stop -= 1
    return value[:stop]


def str_strip(value: str, marks: str) -> str:
    return str_rstrip(str_lstrip(value, marks), marks)


def str_title(value: str) -> str:
    built = StringBuilder()
    inside = False
    for mark in value:
        built.append(
            mark.toLowerCase(Locale.ROOT) if inside else mark.toUpperCase(Locale.ROOT)
        )
        inside = Character.isLetter(mark.codePointAt(0))
    return built.toString()


def str_capitalize(value: str) -> str:
    return value[:1].toUpperCase(Locale.ROOT) + value[1:].toLowerCase(Locale.ROOT)


def _all_marks(value: str, kind: int) -> bool:
    for mark in value:
        code = mark.codePointAt(0)
        letter = Character.isLetter(code)
        digit = Character.isDigit(code)
        fits = letter or digit
        if kind == 0:
            fits = digit
        elif kind == 1:
            fits = letter
        elif kind == 2:
            fits = _is_blank(code)
        if not fits:
            return False
    return len(value) > 0


def str_isdigit(value: str) -> bool:
    return _all_marks(value, 0)


def str_isalpha(value: str) -> bool:
    return _all_marks(value, 1)


def str_isspace(value: str) -> bool:
    return _all_marks(value, 2)


def str_isalnum(value: str) -> bool:
    return _all_marks(value, 3)


def str_isupper(value: str) -> bool:
    upper = value.toUpperCase(Locale.ROOT)
    return value.equals(upper) and not upper.equals(value.toLowerCase(Locale.ROOT))


def str_islower(value: str) -> bool:
    lower = value.toLowerCase(Locale.ROOT)
    return value.equals(lower) and not lower.equals(value.toUpperCase(Locale.ROOT))


def str_count(value: str, part: str) -> int:
    if len(part) == 0:
        return len(value) + 1
    return len(str_split(value, part, -1)) - 1


def str_index(value: str, part: str) -> int:
    found = value.indexOf(part)
    if found < 0:
        raise IllegalArgumentException("substring not found")
    return found


def str_ljust(value: str, width: int, fill: str) -> str:
    return value + str_repeat(fill, width - len(value))


def str_rjust(value: str, width: int, fill: str) -> str:
    return str_repeat(fill, width - len(value)) + value


def str_center(value: str, width: int, fill: str) -> str:
    space = width - len(value)
    if space <= 0:
        return value
    left = space // 2 + (space & width & 1)
    return str_repeat(fill, left) + value + str_repeat(fill, space - left)


def str_zfill(value: str, width: int) -> str:
    if value.startsWith("-") or value.startsWith("+"):
        return value[:1] + str_rjust(value[1:], width - 1, "0")
    return str_rjust(value, width, "0")


def str_removeprefix(value: str, part: str) -> str:
    return value[len(part) :] if value.startsWith(part) else value


def str_removesuffix(value: str, part: str) -> str:
    if len(part) > 0 and value.endsWith(part):
        return value[: len(value) - len(part)]
    return value


def int_pow(base: long, exponent: long) -> long:
    """Return ``base ** exponent``. A fraction does not fit an int."""
    if exponent < 0:
        raise IllegalArgumentException("int ** a negative int is a float in Python")
    result: long = 1
    while exponent > 0:
        if (exponent & 1) == 1:
            result = result * base
        base = base * base
        exponent = exponent >> 1
    return result


def resolved(value: Object) -> Promise:
    promise = Promise()
    promise.complete(value)
    return promise


def rejected(error: Throwable) -> Promise:
    promise = Promise()
    promise.fail(error)
    return promise


def executor() -> ExecutorService:
    return cast(ExecutorService, None)


def fmt_bool(value: bool) -> str:
    if value:
        return "True"
    return "False"


def fmt_nonneg(value: int) -> int:
    if value < 0:
        raise IllegalArgumentException("format width or precision must be non-negative")
    # Same bound as FORMAT_SIZE_LIMIT in Py2APK/compiler_j/types.py.
    if value > 1000000:
        raise IllegalArgumentException("format width or precision exceeds 1000000")
    return value


def _append_repeat(out: StringBuilder, text: str, count: int) -> None:
    index = 0
    while index < count:
        out.append(text)
        index = index + 1


def _append_hex_escape(out: StringBuilder, code_point: int) -> None:
    hex_digits = Integer.toHexString(code_point)
    if code_point < 256:
        out.append("\\x")
        _append_repeat(out, "0", 2 - len(hex_digits))
        out.append(hex_digits)
        return
    if code_point < 65536:
        out.append("\\u")
        _append_repeat(out, "0", 4 - len(hex_digits))
        out.append(hex_digits)
        return
    out.append("\\U")
    _append_repeat(out, "0", 8 - len(hex_digits))
    out.append(hex_digits)


def fmt_pad(text: str, prefix: str, fill: str, align: str, width: int) -> str:
    if width < 0:
        raise IllegalArgumentException("format width must be non-negative")
    j_prefix = cast(String, prefix)
    j_text = cast(String, text)
    total = j_prefix.codePointCount(0, j_prefix.length()) + j_text.codePointCount(
        0, j_text.length()
    )
    if width <= total:
        if len(prefix) == 0:
            return text
        return prefix + text
    pad = width - total
    out = StringBuilder()
    if align == "<":
        out.append(prefix)
        out.append(text)
        _append_repeat(out, fill, pad)
        return out.toString()
    if align == "=":
        out.append(prefix)
        _append_repeat(out, fill, pad)
        out.append(text)
        return out.toString()
    if align == "^":
        left = pad // 2
        right = pad - left
        _append_repeat(out, fill, left)
        out.append(prefix)
        out.append(text)
        _append_repeat(out, fill, right)
        return out.toString()
    _append_repeat(out, fill, pad)
    out.append(prefix)
    out.append(text)
    return out.toString()


def fmt_str(value: str, fill: str, align: str, width: int, precision: int) -> str:
    text = value
    if precision >= 0:
        j_text = cast(String, text)
        count = j_text.codePointCount(0, j_text.length())
        if count > precision:
            end = j_text.offsetByCodePoints(0, precision)
            text = j_text.substring(0, end)
    return fmt_pad(text, "", fill, align, width)


def _is_printable(code_point: int) -> bool:
    """Python ``str.isprintable`` for one code point, from Java's Unicode tables."""
    if code_point == 32:
        return True
    kind = Character.getType(code_point)
    # Character.getType: 0 Cn, 12 Zs, 13 Zl, 14 Zp, 15 Cc, 16 Cf, 18 Co, 19 Cs.
    if kind == 0 or kind == 18 or kind == 19:
        return False
    return kind < 12 or kind > 16


def fmt_repr_str(value: str | None, ascii_only: bool) -> str:
    if value is None:
        return "None"
    j_val = cast(String, value)
    quote = "'"
    if j_val.indexOf("'") >= 0 and j_val.indexOf('"') < 0:
        quote = '"'
    out = StringBuilder()
    out.append(quote)
    length = j_val.length()
    index = 0
    while index < length:
        cp = j_val.codePointAt(index)
        index = index + Character.charCount(cp)
        if cp == 92:
            out.append("\\\\")
        elif cp == 9:
            out.append("\\t")
        elif cp == 10:
            out.append("\\n")
        elif cp == 13:
            out.append("\\r")
        elif cp == 39 and quote == "'":
            out.append("\\'")
        elif (ascii_only and cp > 126) or not _is_printable(cp):
            _append_hex_escape(out, cp)
        else:
            out.appendCodePoint(cp)
    out.append(quote)
    return out.toString()


def fmt_char(code: int, fill: str, align: str, width: int) -> str:
    if code < 0 or code > 1114111:
        raise IllegalArgumentException("chr() arg not in range(0x110000)")
    ch = StringBuilder()
    ch.appendCodePoint(code)
    return fmt_pad(ch.toString(), "", fill, align, width)


def fmt_pct_char_str(value: str, fill: str, align: str, width: int) -> str:
    j_val = cast(String, value)
    if j_val.codePointCount(0, j_val.length()) != 1:
        raise IllegalArgumentException("%c requires int or char")
    return fmt_pad(value, "", fill, align, width)


def _group_digits(digits: str, sep: str, size: int, min_len: int) -> str:
    j_digits = cast(String, digits)
    length = j_digits.length()
    out = StringBuilder()
    first = length % size
    if first == 0:
        first = size
    index = 0
    if length > 0:
        out.append(j_digits.substring(0, first))
        index = first
    while index < length:
        out.append(sep)
        out.append(j_digits.substring(index, index + size))
        index = index + size
    grouped = out.toString()
    if min_len <= len(grouped):
        return grouped
    result = StringBuilder()
    extra_zeros = 0
    rem = min_len - len(grouped)
    lead_len = first
    while rem > 0:
        if lead_len == size:
            rem = rem - 2
            lead_len = 1
            extra_zeros = extra_zeros + 1
        else:
            rem = rem - 1
            lead_len = lead_len + 1
            extra_zeros = extra_zeros + 1
    _append_repeat(result, "0", extra_zeros)
    result.append(digits)
    return _group_digits(result.toString(), sep, size, 0)


def _int_digits(value: int, kind: str) -> str:
    if value == -2147483648:
        if kind == "b":
            return "10000000000000000000000000000000"
        if kind == "o":
            return "20000000000"
        if kind == "x" or kind == "X":
            return "80000000"
        return "2147483648"
    mag = -value if value < 0 else value
    if kind == "b":
        return Integer.toBinaryString(mag)
    if kind == "o":
        return Integer.toOctalString(mag)
    if kind == "x":
        return Integer.toHexString(mag)
    if kind == "X":
        return cast(String, Integer.toHexString(mag)).toUpperCase(Locale.ROOT)
    return Integer.toString(mag)


def _int_base_prefix(alt: bool, kind: str) -> str:
    if not alt:
        return ""
    if kind == "b":
        return "0b"
    if kind == "o":
        return "0o"
    if kind == "x":
        return "0x"
    if kind == "X":
        return "0X"
    return ""


def fmt_int(
    value: int,
    fill: str,
    align: str,
    sign: str,
    alt: bool,
    zero: bool,
    width: int,
    grouping: str,
    precision: int,
    kind: str,
) -> str:
    prefix_sign = ""
    if value < 0:
        prefix_sign = "-"
    elif sign == "+":
        prefix_sign = "+"
    elif sign == " ":
        prefix_sign = " "
    digits = _int_digits(value, kind)
    if precision > len(digits):
        padded = StringBuilder()
        _append_repeat(padded, "0", precision - len(digits))
        padded.append(digits)
        digits = padded.toString()
    prefix = prefix_sign + _int_base_prefix(alt, kind)
    group_size = 3 if (kind == "d" or kind == "") else 4
    if len(grouping) > 0:
        min_len = 0
        if zero and len(align) == 0 and width > 0:
            min_len = width - len(prefix)
        digits = _group_digits(digits, grouping, group_size, min_len)
    eff_fill = fill
    eff_align = align
    if len(eff_align) == 0:
        if zero and len(grouping) == 0:
            eff_fill = "0"
            eff_align = "="
        else:
            eff_align = ">"
    return fmt_pad(digits, prefix, eff_fill, eff_align, width)


def _strip_g_zeros(text: str) -> str:
    j_text = cast(String, text)
    exp_pos = j_text.indexOf("e")
    if exp_pos < 0:
        exp_pos = j_text.indexOf("E")
    mantissa = text if exp_pos < 0 else j_text.substring(0, exp_pos)
    exponent = "" if exp_pos < 0 else j_text.substring(exp_pos, j_text.length())
    j_man = cast(String, mantissa)
    dot_pos = j_man.indexOf(".")
    if dot_pos < 0:
        return text
    end = j_man.length()
    while end > dot_pos + 1 and j_man.codePointAt(end - 1) == 48:
        end = end - 1
    if end == dot_pos + 1:
        end = dot_pos
    return j_man.substring(0, end) + exponent


def _double_digits(raw: str) -> str:
    """Significant digits of ``Double.toString`` text, without dot or exponent."""
    j_raw = cast(String, raw)
    exp_pos = j_raw.indexOf("E")
    end = j_raw.length() if exp_pos < 0 else exp_pos
    dot = j_raw.indexOf(".")
    joined = j_raw.substring(0, dot) + j_raw.substring(dot + 1, end)
    j_all = cast(String, joined)
    start = 0
    stop = j_all.length()
    while start < stop and j_all.substring(start, start + 1) == "0":
        start = start + 1
    while stop > start and j_all.substring(stop - 1, stop) == "0":
        stop = stop - 1
    if start == stop:
        return "0"
    return j_all.substring(start, stop)


def _double_point(raw: str) -> int:
    """Decimal point position of the significant digits in ``Double.toString`` text."""
    j_raw = cast(String, raw)
    exp_pos = j_raw.indexOf("E")
    if exp_pos >= 0:
        return Integer.parseInt(j_raw.substring(exp_pos + 1, j_raw.length())) + 1
    dot = j_raw.indexOf(".")
    if not j_raw.startsWith("0."):
        return dot
    index = dot + 1
    length = j_raw.length()
    while index < length and j_raw.substring(index, index + 1) == "0":
        index = index + 1
    if index == length:
        return 1
    return dot + 1 - index


def _scientific_text(digits: str, exp10: int) -> str:
    j_digits = cast(String, digits)
    out = StringBuilder()
    out.append(j_digits.substring(0, 1))
    if j_digits.length() > 1:
        out.append(".")
        out.append(j_digits.substring(1, j_digits.length()))
    out.append("e-" if exp10 < 0 else "e+")
    mag = -exp10 if exp10 < 0 else exp10
    if mag < 10:
        out.append("0")
    out.append(Integer.toString(mag))
    return out.toString()


def _python_float_text(digits: str, point: int) -> str:
    """Python ``repr`` layout: fixed for 1e-4 <= x < 1e16, else scientific."""
    exp10 = point - 1
    if exp10 < -4 or exp10 >= 16:
        return _scientific_text(digits, exp10)
    j_digits = cast(String, digits)
    count = j_digits.length()
    out = StringBuilder()
    if point <= 0:
        out.append("0.")
        _append_repeat(out, "0", -point)
        out.append(digits)
        return out.toString()
    if point >= count:
        out.append(digits)
        _append_repeat(out, "0", point - count)
        out.append(".0")
        return out.toString()
    out.append(j_digits.substring(0, point))
    out.append(".")
    out.append(j_digits.substring(point, count))
    return out.toString()


def _format_double_default(mag: double) -> str:
    raw = Double.toString(mag)
    return _python_float_text(_double_digits(raw), _double_point(raw))


def _format_double_repr(mag: double, alt: bool) -> str:
    body = _format_double_default(mag)
    j_body = cast(String, body)
    if not alt or j_body.indexOf(".") >= 0:
        return body
    exp_pos = j_body.indexOf("e")
    if exp_pos < 0:
        return body + "."
    return j_body.substring(0, exp_pos) + "." + j_body.substring(exp_pos, len(body))


def _round_sig(mag: double, digits: int) -> BigDecimal:
    """The exact binary value rounded half to even to ``digits`` significant digits."""
    return BigDecimal(mag).round(MathContext(digits, RoundingMode.HALF_EVEN))


def _decimal_exponent(value: BigDecimal) -> int:
    if value.signum() == 0:
        return 0
    return value.precision() - value.scale() - 1


def _fixed_text(value: BigDecimal, decimals: int, alt: bool) -> str:
    """Exact decimal text, rounded half to even as CPython rounds."""
    text = value.setScale(decimals, RoundingMode.HALF_EVEN).toPlainString()
    if alt and decimals == 0:
        return text + "."
    return text


def _exp_text(value: BigDecimal, decimals: int, alt: bool) -> str:
    """Scientific text of a value already rounded to ``decimals + 1`` digits."""
    raw = value.unscaledValue().toString()
    digits = StringBuilder()
    digits.append(raw)
    _append_repeat(digits, "0", decimals + 1 - len(raw))
    text = _scientific_text(digits.toString(), _decimal_exponent(value))
    if not alt or decimals > 0:
        return text
    j_text = cast(String, text)
    return j_text.substring(0, 1) + "." + j_text.substring(1, j_text.length())


def _format_general(mag: double, precision: int, alt: bool, repr_style: bool) -> str:
    """Python ``g``; ``repr_style`` is the omitted type with a precision."""
    sig = 1 if precision == 0 else precision
    rounded = _round_sig(mag, sig)
    exp10 = _decimal_exponent(rounded)
    limit = sig - 1 if repr_style else sig
    text = ""
    if exp10 < -4 or exp10 >= limit:
        text = _exp_text(rounded, sig - 1, alt)
    else:
        text = _fixed_text(rounded, sig - 1 - exp10, alt)
    if not alt:
        text = _strip_g_zeros(text)
    j_text = cast(String, text)
    if repr_style and j_text.indexOf(".") < 0 and j_text.indexOf("e") < 0:
        return text + ".0"
    return text


def _format_double_finite(
    mag: double, alt: bool, precision: int, kind: str
) -> str:
    if len(kind) == 0:
        if precision < 0:
            return _format_double_repr(mag, alt)
        return _format_general(mag, precision, alt, True)
    eff_prec = 6 if precision < 0 else precision
    text = ""
    if kind == "g" or kind == "G":
        text = _format_general(mag, eff_prec, alt, False)
    elif kind == "e" or kind == "E":
        text = _exp_text(_round_sig(mag, eff_prec + 1), eff_prec, alt)
    else:
        text = _fixed_text(BigDecimal(mag), eff_prec, alt)
    if kind == "%":
        return text + "%"
    if kind == "E" or kind == "G":
        return cast(String, text).toUpperCase(Locale.ROOT)
    return text


def _split_float_int_end(body: str) -> int:
    j_body = cast(String, body)
    length = j_body.length()
    index = 0
    while index < length:
        ch = j_body.substring(index, index + 1)
        if ch == "." or ch == "e" or ch == "E" or ch == "%":
            return index
        index = index + 1
    return length


def fmt_float(
    value: double,
    fill: str,
    align: str,
    sign: str,
    alt: bool,
    zero: bool,
    width: int,
    grouping: str,
    precision: int,
    kind: str,
) -> str:
    upper = kind == "E" or kind == "F" or kind == "G"
    if Double.isNaN(value):
        prefix_sign = "+" if sign == "+" else (" " if sign == " " else "")
        body = "NAN" if upper else "nan"
        if kind == "%":
            body = body + "%"
        eff_fill = fill
        eff_align = align
        if len(eff_align) == 0:
            if zero:
                eff_fill = "0"
                eff_align = "="
            else:
                eff_align = ">"
        return fmt_pad(body, prefix_sign, eff_fill, eff_align, width)
    neg = Double.compare(value, double(0)) < 0
    prefix_sign = "-" if neg else ("+" if sign == "+" else (" " if sign == " " else ""))
    if Double.isInfinite(value):
        body = "INF" if upper else "inf"
        if kind == "%":
            body = body + "%"
        eff_fill = fill
        eff_align = align
        if len(eff_align) == 0:
            if zero:
                eff_fill = "0"
                eff_align = "="
            else:
                eff_align = ">"
        return fmt_pad(body, prefix_sign, eff_fill, eff_align, width)
    mag = abs(value)
    body = _format_double_finite(mag, alt, precision, kind)
    if len(grouping) > 0:
        split_at = _split_float_int_end(body)
        j_body = cast(String, body)
        int_part = j_body.substring(0, split_at)
        rest = j_body.substring(split_at, j_body.length())
        min_len = 0
        if zero and len(align) == 0 and width > 0:
            min_len = width - len(prefix_sign) - len(rest)
        body = _group_digits(int_part, grouping, 3, min_len) + rest
    eff_fill = fill
    eff_align = align
    if len(eff_align) == 0:
        if zero and len(grouping) == 0:
            eff_fill = "0"
            eff_align = "="
        else:
            eff_align = ">"
    return fmt_pad(body, prefix_sign, eff_fill, eff_align, width)


def fmt_float_to_int(value: double) -> int:
    if Double.isNaN(value) or Double.isInfinite(value):
        raise IllegalArgumentException("cannot convert non-finite float to int")
    return int(value)


def fmt_f2d(value: float) -> double:
    """Widen a ``float`` through its shortest decimal text, as Python reads it."""
    return Double.parseDouble(Float.toString(value))


def submit(task: Runnable) -> None:
    executor().execute(task)


def anext_default(source: Promise, value: Object) -> Promise:
    result = Promise()
    submit(_AnextDefaultTask(source, value, result))
    return result


def close_iterator(it: Object) -> None:
    if isinstance(it, AutoCloseable):
        it.close()


def close_implicit(it: Object) -> None:
    if not isinstance(it, AutoCloseable):
        return
    try:
        it.close()
    except Throwable as error:
        err = System.err
        err.println(error)


def aclose_object(thing: Object) -> None:
    method = thing.getClass().getMethod("aclose", None)
    try:
        result = method.invoke(thing, None)
    except InvocationTargetException as error:
        cause = error.getCause()
        if cause is not None:
            raise cause  # noqa: B904
        raise
    if isinstance(result, Promise):
        result.get()


def range(start: int, stop: int, step: int) -> Iterator[int]:
    value = start
    if step > 0:
        while value < stop:
            yield value
            value = value + step
    if step < 0:
        while value > stop:
            yield value
            value = value + step
