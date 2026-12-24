from __future__ import annotations

import re
import shutil
import subprocess
import tempfile
import unittest
from pathlib import Path

from _compile_helpers import (
    _assert_region_default,
    _compiled_class,
    _compiled_generator,
    _compiled_named,
    _compiled_outputs,
    _compiled_with_stdlib,
)
from test_print_call_and_bytes_text import _find_jvm_tools

from Py2APK.cli_build import _jar_directories, _single_jar
from Py2APK.cli_compile import _imported_modules
from Py2APK.cli_setup import cache_root
from Py2APK.compiler_j import JasminCompilerError
from Py2APK.module_resolve import resolve_module


def _assert_iterator_alias(test: unittest.TestCase) -> None:
    host, counted = _compiled_generator(
        "Counted",
        "\n".join(
            (
                "from collections.abc import Iterator",
                "",
                "class Counted:",
                "    def values(self) -> Iterator[int]:",
                "        yield 1",
                "        yield 2",
                "",
            )
        ),
    )
    test.assertIn("new Counted$gen$1", host)
    test.assertIn(".implements java/util/Iterator", counted)
    test.assertIn(
        "invokestatic java/lang/Integer/valueOf(I)Ljava/lang/Integer;", counted
    )
    passed = _compiled_class(
        "\n".join(
            (
                "from collections.abc import Iterator",
                "",
                "class Host:",
                "    def take(self, source: Iterator) -> Iterator[int]:",
                "        return source",
                "",
            )
        )
    )
    test.assertIn("Ljava/util/Iterator;", passed)
    test.assertNotIn("$gen$", passed)
    coded = _compiled_class(
        "\n".join(
            (
                "class Host:",
                "    def code(self, text: str) -> str:",
                "        return chr(ord(text[0]))",
                "",
            )
        )
    )
    test.assertEqual(coded.count("invokevirtual java/lang/String/charAt(I)C"), 1)
    test.assertIn("invokestatic py2apk/chr(I)Ljava/lang/String;", coded)
    with tempfile.TemporaryDirectory() as temporary_directory:
        source = Path(temporary_directory) / "mod.py"
        _ = source.write_text("from collections.abc import Iterator\n")
        test.assertNotIn("collections.abc", _imported_modules(source))


def _assert_yield_iterator(test: unittest.TestCase) -> None:
    host, fibonacci = _compiled_generator(
        "Fib",
        "\n".join(
            (
                "class Fib:",
                "    def fibonacci(self) -> int:",
                "        a = 1",
                "        b = 1",
                "        yield a",
                "        yield b",
                "        while True:",
                "            a, b = b, a + b",
                "            yield b",
                "",
            )
        ),
    )
    test.assertIn("new Fib$gen$1", host)
    test.assertIn("areturn", host)
    test.assertIn(".implements java/util/Iterator", fibonacci)
    test.assertIn(".method public hasNext()Z", fibonacci)
    test.assertIn(".method public next()Ljava/lang/Object;", fibonacci)
    test.assertIn(
        "invokestatic java/lang/Integer/valueOf(I)Ljava/lang/Integer;", fibonacci
    )
    test.assertIn("iadd", fibonacci)
    caller, lines = _compiled_generator(
        "Lines",
        "\n".join(
            (
                "class Lines:",
                "    def words(self) -> str:",
                '        yield "a"',
                '        yield "b"',
                "",
                "    def run(self) -> None:",
                "        it = self.words()",
                "        text = it.next()",
                "",
            )
        ),
    )
    test.assertIn(".implements java/util/Iterator", lines)
    test.assertIn(".method public hasNext()Z", lines)
    test.assertIn(".method public next()Ljava/lang/Object;", lines)
    test.assertNotIn("valueOf", lines)
    test.assertIn("invokevirtual Lines$gen$1/next()Ljava/lang/Object;", caller)
    test.assertIn("checkcast java/lang/String", caller)
    _caller, finite = _compiled_generator(
        "Once",
        "\n".join(
            (
                "class Once:",
                "    def one(self) -> int:",
                "        yield 1",
                "        return",
                "",
            )
        ),
    )
    test.assertIn("iconst_m1", finite)
    test.assertIn("new java/util/NoSuchElementException", finite)
    with test.assertRaises(JasminCompilerError) as raised:
        _ = _compiled_class(
            "\n".join(
                (
                    "class BadYield:",
                    "    def words(self) -> str:",
                    "        yield 1",
                    "",
                )
            )
        )
    test.assertIn("does not match", str(raised.exception))


def _assert_context_managers(test: unittest.TestCase) -> None:
    managed = _compiled_with_stdlib(
        "\n".join(
            (
                "from contextlib import contextmanager, nullcontext",
                "",
                "@contextmanager",
                "def resource() -> int:",
                "    try:",
                "        yield 1",
                "    finally:",
                "        pass",
                "",
                "def show() -> int:",
                "    with resource() as value:",
                "        return value",
                "",
                "def empty() -> None:",
                "    with nullcontext():",
                "        pass",
                "",
            )
        )
    )
    test.assertIn("invokevirtual Host$cm$1/__enter__()I", managed)
    test.assertIn(
        "invokevirtual Host$cm$1/__exit__(Ljava/lang/Throwable;Ljava/lang/Throwable;Ljava/lang/Throwable;)Z",
        managed,
    )
    test.assertIn("aconst_null", managed)
    test.assertIn(
        "invokespecial contextlib/nullcontext/<init>(Ljava/lang/Object;)V", managed
    )
    helpers = _compiled_named(Path("Py2APK/stdlib/contextlib.py"))
    test.assertIn("invokeinterface java/lang/AutoCloseable/close()V 1", helpers)
    test.assertIn("getfield contextlib/nullcontext/value Ljava/lang/Object;", helpers)
    suppressed = _compiled_with_stdlib(
        "\n".join(
            (
                "from contextlib import suppress",
                "from java.lang import Exception",
                "from py2apk import Error",
                "",
                "class Host:",
                "    def run(self) -> None:",
                "        with suppress(Error, Exception):",
                "            raise Error()",
                "",
                "    def miss(self) -> None:",
                "        with suppress(Error):",
                "            raise Error()",
                "",
            )
        )
    )
    test.assertIn(".catch py2apk/Error", suppressed)
    test.assertIn(".catch java/lang/Exception", suppressed)
    test.assertIn("pop", suppressed)
    test.assertIn("athrow", suppressed)
    test.assertNotIn(".catch java/lang/Throwable", suppressed)
    born = _compiled_with_stdlib(
        "\n".join(
            (
                "from contextlib import suppress",
                "from py2apk import Error",
                "",
                "class Host:",
                "    def use(self, value: Host) -> None:",
                "        pass",
                "",
                "    def run(self) -> None:",
                "        with suppress(Error):",
                "            kept = self",
                "        self.use(kept)",
                "",
            )
        )
    )
    _assert_region_default(
        test,
        born.split(".method public run", 1)[1],
        "L_suppress_",
        "L_suppressafter_",
    )
    with test.assertRaises(JasminCompilerError):
        _compiled_with_stdlib(
            "\n".join(
                (
                    "from contextlib import contextmanager",
                    "",
                    "@contextmanager",
                    "@contextmanager",
                    "def resource() -> int:",
                    "    yield 1",
                    "",
                )
            )
        )
    with test.assertRaises(JasminCompilerError):
        _compiled_with_stdlib(
            "\n".join(
                (
                    "from contextlib import contextmanager",
                    "",
                    "@contextmanager()",
                    "def resource() -> int:",
                    "    yield 1",
                    "",
                )
            )
        )
    with test.assertRaises(JasminCompilerError):
        _compiled_with_stdlib(
            "\n".join(
                (
                    "from contextlib import contextmanager",
                    "",
                    "@contextmanager",
                    "def resource() -> int:",
                    "    yield 1",
                    "    yield 2",
                    "",
                )
            )
        )
    found = resolve_module("contextlib", Path())
    test.assertIsNotNone(found)
    assert found is not None
    test.assertEqual(found.name, "contextlib.py")
    test.assertIn("stdlib", found.parts)


def _assert_generator_bytecode_invariants(
    test: unittest.TestCase, jasmin: str
) -> None:
    fields: dict[str, str] = {}
    for match in re.finditer(
        r'^\.field\s+private\s+"([^"]+)"\s+(\S+)$', jasmin, re.MULTILINE
    ):
        name, descriptor = match.group(1), match.group(2)
        test.assertNotIn(name, fields, f"duplicate field {name!r}")
        fields[name] = descriptor
    method_body = jasmin.split(".method public next()Ljava/lang/Object;", 1)[1].split(
        ".end method", 1
    )[0]
    lines = [line.strip() for line in method_body.splitlines() if line.strip()]
    for line in lines:
        for opcode in ("getfield", "putfield"):
            if line.startswith(f"{opcode} "):
                parts = line.split()
                field_name = parts[1].rsplit("/", 1)[-1]
                descriptor = parts[2]
                test.assertIn(field_name, fields, f"undeclared field {field_name!r}")
                test.assertEqual(
                    fields[field_name],
                    descriptor,
                    f"descriptor mismatch for {field_name!r}",
                )
    switch_idx = lines.index("lookupswitch")
    before_switch = lines[:switch_idx]
    after_switch = lines[switch_idx + 1 :]
    state_get_idx = next(
        idx
        for idx, line in enumerate(before_switch)
        if line.startswith("getfield ") and line.endswith("/$state I")
    )
    test.assertEqual(before_switch[state_get_idx + 1], "aload_0")
    test.assertEqual(before_switch[state_get_idx + 2], "iconst_m1")
    test.assertTrue(
        before_switch[state_get_idx + 3].startswith("putfield ")
        and before_switch[state_get_idx + 3].endswith("/$state I")
    )
    catch_indices = [
        idx for idx, line in enumerate(lines) if line.startswith(".catch ")
    ]
    for idx, line in enumerate(before_switch):
        if line.startswith("getfield ") and not line.endswith("/$state I"):
            for catch_idx in catch_indices:
                test.assertLess(idx, catch_idx)
    for idx, line in enumerate(after_switch):
        if line.startswith("L_gen_") and line.endswith(":"):
            following = after_switch[idx + 1 : idx + 4]
            for instr in following:
                test.assertFalse(
                    instr.startswith("getfield ")
                    and not instr.endswith("/$inject Ljava/lang/Throwable;"),
                    f"unexpected reload at resume label {line}: {instr}",
                )


class AliasLoweringTests(unittest.TestCase):
    def test_lowers_yield_to_iterator(self) -> None:
        _assert_yield_iterator(self)

    def test_iterator_annotation_is_java_util_iterator(self) -> None:
        _assert_iterator_alias(self)

    def test_lowers_contextmanager_closing_and_suppress(self) -> None:
        _assert_context_managers(self)


class GeneratorTryExceptTests(unittest.TestCase):
    def test_generator_try_except_slots_and_bytecode_invariants(self) -> None:
        source = """\
from collections.abc import Iterator

class Host:
    def multi(self, e: int) -> Iterator[int]:
        try:
            yield e
            raise ValueError("v")
        except ValueError as e:
            yield 1
        except KeyError as e:
            yield 2
        try:
            raise ValueError("anon")
        except ValueError:
            pass
        yield 3
"""
        _host, gen = _compiled_generator("Host", source)
        _assert_generator_bytecode_invariants(self, gen)
        self.assertIn('.field private "e" I', gen)
        self.assertRegex(
            gen, r'\.field private "e\$\d+" Ljava/lang/IllegalArgumentException;'
        )
        self.assertRegex(
            gen, r'\.field private "e\$\d+" Lpy2apk/KeyError;'
        )
        self.assertRegex(
            gen,
            r'\.field private "py2apk_for_exc_\d+" Ljava/lang/IllegalArgumentException;',
        )

    def test_rejects_yield_in_finally_everywhere(self) -> None:
        cases = (
            (
                "sync_direct",
                "from collections.abc import Iterator\n"
                "def g() -> Iterator[int]:\n"
                "    try:\n"
                "        pass\n"
                "    finally:\n"
                "        yield 1\n",
            ),
            (
                "sync_nested_if",
                "from collections.abc import Iterator\n"
                "def g(flag: bool) -> Iterator[int]:\n"
                "    try:\n"
                "        pass\n"
                "    finally:\n"
                "        if flag:\n"
                "            yield 1\n",
            ),
            (
                "sync_nested_for",
                "from collections.abc import Iterator\n"
                "def g() -> Iterator[int]:\n"
                "    try:\n"
                "        pass\n"
                "    finally:\n"
                "        for i in range(2):\n"
                "            yield i\n",
            ),
            (
                "sync_nested_while",
                "from collections.abc import Iterator\n"
                "def g() -> Iterator[int]:\n"
                "    try:\n"
                "        pass\n"
                "    finally:\n"
                "        while False:\n"
                "            yield 1\n",
            ),
            (
                "sync_nested_with",
                "from collections.abc import Iterator\n"
                "from contextlib import nullcontext\n"
                "def g() -> Iterator[int]:\n"
                "    try:\n"
                "        pass\n"
                "    finally:\n"
                "        with nullcontext():\n"
                "            yield 1\n",
            ),
            (
                "sync_nested_try",
                "from collections.abc import Iterator\n"
                "def g() -> Iterator[int]:\n"
                "    try:\n"
                "        pass\n"
                "    finally:\n"
                "        try:\n"
                "            yield 1\n"
                "        except ValueError:\n"
                "            pass\n",
            ),
            (
                "async_direct",
                "from collections.abc import AsyncIterator\n"
                "async def g() -> AsyncIterator[int]:\n"
                "    try:\n"
                "        pass\n"
                "    finally:\n"
                "        yield 1\n",
            ),
            (
                "cm_only_yield_in_finally",
                "from collections.abc import Iterator\n"
                "from contextlib import contextmanager\n"
                "@contextmanager\n"
                "def g() -> Iterator[int]:\n"
                "    try:\n"
                "        pass\n"
                "    finally:\n"
                "        yield 1\n",
            ),
            (
                "cm_two_yields_try_and_finally",
                "from collections.abc import Iterator\n"
                "from contextlib import contextmanager\n"
                "@contextmanager\n"
                "def g() -> Iterator[int]:\n"
                "    try:\n"
                "        yield 1\n"
                "    finally:\n"
                "        yield 2\n",
            ),
        )
        for label, source in cases:
            with (
                self.subTest(case=label),
                self.assertRaises(JasminCompilerError) as raised,
            ):
                _ = _compiled_with_stdlib(source)
            self.assertIn("yield in finally is not supported", str(raised.exception))
        valid_cm = _compiled_with_stdlib(
            "from collections.abc import Iterator\n"
            "from contextlib import contextmanager\n"
            "@contextmanager\n"
            "def g() -> Iterator[int]:\n"
            "    try:\n"
            "        yield 1\n"
            "    finally:\n"
            "        print('clean')\n"
        )
        self.assertIn("$cm$1", valid_cm)

    def test_generator_and_contextmanager_state_isolation(self) -> None:
        accept_cases = (
            (
                "normal_then_gen",
                "from collections.abc import Iterator\n"
                "def mutator() -> int:\n"
                "    x = 1\n"
                "    x = 2\n"
                "    return x\n"
                "def gen() -> Iterator[int]:\n"
                "    x = 10\n"
                "    f = lambda: x\n"
                "    yield f()\n",
            ),
            (
                "gen_then_normal",
                "from collections.abc import Iterator\n"
                "def gen() -> Iterator[int]:\n"
                "    x = 1\n"
                "    x = 2\n"
                "    yield x\n"
                "def reader() -> int:\n"
                "    x = 10\n"
                "    f = lambda: x\n"
                "    return f()\n",
            ),
            (
                "normal_then_cm",
                "from collections.abc import Iterator\n"
                "from contextlib import contextmanager\n"
                "def mutator() -> int:\n"
                "    x = 1\n"
                "    x = 2\n"
                "    return x\n"
                "@contextmanager\n"
                "def cm() -> Iterator[int]:\n"
                "    x = 10\n"
                "    f = lambda: x\n"
                "    yield f()\n",
            ),
            (
                "cm_then_normal",
                "from collections.abc import Iterator\n"
                "from contextlib import contextmanager\n"
                "@contextmanager\n"
                "def cm() -> Iterator[int]:\n"
                "    x = 1\n"
                "    x = 2\n"
                "    yield x\n"
                "def reader() -> int:\n"
                "    x = 10\n"
                "    f = lambda: x\n"
                "    return f()\n",
            ),
        )
        for label, source in accept_cases:
            with self.subTest(accept=label):
                _ = _compiled_with_stdlib(source)

        reject_cases = (
            (
                "clean_then_bad_gen",
                "from collections.abc import Iterator\n"
                "def clean() -> int:\n"
                "    x = 1\n"
                "    return x\n"
                "def gen() -> Iterator[int]:\n"
                "    x = 1\n"
                "    f = lambda: x\n"
                "    x = 2\n"
                "    yield f()\n",
            ),
            (
                "clean_then_bad_cm",
                "from collections.abc import Iterator\n"
                "from contextlib import contextmanager\n"
                "def clean() -> int:\n"
                "    x = 1\n"
                "    return x\n"
                "@contextmanager\n"
                "def cm() -> Iterator[int]:\n"
                "    x = 1\n"
                "    f = lambda: x\n"
                "    x = 2\n"
                "    yield f()\n",
            ),
        )
        from Py2APK.compiler_j.passes import processor_off

        for label, source in reject_cases:
            with (
                self.subTest(reject=label),
                processor_off("closures_nested"),
                self.assertRaises(JasminCompilerError) as raised,
            ):
                _ = _compiled_with_stdlib(source)
            self.assertIn("effectively final", str(raised.exception))

    def test_runtime_exhaustion_hasnext_and_direct_next(self) -> None:
        tools = _find_jvm_tools()
        if tools is None:
            self.skipTest("jasmin or JDK not available")
        jasmin, _javac, java = tools
        source = """\
from collections.abc import Iterator
from java.util import NoSuchElementException

def boom() -> Iterator[int]:
    yield 1
    raise ValueError("fail")

def main(args: list[str]) -> None:
    it = boom()
    print(1 if it.hasNext() else 0)
    print(it.next())
    try:
        it.next()
    except ValueError:
        print("caught_val")
    print(1 if it.hasNext() else 0)
    try:
        it.next()
    except NoSuchElementException:
        print("caught_nse")
"""
        outputs = _compiled_outputs(source, "Main")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            j_dir = root / "j"
            classes = root / "classes"
            j_dir.mkdir()
            for name, text in outputs.items():
                _ = (j_dir / name).write_text(text, encoding="utf-8")
            from Py2APK.stdlib_cache import ensure_stdlib_jasmin

            stdlib_j = ensure_stdlib_jasmin()
            j_files = [str(p) for p in sorted(j_dir.glob("*.j"))] + [
                str(stdlib_j / "GeneratorExit.j"),
                str(stdlib_j / "GeneratorClosed.j"),
            ]
            _ = subprocess.run(  # noqa: S603
                [java, "-jar", str(jasmin), "-d", str(classes), *j_files],
                check=True,
                capture_output=True,
            )
            ran = subprocess.run(  # noqa: S603
                [java, "-Xverify:all", "-cp", str(classes), "Main"],
                check=True,
                capture_output=True,
                text=True,
            )
        self.assertEqual(
            ran.stdout.splitlines(),
            ["1", "1", "caught_val", "0", "caught_nse"],
        )

    def test_optional_d8_accepts_generator_try_except_classes(self) -> None:
        if shutil.which("java") is None:
            self.skipTest("java is not installed")
        tools = _find_jvm_tools()
        if tools is None:
            self.skipTest("jasmin or JDK not available")
        jasmin, _javac, java = tools
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            directories = [
                path
                for path in (*_jar_directories(root), cache_root() / "toolchain")
                if path.is_dir()
            ]
            r8_jar = next(
                (
                    jar
                    for path in directories
                    if (jar := _single_jar(path, "r8-*.jar")) is not None
                ),
                None,
            )
            if r8_jar is None:
                self.skipTest("R8/D8 JAR is not cached")
            source = """\
from collections.abc import Iterator

def gen(e: int) -> Iterator[int]:
    for i in range(2):
        try:
            yield e + i
            raise ValueError("v")
        except ValueError as e:
            yield 9
        finally:
            print(i)
"""
            outputs = _compiled_outputs(source, "Host")
            j_dir = root / "j"
            classes = root / "classes"
            dex_dir = root / "dex"
            j_dir.mkdir()
            dex_dir.mkdir()
            for name, text in outputs.items():
                _ = (j_dir / name).write_text(text, encoding="utf-8")
            j_files = [str(p) for p in sorted(j_dir.glob("*.j"))]
            _ = subprocess.run(  # noqa: S603
                [java, "-jar", str(jasmin), "-d", str(classes), *j_files],
                check=True,
                capture_output=True,
            )
            class_files = [str(p) for p in sorted(classes.rglob("*.class"))]
            ran = subprocess.run(  # noqa: S603
                [
                    java,
                    "-cp",
                    str(r8_jar),
                    "com.android.tools.r8.D8",
                    "--output",
                    str(dex_dir),
                    *class_files,
                ],
                check=False,
                capture_output=True,
                text=True,
            )
            self.assertEqual(ran.returncode, 0, ran.stderr)
