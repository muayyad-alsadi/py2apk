"""Each way out of try and with runs the cleanup code, as in CPython."""

from __future__ import annotations

import unittest

import test_python_idioms

# The expected text is the output of CPython for the same program.
_EXITS = '''from collections.abc import Iterator
from contextlib import contextmanager, suppress

from java.lang import Throwable
from py2apk import Error


class Gate:
    name: str

    def __init__(self, name: str) -> None:
        self.name = name

    def __enter__(self) -> str:
        print("enter " + self.name)
        return self.name

    def __exit__(self, kind: Throwable, value: Throwable, trace: Throwable) -> bool:
        print("exit " + self.name)
        return False


def fail(text: str) -> int:
    print("fail " + text)
    raise Error()


def returned(n: int) -> int:
    try:
        if n > 1:
            return n
        print("end")
    finally:
        print("finally")
    return 0


def value_first() -> int:
    n = 1
    try:
        return n
    finally:
        n = 2
        print(n)


def overridden() -> int:
    try:
        return 1
    finally:
        return 2


def swallowed() -> int:
    try:
        return fail("a")
    finally:
        return 3


def from_handler() -> str:
    try:
        _ = fail("b")
    except Error:
        return "caught"
    finally:
        print("finally")
    return "no"


def from_else() -> str:
    try:
        print("body")
    except Error:
        return "caught"
    else:
        return "else"
    finally:
        print("finally")
    return "no"


def handler_raises() -> None:
    try:
        _ = fail("c")
    except Error:
        _ = fail("d")
    finally:
        print("finally")


def bare_raises() -> None:
    try:
        _ = fail("e")
    except:
        raise
    finally:
        print("finally")


def else_raises() -> None:
    try:
        print("body")
    except Error:
        print("wrong")
    else:
        _ = fail("f")
    finally:
        print("finally")


def nested() -> str:
    try:
        try:
            return "inner"
        finally:
            print("one")
    finally:
        print("two")


def inner_first() -> None:
    try:
        try:
            _ = fail("g")
        except Error:
            print("inner")
    except Error:
        print("outer")


def cleanup_raises() -> str:
    try:
        try:
            return "no"
        finally:
            _ = fail("h")
    except Error:
        return "outer"


def own_handler() -> str:
    try:
        try:
            return "no"
        except Error:
            print("wrong")
        finally:
            _ = fail("i")
    except Error:
        return "outer"
    return "end"


def loops() -> None:
    for i in [1, 2, 3, 4]:
        try:
            if i == 2:
                continue
            if i == 3:
                break
            print(i)
        finally:
            print("finally")
    else:
        print("wrong")
    n = 0
    while n < 3:
        n += 1
        try:
            for j in [1, 2]:
                if j == 2:
                    break
                print(j)
        finally:
            print("outer")
            if n == 2:
                break
    print(n)


def in_loop() -> int:
    for i in [1, 2]:
        try:
            for j in [5, 6]:
                return i + j
        finally:
            break
    return 9


def with_return() -> str:
    with Gate("a") as name, Gate("b"):
        return name
    return "no"


def with_break() -> None:
    for i in [1, 2]:
        with Gate("c"):
            if i == 1:
                continue
            break


def with_suppress() -> str:
    try:
        with suppress(Error):
            return "kept"
    finally:
        print("finally")
    return "no"


def suppress_gap() -> str:
    try:
        with suppress(Error):
            try:
                return "no"
            finally:
                _ = fail("j")
        return "suppressed"
    finally:
        print("finally")


def items(stop: bool) -> Iterator[int]:
    try:
        yield 1
        if stop:
            return
        yield 2
    finally:
        print("closed")


@contextmanager
def opened() -> Iterator[int]:
    print("open")
    try:
        yield 7
    finally:
        print("close")


def with_generator() -> int:
    with opened() as n:
        return n
    return 0


def nothing(n: int) -> None:
    try:
        if n > 0:
            return
        print("past")
    finally:
        print("finally")


def wide(x: float) -> float:
    try:
        return x * 2
    finally:
        print("finally")


def final_try() -> str:
    try:
        return "value"
    finally:
        try:
            _ = fail("k")
        except Error:
            print("handled")


def show(n: int) -> None:
    try:
        if n == 0:
            handler_raises()
        elif n == 1:
            bare_raises()
        else:
            else_raises()
    except Error:
        print("reached")


def main(args: list[str]) -> None:
    print(returned(2))
    print(returned(0))
    print(value_first())
    print(overridden())
    print(swallowed())
    print(from_handler())
    print(from_else())
    for n in [0, 1, 2]:
        show(n)
    print(nested())
    inner_first()
    print(cleanup_raises())
    print(own_handler())
    loops()
    print(in_loop())
    print(with_return())
    with_break()
    print(with_suppress())
    print(suppress_gap())
    for item in items(True):
        print(item)
    for item in items(False):
        print(item)
    print(with_generator())
    nothing(1)
    nothing(0)
    print(wide(1.5))
    print(final_try())
'''

_EXITS_OUTPUT = '''finally
2
end
finally
0
2
1
2
fail a
3
fail b
finally
caught
body
finally
else
fail c
fail d
finally
reached
fail e
finally
reached
body
fail f
finally
reached
one
two
inner
fail g
inner
fail h
outer
fail i
outer
1
finally
finally
finally
1
outer
1
outer
2
9
enter a
enter b
exit b
exit a
a
enter c
exit c
enter c
exit c
finally
kept
fail j
finally
suppressed
1
closed
1
2
closed
open
close
7
finally
past
finally
finally
3.0
fail k
handled
value
'''

_ASYNC = '''async def one(n: int) -> int:
    return n


async def work(n: int) -> int:
    for i in [1, 2, 3]:
        try:
            if await one(i) == n:
                return i * 10
        finally:
            print("finally")
    return 0


async def none() -> None:
    try:
        return
    finally:
        print("closed")


def main(args: list[str]) -> None:
    print(work(2).get())
    none().get()
'''

_SYNC_PROTOCOLS = '''class NoneGate:
    name: str

    def __init__(self, name: str) -> None:
        self.name = name

    def __enter__(self) -> str:
        print("enter", self.name)
        return self.name

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: object,
    ) -> None:
        print("none", self.name, "none" if exc_type is None else "error")


class BoolGate:
    name: str
    stop: bool

    def __init__(self, name: str, stop: bool) -> None:
        self.name = name
        self.stop = stop

    def __enter__(self) -> str:
        print("enter", self.name)
        return self.name

    def __exit__(
        self,
        exc_type: BaseException | None,
        exc_value: BaseException | None,
        traceback: object,
    ) -> bool:
        print("bool", self.name, "none" if exc_type is None else "error")
        return self.stop


class OptionalGate:
    name: str
    choice: int

    def __init__(self, name: str, choice: int) -> None:
        self.name = name
        self.choice = choice

    def __enter__(self) -> str:
        print("enter", self.name)
        return self.name

    def __exit__(
        self,
        exc_type: BaseException | None,
        exc_value: BaseException | None,
        traceback: object,
    ) -> bool | None:
        print("opt", self.name, "none" if exc_type is None else "error")
        if self.choice == 0:
            return None
        if self.choice == 1:
            return False
        return True


class ObjectGate:
    name: str
    flag: bool

    def __init__(self, name: str, flag: bool) -> None:
        self.name = name
        self.flag = flag

    def __enter__(self) -> str:
        print("enter", self.name)
        return self.name

    def __exit__(
        self,
        exc_type: BaseException | None,
        exc_value: BaseException | None,
        traceback: object,
    ) -> object:
        print("obj", self.name, "none" if exc_type is None else "error")
        return self.flag


class ClassGate:
    name: str

    def __init__(self, name: str) -> None:
        self.name = name

    def __enter__(self) -> str:
        print("enter", self.name)
        return self.name

    def __exit__(
        self,
        exc_type: type[BaseException] | None,
        exc_value: BaseException | None,
        traceback: object,
    ) -> bool:
        print("class", self.name, "none" if exc_type is None else "error")
        return False


def main(args: list[str]) -> None:
    with NoneGate("n"):
        print("body n")
    try:
        with NoneGate("ne"):
            print("body ne")
            raise ValueError("x")
    except ValueError:
        print("caught ne")
    with BoolGate("b", False):
        print("body b")
    try:
        with BoolGate("be", False):
            raise ValueError("x")
    except ValueError:
        print("caught be")
    with BoolGate("bs", True):
        raise ValueError("x")
    print("after bs")
    with OptionalGate("on", 0):
        print("body on")
    try:
        with OptionalGate("of", 1):
            raise ValueError("x")
    except ValueError:
        print("caught of")
    with OptionalGate("ot", 2):
        raise ValueError("x")
    print("after ot")
    try:
        with ObjectGate("xf", False):
            raise ValueError("x")
    except ValueError:
        print("caught xf")
    with ObjectGate("xt", True):
        raise ValueError("x")
    print("after xt")
    with ClassGate("cn"):
        print("body cn")
    try:
        with ClassGate("cf"):
            raise ValueError("x")
    except ValueError:
        print("caught cf")
'''

_SYNC_PROTOCOLS_OUTPUT = '''enter n
body n
none n none
enter ne
body ne
none ne error
caught ne
enter b
body b
bool b none
enter be
bool be error
caught be
enter bs
bool bs error
after bs
enter on
body on
opt on none
enter of
opt of error
caught of
enter ot
opt ot error
after ot
enter xf
obj xf error
caught xf
enter xt
obj xt error
after xt
enter cn
body cn
class cn none
enter cf
class cf error
caught cf
'''


class TryExitTests(unittest.TestCase):
    def _check(self, source: str, expected: str) -> None:
        ran = test_python_idioms.PythonIdiomTests()._run(source)
        self.assertEqual(ran, expected)

    def test_each_exit_runs_the_cleanup_one_time(self) -> None:
        self._check(_EXITS, _EXITS_OUTPUT)

    def test_an_async_return_runs_the_cleanup(self) -> None:
        self._check(_ASYNC, "finally\nfinally\n20\nclosed\n")

    def test_sync_exit_parameters_and_return_kinds(self) -> None:
        self._check(_SYNC_PROTOCOLS, _SYNC_PROTOCOLS_OUTPUT)

    def test_async_and_contextmanager_loop_carried_locals(self) -> None:
        source = (
            "import asyncio\n"
            "from contextlib import contextmanager\n"
            "from collections.abc import Iterator\n\n"
            "@contextmanager\n"
            "def cm_loop() -> Iterator[int]:\n"
            "    acc = 0\n"
            "    for i in range(3):\n"
            "        if i == 0:\n"
            "            v = 10\n"
            "        acc += v\n"
            "    yield acc\n\n"
            "async def async_loop() -> int:\n"
            "    acc = 0\n"
            "    for i in range(3):\n"
            "        try:\n"
            "            if i == 1:\n"
            "                raise ValueError('x')\n"
            "            v = i + 5\n"
            "        except ValueError:\n"
            "            acc += v\n"
            "        else:\n"
            "            acc += v\n"
            "    return acc\n\n"
            "def main(args: list[str]) -> None:\n"
            "    with cm_loop() as x:\n"
            "        print(x)\n"
            "    print(asyncio.run(async_loop()))\n"
        )
        self._check(source, "30\n17\n")

    def test_maybe_unassigned_compile_warning(self) -> None:
        import tempfile
        import warnings
        from pathlib import Path

        from _compile_helpers import _alias_catalog

        from Py2APK.compiler_j import compile_py2j
        from Py2APK.jar_index import JarCatalog

        warn_src = (
            "def f(flag: bool) -> int:\n"
            "    if flag:\n"
            "        x = 1\n"
            "    return x\n"
        )
        clean_src = (
            "def f(flag: bool) -> int:\n"
            "    if flag:\n"
            "        x = 1\n"
            "    else:\n"
            "        x = 2\n"
            "    return x\n"
        )
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            _alias_catalog(root / "jars.db")
            catalog = JarCatalog(root / "jars.db")
            try:
                p1 = root / "Warn.py"
                _ = p1.write_text(warn_src, encoding="utf-8")
                with warnings.catch_warnings(record=True) as caught:
                    warnings.simplefilter("always")
                    compile_py2j(p1, root / "Warn.j", catalog, {})
                self.assertTrue(
                    any("local 'x' may be read before assignment" in str(w.message) for w in caught)
                )

                p2 = root / "Clean.py"
                _ = p2.write_text(clean_src, encoding="utf-8")
                with warnings.catch_warnings(record=True) as caught2:
                    warnings.simplefilter("always")
                    compile_py2j(p2, root / "Clean.j", catalog, {})
                self.assertEqual(
                    [w for w in caught2 if "may be read before assignment" in str(w.message)],
                    [],
                )
            finally:
                catalog.close()


if __name__ == "__main__":
    unittest.main()
