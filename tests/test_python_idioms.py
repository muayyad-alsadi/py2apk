"""Run Python idioms on the JVM, and check the errors for the rest."""

from __future__ import annotations

import io
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path

from _compile_helpers import _compiled_with_stdlib
from test_print_call_and_bytes_text import _find_jvm_tools
from test_templates_compile import create_template

from Py2APK.cli_compile import compile_project
from Py2APK.compiler_j import JasminCompilerError

_STATEMENTS = '''from __future__ import annotations
from collections.abc import Callable, Iterator
from dataclasses import dataclass
import math

LIMIT: int = 2

@dataclass
class Pet:
    name: str
    age: int = 1

def double_it(x: int) -> int:
    return x * 2

def evens(n: int) -> Iterator[int]:
    for i in range(n):
        if i % 2 == 0:
            yield i

def names(pets: list[Pet]) -> list[str]:
    return [pet.name for pet in pets]

def ints(n: int) -> list[int]:
    return [i for i in evens(n)]

def show(a: int, xs: list[int], label: str) -> None:
    print(f"{label} {a} {len(xs)} {xs[0]}")

def counted(words: list[str]) -> Iterator[str]:
    total = 0
    for i, word in enumerate(words, start=1):
        total += i
        yield f"{i}:{word}:{total}"
    squares = [j * j for j in range(3)]
    yield f"{len(squares)}"

def next_index(log: list[int]) -> int:
    log[0] += 1
    return 0

class Counter:
    hits: int
    ratio: float

    def __init__(self) -> None:
        self.hits = 0
        self.ratio = 1.0

    def hit(self) -> None:
        self.hits += 1
        self.ratio *= 1.5

def main(args: list[str]) -> None:
    n = 5
    n += 2
    n -= 1
    n *= 3
    n //= 4
    n %= 3
    print(n)
    f = 1.0
    f /= 4
    f += 1
    print(f)
    text = "a"
    text += "b"
    text += f"{n}"
    print(text)
    counter = Counter()
    counter.hit()
    counter.hit()
    print(f"{counter.hits} {counter.ratio}")
    log = [0]
    grid = [10, 20]
    grid[next_index(log)] += 5
    print(f"{grid[0]} {log[0]}")
    for i, word in enumerate(["x", "y"]):
        if i == 0:
            continue
        print(f"{i} {word}")
    for i, (a, b) in enumerate([(1, 2), (3, 4)], 7):
        print(f"{i} {a} {b}")
    else:
        print("done")
    for i, value in enumerate(evens(5)):
        print(f"{i}={value}")
    pets = [Pet("Rex", 3), Pet(name="Tom")]
    print(", ".join(names(pets)))
    print(", ".join(pet.name.upper() for pet in pets if pet.age > 1))
    show(1, [i + 1 for i in evens(9) if i > 2], "lbl")
    i = 99
    squares = [i * i for i in range(4)]
    squares.append(100)
    print(f"{i} {len(squares)} {squares[3]} {squares[4]}")
    pairs = [x * y for x in range(1, 3) for y in (10, 20) if x * y != 20]
    print(", ".join([str(p) for p in pairs]))
    numbered = [f"{k}{w}" for k, w in enumerate(["p", "q"], start=1)]
    print("".join(numbered))
    low = [x for x in [3, 1, 2]]
    print(f"{sorted(x for x in low)[0]}")
    unique = {x % 2 for x in range(5)}
    lengths = {w: len(w) for w in ("aa", "b")}
    print(f"{len(unique)} {1 in unique} {7 in unique} {'aa' in lengths} {'z' in lengths}")
    print(f"{'ell' in 'hello'} {'z' not in 'hello'} {3 in low} {9 in low} {2 in (1, 2)} {1.0 in (1, 2)}")
    print(f"{4 in range(5)} {5 in range(5)} {2 in evens(5)} {'x' in ['x', 'y']}")
    if "Rex" in names(pets) and 3 not in (1, 2):
        print("found")
    doubled = map(lambda x: double_it(x) + LIMIT, [1, 2])
    print(f"{doubled[0]} {doubled[1]}")
    root: Callable[[int], float] = lambda x: float(math.sqrt(x))
    print(root(16))
    made = map(lambda x: Pet(name=f"n{x}"), [1, 2])
    print(", ".join(pet.name for pet in made))
    print(" ".join(x for x in counted(["u", "v"])))
    add = 10
    shifted = map(lambda x: len([y for y in range(x) if y + add > 10]), [1, 5])
    print(f"{shifted[0]} {shifted[1]}")
    total = 0
    for x in ints(5):
        total += x
    print(total)
'''

_STATEMENTS_OUTPUT = '''1
1.25
ab1
2 2.25
15 1
1 y
7 1 2
8 3 4
done
0=0
1=2
2=4
Rex, Tom
REX
lbl 1 3 5
99 5 9 100
10, 40
1p2q
1
2 True False True False
True True True False True True
True False True True
found
4 6
4.0
n1, n2
1:u:1 2:v:3 3
0 4
6
'''

_OPTIONAL_AND_LIST = '''from collections.abc import Generator, Iterator
from contextlib import contextmanager


def names(text: str | None) -> Generator[str]:
    if text is None:
        return
    for part in text.split(","):
        yield part


def numbers() -> Generator[int, None, None]:
    yield 1
    yield 2


@contextmanager
def noted(label: str) -> Generator[str]:
    print("in")
    yield label + "!"
    print("out")


def first(items: list[str] | None) -> str | None:
    if items is None:
        return None
    return items[0]


def main(args: list[str]) -> None:
    words = list(names("b,a"))
    words.append("c")
    print(len(words), ",".join(words), sorted(list(names("z,y")))[0])
    print(sum_of(list(numbers())))
    print(len(list(names(None))))
    with noted("x") as text:
        print(text)
    print(first(words), first(None) is None)


def sum_of(values: list[int]) -> int:
    total = 0
    for value in values:
        total += value
    return total
'''

_OPTIONAL_AND_LIST_OUTPUT = '''3 b,a,c y
3
0
in
x!
out
b true
'''

_NULLABLE_NUMBER = '''from __future__ import annotations

from collections.abc import Callable, Iterator


class Box:
    size: int | None
    ratio: float | None

    def __init__(self, size: int | None = None, name: str | None = None) -> None:
        self.size = size
        self.ratio = None
        self.name_of = name

    name_of: str | None

    def put(self, size: int | None) -> None:
        self.size = size

    def grow(self) -> None:
        if self.size is not None:
            self.size += 1
        self.ratio = 2


def find(items: list[int], wanted: int) -> int | None:
    for index, item in enumerate(items):
        if item == wanted:
            return index
    return None


def twice(n: int) -> int:
    return n * 2


def halves(n: int) -> Iterator[int | None]:
    yield n
    yield None


def scale(x: float | None, by: int = 2) -> float:
    return 0.0 if x is None else x * by


def pick(flag: bool) -> int | None:
    return 7 if flag else None


def main(args: list[str]) -> None:
    items = [5, 6, 7]
    at = find(items, 6)
    print(at, find(items, 9))
    if at is not None:
        print(twice(at), items[at], at + 1, -at, at < 5, 0 < at < 2, at % 2)
    print(at == 1, at == 2, 1 == at, at != 1, at is None, find(items, 9) == 1)
    print(find(items, 6) == find(items, 6), f"{at} {find(items, 9)} {at:03d} {at!s}")
    box = Box()
    print(box.size, box.ratio, box.name_of is None)
    box.put(4)
    box.grow()
    print(box.size, box.ratio)
    three = Box(3)
    named = Box(name="x")
    print(three.size, named.size, named.name_of)
    count: int | None = 3
    count = None
    count = 9
    count += 1
    print(count)
    big: double | None = 2
    print(big, scale(1.5), scale(None), scale(3, by=3))
    for value in halves(1):
        print(value)
    zero: int | None = 0
    print("yes" if zero else "no", "yes" if count else "no", "yes" if pick(False) else "no")
    while count:
        count = None
    print(pick(True), pick(False))
    text: str | None = "a"
    text = None
    print(text is None)
    call: Callable[[int | None], int | None] = lambda v: v
    print(call(5), call(None))
    print(str(at) + "!", str(find(items, 9)), abs(at), max(at, 4), float(at), int(at), items[:at][0])
    items[at] = 60
    print(items[1], len([x for x in range(at)]))
    print("done")
'''

_NULLABLE_NUMBER_OUTPUT = '''1 None
2 6 2 -1 true true 1
true false true false false false
true 1 None 001 1
None None true
5 2.0
3 None x
10
2.0 3.0 0.0 9.0
1
None
no yes no
7 None
true
5 None
1! None 1 4 1.0 1 5
60 1
done
'''

_LIST_FIELD = '''class Host:
    names: list[str]
    def keep(self, given: list[str]) -> None:
        self.names = given
    def own(self) -> None:
        grown = ["a"]
        grown.append("b")
        self.names = grown
    def comp(self) -> None:
        self.names = [f"{i}" for i in range(3)]

def main(args: list[str]) -> None:
    host = Host()
    host.keep(["q"])
    print(len(host.names))
    host.own()
    print(len(host.names))
    host.comp()
    print(len(host.names))
'''

_REJECTED = (
    ("def f(x: str) -> bool:\n    return 1 in x\n", "in on a str needs a str"),
    ("def f(x: int) -> bool:\n    return 1 in x\n", "in needs a str, a list"),
    (
        "def f(x: list[int]) -> None:\n    for i in enumerate(x):\n        pass\n",
        "enumerate() needs two names",
    ),
    (
        "def f(x: list[int]) -> None:\n    a = (i for i in x)\n",
        "a generator expression is only supported in",
    ),
    (
        "def f(x: list[int]) -> None:\n    a = [i for i in x]\n    print(i)\n",
        "unknown local 'i'",
    ),
    ("def f() -> None:\n    n += 1\n", "unknown local 'n'"),
    ("A: int = 1\ndef f() -> None:\n    A += 1\n", "cannot reassign constant"),
    (
        "def f() -> None:\n    n = 1\n    n += 1\n    g = lambda: n\n",
        "captured local 'n' is reassigned",
    ),
    ("def f() -> int:\n    return None\n", "write int | None"),
    ("def f(x: int = None) -> None:\n    pass\n", "None default"),
)

_JSON = '''import json
from dataclasses import asdict, dataclass


@dataclass
class Letter:
    title: str


def copy(letter: Letter) -> Letter:
    return Letter(**json.loads(json.dumps(asdict(letter))))
'''


class PythonIdiomTests(unittest.TestCase):
    def _run(self, source: str) -> str:
        """Compile against the real Android index, and run the program."""
        tools = _find_jvm_tools()
        if tools is None:
            self.skipTest("jasmin or JDK not available")
        jasmin, _javac, java = tools
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "app"
            create_template(self, "blank", root)
            for old in (root / "src").rglob("*.py"):
                old.unlink()
            _ = (root / "src" / "Main.py").write_text(source, encoding="utf-8")
            output = io.StringIO()
            with redirect_stdout(output), redirect_stderr(output):
                status = compile_project(root)
            self.assertEqual(status, 0, output.getvalue())
            classes = root / "classes"
            files = map(str, (root / ".py2apk" / "j").rglob("*.j"))
            _ = subprocess.run(  # noqa: S603
                [java, "-jar", str(jasmin), "-d", str(classes), *files],
                check=True,
                capture_output=True,
            )
            ran = subprocess.run(  # noqa: S603
                [java, "-Xverify:all", "-cp", str(classes), "Main"],
                check=False,
                capture_output=True,
                text=True,
            )
        self.assertEqual(ran.returncode, 0, ran.stderr)
        return ran.stdout

    def test_assignment_loop_comprehension_and_membership(self) -> None:
        self.assertEqual(self._run(_STATEMENTS), _STATEMENTS_OUTPUT)

    def test_optional_types_and_list_of_a_generator(self) -> None:
        self.assertEqual(self._run(_OPTIONAL_AND_LIST), _OPTIONAL_AND_LIST_OUTPUT)

    def test_an_optional_number_is_a_java_box(self) -> None:
        self.assertEqual(self._run(_NULLABLE_NUMBER), _NULLABLE_NUMBER_OUTPUT)

    def test_a_list_field_takes_a_grown_list(self) -> None:
        self.assertEqual(self._run(_LIST_FIELD), "1\n2\n3\n")

    def test_the_rest_has_a_clear_error(self) -> None:
        for source, message in _REJECTED:
            with (
                self.subTest(source=source),
                self.assertRaises(JasminCompilerError) as raised,
            ):
                _ = _compiled_with_stdlib(source)
            self.assertIn(message, str(raised.exception))

    def test_a_dataclass_goes_to_json_and_back(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "app"
            create_template(self, "blank", root)
            _ = (root / "src" / "Main.py").write_text(_JSON, encoding="utf-8")
            output = io.StringIO()
            with redirect_stdout(output), redirect_stderr(output):
                self.assertEqual(compile_project(root), 0, output.getvalue())
            text = (root / ".py2apk" / "j" / "Main.j").read_text(encoding="utf-8")
        self.assertIn("org/json/JSONObject/put", text)
        self.assertIn("/from_json(Ljava/lang/String;)", text)


if __name__ == "__main__":
    unittest.main()
