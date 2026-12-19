"""Tests for ``Py2APK/stdlib/re.py``, the Python ``re`` over ``java.util.regex``.

The comparison tests run one table of patterns two times: on the JVM with the
compiled module, and here with the ``re`` of CPython. The results must agree.
"""

from __future__ import annotations

import io
import re
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from _compile_helpers import (
    _assert_positive_compile_cases,
    _assert_rejected_compile_cases,
    _compiled_host_output,
    _compiled_with_stdlib,
    _run_jvm_case,
)
from test_templates_compile import _run_tool, create_template

from Py2APK.cli_compile import compile_project
from Py2APK.cli_stubs import write_stubs
from Py2APK.module_resolve import resolve_module, stdlib_root
from Py2APK.stdlib_cache import ensure_stdlib_jasmin

_HEAD = "from __future__ import annotations\nimport re\n"

# pattern, text, flags
_MATCH_CASES: tuple[tuple[str, str, int], ...] = (
    ("a", "banana", 0),
    ("a+?", "aaa", 0),
    ("a++b", "aaab", 0),
    ("(?>a+)b", "aab", 0),
    ("(a)|(b)", "ab", 0),
    ("x*", "axbxxc", 0),
    ("", "ab", 0),
    ("a{2}", "aaaa", 0),
    ("a{,2}", "aaaa", 0),
    ("a{1,}", "aaaa", 0),
    ("a{,}", "aaa", 0),
    ("a{x}", "a{x}", 0),
    ("a{}", "a{}", 0),
    ("{a}", "{a}", 0),
    ("a{1", "a{1", 0),
    ("]}", "]}", 0),
    (r"(?P<first_name>\w+) (?P<b2>\w+)", "ada love x y", 0),
    (r"(?P<q_1>['\"]).*?(?P=q_1)", "'a' \"b'c\"", 0),
    (r"(a)(b)?\1", "aa aba", 0),
    (r"(a)(?:\1)0", "aa0", 0),
    (r"(a)(b)(c)(d)(e)(f)(g)(h)(i)(j)\10", "abcdefghijj", 0),
    (r"(a)\1", "aab", 0),
    (r"(?:a|b)+(?=c)(?!d)", "abc", 0),
    (r"(?<=a)b(?<!c)", "ab cb", 0),
    (r"a(?#note)+", "aaa", 0),
    # Anchors and ends of lines.
    ("^a$", "a\na\n", 0),
    ("^a$", "a\na\n", re.M),
    ("^", "a\nb\n", re.M),
    ("$", "a\nb\n", re.M),
    ("^", "", re.M),
    ("^$", "", 0),
    ("$", "a\n", 0),
    (r"a\Z", "a\na", 0),
    (r"\Aa", "aa", re.M),
    ("a$", "a\r", 0),
    (".", "a\r\x85\u2028\u2029\n", 0),
    (".", "a\r\n", re.S),
    ("^.", "a\rb\u2028c\nd", re.M),
    (".$", "a\rb\u2028c\nd", re.M),
    # Categories.
    (r"\d+", "12 \u0663\u0664 \u00b2", 0),
    (r"\d+", "12 \u0663\u0664", re.A),
    (r"\D+", "1a\u06632", 0),
    (r"\D+", "1a\u06632", re.A),
    (r"\w+", "caf\u00e9_1 \u0645\u0631 \u00b2 e\u0301", 0),
    (r"\w+", "caf\u00e9_1", re.A),
    (r"\W+", "caf\u00e9 - x", 0),
    (r"\s", "a b\tc\x1cd\x85e\u00a0f\u2003g\u200bh\ufeff", 0),
    (r"\s", "a b\tc\x1cd\x85e\u00a0f", re.A),
    (r"\S+", "a\u00a0b", 0),
    (r"\b\w", "\u00e9t\u00e9 a\u00e9", 0),
    (r"\b\w", "\u00e9t\u00e9 a\u00e9", re.A),
    (r"\Ba", "aa ba a", 0),
    # Sets.
    ("[]a]+", "a]b", 0),
    ("[^]a]+", "a]bc", 0),
    ("[a-c]+", "abcd", 0),
    ("[a-]+", "a-b", 0),
    ("[-a]+", "a-b", 0),
    ("[a-b-c]+", "ab-cd", 0),
    ("[[]+", "a[[", 0),
    ("[a[b]+", "a[bc", 0),
    ("[a&b]+", "a&bc", 0),
    ("[(?P<x>)]+", "(?P<x>)y", 0),
    ("[.*+?|$^(){}]+", "a.*+?|$^(){}b", 0),
    (r"[\]\[\\]+", "a]\\[b", 0),
    (r"[\d_]+", "a1_\u0663b", 0),
    (r"[\w-]+", "a-\u00e9 b", 0),
    (r"[^\W_]+", "a_b1 c", 0),
    (r"[\W\d]+", "a1 -2b", 0),
    (r"[\D]+", "a1b", 0),
    (r"[^\D]+", "a12b", 0),
    (r"[^\s\d]+", "a1 b", 0),
    (r"[\s\S]+", "a\nb", 0),
    (r"[^\S\n]+", "a \n\tb", 0),
    (r"(?<=[\W_])a", "_a a", 0),
    ("[\\b]", "a\x08b", 0),
    (r"[\101\x42\u0043]+", "ABCD", 0),
    (r"[\0-\x05]+", "\x01\x02a", 0),
    ("[#&~ -]+", "a#&~ -b", 0),
    # Escapes.
    (r"\a\f\n\r\t\v\\", "\x07\x0c\n\r\t\x0b\\", 0),
    (r"\x41\u0042\U00000043", "ABC", 0),
    (r"\U0001F600+", "a\U0001f600\U0001f600", 0),
    ("[\U0001f600-\U0001f60f]+", "\U0001f601\U0001f602a", 0),
    ("\U0001f600+", "\U0001f600\U0001f600", 0),
    (r"\101\0\012", "A\0\n", 0),
    (r"\x2a\x5B", "*[", 0),
    (r"\.\*\-\_\ \#\&\<\!", ".*-_ #&<!", 0),
    (r"\N{LATIN SMALL LETTER A}", "ba", 0),
    (r"\w+@\w+\.com", "me@site.com", 0),
    # Flags.
    ("caf\u00c9", "CAF\u00e9", re.I),
    ("caf\u00c9", "CAF\u00e9 CAF\u00c9", re.I | re.A),
    ("[a-c]+", "ABCD", re.I),
    ("[^a]", "Ab", re.I),
    ("a.c", "A\nC", re.I | re.S),
    (" a  b # c\n \\  [ #] \\# ", "ab  #", re.X),
    ("a +", "aaa", re.X),
    ("a # only a comment", "a", re.X),
    ("( a ) \\1", "aa", re.X | re.I),
)

_BAD_PATTERNS: tuple[str, ...] = (
    "*a", "a**", "a{2}{3}", "a+*", "^*", r"\b+", "|*", "(*a)",
    "(", ")", "a)", "(a", "[", "[a", "[]", "[^]", "[a-", "\\", "[\\",
    "[b-a]", r"[\d-a]", r"[a-\w]", "a{3,2}",
    r"\q", r"\p{L}", r"\P{L}", r"\x{41}", r"\x4", r"\u123", r"\U00110000",
    r"\U99999999", r"\Qa\E", r"\G", r"\R", r"\X", r"\k<a>", r"\h", r"\H",
    r"\V", r"\cA", r"\e", r"[\q]", r"[\8]", r"[\400]", r"\400",
    r"\N{NO SUCH NAME}", r"\N",
    "(?<a>b)", "(?P<a>b)(?P<a>c)", "(?P<1a>b)", "(?P<a-b>c)", "(?P<>a)",
    "(?P<a", "(?P=a)", "(?P=a)(?P<a>b)", "(?P<a>b(?P=a))", "(?P>a)",
    r"\1", r"(a)\2", r"(a\1)", "(?#a",
)

# Python accepts these. This module rejects them.
_UNSUPPORTED_PATTERNS: tuple[tuple[str, str], ...] = (
    ("(?i)a", "unsupported group syntax (?i"),
    ("(?i:a)", "unsupported group syntax (?i"),
    ("(a)?(?(1)b|c)", "unsupported group syntax (?("),
    ("(?P<\u00e9>a)", "bad group name"),
    ("[[:alpha:]]", "POSIX class [:alpha:] is unsupported"),
    ("[a&&b]", "&& in a character set is unsupported"),
)

# pattern, replacement, text, count
_SUB_CASES: tuple[tuple[str, str, str, int], ...] = (
    ("a", "b", "banana", 0),
    ("a", "aa", "banana", 2),
    ("a", "aa", "banana", 0),
    ("a", "", "banana", 1),
    ("a", "x", "bbb", 1),
    ("x*", "-", "abxd", 0),
    ("x*", "-", "abxd", 2),
    ("a", "$1 ${x} $", "a-a", 0),
    ("(a)", r"$\1$0", "a-a", 0),
    ("a", r"\\ \n\t\r\a\b\f\v", "a", 0),
    ("a", r"\. \- \$", "a", 0),
    (r"(?P<first_name>\w+) (\w+)", r"\2, \g<first_name>!", "ada love", 0),
    (r"(\w)(\w)", r"\g<2>0\g<1>1\g<0>", "abcd", 1),
    (r"(a)(b)(c)(d)(e)(f)(g)(h)(i)(j)", r"\10\1", "abcdefghij", 0),
    ("(a)|(b)", r"[\1\2]", "ab", 0),
    ("a", r"\101\0\060", "a", 0),
)

_BAD_TEMPLATES: tuple[tuple[str, str], ...] = (
    ("a", r"\1"), ("(a)", r"\2"), ("(a)", r"\g<2>"), ("a", r"\g<x>"),
    ("a", r"\g<1a>"), ("a", r"\g<>"), ("a", r"\g<a"), ("a", r"\g"),
    ("a", r"\q"), ("a", "\\"), ("a", r"\400"), ("a", r"\g<9999999999>"),
)

# pattern, text, maxsplit
_SPLIT_CASES: tuple[tuple[str, str, int], ...] = (
    (",", "a,b,c", 0),
    (",", "a,b,c", 1),
    (",", "abc", 0),
    (",", "", 0),
    ("(,)", "a,b", 0),
    ("(a)?b", "b", 0),
    ("(a)|(b)", "xaybz", 0),
    ("x*", "axbc", 0),
    (r"\b", "ab cd", 0),
    (r"\W+", "Words, words, words.", 0),
)

# text, pos, endpos
_BOUNDS: tuple[tuple[str, int, int], ...] = (
    ("abcab", 0, 99), ("abcab", 3, 99), ("abcab", -5, 99), ("abcab", 0, 2),
    ("abcab", 0, -1), ("abcab", 4, 2), ("abcab", 99, 99), ("abcab", 1, 4),
)
_BOUND_PATTERNS = ("^a", "ab", "b$", r"(?<=c)a", r"b\b", "b(?=c)", "c*")

_FLAG_CASES: tuple[tuple[str, int], ...] = (
    ("0", re.U), ("re.NOFLAG", re.U), ("re.I", re.I | re.U),
    ("re.IGNORECASE | re.M", re.I | re.M | re.U), ("re.A", re.A),
    ("re.ASCII | re.S", re.A | re.S), ("re.U", re.U),
    ("re.MULTILINE | re.DOTALL | re.VERBOSE | re.X", re.M | re.S | re.X | re.U),
)


def _literal(text: str) -> str:
    """Return ASCII source for ``text``. A NUL in the source would not parse."""
    return ascii(text)


def _calls(name: str, rows: list[str], size: int = 25) -> str:
    """Put the calls in many functions, because a Java method has a size limit."""
    chunks = [rows[at : at + size] for at in range(0, len(rows), size)]
    parts = [
        f"def part{number}() -> None:\n" + "".join(f"    {name}({row})\n" for row in chunk)
        for number, chunk in enumerate(chunks)
    ]
    run = "".join(f"    part{number}()\n" for number in range(len(chunks)))
    return "".join(parts) + "def main(args: list[str]) -> None:\n" + run


def _row(*values: str | int) -> str:
    return ", ".join(
        _literal(value) if isinstance(value, str) else str(int(value))
        for value in values
    )


def _shown(text: str | None) -> str:
    return "None" if text is None else ascii(text)


_SHOW = '''
def shown(text: str | None) -> str:
    return "None" if text is None else f"{text!a}"
'''

_SHOW_MATCHES = _SHOW + '''
def show(pattern: str, text: str, flags: int) -> None:
    print(f"# {pattern!a}")
    compiled = re.compile(pattern, flags)
    for found in compiled.finditer(text):
        line = ""
        for number in range(compiled.groups + 1):
            line += f" {found.start(number)}:{found.end(number)}:{shown(found.group(number))}"
        print(line)
    print(f"{re.match(pattern, text, flags) is None} {re.fullmatch(pattern, text, flags) is None}")
'''


def _utf16(text: str, at: int) -> int:
    """Return the offset that Java uses for ``at``."""
    return at if at < 0 else len(text[:at].encode("utf-16-le")) // 2


def _expected_matches(pattern: str, text: str, flags: int) -> list[str]:
    compiled = re.compile(pattern, flags)
    lines = [f"# {pattern!a}"]
    lines.extend(
        "".join(
            f" {_utf16(text, found.start(number))}:{_utf16(text, found.end(number))}"
            f":{_shown(found.group(number))}"
            for number in range(compiled.groups + 1)
        )
        for found in compiled.finditer(text)
    )
    missing = [call(text) is None for call in (compiled.match, compiled.fullmatch)]
    lines.append(" ".join(str(value) for value in missing))
    return lines


_PROJECT = """from __future__ import annotations
import re

def number(text: str) -> int | None:
    pattern = re.compile(r"(?P<user_id>[0-9]+)", re.I | re.M)
    index: int | None = pattern.groupindex.get("user_id")
    for found in re.finditer('a', text):
        print(found.group_name('b'))
    return index

def check(text: str) -> str | None:
    try:
        found = re.search(text, "abc")
    except re.error as problem:
        return problem.getMessage()
    if found is None:
        return None
    parts = re.split(",", "a,b")
    return f"{found.group()} {len(parts)} {len(re.findall('a', text))}"
"""


_IDIOMS = """from __future__ import annotations
import re
from dataclasses import dataclass
@dataclass
class Word:
    text: str
    size: int
class Parser:
    last: re.Match | None
    rule: re.Pattern
    def __init__(self) -> None:
        self.last = None
        self.rule = re.compile("[a-z]+")
    def feed(self, text: str) -> bool:
        self.last = self.rule.search(text)
        return self.last is not None
def main(args: list[str]) -> None:
    words = [m.group() for m in re.finditer("[a-z]+", "ab c def")]
    print(len(words))
    for i, m in enumerate(re.finditer("[a-z]", "xy"), start=1):
        print(f"{i} {m.group()} {m.start()}")
    sizes = {m.group(): m.end() - m.start() for m in re.finditer("[a-z]+", "ab c")}
    print("ab" in sizes)
    print("c" in re.findall("[a-z]", "abc"))
    parser = Parser()
    print(parser.feed("12 ab"))
    print(parser.feed("12"))
    flags = re.I
    flags |= re.M
    print(flags)
    made = [Word(m.group(), m.start()) for m in re.finditer("[a-z]+", "ab c")]
    second = made[1]
    print(second.text)
    found = re.search("b", "ab")
    if found:
        print(found.start())
    if not re.match("b", "ab"):
        print("no match")
"""


class ReCompileTests(unittest.TestCase):
    def test_import_finds_the_packaged_module(self) -> None:
        found = resolve_module("re", Path("absent"))
        self.assertEqual(found, stdlib_root() / "re.py")

    def test_callers_use_the_module(self) -> None:
        text = _compiled_host_output(
            _HEAD
            + "def use(text: str) -> str | None:\n"
            + "    compiled = re.compile('a(b)', re.I | re.M)\n"
            + "    found = compiled.search(text, 1)\n"
            + "    if found is None:\n"
            + "        return None\n"
            + "    return found.group(1)\n"
        )
        for expected in (
            "getstatic re/I I",
            "ior",
            "invokestatic re/compile(Ljava/lang/String;I)Lre/Pattern;",
            "invokevirtual re/Pattern/search(Ljava/lang/String;II)Lre/Match;",
            "invokevirtual re/Match/group(I)Ljava/lang/String;",
        ):
            with self.subTest(expected=expected):
                self.assertIn(expected, text)

    def test_nullable_types(self) -> None:
        cases = {
            "T | None": "def f(a: str | None) -> str | None:\n    return None\n",
            "None | T": "def f(a: None | str) -> None | str:\n    return a\n",
            "list[str | None]": "def f(a: list[str | None]) -> int:\n    return len(a)\n",
            "dict[str, str | None]": (
                "def f(a: dict[str, str | None]) -> bool:\n    return 'x' in a\n"
            ),
            "dict local": (
                "def f(a: dict[str, int]) -> bool:\n"
                "    b: dict[str, int] = a\n"
                "    return 'x' in b\n"
            ),
            "method result": (
                "class A:\n"
                "    def f(self, n: int) -> A | None:\n"
                "        return self if n > 0 else None\n"
                "def g(a: A) -> bool:\n"
                "    return a.f(1) is None or a.f(2) is not None\n"
            ),
            "append None": (
                "def f() -> int:\n"
                "    a = ['x']\n"
                "    a.append(None)\n"
                "    return len(a)\n"
            ),
            "from import": (
                "from re import I, Match, Pattern, escape, search\n"
                "def f(text: str) -> Match | None:\n"
                "    return search(escape(text), text, I)\n"
            ),
        }
        _assert_positive_compile_cases(self, cases)
        text = _compiled_with_stdlib(cases["T | None"])
        self.assertIn("f(Ljava/lang/String;)Ljava/lang/String;", text)
        self.assertRegex(text, r"aconst_null\s+areturn")
        text = _compiled_with_stdlib(cases["dict[str, str | None]"])
        self.assertIn("f(Ljava/util/LinkedHashMap;)Z", text)

    def test_rejected_calls(self) -> None:
        use = _HEAD + "def use(m: re.Match, p: re.Pattern, b: bytes) -> None:\n    "
        unknown = "unknown method signature"
        cases = {
            "bare return": ("def f() -> str | None:\n    return\n", "needs a value"),
            "None for int": ("def f() -> int:\n    return None\n", "int | None"),
            "str | int": ("def f(a: str | int) -> None:\n    pass\n", ""),
            "dict[str, x]": ("def f(a: dict[str, x]) -> None:\n    pass\n", "x"),
            "float |": ("def f(a: float) -> float:\n    return a | 1\n", "arithmetic"),
            "bytes pattern": (use + "re.compile(b'a')\n", unknown),
            "bytes text": (use + "p.match(b)\n", unknown),
            "callable repl": (use + "re.sub('a', lambda x: x, 'a')\n", ""),
            "compiled pattern": (use + "re.match(p, 'a')\n", unknown),
            "name in group": (use + "m.group('a')\n", unknown),
            "two groups": (use + "m.group(1, 2)\n", unknown),
            "span": (use + "m.span()\n", unknown),
            "groups": (use + "m.groups()\n", unknown),
            "subn": (use + "re.subn('a', 'b', 'a')\n", ""),
            "lastindex": (use + "x = m.lastindex\n", ""),
        }
        _assert_rejected_compile_cases(self, cases)

    def test_cached_jasmin_stays_in_the_old_android_api(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            cache = ensure_stdlib_jasmin(Path(temporary) / "cache")
            names = (cache / "re.j.list").read_text(encoding="utf-8").split()
            text = "\n".join((cache / name).read_text(encoding="utf-8") for name in names)
        buffer = "Ljava/lang/StringBuffer;"
        for expected in (
            f"Matcher/appendReplacement({buffer}Ljava/lang/String;)",
            f"Matcher/appendTail({buffer}){buffer}",
            "Matcher/useAnchoringBounds(Z)",
            "Matcher/useTransparentBounds(Z)",
            "Matcher/region(II)",
            "getstatic java/util/regex/Pattern/UNIX_LINES I",
            "getstatic java/util/regex/Pattern/UNICODE_CASE I",
            "Throwable/getMessage()",
        ):
            with self.subTest(expected=expected):
                self.assertIn(expected, text)
        for absent in (
            "UNICODE_CHARACTER_CLASS",  # API 24
            "Matcher/group(Ljava/lang/String;)",  # API 26
            "appendReplacement(Ljava/lang/StringBuilder;",  # API 34
            "appendTail(Ljava/lang/StringBuilder;",  # API 34
            "(?<p",  # Android 5 has no named groups
        ):
            with self.subTest(absent=absent):
                self.assertNotIn(absent, text)


class ReComparisonTests(unittest.TestCase):
    """Compare the compiled module on the JVM with CPython."""

    def test_matches(self) -> None:
        rows = [_row(*case) for case in _MATCH_CASES]
        expected = [line for case in _MATCH_CASES for line in _expected_matches(*case)]
        source = _HEAD + _SHOW_MATCHES + _calls("show", rows)
        _run_jvm_case(self, source, expected)

    def test_bad_patterns(self) -> None:
        for pattern in _BAD_PATTERNS:
            with self.subTest(pattern=pattern), self.assertRaises(re.error):
                re.compile(pattern)
        rows = [_row(pattern) for pattern in _BAD_PATTERNS]
        rows.extend(_row(pattern) for pattern, _ in _UNSUPPORTED_PATTERNS)
        expected = [f"{pattern!a} error" for pattern in _BAD_PATTERNS]
        expected.extend(
            f"{pattern!a} error" for pattern, _ in _UNSUPPORTED_PATTERNS
        )
        show = (
            "def show(pattern: str) -> None:\n"
            "    try:\n"
            "        re.compile(pattern)\n"
            "        print(f'{pattern!a} compiled')\n"
            "    except re.error as problem:\n"
            "        print(f'{pattern!a} error')\n"
        )
        _run_jvm_case(self, _HEAD + show + _calls("show", rows), expected)

    def test_sub_and_expand(self) -> None:
        rows = [_row(*case) for case in _SUB_CASES]
        rows.extend(_row("a", "b", "banana", count) for count in (-1, 9))
        expected = [
            ascii(re.sub(pattern, repl, text, count=count))
            for pattern, repl, text, count in _SUB_CASES
        ]
        expected += ["'banana'", "'bbnbnb'"]
        expected += ["template error"] * len(_BAD_TEMPLATES)
        for pattern, repl in _BAD_TEMPLATES:
            with self.subTest(repl=repl), self.assertRaises((re.error, IndexError)):
                re.sub(pattern, repl, "a")
        rows.extend(_row(pattern, repl, "a", 0) for pattern, repl in _BAD_TEMPLATES)
        source = (
            _HEAD + "def show(pattern: str, repl: str, text: str, count: int) -> None:\n"
            "    try:\n"
            "        print(f'{re.sub(pattern, repl, text, count)!a}')\n"
            "    except re.error as problem:\n"
            "        print('template error')\n"
        )
        _run_jvm_case(self, source + _calls("show", rows), expected)

    def test_split_and_findall(self) -> None:
        texts = [(pattern, text) for pattern, text, _ in _SPLIT_CASES]
        rows = [_row(*case) for case in _SPLIT_CASES]
        rows.append(_row(",", "a,b", -1))
        expected: list[str] = []
        for (pattern, text), (_, _, limit) in zip(texts, _SPLIT_CASES, strict=True):
            expected.append(
                " ".join(map(_shown, re.split(pattern, text, maxsplit=limit)))
            )
            expected.append(self._found(pattern, text))
        expected += ["'a,b'", self._found(",", "a,b")]
        source = (
            _HEAD + _SHOW + "def joined(items: list[str | None]) -> str:\n"
            "    line = ''\n"
            "    for index, item in enumerate(items):\n"
            "        line += shown(item) if index == 0 else ' ' + shown(item)\n"
            "    return line\n"
            "def show(pattern: str, text: str, limit: int) -> None:\n"
            "    print(joined(re.split(pattern, text, limit)))\n"
            "    try:\n"
            "        print(joined(re.findall(pattern, text)))\n"
            "    except re.error as problem:\n"
            "        print('many groups')\n"
        )
        _run_jvm_case(self, source + _calls("show", rows), expected)

    @staticmethod
    def _found(pattern: str, text: str) -> str:
        if re.compile(pattern).groups > 1:
            return "many groups"
        return " ".join(map(_shown, re.findall(pattern, text)))

    def test_pos_and_endpos(self) -> None:
        cases = [(pattern, *bound) for pattern in _BOUND_PATTERNS for bound in _BOUNDS]
        expected: list[str] = []
        for pattern, text, pos, endpos in cases:
            compiled = re.compile(pattern)
            found = (
                compiled.match(text, pos, endpos),
                compiled.search(text, pos, endpos),
                compiled.fullmatch(text, pos, endpos),
            )
            line = " ".join(
                "None" if m is None else f"{m.start()}:{m.end()}:{m.pos}:{m.endpos}"
                for m in found
            )
            expected.append(f"{line} {len(compiled.findall(text, pos, endpos))}")
        source = (
            _HEAD + "def at(m: re.Match | None) -> str:\n"
            "    if m is None:\n"
            "        return 'None'\n"
            "    return f'{m.start()}:{m.end()}:{m.pos}:{m.endpos}'\n"
            "def show(pattern: str, text: str, pos: int, endpos: int) -> None:\n"
            "    p = re.compile(pattern)\n"
            "    found = p.findall(text, pos, endpos)\n"
            "    print(f'{at(p.match(text, pos, endpos))} {at(p.search(text, pos, endpos))}"
            " {at(p.fullmatch(text, pos, endpos))} {len(found)}')\n"
        )
        rows = [_row(*case) for case in cases]
        _run_jvm_case(self, source + _calls("show", rows), expected)

    def test_groupdict_and_groupindex(self) -> None:
        pattern, text = "(?P<first_name>a)(?P<b>x)?(c)", "ac"
        found = re.search(pattern, text)
        assert found is not None
        expected = [
            _shown(found.groupdict().get("first_name")),
            _shown(found.groupdict().get("b")),
            _shown(found.groupdict("none").get("b")),
            str("c" in found.groupdict()).lower(),
            str(found.re.groupindex.get("b")),
        ]
        source = _HEAD + _SHOW + (
            "def main(args: list[str]) -> None:\n"
            f"    p = re.compile({pattern!r})\n"
            f"    m = p.search({text!r})\n"
            "    if m is None:\n"
            "        return\n"
            "    first: str | None = m.groupdict().get('first_name')\n"
            "    missing: str | None = m.groupdict().get('b')\n"
            "    filled: str | None = m.groupdict('none').get('b')\n"
            "    number: int | None = p.groupindex.get('b')\n"
            "    print(shown(first))\n"
            "    print(shown(missing))\n"
            "    print(shown(filled))\n"
            "    print('c' in m.groupdict())\n"
            "    print(number)\n"
        )
        _run_jvm_case(self, source, expected)

    def test_typed_python_idioms(self) -> None:
        expected = [
            "3",
            "1 x 0",
            "2 y 1",
            "true",
            "true",
            "true",
            "false",
            "10",
            "c",
            "1",
            "no match",
        ]
        _run_jvm_case(self, _IDIOMS, expected)

    def test_flags_names_errors_and_escape(self) -> None:
        special = "a.b*c[d]{e}(f)^$|\\ \t\n-&~#_\u00e9\U0001f600/"
        flags = "".join(
            f"    effective({text})\n" for text, _ in _FLAG_CASES
        )
        source = (
            _HEAD + _SHOW + "def bad(pattern: str, flags: int) -> None:\n"
            "    try:\n"
            "        re.compile(pattern, flags)\n"
            "    except re.error as problem:\n"
            "        message = problem.getMessage()\n"
            "        print(problem.msg == message)\n"
            "        lines = message.split('\\n')\n"
            "        print(lines[0])\n"
            "def lookup(m: re.Match, name: str, index: int) -> None:\n"
            "    try:\n"
            "        if len(name) > 0:\n"
            "            m.group_name(name)\n"
            "        m.group(index)\n"
            "    except re.error as problem:\n"
            "        print(problem.msg)\n"
            "def names() -> None:\n"
            "    p = re.compile('(?P<first_name>\\\\w+) (x)?(?P<b>\\\\w+)')\n"
            "    m = p.search('- ada love')\n"
            "    if m is None:\n"
            "        return\n"
            "    print(f\"{m.group_name('first_name')} {m.start_name('b')}"
            " {m.end_name('b')} {m.group()} {shown(m.group(2))} {m.start(2)}\")\n"
            "    print(m.expand('\\\\g<b>-\\\\1[\\\\2]$1'))\n"
            "    index = p.groupindex\n"
            "    print(f\"{p.groups} {'first_name' in index} {'b' in index}"
            " {'x' in index} {p.pattern}\")\n"
            "    owner = m.re\n"
            "    print(f'{owner.groups} {m.string}')\n"
            "    lookup(m, 'missing', 0)\n"
            "    lookup(m, '', 4)\n"
            "    lookup(m, '', -1)\n"
            "def effective(flags: int) -> None:\n"
            "    p = re.compile('a', flags)\n"
            "    print(p.flags)\n"
            "def stable() -> None:\n"
            "    kept = re.search('b', 'b')\n"
            "    for found in re.finditer('[a-c]', 'abc'):\n"
            "        if found.group() == 'a':\n"
            "            kept = found\n"
            "    if kept is not None:\n"
            "        print(f'{kept.group()} {kept.start()} {kept.end()}')\n"
            "def main(args: list[str]) -> None:\n"
            + flags
            + "    bad('a', re.L)\n    bad('a', re.DEBUG)\n    bad('a', 512)\n"
            "    bad('a', re.A | re.U)\n    bad('[b-a]', 0)\n"
            + "".join(
                f"    bad({_literal(pattern)}, 0)\n"
                for pattern, _ in _UNSUPPORTED_PATTERNS[:3]
            )
            + "    names()\n    stable()\n"
            f"    special = {_literal(special)}\n"
            "    quoted = re.escape(special)\n"
            "    print(f'{quoted!a}')\n"
            "    print(re.fullmatch(quoted, special) is not None)\n"
            "    print(re.fullmatch(quoted, special, re.X) is not None)\n"
            "    print(re.fullmatch('[' + quoted + ']+', special) is not None)\n"
        )
        errors = [
            "the LOCALE flag is unsupported",
            "the DEBUG flag is unsupported",
            "unknown flags 512",
            "ASCII and UNICODE flags are incompatible",
            "bad pattern: Illegal character range near index 3",
            *(message for _, message in _UNSUPPORTED_PATTERNS[:3]),
        ]
        expected = [str(int(value)) for _, value in _FLAG_CASES]
        for message in errors:
            expected += ["true", message]
        expected += [
            "ada 6 10 ada love None -1",
            "love-ada[]$1",
            r"3 True True False (?P<first_name>\w+) (x)?(?P<b>\w+)",
            "3 - ada love",
            "unknown group name 'missing'",
            "no such group 4",
            "no such group -1",
            "a 0 1",
            ascii(re.escape(special)),
            "true",
            "true",
            "true",
        ]
        _run_jvm_case(self, source, expected)


class ReProjectTests(unittest.TestCase):
    def test_a_project_for_android_5_can_use_the_module(self) -> None:
        """Use the real ``android.jar``. The template has ``minSdkVersion`` 21."""
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "app"
            create_template(self, "blank", root)
            _ = (root / "src" / "words.py").write_text(_PROJECT, encoding="utf-8")
            output = io.StringIO()
            with redirect_stdout(output), redirect_stderr(output):
                status = compile_project(root)
                self.assertEqual(status, 0, output.getvalue())
                # An older version wrote this name. The next compile removes it.
                jasmin = root / ".py2apk" / "j"
                _ = (jasmin / "re$Pattern.j").rename(jasmin / "Pattern.j")
                (jasmin / "re.j").unlink()
                self.assertEqual(compile_project(root), 0, output.getvalue())
            self.assertTrue((jasmin / "re$Pattern.j").is_file())
            self.assertFalse((jasmin / "Pattern.j").exists())
            self.assertEqual(write_stubs(root), 0)
            _run_tool(
                self, root, "ty", "check", "--extra-search-path", "typings",
                "--project", str(root), "src",
            )

    def test_a_project_class_can_have_the_same_name(self) -> None:
        _run_jvm_case(
            self,
            {
                "Match.py": (
                    "class Match:\n"
                    "    n: int\n"
                    "    def __init__(self, n: int) -> None:\n"
                    "        self.n = n\n"
                ),
                "Main.py": (
                    "import re\n"
                    "from Match import Match\n"
                    "def main(args: list[str]) -> None:\n"
                    "    own = Match(3)\n"
                    "    print(own.n)\n"
                    "    print(re.sub('a', 'b', 'aa'))\n"
                ),
            },
            ["3", "bb"],
        )


if __name__ == "__main__":
    unittest.main()
