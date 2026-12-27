from __future__ import annotations

import gzip
import io
import json
import secrets
import shutil
import sqlite3
import subprocess
import sys
import tempfile
import time
import unittest
from collections.abc import Generator, Iterable, Iterator, Mapping
from contextlib import contextmanager, redirect_stdout
from dataclasses import dataclass
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from threading import Barrier, BrokenBarrierError, Lock, Thread
from typing import ClassVar, Generic, TypeVar, cast

from Py2APK.cli_compile import compile_project
from Py2APK.compiler_j import (
    JasminCompilerError,
    compile_py2j,
    index_project_types,
)
from Py2APK.jar_index import MEMBER_SCHEMA, JarCatalog
from Py2APK.stdlib_cache import (
    _RUNTIME_DECIMAL_METHODS,
    _RUNTIME_FIELDS,
    _RUNTIME_FORMAT_METHODS,
)

T = TypeVar("T")


class FakeProgress(Generic[T]):
    descriptions: ClassVar[list[str]] = []
    initial_descriptions: ClassVar[list[str]] = []

    def __init__(
        self,
        items: Iterable[T],
        desc: str | None = None,
        unit: str | None = None,
    ) -> None:
        self.items: list[T] = list(items)
        if desc is not None:
            self.initial_descriptions.append(desc)
        _ = unit

    def __iter__(self) -> Iterator[T]:
        return iter(self.items)

    def __enter__(self) -> FakeProgress[T]:
        return self

    def __exit__(self, *args: object) -> None:
        self.close()

    def set_description(self, description: str) -> None:
        self.descriptions.append(description)

    def close(self) -> None:
        pass


def _compile_outputs(
    source_text: str,
    name: str,
    *,
    collections: bool = False,
    promise: bool = False,
    stdlib: bool = False,
) -> dict[str, str]:
    with tempfile.TemporaryDirectory() as temporary_directory:
        root = Path(temporary_directory)
        database = root / "jars.db"
        _alias_catalog(database)
        if collections:
            _collection_catalog(database)
        if promise:
            _promise_catalog(database)
        source = root / "src" / f"{name}.py"
        source.parent.mkdir(parents=True)
        _ = source.write_text(source_text)
        output = root / f"{name}.j"
        extra = list(Path("Py2APK/stdlib").rglob("*.py")) if stdlib else None
        project = index_project_types(root / "src", extra) if stdlib else {}
        catalog = JarCatalog(database)
        try:
            written = compile_py2j(source, output, catalog, project)
        finally:
            catalog.close()
        return {path.name: path.read_text() for path in written}


def _compiled_outputs(
    source_text: str, name: str = "Host", *, collections: bool = False
) -> dict[str, str]:
    return _compile_outputs(source_text, name, collections=collections)


def _compiled_named(source: Path) -> str:
    with tempfile.TemporaryDirectory() as temporary_directory:
        root = Path(temporary_directory)
        database = root / "jars.db"
        _alias_catalog(database)
        output = root / f"{source.stem}.j"
        project = index_project_types(root / "src", [source])
        catalog = JarCatalog(database)
        try:
            compile_py2j(source, output, catalog, project)
        finally:
            catalog.close()
        parts = [output.read_text()]
        parts.extend(
            path.read_text() for path in output.parent.glob("*.j") if path != output
        )
        return "\n".join(parts)


def _compiled_with_stdlib_outputs(
    source_text: str, *, name: str = "Host", promise: bool = False
) -> dict[str, str]:
    return _compile_outputs(source_text, name, promise=promise, stdlib=True)


def _compiled_host_output(source_text: str, *, promise: bool = True) -> str:
    return _compiled_with_stdlib_outputs(source_text, promise=promise)["Host.j"]


def _compiled_with_stdlib(source_text: str, *, promise: bool = False) -> str:
    return _compiled_with_stdlib_outputs(source_text, promise=promise)["Host.j"]


def _compiled_project_outputs(
    files: Mapping[str, str], *, promise: bool = True
) -> str:
    """Compile a small project and return all of its Jasmin text."""
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        source_root = root / "src"
        source_root.mkdir()
        for name, text in files.items():
            _ = (source_root / name).write_text(text, encoding="utf-8")
        _ = (root / "AndroidManifest.xml").write_text(
            "<manifest />", encoding="utf-8"
        )
        database = root / "jars.db"
        _alias_catalog(database)
        if promise:
            _promise_catalog(database)
        with redirect_stdout(io.StringIO()):
            status = compile_project(root)
        if status != 0:
            raise AssertionError("compile_project failed")
        return "\n".join(
            path.read_text(encoding="utf-8")
            for path in sorted((root / ".py2apk" / "j").rglob("*.j"))
        )


def _run_verified_class(
    java_bin: str,
    classes: Path,
    main: str,
    *,
    timeout: int = 20,
    jvm_args: tuple[str, ...] = (),
) -> subprocess.CompletedProcess[str]:
    return subprocess.run(  # noqa: S603
        [java_bin, "-Xverify:all", *jvm_args, "-cp", str(classes), main],
        check=True,
        capture_output=True,
        text=True,
        timeout=timeout,
    )


def _assert_positive_compile_cases(
    test: unittest.TestCase, cases: dict[str, str], *, promise: bool = True
) -> None:
    for label, source in cases.items():
        with test.subTest(case=label):
            text = _compiled_with_stdlib(source, promise=promise)
            test.assertIn(".method", text)


def _assert_rejected_compile_cases(
    test: unittest.TestCase,
    cases: dict[str, tuple[str, str]],
    *,
    promise: bool = True,
) -> None:
    for label, (source, expected) in cases.items():
        with test.subTest(case=label):
            with test.assertRaises(JasminCompilerError) as raised:
                _ = _compiled_with_stdlib(source, promise=promise)
            test.assertIn(expected, str(raised.exception))


def _assert_checkcast_before_unbox(test: unittest.TestCase, text: str) -> None:
    test.assertIn("checkcast java/lang/Integer", text)
    test.assertIn("invokevirtual java/lang/Integer/intValue()I", text)
    test.assertLess(
        text.index("checkcast java/lang/Integer"),
        text.index("invokevirtual java/lang/Integer/intValue()I"),
    )


def _compile_and_assemble(
    root: Path, files: dict[str, str], jasmin_jar: Path, java_bin: str
) -> Path:
    _compile_files(root, files)
    return _assemble_project(root, jasmin_jar, java_bin)


def _compile_files(
    root: Path, files: dict[str, str], *, checked_int: bool = False
) -> None:
    """Write a project with ``files`` in ``root``, and compile it."""
    source_root = root / "src"
    source_root.mkdir()
    for name, text in files.items():
        path = source_root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        _ = path.write_text(text, encoding="utf-8")
    _ = (root / "AndroidManifest.xml").write_text("<manifest />", encoding="utf-8")
    database = root / "jars.db"
    _alias_catalog(database)
    _collection_catalog(database)
    _promise_catalog(database)
    with redirect_stdout(io.StringIO()):
        status = compile_project(root, checked_int=checked_int)
    if status != 0:
        raise AssertionError("compile_project failed")


def _assemble_project(root: Path, jasmin_jar: Path, java_bin: str) -> Path:
    """Return the directory of the classes of a compiled project."""
    classes = root / "classes"
    classes.mkdir()
    files = [str(path) for path in sorted((root / ".py2apk" / "j").rglob("*.j"))]
    assembled = subprocess.run(  # noqa: S603
        [java_bin, "-jar", str(jasmin_jar), "-d", str(classes), *files],
        check=False,
        capture_output=True,
        text=True,
    )
    if assembled.returncode != 0 or assembled.stderr:
        raise AssertionError(f"jasmin failed: {assembled.stderr}")
    return classes


@dataclass(frozen=True)
class _TlsCert:
    cert_pem: Path
    key_pem: Path
    truststore: Path
    password: str
    jvm_args: tuple[str, ...]


@contextmanager
def _temp_tls_cert(
    cn: str = "localhost",
    san: str = "DNS:localhost,IP:127.0.0.1",
) -> Generator[_TlsCert]:
    """Generate a temporary self-signed certificate and PKCS12 truststore."""
    openssl_bin = shutil.which("openssl")
    keytool_bin = shutil.which("keytool")
    if openssl_bin is None or keytool_bin is None:
        raise unittest.SkipTest("openssl or keytool not available")
    password = secrets.token_hex(12)
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        cert_pem = root / "cert.pem"
        key_pem = root / "key.pem"
        truststore = root / "truststore.p12"
        subprocess.run(  # noqa: S603
            [
                openssl_bin,
                "req",
                "-x509",
                "-newkey",
                "rsa:2048",
                "-keyout",
                str(key_pem),
                "-out",
                str(cert_pem),
                "-days",
                "1",
                "-nodes",
                "-subj",
                f"/CN={cn}",
                "-addext",
                f"subjectAltName={san}",
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        subprocess.run(  # noqa: S603
            [
                keytool_bin,
                "-importcert",
                "-noprompt",
                "-trustcacerts",
                "-alias",
                "py2apk-test-ca",
                "-file",
                str(cert_pem),
                "-keystore",
                str(truststore),
                "-storetype",
                "PKCS12",
                "-storepass",
                password,
            ],
            check=True,
            capture_output=True,
            text=True,
        )
        jvm_args = (
            f"-Djavax.net.ssl.trustStore={truststore}",
            f"-Djavax.net.ssl.trustStorePassword={password}",
            "-Djavax.net.ssl.trustStoreType=PKCS12",
        )
        yield _TlsCert(
            cert_pem=cert_pem,
            key_pem=key_pem,
            truststore=truststore,
            password=password,
            jvm_args=jvm_args,
        )


def _run_jvm_case(
    test: unittest.TestCase,
    source: str | dict[str, str],
    expected: list[str],
    *,
    timeout: int = 20,
    jvm_args: tuple[str, ...] = (),
) -> None:
    """Run ``Main.py``, or a project given as a dict of paths and sources."""
    tools = _find_jvm_tools()
    if tools is None:
        test.skipTest("jasmin or JDK not available")
    jasmin_jar, _javac_bin, java_bin = tools
    files = {"Main.py": source} if isinstance(source, str) else source
    with tempfile.TemporaryDirectory() as temporary:
        classes = _compile_and_assemble(Path(temporary), files, jasmin_jar, java_bin)
        result = _run_verified_class(
            java_bin, classes, "Main", timeout=timeout, jvm_args=jvm_args
        )
        test.assertEqual(result.stderr, "")
        test.assertEqual(result.stdout.splitlines(), expected)


def _find_jvm_tools() -> tuple[Path, str, str] | None:
    cache_root = Path.home() / ".cache/py2apk"
    jasmin_jar = (
        next(cache_root.rglob("jasmin*.jar"), None) if cache_root.is_dir() else None
    )
    javac_bin = shutil.which("javac")
    java_bin = shutil.which("java")
    if jasmin_jar is None or javac_bin is None or java_bin is None:
        return None
    return jasmin_jar, javac_bin, java_bin


def _compiled_indexed(source_text: str) -> str:
    with tempfile.TemporaryDirectory() as temporary_directory:
        root = Path(temporary_directory)
        database = root / "jars.db"
        _alias_catalog(database)
        source = root / "src" / "Host.py"
        source.parent.mkdir(parents=True)
        _ = source.write_text(source_text)
        output = root / "Host.j"
        project = index_project_types(root / "src")
        catalog = JarCatalog(database)
        try:
            compile_py2j(source, output, catalog, project)
        finally:
            catalog.close()
        return output.read_text()


def _compiled_class(
    source_text: str,
    name: str = "Host",
    *,
    collections: bool = False,
) -> str:
    with tempfile.TemporaryDirectory() as temporary_directory:
        root = Path(temporary_directory)
        database = root / "jars.db"
        _alias_catalog(database)
        if collections:
            _collection_catalog(database)
        source = root / "src" / f"{name}.py"
        source.parent.mkdir(parents=True)
        _ = source.write_text(source_text)
        output = root / f"{name}.j"
        catalog = JarCatalog(database)
        try:
            compile_py2j(source, output, catalog, {})
        finally:
            catalog.close()
        return output.read_text()


def _compiled_generator(name: str, source_text: str) -> tuple[str, str]:
    with tempfile.TemporaryDirectory() as temporary_directory:
        root = Path(temporary_directory)
        database = root / "jars.db"
        _alias_catalog(database)
        source = root / "src" / f"{name}.py"
        source.parent.mkdir(parents=True)
        _ = source.write_text(source_text)
        output = root / f"{name}.j"
        catalog = JarCatalog(database)
        try:
            compile_py2j(source, output, catalog, {})
        finally:
            catalog.close()
        return output.read_text(), (output.parent / f"{name}$gen$1.j").read_text()


def _assert_region_default(
    test: unittest.TestCase,
    method: str,
    start: str,
    after: str,
) -> None:
    prefix = method[: method.index(start)]
    test.assertIn("aconst_null", prefix)
    store = prefix.split("aconst_null", 1)[1].strip().splitlines()[0].strip()
    test.assertTrue(store.startswith("astore "))
    slot = store.split()[1]
    test.assertGreaterEqual(method.count(f"astore {slot}"), 2)
    test.assertIn(f"aload {slot}", method[method.index(after) :])


def _math_double_rows() -> tuple[tuple[str, str, str, str, int, str], ...]:
    unary = (
        "abs sqrt sin cos tan asin acos atan exp log log10 "
        "floor ceil toRadians toDegrees"
    )
    binary = "atan2 hypot pow"
    rows = [
        ("java/lang/Math", name, "D", "D", 1, "invokestatic") for name in unary.split()
    ]
    rows.extend(
        ("java/lang/Math", name, "DD", "D", 1, "invokestatic")
        for name in binary.split()
    )
    return tuple(rows)


def _format_runtime_rows() -> tuple[tuple[str, str, str, str, int, str], ...]:
    """The runtime format rows, shared so the test catalog cannot drift."""
    return (*_RUNTIME_FORMAT_METHODS, *_RUNTIME_DECIMAL_METHODS)


def _alias_catalog(database: Path) -> None:
    string = "Ljava/lang/String;"
    builder = "Ljava/lang/StringBuilder;"
    connection = sqlite3.connect(database)
    connection.executescript(MEMBER_SCHEMA)
    methods = (
        ("java/lang/String", "valueOf", "I", string, 1, "invokestatic"),
        (
            "java/lang/String",
            "format",
            string + "[Ljava/lang/Object;",
            string,
            1,
            "invokestatic",
        ),
        ("java/lang/String", "length", "", "I", 0, "invokevirtual"),
        ("java/lang/String", "substring", "II", string, 0, "invokevirtual"),
        ("java/lang/CharSequence", "length", "", "I", 0, "invokeinterface"),
        ("java/lang/String", "toUpperCase", "", string, 0, "invokevirtual"),
        ("java/lang/String", "toLowerCase", "", string, 0, "invokevirtual"),
        ("java/lang/String", "trim", "", string, 0, "invokevirtual"),
        ("java/lang/String", "endsWith", string, "Z", 0, "invokevirtual"),
        ("java/lang/String", "indexOf", string, "I", 0, "invokevirtual"),
        ("java/lang/String", "replace", string + string, string, 0, "invokevirtual"),
        (
            "java/lang/String",
            "split",
            string,
            "[Ljava/lang/String;",
            0,
            "invokevirtual",
        ),
        ("java/util/regex/Pattern", "quote", string, string, 1, "invokestatic"),
        (
            "java/lang/String",
            "split",
            string + "I",
            "[Ljava/lang/String;",
            0,
            "invokevirtual",
        ),
        ("java/lang/StringBuilder", "<init>", "", "V", 0, "invokespecial"),
        ("java/lang/StringBuilder", "append", string, builder, 0, "invokevirtual"),
        (
            "java/lang/StringBuilder",
            "append",
            "Ljava/lang/CharSequence;",
            builder,
            0,
            "invokevirtual",
        ),
        ("java/lang/StringBuilder", "append", "I", builder, 0, "invokevirtual"),
        ("java/lang/StringBuilder", "append", "D", builder, 0, "invokevirtual"),
        ("java/lang/StringBuilder", "toString", "", string, 0, "invokevirtual"),
        ("java/lang/AutoCloseable", "close", "", "V", 0, "invokeinterface"),
        ("java/io/IOException", "<init>", string, "V", 0, "invokespecial"),
        ("java/lang/Integer", "parseInt", string, "I", 1, "invokestatic"),
        ("java/lang/Integer", "valueOf", "I", "Ljava/lang/Integer;", 1, "invokestatic"),
        ("java/lang/Float", "valueOf", "F", "Ljava/lang/Float;", 1, "invokestatic"),
        ("java/lang/Boolean", "valueOf", "Z", "Ljava/lang/Boolean;", 1, "invokestatic"),
        ("java/lang/Float", "parseFloat", string, "F", 1, "invokestatic"),
        ("java/lang/Double", "parseDouble", string, "D", 1, "invokestatic"),
        ("java/lang/Double", "valueOf", "D", "Ljava/lang/Double;", 1, "invokestatic"),
        ("java/lang/Long", "valueOf", "J", "Ljava/lang/Long;", 1, "invokestatic"),
        ("java/lang/Math", "abs", "I", "I", 1, "invokestatic"),
        ("java/lang/Math", "min", "II", "I", 1, "invokestatic"),
        ("java/lang/Math", "max", "II", "I", 1, "invokestatic"),
        ("java/lang/Math", "abs", "J", "J", 1, "invokestatic"),
        ("java/lang/Math", "min", "JJ", "J", 1, "invokestatic"),
        ("java/lang/Math", "max", "FF", "F", 1, "invokestatic"),
        *_math_double_rows(),
        ("java/util/Arrays", "copyOfRange", "[BII", "[B", 1, "invokestatic"),
        ("java/util/Arrays", "copyOfRange", "[ZII", "[Z", 1, "invokestatic"),
        ("java/util/Arrays", "copyOfRange", "[III", "[I", 1, "invokestatic"),
        ("java/util/Arrays", "copyOfRange", "[FII", "[F", 1, "invokestatic"),
        ("java/util/Arrays", "copyOfRange", "[DII", "[D", 1, "invokestatic"),
        ("java/util/Arrays", "copyOfRange", "[JII", "[J", 1, "invokestatic"),
        (
            "java/util/Arrays",
            "copyOfRange",
            "[Ljava/lang/Object;II",
            "[Ljava/lang/Object;",
            1,
            "invokestatic",
        ),
        ("java/lang/System", "currentTimeMillis", "", "J", 1, "invokestatic"),
        ("java/lang/Thread", "sleep", "J", "V", 1, "invokestatic"),
        ("java/util/concurrent/Semaphore", "<init>", "I", "V", 0, "invokespecial"),
        ("java/util/concurrent/Semaphore", "<init>", "IZ", "V", 0, "invokespecial"),
        ("java/util/concurrent/Semaphore", "acquire", "", "V", 0, "invokevirtual"),
        ("java/util/concurrent/Semaphore", "acquireUninterruptibly", "", "V", 0, "invokevirtual"),
        ("java/util/concurrent/Semaphore", "availablePermits", "", "I", 0, "invokevirtual"),
        ("java/util/concurrent/Semaphore", "tryAcquire", "", "Z", 0, "invokevirtual"),
        ("java/util/concurrent/Semaphore", "release", "", "V", 0, "invokevirtual"),
        ("java/lang/Thread", "currentThread", "", "Ljava/lang/Thread;", 1, "invokestatic"),
        ("java/lang/Thread", "interrupt", "", "V", 0, "invokevirtual"),
        ("java/lang/Thread", "isInterrupted", "", "Z", 0, "invokevirtual"),
        ("java/util/concurrent/atomic/AtomicBoolean", "<init>", "Z", "V", 0, "invokespecial"),
        ("java/util/concurrent/atomic/AtomicBoolean", "compareAndSet", "ZZ", "Z", 0, "invokevirtual"),
        ("java/util/concurrent/atomic/AtomicBoolean", "get", "", "Z", 0, "invokevirtual"),
        ("java/util/concurrent/atomic/AtomicBoolean", "set", "Z", "V", 0, "invokevirtual"),
        ("java/lang/NullPointerException", "<init>", "Ljava/lang/String;", "V", 0, "invokespecial"),
        ("java/lang/AssertionError", "<init>", "", "V", 0, "invokespecial"),
        ("java/lang/AssertionError", "<init>", "Ljava/lang/Object;", "V", 0, "invokespecial"),
        ("java/io/EOFException", "<init>", "", "V", 0, "invokespecial"),
        ("java/io/EOFException", "<init>", "Ljava/lang/String;", "V", 0, "invokespecial"),
        ("java/net/ServerSocket", "<init>", "I", "V", 0, "invokespecial"),
        ("java/net/ServerSocket", "getLocalPort", "", "I", 0, "invokevirtual"),
        ("java/net/ServerSocket", "accept", "", "Ljava/net/Socket;", 0, "invokevirtual"),
        ("java/net/ServerSocket", "close", "", "V", 0, "invokevirtual"),
        ("java/net/Socket", "getOutputStream", "", "Ljava/io/OutputStream;", 0, "invokevirtual"),
        ("java/net/Socket", "close", "", "V", 0, "invokevirtual"),
        ("java/io/OutputStream", "write", "[B", "V", 0, "invokevirtual"),
        ("java/io/OutputStream", "flush", "", "V", 0, "invokevirtual"),
        ("java/net/SocketTimeoutException", "<init>", "", "V", 0, "invokespecial"),
        ("java/net/SocketTimeoutException", "<init>", string, "V", 0, "invokespecial"),
        ("java/util/LinkedHashMap", "get", "Ljava/lang/Object;", "Ljava/lang/Object;", 0, "invokevirtual"),
        ("java/lang/Throwable", "getMessage", "", string, 0, "invokevirtual"),
        ("java/lang/Object", "getClass", "", "Ljava/lang/Class;", 0, "invokevirtual"),
        ("java/lang/Class", "getMethod", f"{string}[Ljava/lang/Class;", "Ljava/lang/reflect/Method;", 0, "invokevirtual"),
        ("java/lang/reflect/Method", "invoke", "Ljava/lang/Object;[Ljava/lang/Object;", "Ljava/lang/Object;", 0, "invokevirtual"),
        ("java/lang/reflect/InvocationTargetException", "getCause", "", "Ljava/lang/Throwable;", 0, "invokevirtual"),
        *_format_runtime_rows(),
        ("java/util/concurrent/ExecutorService", "execute", "Ljava/lang/Runnable;", "V", 0, "invokeinterface"),
    )
    _ = connection.executemany(
        "INSERT OR IGNORE INTO classes (internal, super_internal, is_interface) VALUES (?, ?, ?)",
        (
            ("java/lang/Exception", "java/lang/Throwable", 0),
            ("java/io/IOException", "java/lang/Exception", 0),
            ("java/io/InterruptedIOException", "java/io/IOException", 0),
            ("java/net/SocketTimeoutException", "java/io/InterruptedIOException", 0),
            ("java/lang/reflect/InvocationTargetException", "java/lang/Exception", 0),
            ("java/lang/reflect/Method", "java/lang/Object", 0),
            ("java/lang/RuntimeException", "java/lang/Exception", 0),
            ("java/lang/NullPointerException", "java/lang/RuntimeException", 0),
            ("java/lang/AssertionError", "java/lang/Error", 0),
            ("java/lang/Error", "java/lang/Throwable", 0),
            ("java/io/EOFException", "java/io/IOException", 0),
            ("java/net/ServerSocket", "java/lang/Object", 0),
            ("java/net/Socket", "java/lang/Object", 0),
            ("java/io/OutputStream", "java/lang/Object", 0),
            ("java/lang/IllegalArgumentException", "java/lang/RuntimeException", 0),
            ("java/util/Locale", "java/lang/Object", 0),
            ("java/math/BigDecimal", "java/lang/Object", 0),
            ("java/math/BigInteger", "java/lang/Object", 0),
            ("java/math/MathContext", "java/lang/Object", 0),
            ("java/math/RoundingMode", "java/lang/Object", 0),
        ),
    )
    _ = connection.executemany(
        "INSERT INTO methods (owner, name, params, result, is_static, opcode) VALUES (?, ?, ?, ?, ?, ?)",
        methods,
    )
    _ = connection.executemany(
        "INSERT INTO fields (owner, name, descriptor, is_static) VALUES (?, ?, ?, ?)",
        _RUNTIME_FIELDS,
    )
    connection.commit()
    connection.close()


def _listener_catalog(database: Path) -> None:
    connection = sqlite3.connect(database)
    _ = connection.executemany(
        "INSERT INTO classes (internal, super_internal, is_interface) VALUES (?, ?, ?)",
        (
            ("java/lang/Runnable", "java/lang/Object", 1),
            ("java/util/concurrent/ExecutorService", "java/lang/Object", 1),
            ("android/view/View$OnClickListener", "java/lang/Object", 1),
            ("okhttp3/Callback", "java/lang/Object", 1),
            ("android/text/TextWatcher", "java/lang/Object", 1),
            ("android/widget/EditText", "java/lang/Object", 0),
        ),
    )
    _ = connection.executemany(
        "INSERT INTO methods (owner, name, params, result, is_static, opcode) VALUES (?, ?, ?, ?, ?, ?)",
        (
            ("java/lang/Runnable", "run", "", "V", 0, "invokeinterface"),
            (
                "java/util/concurrent/ExecutorService",
                "execute",
                "Ljava/lang/Runnable;",
                "V",
                0,
                "invokeinterface",
            ),
            (
                "android/os/Handler",
                "post",
                "Ljava/lang/Runnable;",
                "Z",
                0,
                "invokevirtual",
            ),
            (
                "android/widget/Button",
                "setOnClickListener",
                "Landroid/view/View$OnClickListener;",
                "V",
                0,
                "invokevirtual",
            ),
            (
                "android/view/View$OnClickListener",
                "onClick",
                "Landroid/view/View;",
                "V",
                0,
                "invokeinterface",
            ),
            (
                "okhttp3/Call",
                "enqueue",
                "Lokhttp3/Callback;",
                "V",
                0,
                "invokeinterface",
            ),
            (
                "okhttp3/Callback",
                "onResponse",
                "Lokhttp3/Call;Lokhttp3/Response;",
                "V",
                0,
                "invokeinterface",
            ),
            (
                "okhttp3/Callback",
                "onFailure",
                "Lokhttp3/Call;Ljava/io/IOException;",
                "V",
                0,
                "invokeinterface",
            ),
            (
                "android/widget/EditText",
                "addTextChangedListener",
                "Landroid/text/TextWatcher;",
                "V",
                0,
                "invokevirtual",
            ),
            (
                "android/text/TextWatcher",
                "afterTextChanged",
                "Landroid/text/Editable;",
                "V",
                0,
                "invokeinterface",
            ),
            (
                "android/text/TextWatcher",
                "beforeTextChanged",
                "Ljava/lang/CharSequence;III",
                "V",
                0,
                "invokeinterface",
            ),
            (
                "android/text/TextWatcher",
                "onTextChanged",
                "Ljava/lang/CharSequence;III",
                "V",
                0,
                "invokeinterface",
            ),
        ),
    )
    connection.commit()
    connection.close()


_ORDERING_ROWS: tuple[tuple[str, str, str, str, int, str], ...] = (
    ("java/util/ArrayList", "get", "I", "Ljava/lang/Object;", 0, "invokevirtual"),
    ("java/util/Collections", "sort", "Ljava/util/List;", "V", 1, "invokestatic"),
    (
        "java/util/Collections",
        "sort",
        "Ljava/util/List;Ljava/util/Comparator;",
        "V",
        1,
        "invokestatic",
    ),
    ("java/lang/Float", "valueOf", "F", "Ljava/lang/Float;", 1, "invokestatic"),
    ("java/lang/Long", "valueOf", "J", "Ljava/lang/Long;", 1, "invokestatic"),
    ("java/lang/Boolean", "valueOf", "Z", "Ljava/lang/Boolean;", 1, "invokestatic"),
    ("java/lang/Integer", "compare", "II", "I", 1, "invokestatic"),
    ("java/lang/Float", "compare", "FF", "I", 1, "invokestatic"),
    ("java/lang/Double", "compare", "DD", "I", 1, "invokestatic"),
    (
        "java/lang/String",
        "compareTo",
        "Ljava/lang/String;",
        "I",
        0,
        "invokevirtual",
    ),
)


def _collection_catalog(database: Path) -> None:
    connection = sqlite3.connect(database)
    _ = connection.executemany(
        "INSERT INTO classes (internal, super_internal, is_interface) VALUES (?, ?, ?)",
        (("java/util/HashSet", "java/lang/Object", 0),),
    )
    _ = connection.executemany(
        "INSERT INTO methods (owner, name, params, result, is_static, opcode) VALUES (?, ?, ?, ?, ?, ?)",
        (
            ("java/util/ArrayList", "<init>", "", "V", 0, "invokespecial"),
            (
                "java/util/ArrayList",
                "add",
                "Ljava/lang/Object;",
                "Z",
                0,
                "invokevirtual",
            ),
            ("java/util/ArrayList", "size", "", "I", 0, "invokevirtual"),
            (
                "java/util/ArrayList",
                "toArray",
                "[Ljava/lang/Object;",
                "[Ljava/lang/Object;",
                0,
                "invokevirtual",
            ),
            ("java/util/LinkedHashMap", "<init>", "", "V", 0, "invokespecial"),
            (
                "java/util/LinkedHashMap",
                "put",
                "Ljava/lang/Object;Ljava/lang/Object;",
                "Ljava/lang/Object;",
                0,
                "invokevirtual",
            ),
            ("java/util/HashSet", "<init>", "", "V", 0, "invokespecial"),
            (
                "java/util/HashSet",
                "add",
                "Ljava/lang/Object;",
                "Z",
                0,
                "invokevirtual",
            ),
            ("java/util/HashSet", "size", "", "I", 0, "invokevirtual"),
            (
                "java/util/Objects",
                "requireNonNull",
                "Ljava/lang/Object;",
                "Ljava/lang/Object;",
                1,
                "invokestatic",
            ),
            (
                "android/app/Activity",
                "requestPermissions",
                "[Ljava/lang/String;I",
                "V",
                0,
                "invokevirtual",
            ),
            *_ORDERING_ROWS,
        ),
    )
    connection.commit()
    connection.close()


_PROMISE_CLASSES = (
    ("java/lang/Object", None, 0),
    ("java/lang/String", "java/lang/Object", 0),
    ("java/lang/Throwable", "java/lang/Object", 0),
    ("java/lang/Exception", "java/lang/Throwable", 0),
    ("java/lang/RuntimeException", "java/lang/Exception", 0),
    ("java/lang/NullPointerException", "java/lang/RuntimeException", 0),
    ("java/util/NoSuchElementException", "java/lang/RuntimeException", 0),
    ("java/lang/IllegalStateException", "java/lang/RuntimeException", 0),
    ("java/lang/Integer", "java/lang/Object", 0),
    ("java/lang/Boolean", "java/lang/Object", 0),
    ("java/lang/Float", "java/lang/Object", 0),
    ("java/lang/Double", "java/lang/Object", 0),
    ("java/lang/Long", "java/lang/Object", 0),
    ("java/util/ArrayList", "java/lang/Object", 0),
    ("java/lang/Thread", "java/lang/Object", 0),
    ("java/lang/Runnable", "java/lang/Object", 1),
    ("java/util/concurrent/ThreadFactory", "java/lang/Object", 1),
    ("java/util/concurrent/Executor", "java/lang/Object", 1),
    ("java/util/concurrent/ExecutorService", "java/lang/Object", 1),
    ("java/util/concurrent/Future", "java/lang/Object", 1),
    ("java/util/concurrent/FutureTask", "java/lang/Object", 0),
    ("java/util/concurrent/Callable", "java/lang/Object", 1),
    ("java/util/concurrent/Executors", "java/lang/Object", 0),
    ("java/util/concurrent/Semaphore", "java/lang/Object", 0),
    ("java/util/concurrent/atomic/AtomicBoolean", "java/lang/Object", 0),
)

_PROMISE_INTERFACES = (
    ("java/util/concurrent/ExecutorService", "java/util/concurrent/Executor"),
    ("java/util/concurrent/FutureTask", "java/util/concurrent/Future"),
)

_PROMISE_METHODS = (
    ("java/lang/Object", "<init>", "", "V", 0, "invokespecial"),
    ("java/lang/String", "valueOf", "Z", "Ljava/lang/String;", 1, "invokestatic"),
    ("java/lang/Boolean", "valueOf", "Z", "Ljava/lang/Boolean;", 1, "invokestatic"),
    ("java/lang/Float", "valueOf", "F", "Ljava/lang/Float;", 1, "invokestatic"),
    ("java/lang/Long", "valueOf", "J", "Ljava/lang/Long;", 1, "invokestatic"),
    ("java/util/ArrayList", "<init>", "", "V", 0, "invokespecial"),
    ("java/util/ArrayList", "add", "Ljava/lang/Object;", "Z", 0, "invokevirtual"),
    ("java/util/ArrayList", "get", "I", "Ljava/lang/Object;", 0, "invokevirtual"),
    ("java/util/ArrayList", "size", "", "I", 0, "invokevirtual"),
    ("java/lang/Runnable", "run", "", "V", 0, "invokeinterface"),
    ("java/lang/Thread", "<init>", "Ljava/lang/Runnable;", "V", 0, "invokespecial"),
    ("java/lang/Thread", "setDaemon", "Z", "V", 0, "invokevirtual"),
    ("java/util/concurrent/ThreadFactory", "newThread", "Ljava/lang/Runnable;", "Ljava/lang/Thread;", 0, "invokeinterface"),
    ("java/util/concurrent/Executor", "execute", "Ljava/lang/Runnable;", "V", 0, "invokeinterface"),
    ("java/util/concurrent/ExecutorService", "execute", "Ljava/lang/Runnable;", "V", 0, "invokeinterface"),
    ("java/util/concurrent/Future", "get", "", "Ljava/lang/Object;", 0, "invokeinterface"),
    ("java/util/concurrent/Callable", "call", "", "Ljava/lang/Object;", 0, "invokeinterface"),
    ("java/util/concurrent/FutureTask", "<init>", "Ljava/lang/Runnable;Ljava/lang/Object;", "V", 0, "invokespecial"),
    ("java/util/concurrent/FutureTask", "<init>", "Ljava/util/concurrent/Callable;", "V", 0, "invokespecial"),
    ("java/util/concurrent/FutureTask", "run", "", "V", 0, "invokevirtual"),
    ("java/util/concurrent/FutureTask", "get", "", "Ljava/lang/Object;", 0, "invokevirtual"),
    ("java/util/concurrent/Executors", "newCachedThreadPool", "Ljava/util/concurrent/ThreadFactory;", "Ljava/util/concurrent/ExecutorService;", 1, "invokestatic"),
    ("java/util/concurrent/Semaphore", "<init>", "I", "V", 0, "invokespecial"),
    ("java/util/concurrent/Semaphore", "<init>", "IZ", "V", 0, "invokespecial"),
    ("java/util/concurrent/Semaphore", "acquire", "", "V", 0, "invokevirtual"),
    ("java/util/concurrent/Semaphore", "acquireUninterruptibly", "", "V", 0, "invokevirtual"),
    ("java/util/concurrent/Semaphore", "availablePermits", "", "I", 0, "invokevirtual"),
    ("java/util/concurrent/Semaphore", "tryAcquire", "", "Z", 0, "invokevirtual"),
    ("java/util/concurrent/Semaphore", "release", "", "V", 0, "invokevirtual"),
    ("java/lang/RuntimeException", "<init>", "", "V", 0, "invokespecial"),
    ("java/lang/RuntimeException", "<init>", "Ljava/lang/String;", "V", 0, "invokespecial"),
    ("java/util/concurrent/atomic/AtomicBoolean", "<init>", "Z", "V", 0, "invokespecial"),
    ("java/util/concurrent/atomic/AtomicBoolean", "compareAndSet", "ZZ", "Z", 0, "invokevirtual"),
    ("java/util/concurrent/atomic/AtomicBoolean", "get", "", "Z", 0, "invokevirtual"),
    ("java/util/concurrent/atomic/AtomicBoolean", "set", "Z", "V", 0, "invokevirtual"),
    ("java/util/NoSuchElementException", "<init>", "", "V", 0, "invokespecial"),
    ("java/util/NoSuchElementException", "<init>", "Ljava/lang/String;", "V", 0, "invokespecial"),
    ("java/lang/IllegalStateException", "<init>", "", "V", 0, "invokespecial"),
    ("java/lang/IllegalStateException", "<init>", "Ljava/lang/String;", "V", 0, "invokespecial"),
)


def _promise_catalog(database: Path) -> None:
    connection = sqlite3.connect(database)
    statements = (
        (
            "INSERT OR IGNORE INTO classes (internal, super_internal, is_interface) VALUES (?, ?, ?)",
            _PROMISE_CLASSES,
        ),
        (
            "INSERT OR IGNORE INTO class_interfaces (owner, interface) VALUES (?, ?)",
            _PROMISE_INTERFACES,
        ),
        (
            "INSERT INTO methods (owner, name, params, result, is_static, opcode) VALUES (?, ?, ?, ?, ?, ?)",
            _PROMISE_METHODS,
        ),
    )
    for sql, rows in statements:
        _ = connection.executemany(sql, rows)
    connection.commit()
    connection.close()


_HTTP_SERVER_LOCK = Lock()


class _HttpTestServer(ThreadingHTTPServer):
    daemon_threads = True

    def __init__(self) -> None:
        super().__init__(("127.0.0.1", 0), _HttpTestHandler)
        self.seen: list[tuple[str, str, str, str, str]] = []
        self.barrier = Barrier(2)

    @property
    def port(self) -> int:
        return int(self.server_address[1])

    def record(self, method: str, path: str, auth: str, ctype: str, body: str) -> None:
        with _HTTP_SERVER_LOCK:
            self.seen.append((method, path, auth, ctype, body))

    def hits(self, path: str) -> int:
        with _HTTP_SERVER_LOCK:
            return sum(1 for entry in self.seen if entry[1] == path)


class _HttpTestHandler(BaseHTTPRequestHandler):
    protocol_version = "HTTP/1.1"

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return

    def _body(self) -> bytes:
        length = int(self.headers.get("Content-Length", "0") or "0")
        return self.rfile.read(length) if length > 0 else b""

    def _send(
        self,
        code: int,
        body: bytes,
        headers: list[tuple[str, str]],
        *,
        send_length: bool = True,
    ) -> None:
        self.send_response(code)
        for name, value in headers:
            self.send_header(name, value)
        if send_length and code not in (204, 304):
            self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        if self.command == "HEAD" or code in (204, 304):
            return
        try:
            self.wfile.write(body)
        except (BrokenPipeError, ConnectionResetError):
            return

    def _handle(self) -> None:  # noqa: C901
        server = cast(_HttpTestServer, self.server)
        raw = self._body()
        body_text = raw.decode("utf-8", "replace")
        ctype = self.headers.get("Content-Type", "-")
        auth = self.headers.get("Authorization", "-")
        server.record(self.command, self.path, auth, ctype, body_text)
        if self.path.startswith("http://"):
            line = f"PROXY|{self.command}|{self.path}|{auth}|{body_text}"
            self._send(200, line.encode("utf-8"), [("Content-Type", "text/plain")])
            return
        path, _, query = self.path.partition("?")
        parts = path.split("/")
        if path == "/close":
            self.close_connection = True
            return
        if path == "/cut":
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", "100")
            self.end_headers()
            try:
                self.wfile.write(b"short")
                self.wfile.flush()
            except (BrokenPipeError, ConnectionResetError):
                pass
            self.close_connection = True
            return
        if path == "/slow":
            time.sleep(2)
            self._send(200, b"late", [])
            return
        if path == "/trickle":
            self.send_response(200)
            self.send_header("Content-Type", "text/plain")
            self.send_header("Content-Length", "20")
            self.end_headers()
            for _ in range(20):
                try:
                    self.wfile.write(b"x")
                    self.wfile.flush()
                except (BrokenPipeError, ConnectionResetError):
                    return
                time.sleep(0.12)
            return
        if len(parts) == 3 and parts[1] == "delay":
            time.sleep(int(parts[2]) / 1000.0)
            self._send(200, b"ok", [("Content-Type", "text/plain")])
            return
        if len(parts) == 3 and parts[1] == "slowgo":
            n = int(parts[2])
            time.sleep(0.25)
            target = f"/slowgo/{n - 1}" if n > 1 else "/echo"
            self._send(302, b"", [("Location", target)])
            return
        if path == "/barrier":
            try:
                server.barrier.wait(timeout=5.0)
            except BrokenBarrierError:
                self._send(500, b"barrier-timeout", [("Content-Type", "text/plain")])
                return
            self._send(200, b"both", [("Content-Type", "text/plain")])
            return
        if path == "/login":
            self._send(
                200,
                b"logged-in",
                [
                    ("Content-Type", "text/plain"),
                    ("Set-Cookie", "sid=abc; Path=/; Expires=Wed, 21 Oct 2037 07:28:00 GMT"),
                    ("Set-Cookie", "tok=xyz; Path=/"),
                ],
            )
            return
        if path == "/cookies":
            cookie_hdr = self.headers.get("Cookie", "-")
            parts_c = sorted(p.strip() for p in cookie_hdr.split(";")) if cookie_hdr != "-" else ["-"]
            self._send(200, "; ".join(parts_c).encode("utf-8"), [("Content-Type", "text/plain")])
            return
        if path == "/multipart":
            is_mp = ctype.lower().startswith("multipart/form-data")
            self._send(200, f"{is_mp}|{body_text}".encode(), [("Content-Type", "text/plain")])
            return
        if path == "/httpbin/get":
            args_dict: dict[str, str] = {}
            for pair in query.split("&"):
                if "=" in pair:
                    k, _, v = pair.partition("=")
                    args_dict[k] = v
            payload = json.dumps({"args": args_dict}).encode("utf-8")
            self._send(200, payload, [("Content-Type", "application/json")])
            return
        if path == "/httpbin/post":
            parsed = json.loads(body_text) if body_text else None
            payload = json.dumps({"json": parsed}).encode("utf-8")
            self._send(200, payload, [("Content-Type", "application/json")])
            return
        if path == "/gzip":
            packed = gzip.compress(b"packed text")
            self._send(
                200, packed, [("Content-Type", "text/plain"), ("Content-Encoding", "gzip")]
            )
            return
        if path == "/head-gzip":
            self._send(
                200, b"", [("Content-Type", "text/plain"), ("Content-Encoding", "gzip")]
            )
            return
        if path == "/empty204":
            self._send(204, b"", [])
            return
        if path == "/latin1":
            self._send(
                200,
                b"caf\xe9",
                [("Content-Type", "text/plain; charset=iso-8859-1")],
            )
            return
        if path == "/dup":
            self._send(
                200,
                b"ok",
                [("Content-Type", "text/plain"), ("X-Dup", "a"), ("X-Dup", "b")],
            )
            return
        if path == "/json":
            self._send(
                200,
                b'{"a": 1, "b": [2, 3]}',
                [("Content-Type", "application/json")],
            )
            return
        if path == "/json-problem":
            self._send(
                200,
                b'{"title": "oops"}',
                [("Content-Type", "application/problem+json")],
            )
            return
        if path == "/json-empty":
            self._send(200, b"", [("Content-Type", "application/json")])
            return
        if path == "/html":
            self._send(200, b"<h1>hi</h1>", [("Content-Type", "text/html")])
            return
        if path == "/no-ctype":
            self._send(200, b'{"a": 1}', [])
            return
        if path == "/lines":
            self._send(200, b"line1\nline2\nline3", [("Content-Type", "text/plain")])
            return
        if len(parts) == 3 and parts[1] == "status":
            code = int(parts[2])
            self._send(code, f"error {code}".encode(), [("Content-Type", "text/plain")])
            return
        if path == "/loop":
            self._send(302, b"", [("Location", "/loop")])
            return
        if path == "/gofile":
            self._send(302, b"", [("Location", "file:///etc/hostname")])
            return
        if len(parts) == 4 and parts[1] == "go":
            self._send(int(parts[2]), b"", [("Location", "/" + parts[3])])
            return
        if len(parts) == 4 and parts[1] == "goabs":
            location = f"http://127.0.0.1:{parts[3]}/echo"
            self._send(int(parts[2]), b"", [("Location", location)])
            return
        if path == "/badgzip":
            self._send(
                200,
                b"not gzip data",
                [("Content-Type", "text/plain"), ("Content-Encoding", "gzip")],
            )
            return
        sent_type = ctype if ctype == "application/json" else "-"
        line = f"{self.command}|{self.path}|{sent_type}|{auth}|{body_text}"
        self._send(200, line.encode("utf-8"), [("Content-Type", "text/plain; charset=utf-8")])

    do_GET = _handle
    do_POST = _handle
    do_PUT = _handle
    do_PATCH = _handle
    do_DELETE = _handle
    do_HEAD = _handle
    do_OPTIONS = _handle


@contextmanager
def _serving() -> Generator[_HttpTestServer]:
    server = _HttpTestServer()
    thread = Thread(target=server.serve_forever, daemon=True)
    thread.start()
    try:
        yield server
    finally:
        server.shutdown()
        server.server_close()


def _host_module_output(
    module: str, source: str, *, fail_on_error: bool = False
) -> str | None:
    """Run ``source`` on CPython when ``module`` is installed, else None."""
    probe = subprocess.run(  # noqa: S603
        [sys.executable, "-c", f"import {module}"],
        capture_output=True,
        text=True,
        check=False,
    )
    if probe.returncode != 0:
        return None
    run = subprocess.run(  # noqa: S603
        [sys.executable, "-c", source + "\nmain([])\n"],
        capture_output=True,
        text=True,
        check=False,
        timeout=120,
    )
    if fail_on_error and run.returncode != 0:
        raise AssertionError(f"host {module} failed:\n{run.stderr}\n{run.stdout}")
    return run.stdout
