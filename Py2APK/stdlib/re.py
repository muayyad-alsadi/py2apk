"""Python ``re`` over ``java.util.regex``.

``_Scanner`` translates a Python pattern to a Java pattern at run time. It
writes only syntax that the JVM and Android API 21 both have:

- Groups have numbers, not names. ``Pattern`` keeps the Python names. Android
  5 does not know ``(?<name>...)``, and no Java name can contain ``_``.
- ``\\d``, ``\\s``, ``\\w``, and ``\\b`` become explicit classes. Java reads
  ``\\d`` as ASCII, Android reads it as Unicode, and the flag that selects
  one of them needs API 24.

``Match`` is a copy of one result. It never shares the Java ``Matcher``.
"""

from __future__ import annotations

from collections.abc import Iterator
from typing import cast

from java.lang import (
    Character,
    Exception,  # noqa: A004
    Integer,
    Object,
    String,
    StringBuffer,
    StringBuilder,
)
from java.util.regex import Matcher, PatternSyntaxException
from java.util.regex import Pattern as JavaPattern

NOFLAG: int = 0
IGNORECASE: int = 2
I: int = 2
LOCALE: int = 4
L: int = 4
MULTILINE: int = 8
M: int = 8
DOTALL: int = 16
S: int = 16
UNICODE: int = 32
U: int = 32
VERBOSE: int = 64
X: int = 64
DEBUG: int = 128
ASCII: int = 256
A: int = 256

_SUPPORTED: int = 378
_ANY_LENGTH: int = 2147483647

_DIGITS: str = "0123456789"
_OCTAL: str = "01234567"
_HEX: str = "0123456789abcdefABCDEF"
_LETTERS: str = "abcdefghijklmnopqrstuvwxyzABCDEFGHIJKLMNOPQRSTUVWXYZ"
_SPACES: str = " \t\n\r\x0b\x0c"
_JAVA_SPECIAL: str = "\\*?+[](){}^$|.-&~#"
_PYTHON_SPECIAL: str = "()[]{}?*+-|^$\\.&~# \t\n\r\x0b\x0c"

_UNICODE_SPACE: str = (
    "\\t-\\r\\x1c-\\x20\\x85\\xa0\\u1680\\u2000-\\u200a"
    "\\u2028\\u2029\\u202f\\u205f\\u3000"
)

# What a quantifier finds on its left side.
_NOTHING: int = 0
_ATOM: int = 1
_REPEATED: int = 2


class error(Exception):
    msg: str

    def __init__(self, msg: str) -> None:
        super().__init__(msg)
        self.msg = msg


class _Reader:
    """A position in a pattern or in a replacement template."""

    text: str
    at: int

    def __init__(self, text: str) -> None:
        self.text = text
        self.at = 0

    def done(self) -> bool:
        return self.at >= len(self.text)

    def seek(self, at: int) -> None:
        self.at = at

    def peek(self) -> str:
        """Return the next character, or an empty string at the end."""
        if self.done():
            return ""
        code = cast(String, self.text).codePointAt(self.at)
        return self.text[self.at : self.at + Character.charCount(code)]

    def take(self) -> str:
        char = self.peek()
        self.at = self.at + len(char)
        return char

    def sees(self, wanted: str) -> bool:
        return self.text[self.at : self.at + len(wanted)] == wanted

    def accept(self, wanted: str) -> bool:
        if not self.sees(wanted):
            return False
        self.at = self.at + len(wanted)
        return True

    def run(self, allowed: str, limit: int) -> str:
        """Take at most ``limit`` characters that are in ``allowed``."""
        start = self.at
        while not self.done() and self.at - start < limit and self.peek() in allowed:
            self.at = self.at + 1
        return self.text[start : self.at]

    def until(self, mark: str) -> str:
        """Take the text before ``mark``, and skip ``mark``."""
        end = cast(String, self.text).indexOf(mark, self.at)
        if end < 0:
            raise error(f"missing {mark}, unterminated name or comment")
        taken = self.text[self.at : end]
        self.at = end + len(mark)
        return taken

    def octal_or_group(self, digit: str) -> int:
        """Read the number after a backslash.

        The result is a group number, or ``-1 - code`` for an octal character.
        """
        if digit == "0":
            return -1 - Integer.parseInt(digit + self.run(_OCTAL, 2), 8)
        digits = digit + self.run(_DIGITS, 1)
        if len(digits) == 1:
            return Integer.parseInt(digits)
        if not _is_octal(digits) or self.done() or self.peek() not in _OCTAL:
            return Integer.parseInt(digits)
        return -1 - _octal_code(digits + self.take())


def _is_octal(digits: str) -> bool:
    return digits[0:1] in _OCTAL and digits[1:2] in _OCTAL


def _octal_code(digits: str) -> int:
    code = Integer.parseInt(digits, 8)
    if code > 255:
        raise error(f"octal escape value \\{digits} outside of range 0-0o377")
    return code


def _char(code: int) -> str:
    out = StringBuilder()
    out.appendCodePoint(code)
    return out.toString()


def _quoted(char: str) -> str:
    """Return the Java pattern for one literal character."""
    if char in _JAVA_SPECIAL:
        return "\\" + char
    return char


def _simple_escape(char: str) -> str:
    """Return the control character for ``\\n`` and so on, or an empty string."""
    index = "abfnrtv\\".find(char)
    if index < 0:
        return ""
    return "\x07\x08\x0c\n\r\t\x0b\\"[index : index + 1]


def _is_category(item: str) -> bool:
    return len(item) == 2 and item[0:1] == "\\" and item[1:2] in "dDsSwW"


def _is_name(name: str) -> bool:
    if len(name) == 0 or name[0:1] in _DIGITS:
        return False
    reader = _Reader(name)
    _ = reader.run(_LETTERS + _DIGITS + "_", len(name))
    return reader.done()


class _Scanner:
    """Translate one pattern. ``names`` has one ``,name`` for each group."""

    reader: _Reader
    out: StringBuilder
    ascii: bool
    multiline: bool
    verbose: bool
    groups: int
    names: str
    open_groups: str

    def __init__(self, pattern: str, flags: int) -> None:
        self.reader = _Reader(pattern)
        self.out = StringBuilder()
        self.ascii = flags & ASCII != 0
        self.multiline = flags & MULTILINE != 0
        self.verbose = flags & VERBOSE != 0
        self.groups = 0
        self.names = ""
        self.open_groups = ","

    def run(self) -> str:
        self._sequence()
        if not self.reader.done():
            raise error("unbalanced parenthesis")
        return self.out.toString()

    def _sequence(self) -> None:
        """Translate up to the end, or up to the ``)`` of this group."""
        state = _NOTHING
        while not self.reader.done() and not self.reader.sees(")"):
            char = self.reader.take()
            if self.verbose and self._skipped(char):
                continue
            if char == "|":
                self.out.append("|")
                state = _NOTHING
            elif char in "*+?{":
                state = self._repeat(char, state)
            else:
                state = self._item(char, state)

    def _skipped(self, char: str) -> bool:
        """Skip the space or the comment that ``VERBOSE`` permits."""
        if char == "#":
            while not self.reader.done() and self.reader.take() != "\n":
                pass
            return True
        return char in _SPACES

    def _repeat(self, char: str, state: int) -> int:
        counts = char
        if char == "{":
            counts = self._counts()
        if len(counts) == 0:
            self.out.append("\\{")
            return _ATOM
        if state == _NOTHING:
            raise error("nothing to repeat")
        if state == _REPEATED:
            raise error("multiple repeat")
        self.out.append(counts)
        if self.reader.accept("?"):
            self.out.append("?")
        elif self.reader.accept("+"):
            self.out.append("+")
        return _REPEATED

    def _counts(self) -> str:
        """Read ``m,n}``. The result is empty when the ``{`` is a literal."""
        reader = self.reader
        start = reader.at
        low = reader.run(_DIGITS, _ANY_LENGTH)
        rest = ""
        if reader.accept(","):
            rest = "," + reader.run(_DIGITS, _ANY_LENGTH)
        if not reader.accept("}") or len(low + rest) == 0:
            reader.seek(start)
            return ""
        if len(low) == 0:
            low = "0"
        return "{" + low + rest + "}"

    def _item(self, char: str, state: int) -> int:
        if char == "(":
            return self._group(state)
        if char == "\\":
            return self._escape()
        if char == "^":
            # Java does not match a multiline ^ after the last newline.
            self.out.append("(?:\\A|(?<=\\n))" if self.multiline else "^")
            return _NOTHING
        if char == "$":
            self.out.append("$")
            return _NOTHING
        if char == "[":
            self._char_class()
        elif char == ".":
            self.out.append(".")
        else:
            self.out.append(_quoted(char))
        return _ATOM

    def _group(self, state: int) -> int:
        if not self.reader.accept("?"):
            self._capture("")
            return _ATOM
        if self.reader.accept("#"):
            _ = self.reader.until(")")
            return state
        if self.reader.accept("P<"):
            self._capture(self._new_name(self.reader.until(">")))
            return _ATOM
        if self.reader.accept("P="):
            name = self.reader.until(")")
            self._back_reference(_group_number(self.names.split(","), name))
            return _ATOM
        for opener in [":", "=", "!", ">", "<=", "<!"]:
            if self.reader.accept(opener):
                self._body("(?" + opener)
                return _ATOM
        raise error(f"unsupported group syntax (?{self.reader.peek()}")

    def _new_name(self, name: str) -> str:
        if not _is_name(name):
            raise error(f"bad group name {name!r}, use ASCII letters, digits, and _")
        if f",{name}," in self.names + ",":
            raise error(f"redefinition of group name {name!r}")
        return name

    def _capture(self, name: str) -> None:
        self.groups = self.groups + 1
        self.names = self.names + "," + name
        before = self.open_groups
        self.open_groups = f"{before}{self.groups},"
        self._body("(")
        self.open_groups = before

    def _body(self, opener: str) -> None:
        self.out.append(opener)
        self._sequence()
        if not self.reader.accept(")"):
            raise error("missing ), unterminated subpattern")
        self.out.append(")")

    def _back_reference(self, number: int) -> None:
        if number > self.groups:
            raise error(f"invalid group reference {number}")
        if f",{number}," in self.open_groups:
            raise error("cannot refer to an open group")
        # The group keeps a digit that follows out of the number.
        self.out.append(f"(?:\\{number})")

    def _escape(self) -> int:
        if self.reader.done():
            raise error("bad escape (end of pattern)")
        char = self.reader.take()
        if char in "AZzbB":
            self.out.append(self._boundary(char))
            return _NOTHING
        if char in "dDsSwW":
            self.out.append(self._category(char))
            return _ATOM
        if char not in _DIGITS:
            self.out.append(self._literal_escape(char))
            return _ATOM
        number = self.reader.octal_or_group(char)
        if number < 0:
            self.out.append(_quoted(_char(-1 - number)))
        else:
            self._back_reference(number)
        return _ATOM

    def _boundary(self, char: str) -> str:
        if char == "A":
            return "\\A"
        if char in "Zz":
            return "\\z"
        word = self._category("w")
        if char == "b":
            return f"(?:(?<={word})(?!{word})|(?<!{word})(?={word}))"
        return f"(?:(?<={word})(?={word})|(?<!{word})(?!{word}))"

    def _category(self, char: str) -> str:
        lower = char.lower()
        if char == lower:
            return "[" + self._members(lower) + "]"
        return "[^" + self._members(lower) + "]"

    def _members(self, char: str) -> str:
        """Return the characters of ``\\d``, ``\\s``, or ``\\w`` for a Java class."""
        if char == "d":
            return "0-9" if self.ascii else "\\p{Nd}"
        if char == "s":
            return "\\t-\\r\\x20" if self.ascii else _UNICODE_SPACE
        return "a-zA-Z0-9_" if self.ascii else "\\p{L}\\p{N}_"

    def _literal_escape(self, char: str) -> str:
        """Translate an escape that stands for one character."""
        simple = _simple_escape(char)
        if len(simple) > 0:
            return _quoted(simple)
        if char == "x":
            return self._hex_escape(char, 2)
        if char == "u":
            return self._hex_escape(char, 4)
        if char == "U":
            return self._hex_escape(char, 8)
        if char == "N" and self.reader.accept("{"):
            return "\\N{" + self.reader.until("}") + "}"
        if char in _LETTERS:
            raise error(f"bad escape \\{char}")
        return _quoted(char)

    def _hex_escape(self, char: str, size: int) -> str:
        digits = self.reader.run(_HEX, size)
        if len(digits) != size:
            raise error(f"incomplete escape \\{char}{digits}")
        if size == 8 and digits[0:2] != "00":
            raise error(f"bad escape \\{char}{digits}")
        code = Integer.parseInt(digits, 16)
        if code > 1114111:
            raise error(f"bad escape \\{char}{digits}")
        return _quoted(_char(code))

    def _char_class(self) -> None:
        negated = self.reader.accept("^")
        plain = StringBuilder()
        others = StringBuilder()
        first = True
        while first or not self.reader.accept("]"):
            first = False
            self._reject_set_syntax()
            item = self._class_item()
            if self.reader.sees("-") and not self.reader.sees("-]"):
                _ = self.reader.take()
                plain.append(_class_range(item, self._class_item()))
            elif not _is_category(item):
                plain.append(item)
            elif item[1:2] in "dsw":
                plain.append(self._members(item[1:2]))
            else:
                others.append("|" + self._category(item[1:2]))
        self.out.append(_java_class(plain.toString(), others.toString(), negated))

    def _class_item(self) -> str:
        """Return one character in Java syntax, or a category such as ``\\d``."""
        if self.reader.done():
            raise error("unterminated character set")
        char = self.reader.take()
        if char != "\\":
            return _quoted(char)
        if self.reader.done():
            raise error("unterminated character set")
        char = self.reader.take()
        if char in "dDsSwW":
            return "\\" + char
        if char in _OCTAL:
            return _quoted(_char(_octal_code(char + self.reader.run(_OCTAL, 2))))
        if char in _DIGITS:
            raise error(f"bad escape \\{char}")
        if char == "b":
            return "\x08"
        return self._literal_escape(char)

    def _reject_set_syntax(self) -> None:
        """Reject text that Python reads as characters and Java as a set."""
        reader = self.reader
        if reader.sees("&&"):
            raise error("&& in a character set is unsupported, write \\&")
        start = reader.at
        if not reader.accept("[:"):
            return
        _ = reader.accept("^")
        name = reader.run(_LETTERS, _ANY_LENGTH)
        if len(name) > 0 and reader.accept(":]"):
            raise error(f"POSIX class [:{name}:] is unsupported")
        reader.seek(start)


def _class_range(low: str, high: str) -> str:
    if _is_category(low) or _is_category(high):
        raise error(f"bad character range {low}-{high}")
    return low + "-" + high


def _java_class(plain: str, others: str, negated: bool) -> str:
    """Join the characters and the negated categories of one class.

    Java versions differ on ``[^a[^b]]``, so a negated category becomes an
    alternative. ``others`` has a ``|`` before each one.
    """
    if len(others) == 0:
        return ("[^" if negated else "[") + plain + "]"
    choices = others[1:]
    if len(plain) > 0:
        choices = "[" + plain + "]" + others
    if negated:
        return "(?:(?!" + choices + ")(?s:.))"
    return "(?:" + choices + ")"


def _group_number(names: list[str], name: str) -> int:
    """Return the number of group ``name``. ``names[0]`` is the whole match."""
    for number, known in enumerate(names):
        if number > 0 and known == name and len(name) > 0:
            return number
    raise error(f"unknown group name {name!r}")


def _check_flags(flags: int) -> None:
    if flags & LOCALE != 0:
        raise error("the LOCALE flag is unsupported")
    if flags & DEBUG != 0:
        raise error("the DEBUG flag is unsupported")
    if flags | _SUPPORTED != _SUPPORTED:
        raise error(f"unknown flags {flags}")
    if flags & ASCII != 0 and flags & UNICODE != 0:
        raise error("ASCII and UNICODE flags are incompatible")


def _java_flags(flags: int) -> int:
    # Only \n ends a line in Python.
    result = JavaPattern.UNIX_LINES
    if flags & IGNORECASE != 0:
        result = result | JavaPattern.CASE_INSENSITIVE
        if flags & ASCII == 0:
            result = result | JavaPattern.UNICODE_CASE
    if flags & MULTILINE != 0:
        result = result | JavaPattern.MULTILINE
    if flags & DOTALL != 0:
        result = result | JavaPattern.DOTALL
    return result


def _clamp(value: int, size: int) -> int:
    return max(0, min(value, size))


def _text_or_empty(text: str | None) -> str:
    return "" if text is None else text


class Pattern:
    pattern: str
    flags: int
    groups: int
    groupindex: dict[str, int]
    _names: list[str]
    _java: JavaPattern

    def __init__(self, pattern: str, flags: int = 0) -> None:
        _check_flags(flags)
        scanner = _Scanner(pattern, flags)
        text = scanner.run()
        try:
            self._java = JavaPattern.compile(text, _java_flags(flags))
        except PatternSyntaxException as problem:
            raise error(f"bad pattern: {problem.getMessage()}")  # noqa: B904
        self._names = scanner.names.split(",")
        self.pattern = pattern
        self.flags = flags if flags & ASCII != 0 else flags | UNICODE
        self.groups = scanner.groups
        self.groupindex = {
            name: number
            for number, name in enumerate(scanner.names.split(","))
            if len(name) > 0
        }

    def match(
        self, string: str, pos: int = 0, endpos: int = 2147483647
    ) -> Match | None:
        start = _clamp(pos, len(string))
        stop = _clamp(endpos, len(string))
        if start > stop:
            return None
        matcher = self._matcher(string, start, stop)
        if not matcher.lookingAt():
            return None
        return Match(self, matcher, string, start, stop)

    def search(
        self, string: str, pos: int = 0, endpos: int = 2147483647
    ) -> Match | None:
        for found in self.finditer(string, pos, endpos):
            return found
        return None

    def fullmatch(
        self, string: str, pos: int = 0, endpos: int = 2147483647
    ) -> Match | None:
        start = _clamp(pos, len(string))
        stop = _clamp(endpos, len(string))
        if start > stop:
            return None
        matcher = self._matcher(string, start, stop)
        if not matcher.matches():
            return None
        return Match(self, matcher, string, start, stop)

    def finditer(
        self, string: str, pos: int = 0, endpos: int = 2147483647
    ) -> Iterator[Match]:
        start = _clamp(pos, len(string))
        stop = _clamp(endpos, len(string))
        if start > stop:
            return
        matcher = self._matcher(string, start, stop)
        while matcher.find():
            yield Match(self, matcher, string, start, stop)

    def findall(
        self, string: str, pos: int = 0, endpos: int = 2147483647
    ) -> list[str]:
        if self.groups > 1:
            raise error("findall with more than one group is unsupported, use finditer")
        return [
            _text_or_empty(found.group(self.groups))
            for found in self.finditer(string, pos, endpos)
        ]

    def split(self, string: str, maxsplit: int = 0) -> list[str | None]:
        return list(self._pieces(string, maxsplit))

    def sub(self, repl: str, string: str, count: int = 0) -> str:
        parts = list(_template_parts(repl, self))
        if count < 0:
            return string
        matcher = self._java.matcher(string)
        if count == 0 and len(parts) == 1:
            return matcher.replaceAll(Matcher.quoteReplacement(parts[0]))
        out = StringBuffer()
        done = 0
        while (count == 0 or done < count) and matcher.find():
            found = Match(self, matcher, string, 0, len(string))
            text = _filled(parts, found)
            matcher.appendReplacement(out, Matcher.quoteReplacement(text))
            done = done + 1
        matcher.appendTail(out)
        return out.toString()

    def _pieces(self, string: str, maxsplit: int) -> Iterator[str | None]:
        matcher = self._java.matcher(string)
        last = 0
        done = 0
        while (maxsplit == 0 or done < maxsplit) and matcher.find():
            yield string[last : matcher.start()]
            for number in range(1, self.groups + 1):
                yield matcher.group(number)
            last = matcher.end()
            done = done + 1
        yield string[last:]

    def _matcher(self, string: str, start: int, stop: int) -> Matcher:
        # The text ends at endpos, but it does not begin at pos. So ^ and a
        # lookbehind see the text before pos.
        matcher = self._java.matcher(string[:stop])
        matcher.useAnchoringBounds(False)
        matcher.useTransparentBounds(True)
        return matcher.region(start, stop)

    def _number(self, name: str) -> int:
        return _group_number(self._names, name)


class Match:
    re: Pattern
    string: str
    pos: int
    endpos: int
    _starts: list[int]
    _ends: list[int]

    def __init__(
        self, owner: Pattern, matcher: Matcher, string: str, pos: int, endpos: int
    ) -> None:
        self.re = owner
        self.string = string
        self.pos = pos
        self.endpos = endpos
        self._starts = [matcher.start(i) for i in range(owner.groups + 1)]
        self._ends = [matcher.end(i) for i in range(owner.groups + 1)]

    def __bool__(self) -> bool:
        """A match is always true, so ``if found:`` tests only for ``None``."""
        return True

    def _number(self, key: Object) -> int:
        """Return the number of a group from its number or its name."""
        if isinstance(key, String):
            return self.re._number(key)
        number = cast(Integer, key).intValue()
        if number < 0 or number >= len(self._starts):
            raise error(f"no such group {number}")
        return number

    def __getitem__(self, key: Object) -> str | None:
        return self.group(key)

    def group(self, key: Object = 0) -> str | None:
        number = self._number(key)
        if self._starts[number] < 0:
            return None
        return self.string[self._starts[number] : self._ends[number]]

    def start(self, key: Object = 0) -> int:
        return self._starts[self._number(key)]

    def end(self, key: Object = 0) -> int:
        return self._ends[self._number(key)]

    def groupdict(self, default: str | None = None) -> dict[str, str | None]:
        """Return the text of each named group, or ``default`` without a match."""
        owner = self.re
        return {
            name: self._group_or(number, default)
            for number, name in enumerate(owner._names)
            if len(name) > 0
        }

    def _group_or(self, index: int, default: str | None) -> str | None:
        text = self.group(index)
        return default if text is None else text

    def expand(self, template: str) -> str:
        return _filled(list(_template_parts(template, self.re)), self)


def _template_parts(template: str, owner: Pattern) -> Iterator[str]:
    """Yield literal text and group numbers in turn. The first is a literal."""
    reader = _Reader(template)
    literal = StringBuilder()
    while not reader.done():
        char = reader.take()
        if char != "\\":
            literal.append(char)
            continue
        if reader.done():
            raise error("bad escape (end of template)")
        char = reader.take()
        number = _template_group(reader, char, owner)
        if number == -1:
            literal.append(_template_literal(char))
        elif number < 0:
            literal.append(_char(-2 - number))
        else:
            yield literal.toString()
            yield str(number)
            literal = StringBuilder()
    yield literal.toString()


def _template_group(reader: _Reader, char: str, owner: Pattern) -> int:
    """Return a group number, ``-1`` for no number, or ``-2 - code`` for octal."""
    if char == "g":
        if not reader.accept("<"):
            raise error("missing < after \\g")
        return _template_name(reader.until(">"), owner)
    if char not in _DIGITS:
        return -1
    number = reader.octal_or_group(char)
    if number < 0:
        return number - 1
    return _known_group(number, owner)


def _template_name(name: str, owner: Pattern) -> int:
    reader = _Reader(name)
    digits = reader.run(_DIGITS, 9)
    if len(digits) > 0 and reader.done():
        return _known_group(Integer.parseInt(digits), owner)
    if not _is_name(name):
        raise error(f"bad group name {name!r}")
    return owner._number(name)


def _known_group(number: int, owner: Pattern) -> int:
    if number > owner.groups:
        raise error(f"invalid group reference {number}")
    return number


def _template_literal(char: str) -> str:
    simple = _simple_escape(char)
    if len(simple) > 0:
        return simple
    if char in _LETTERS:
        raise error(f"bad escape \\{char}")
    return "\\" + char


def _filled(parts: list[str], found: Match) -> str:
    out = StringBuilder()
    for index, part in enumerate(parts):
        if index % 2 == 0:
            out.append(part)
        else:
            out.append(_text_or_empty(found.group(Integer.parseInt(part))))
    return out.toString()


def compile(pattern: str, flags: int = 0) -> Pattern:
    return Pattern(pattern, flags)


def match(pattern: str, string: str, flags: int = 0) -> Match | None:
    return Pattern(pattern, flags).match(string)


def search(pattern: str, string: str, flags: int = 0) -> Match | None:
    return Pattern(pattern, flags).search(string)


def fullmatch(pattern: str, string: str, flags: int = 0) -> Match | None:
    return Pattern(pattern, flags).fullmatch(string)


def sub(pattern: str, repl: str, string: str, count: int = 0, flags: int = 0) -> str:
    return Pattern(pattern, flags).sub(repl, string, count)


def split(
    pattern: str, string: str, maxsplit: int = 0, flags: int = 0
) -> list[str | None]:
    return Pattern(pattern, flags).split(string, maxsplit)


def findall(pattern: str, string: str, flags: int = 0) -> list[str]:
    return Pattern(pattern, flags).findall(string)


def finditer(pattern: str, string: str, flags: int = 0) -> Iterator[Match]:
    # A generator tells the compiler the type of each item.
    for found in Pattern(pattern, flags).finditer(string):  # noqa: UP028
        yield found


def escape(pattern: str) -> str:
    """Escape the same characters as CPython.

    ``Pattern.quote`` writes ``\\Q...\\E``, which is not Python syntax and has
    no meaning between ``[`` and ``]``.
    """
    reader = _Reader(pattern)
    out = StringBuilder()
    while not reader.done():
        char = reader.take()
        if char in _PYTHON_SPECIAL:
            out.append("\\")
        out.append(char)
    return out.toString()
