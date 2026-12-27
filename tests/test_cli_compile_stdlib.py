from __future__ import annotations

import os
import tempfile
import time
import unittest
from pathlib import Path

from _compile_helpers import (
    _alias_catalog,
    _compiled_class,
    _compiled_named,
    _compiled_outputs,
    _compiled_with_stdlib,
    _find_jvm_tools,
)

from Py2APK.cli_compile import compile_project
from Py2APK.compiler_j import JasminCompilerError


def _assert_stdlib_fallback(test: unittest.TestCase) -> None:
    from Py2APK.module_resolve import resolve_module, stdlib_root

    classes = _compiled_outputs(
        "\n".join(
            (
                "class Alpha:",
                "    def run(self) -> None:",
                "        pass",
                "",
                "class Beta:",
                "    def run(self) -> None:",
                "        pass",
                "",
            )
        )
    )
    test.assertIn(".class public Alpha", classes["Host.j"])
    test.assertIn(".class public Beta", classes["Beta.j"])
    functions = _compiled_class(
        "\n".join(
            (
                "def answer() -> int:",
                "    return 7",
                "",
            )
        )
    )
    test.assertIn(".method public static answer()I", functions)
    test.assertIn("ireturn", functions)
    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        project = root / "proj"
        (project / "src").mkdir(parents=True)
        _ = (project / "src" / "bisect.py").write_text(
            "def marker() -> int:\n    return 1\n"
        )
        test.assertEqual(
            resolve_module("bisect", project), project / "src" / "bisect.py"
        )
        _ = (project / "src" / "math.py").write_text(
            "def marker() -> int:\n    return 1\n"
        )
        test.assertEqual(resolve_module("math", project), project / "src" / "math.py")
        empty = root / "empty"
        (empty / "src").mkdir(parents=True)
        test.assertIsNone(resolve_module("math", empty))
        fallback = resolve_module("bisect", empty)
        test.assertEqual(fallback, stdlib_root() / "bisect.py")
        host = root / "host"
        host.mkdir()
        _ = (host / "onlyhost.py").write_text("def marker() -> int:\n    return 2\n")
        missing = root / "missing-fallback"
        missing.mkdir()
        test.assertEqual(
            resolve_module("onlyhost", empty, fallback=missing, host=host),
            host / "onlyhost.py",
        )
    bisect = _compiled_named(Path("Py2APK/stdlib/bisect.py"))
    test.assertIn("ireturn", bisect)
    test.assertIn("if_icmp", bisect)
    itertools = _compiled_named(Path("Py2APK/stdlib/itertools.py"))
    test.assertIn(".catch java/util/NoSuchElementException", itertools)
    test.assertIn("if_icmp", itertools)
    caller = _compiled_with_stdlib(
        "\n".join(
            (
                "import itertools",
                "",
                "class Host:",
                "    def run(self) -> None:",
                "        it = itertools.islice(itertools.count(0, 1), 1)",
                "",
            )
        )
    )
    test.assertIn("invokestatic itertools/islice", caller)


def _assert_stdlib_cache(test: unittest.TestCase) -> None:
    from Py2APK.stdlib_cache import ensure_stdlib_jasmin

    with tempfile.TemporaryDirectory() as temporary:
        root = Path(temporary)
        source = root / "stdlib"
        source.mkdir()
        module = source / "sample.py"
        _ = module.write_text("def answer() -> int:\n    return 1\n")
        cache = root / "stdlib_j"
        _ = ensure_stdlib_jasmin(cache, source)
        cached = cache / "sample.j"
        first = cached.stat().st_mtime_ns
        past = time.time() - 100
        os.utime(source, (past, past))
        os.utime(module, (past, past))
        os.utime(cache, None)
        _ = ensure_stdlib_jasmin(cache, source)
        test.assertEqual(cached.stat().st_mtime_ns, first)
        os.utime(source, None)
        _ = ensure_stdlib_jasmin(cache, source)
        test.assertGreater(cached.stat().st_mtime_ns, first)

        project = root / "app"
        app_src = project / "src"
        app_src.mkdir(parents=True)
        _ = (project / "AndroidManifest.xml").write_text("<manifest />")
        _ = (app_src / "bisect.py").write_text("def marker() -> int:\n    return 3\n")
        _alias_catalog(project / "jars.db")
        test.assertEqual(compile_project(project), 0)
        produced = (project / ".py2apk" / "j" / "bisect.j").read_text(encoding="utf-8")
        test.assertIn("marker", produced)
        test.assertIn("iconst_3", produced)


def _assert_slice_and_chr_calls(test: unittest.TestCase) -> None:
    from Py2APK.stdlib_cache import cache_directory, ensure_stdlib_jasmin

    sliced = _compiled_class(
        "\n".join(
            (
                "class Host:",
                "    def run(self) -> None:",
                '        items = ["abc", "def", "ghi"]',
                "        for item in items[1:3]:",
                "            pass",
                "",
            )
        )
    )
    test.assertIn("invokestatic py2apk/slice_start(IIII)I", sliced)
    test.assertIn("invokestatic py2apk/slice_stop(IIII)I", sliced)
    test.assertNotIn("ifge", sliced)
    letters = _compiled_class(
        "\n".join(
            (
                "class Host:",
                "    def run(self) -> str:",
                "        return chr(65)",
                "",
            )
        )
    )
    test.assertIn("invokestatic py2apk/chr(I)Ljava/lang/String;", letters)
    _ = ensure_stdlib_jasmin()
    cached = (cache_directory() / "py2apk.j").read_text(encoding="utf-8")
    test.assertIn("newarray char", cached)
    test.assertIn("str_join", cached)
    test.assertIn("StringBuilder/append", cached)


def _expect_compile_error(test: unittest.TestCase, source: str, text: str) -> None:
    with test.assertRaises(JasminCompilerError) as raised:
        _compiled_class(source)
    test.assertIn(text, str(raised.exception))


def _class_source(body: str, preamble: str = "", params: str = "") -> str:
    signature = "self" if not params else f"self, {params}"
    lines: list[str] = []
    if preamble:
        lines.extend((preamble, ""))
    lines.extend(("class Host:", f"    def run({signature}) -> None:"))
    lines.extend(f"        {line}" for line in body.splitlines())
    return "\n".join(lines) + "\n"


class AliasLoweringTests(unittest.TestCase):
    def test_resolves_stdlib_fallbacks(self) -> None:
        _assert_stdlib_fallback(self)

    def test_caches_stdlib_jasmin_and_calls_runtime_helpers(self) -> None:
        _assert_stdlib_cache(self)
        _assert_slice_and_chr_calls(self)

    def test_lowers_math_sqrt_of_float(self) -> None:
        jasmin = _compiled_class(
            _class_source(
                "x: double = math.sqrt(size)", "import math", "size: float"
            )
        )
        self.assertIn("f2d", jasmin)
        self.assertIn("invokestatic java/lang/Math/sqrt(D)D", jasmin)
        self.assertNotIn("d2f", jasmin)

    def test_lowers_math_sqrt_of_int(self) -> None:
        jasmin = _compiled_class(
            _class_source("n: int = 4\nx: double = math.sqrt(n)", "import math")
        )
        self.assertIn("i2d", jasmin)
        self.assertIn("invokestatic java/lang/Math/sqrt(D)D", jasmin)

    def test_lowers_math_alias_pow(self) -> None:
        jasmin = _compiled_class(
            _class_source("x: double = m.pow(2.0, 3.0)", "import math as m")
        )
        self.assertIn("invokestatic java/lang/Math/pow(DD)D", jasmin)

    def test_lowers_math_radians_alias(self) -> None:
        jasmin = _compiled_class(
            _class_source(
                "x: double = rad(value)",
                "from math import radians as rad",
                "value: double",
            )
        )
        self.assertIn("invokestatic java/lang/Math/toRadians(D)D", jasmin)
        for opcode in ("i2d", "f2d", "d2f"):
            self.assertNotIn(opcode, jasmin)

    def test_lowers_math_fabs_to_double_abs(self) -> None:
        jasmin = _compiled_class(
            _class_source(
                "x: double = fabs(count)", "from math import fabs", "count: int"
            )
        )
        self.assertIn("i2d", jasmin)
        self.assertIn("invokestatic java/lang/Math/abs(D)D", jasmin)
        self.assertNotIn("invokestatic java/lang/Math/abs(I)I", jasmin)

    def test_builtin_abs_stays_int(self) -> None:
        jasmin = _compiled_class(_class_source("x: int = abs(4)"))
        self.assertIn("invokestatic java/lang/Math/abs(I)I", jasmin)

    def test_rejects_unknown_math_import(self) -> None:
        _expect_compile_error(
            self, "from math import factorial\n", "unsupported import math.factorial"
        )

    def test_rejects_unknown_math_call(self) -> None:
        _expect_compile_error(
            self,
            _class_source("math.factorial(1.0)", "import math"),
            "unknown method signature java/lang/Math.factorial",
        )

    def test_lowers_time_time(self) -> None:
        jasmin = _compiled_with_stdlib(
            _class_source("t: float = time.time()", "import time")
        )
        self.assertIn("invokestatic time/time()F", jasmin)

    def test_lowers_time_sleep(self) -> None:
        jasmin = _compiled_with_stdlib(
            _class_source("sleep(1)", "from time import sleep")
        )
        self.assertIn("invokestatic time/sleep(I)V", jasmin)

    def test_compiles_time_fallback_body(self) -> None:
        jasmin = _compiled_named(Path("Py2APK/stdlib/time.py"))
        self.assertIn("System/currentTimeMillis()J", jasmin)
        self.assertIn("l2f", jasmin)
        self.assertIn("fdiv", jasmin)
        self.assertIn("Thread/sleep(J)V", jasmin)
        self.assertIn("i2l", jasmin)


class BytesLoweringTests(unittest.TestCase):
    def test_lowers_bytes_literals_index_len_and_truth(self) -> None:
        jasmin = _compiled_class(
            "\n".join(
                (
                    "class Host:",
                    "    def echo(self, data: bytes) -> bytes:",
                    "        empty: bytes = b''",
                    '        hi: bytes = b"hi"',
                    '        high: bytes = b"\\x80\\xff"',
                    "        first: int = data[0] + 1",
                    "        size: int = len(data) + len(hi) + len(empty)",
                    "        if not data:",
                    "            return empty",
                    "        if data and data is not None:",
                    "            return high",
                    "        return data",
                    "",
                )
            )
        )
        self.assertIn(".method public echo([B)[B", jasmin)
        self.assertIn("newarray byte", jasmin)
        self.assertIn("bipush 104", jasmin)
        self.assertIn("bipush 105", jasmin)
        self.assertIn("sipush 128", jasmin)
        self.assertIn("sipush 255", jasmin)
        self.assertIn("bastore", jasmin)
        self.assertIn("baload", jasmin)
        self.assertIn("iand", jasmin)
        self.assertIn("arraylength", jasmin)
        self.assertIn("truthnull", jasmin)
        self.assertIn("pop", jasmin)
        self.assertNotIn("iconst_255", jasmin)

    def test_rejects_unsupported_bytes_operations(self) -> None:
        cases = (
            (
                "item_assign",
                _class_source("data[0] = 65", params="data: bytes"),
                "bytes does not support item assignment",
            ),
            (
                "bytearray",
                _class_source('buf = bytearray(b"hi")'),
                "unsupported builtin bytearray",
            ),
        )
        for label, source, expected in cases:
            with self.subTest(case=label):
                _expect_compile_error(self, source, expected)

    def test_lowers_bytes_decode_utf8_strict_and_replace(self) -> None:
        jasmin = _compiled_class(
            "\n".join(
                (
                    "class Host:",
                    "    def strict_default(self, data: bytes) -> str:",
                    '        return data.decode("utf-8")',
                    "",
                    "    def strict_no_args(self, data: bytes) -> str:",
                    "        return data.decode()",
                    "",
                    "    def strict_kw(self, data: bytes) -> str:",
                    '        text = data.decode(encoding="utf-8", errors="strict")',
                    "        return text.upper()",
                    "",
                    "    def replace_kw(self, data: bytes) -> str:",
                    '        return data.decode("utf-8", errors="replace")',
                    "",
                    "    def replace_pos(self, data: bytes) -> str:",
                    '        return data.decode("utf-8", "replace")',
                    "",
                    "    def literal_replace(self) -> str:",
                    '        return b"hi".decode(errors="replace")',
                    "",
                )
            )
        )
        self.assertIn("java/lang/String", jasmin)
        self.assertNotIn("unsupported builtin", jasmin)
        self.assertIn(
            "invokestatic java/nio/ByteBuffer/wrap([B)Ljava/nio/ByteBuffer;",
            jasmin,
        )
        self.assertIn(
            "invokestatic java/nio/charset/Charset/forName"
            "(Ljava/lang/String;)Ljava/nio/charset/Charset;",
            jasmin,
        )
        self.assertIn(
            "getstatic java/nio/charset/CodingErrorAction/REPORT "
            "Ljava/nio/charset/CodingErrorAction;",
            jasmin,
        )
        self.assertIn(
            "getstatic java/nio/charset/CodingErrorAction/REPLACE "
            "Ljava/nio/charset/CodingErrorAction;",
            jasmin,
        )
        self.assertIn(
            "invokevirtual java/nio/CharBuffer/toString()Ljava/lang/String;",
            jasmin,
        )
        self.assertIn(
            "invokevirtual java/lang/String/toUpperCase()Ljava/lang/String;",
            jasmin,
        )

    def test_rejects_unsupported_bytes_decode_calls(self) -> None:
        cases = (
            (
                "latin1",
                _class_source('text = data.decode("latin-1")', params="data: bytes"),
                "bytes.decode only supports 'utf-8'",
            ),
            (
                "ascii",
                _class_source('text = data.decode("ascii")', params="data: bytes"),
                "bytes.decode only supports 'utf-8'",
            ),
            (
                "dynamic_encoding",
                _class_source(
                    "text = data.decode(enc)",
                    params="data: bytes, enc: str",
                ),
                "bytes.decode only supports 'utf-8'",
            ),
            (
                "ignore_kw",
                _class_source(
                    'text = data.decode("utf-8", errors="ignore")',
                    params="data: bytes",
                ),
                "bytes.decode errors must be 'strict' or 'replace'",
            ),
            (
                "ignore_pos",
                _class_source(
                    'text = data.decode("utf-8", "ignore")',
                    params="data: bytes",
                ),
                "bytes.decode errors must be 'strict' or 'replace'",
            ),
            (
                "dynamic_errors",
                _class_source(
                    'text = data.decode("utf-8", errors=mode)',
                    params="data: bytes, mode: str",
                ),
                "bytes.decode errors must be 'strict' or 'replace'",
            ),
            (
                "too_many_args",
                _class_source(
                    'text = data.decode("utf-8", "strict", "extra")',
                    params="data: bytes",
                ),
                "bytes.decode takes at most 2 arguments",
            ),
            (
                "encoding_overlap",
                _class_source(
                    'text = data.decode("utf-8", encoding="utf-8")',
                    params="data: bytes",
                ),
                "keyword argument 'encoding' overlaps a positional argument",
            ),
            (
                "errors_overlap",
                _class_source(
                    'text = data.decode("utf-8", "strict", errors="replace")',
                    params="data: bytes",
                ),
                "keyword argument 'errors' overlaps a positional argument",
            ),
            (
                "unknown_kw",
                _class_source('text = data.decode(foo="bar")', params="data: bytes"),
                "unknown keyword argument 'foo'",
            ),
            (
                "other_bytes_method",
                _class_source("out = data.upper()", params="data: bytes"),
                "unsupported bytes method upper",
            ),
        )
        for label, source, expected in cases:
            with self.subTest(case=label):
                _expect_compile_error(self, source, expected)


def _class_output(outputs: dict[str, str], name: str) -> str:
    return next(text for text in outputs.values() if f".class public {name}" in text)


class DataclassLoweringTests(unittest.TestCase):
    def test_lowers_inventory_item_dataclass_and_defaults(self) -> None:
        outputs = _compiled_outputs(
            "\n".join(
                (
                    "from dataclasses import dataclass",
                    "",
                    "@dataclass",
                    "class InventoryItem:",
                    "    name: str",
                    "    unit_price: float",
                    "    quantity: int = 0",
                    "",
                    "    def total_cost(self) -> float:",
                    "        return self.unit_price * self.quantity",
                    "",
                    "class Caller:",
                    "    def build_default(self) -> float:",
                    '        item = InventoryItem("widget", 3.0)',
                    "        return item.total_cost()",
                    "",
                    "    def build_explicit(self) -> float:",
                    '        item = InventoryItem("widget", 3.0, 5)',
                    "        return item.total_cost()",
                    "",
                    "    def build_kw(self) -> float:",
                    '        item = InventoryItem(name="widget", unit_price=3.0)',
                    "        return item.total_cost()",
                    "",
                )
            )
        )
        item_j = _class_output(outputs, "InventoryItem")
        caller_j = _class_output(outputs, "Caller")
        self.assertIn(".method public <init>(Ljava/lang/String;FI)V", item_j)
        self.assertIn("putfield InventoryItem/name Ljava/lang/String;", item_j)
        self.assertIn("putfield InventoryItem/unit_price F", item_j)
        self.assertIn("putfield InventoryItem/quantity I", item_j)
        self.assertIn(".method public total_cost()F", item_j)
        self.assertIn("iconst_0", caller_j)
        self.assertIn("iconst_5", caller_j)
        self.assertIn(
            "invokespecial InventoryItem/<init>(Ljava/lang/String;FI)V", caller_j
        )

    def test_lowers_multiple_defaults_negative_and_module_import(self) -> None:
        outputs = _compiled_outputs(
            "\n".join(
                (
                    "import dataclasses",
                    "from dataclasses import dataclass as dc",
                    "",
                    "@dataclasses.dataclass",
                    "class Reading:",
                    "    label: str",
                    "    offset: int = -1",
                    "    scale: float = -0.5",
                    "    active: bool = True",
                    '    note: str = "ok"',
                    "",
                    "@dc()",
                    "class Tag:",
                    '    name: str = "empty"',
                    "",
                    "class Runner:",
                    "    def make(self) -> Reading:",
                    "        t = Tag()",
                    "        return Reading(t.name)",
                    "",
                )
            )
        )
        reading_j = _class_output(outputs, "Reading")
        runner_j = _class_output(outputs, "Runner")
        self.assertIn(
            ".method public <init>(Ljava/lang/String;IFZLjava/lang/String;)V",
            reading_j,
        )
        self.assertIn("iconst_m1", runner_j)
        self.assertIn("ldc -0.5", runner_j)
        self.assertIn("iconst_1", runner_j)
        self.assertIn('ldc "ok"', runner_j)
        self.assertIn('ldc "empty"', runner_j)

    def test_compiles_dataclass_across_files_without_host_stdlib(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary) / "app"
            app_src = project / "src"
            app_src.mkdir(parents=True)
            _ = (project / "AndroidManifest.xml").write_text("<manifest />")
            _ = (app_src / "InventoryItem.py").write_text(
                "\n".join(
                    (
                        "from dataclasses import dataclass",
                        "",
                        "@dataclass",
                        "class InventoryItem:",
                        "    name: str",
                        "    unit_price: float",
                        "    quantity: int = 0",
                        "",
                        "    def total_cost(self) -> float:",
                        "        return self.unit_price * self.quantity",
                        "",
                    )
                )
            )
            _ = (app_src / "Host.py").write_text(
                "\n".join(
                    (
                        "from .InventoryItem import InventoryItem",
                        "",
                        "class Host:",
                        "    def price(self) -> float:",
                        '        item = InventoryItem("bolt", 2.5)',
                        "        return item.total_cost()",
                        "",
                    )
                )
            )
            _alias_catalog(project / "jars.db")
            self.assertEqual(compile_project(project), 0)
            self.assertFalse((project / ".py2apk" / "j" / "dataclasses.j").exists())
            host_j = (project / ".py2apk" / "j" / "Host.j").read_text(encoding="utf-8")
            self.assertIn("iconst_0", host_j)
            self.assertIn(
                "invokespecial InventoryItem/<init>(Ljava/lang/String;FI)V",
                host_j,
            )

    def test_rejects_unsupported_dataclass_shapes(self) -> None:
        cases = (
            (
                "required_after_default",
                "from dataclasses import dataclass\n\n@dataclass\nclass Bad:\n    a: int = 1\n    b: int\n",
                "non-default dataclass field 'b' follows default field",
            ),
            (
                "explicit_init",
                "from dataclasses import dataclass\n\n@dataclass\nclass Bad:\n    a: int\n    def __init__(self, a: int) -> None:\n        self.a = a\n",
                "dataclass cannot define __init__",
            ),
            (
                "inheritance",
                "from dataclasses import dataclass\n\nclass Base:\n    pass\n\n@dataclass\nclass Bad(Base):\n    a: int\n",
                "dataclass inheritance is unsupported",
            ),
            (
                "eq_keyword",
                "from dataclasses import dataclass\n\n@dataclass(eq=False)\nclass Bad:\n    a: int\n",
                "class decorators and class keywords are unsupported",
            ),
            (
                "duplicate_field",
                "from dataclasses import dataclass\n\n@dataclass\nclass Bad:\n    a: int\n    a: int = 1\n",
                "duplicate dataclass field 'a'",
            ),
            (
                "bool_default_for_int",
                "from dataclasses import dataclass\n\n@dataclass\nclass Bad:\n    a: int = True\n",
                "dataclass default for 'a' must be a matching literal",
            ),
            (
                "int_default_for_bool",
                "from dataclasses import dataclass\n\n@dataclass\nclass Bad:\n    flag: bool = 1\n",
                "dataclass default for 'flag' must be a matching literal",
            ),
            (
                "non_literal_default",
                "from dataclasses import dataclass\n\n@dataclass\nclass Bad:\n    a: int = 1 + 2\n",
                "dataclass default for 'a' must be a matching literal",
            ),
            (
                "missing_required_arg",
                "\n".join(
                    (
                        "from dataclasses import dataclass",
                        "",
                        "@dataclass",
                        "class Item:",
                        "    name: str",
                        "    price: float",
                        "    qty: int = 0",
                        "",
                        "class Host:",
                        "    def run(self) -> None:",
                        '        item = Item("widget")',
                        "",
                    )
                ),
                "missing argument for parameter 'price'",
            ),
            (
                "too_many_positional",
                "\n".join(
                    (
                        "from dataclasses import dataclass",
                        "",
                        "@dataclass",
                        "class Item:",
                        "    name: str",
                        "    price: float",
                        "    qty: int = 0",
                        "",
                        "class Host:",
                        "    def run(self) -> None:",
                        '        item = Item("widget", 3.0, 5, 9)',
                        "",
                    )
                ),
                "expected 3 arguments, got 4",
            ),
        )
        for label, source, expected in cases:
            with self.subTest(case=label):
                _expect_compile_error(self, source, expected)


_ORG_JSON_SHIM = r"""
package org.json;
import java.util.LinkedHashMap;
import java.util.Map;
public class JSONObject {
    public static final Object NULL = new Object() {
        public String toString() { return "null"; }
    };
    private final Map<String, Object> map = new LinkedHashMap<>();
    public JSONObject() {}
    public JSONObject(String text) {
        String s = text.trim();
        if (s.startsWith("{") && s.endsWith("}")) {
            s = s.substring(1, s.length() - 1).trim();
        }
        if (s.isEmpty()) return;
        int i = 0;
        while (i < s.length()) {
            while (i < s.length() && (s.charAt(i) == ' ' || s.charAt(i) == ',' || s.charAt(i) == '\n')) i++;
            if (i >= s.length()) break;
            int k1 = s.indexOf('"', i) + 1;
            int k2 = s.indexOf('"', k1);
            String key = s.substring(k1, k2);
            int colon = s.indexOf(':', k2) + 1;
            while (colon < s.length() && s.charAt(colon) == ' ') colon++;
            if (s.charAt(colon) == '"') {
                int v1 = colon + 1;
                int v2 = s.indexOf('"', v1);
                map.put(key, s.substring(v1, v2));
                i = v2 + 1;
            } else {
                int end = colon;
                while (end < s.length() && s.charAt(end) != ',' && s.charAt(end) != '\n') end++;
                String raw = s.substring(colon, end).trim();
                if (raw.equals("null")) map.put(key, null);
                else if (raw.equals("true")) map.put(key, Boolean.TRUE);
                else if (raw.equals("false")) map.put(key, Boolean.FALSE);
                else if (raw.contains(".")) map.put(key, Double.valueOf(raw));
                else map.put(key, Long.valueOf(raw));
                i = end + 1;
            }
        }
    }
    public JSONObject put(String k, boolean v) { map.put(k, v); return this; }
    public JSONObject put(String k, double v) { map.put(k, v); return this; }
    public JSONObject put(String k, int v) { map.put(k, v); return this; }
    public JSONObject put(String k, long v) { map.put(k, v); return this; }
    public JSONObject put(String k, Object v) {
        if (v == null) map.remove(k); else map.put(k, v);
        return this;
    }
    public boolean has(String k) { return map.containsKey(k); }
    public boolean isNull(String k) { return !map.containsKey(k) || map.get(k) == null; }
    public String getString(String k) { return need(k).toString(); }
    private Object need(String k) {
        if (!map.containsKey(k)) throw new RuntimeException("No value for " + k);
        return String.valueOf(map.get(k)).equals("null") ? "null" : map.get(k);
    }
    public int getInt(String k) { return ((Number) need(k)).intValue(); }
    public long getLong(String k) { return ((Number) need(k)).longValue(); }
    public double getDouble(String k) { return ((Number) need(k)).doubleValue(); }
    public boolean getBoolean(String k) { return (Boolean) need(k); }
    public static String quote(String s) {
        return "\"" + s.replace("\\", "\\\\").replace("\"", "\\\"") + "\"";
    }
    public String toString() { return toString(0); }
    public String toString(int indent) {
        StringBuilder sb = new StringBuilder("{");
        boolean first = true;
        for (Map.Entry<String, Object> e : map.entrySet()) {
            if (!first) sb.append(indent > 0 ? ",\n" : ",");
            first = false;
            sb.append(quote(e.getKey())).append(":");
            Object v = e.getValue();
            if (v instanceof String) sb.append(quote((String) v));
            else sb.append(String.valueOf(v));
        }
        return sb.append("}").toString();
    }
}
"""


class JsonValuesLoweringTests(unittest.TestCase):
    def test_lowers_json_dumps_and_from_json_for_dataclass(self) -> None:
        outputs = _compiled_outputs(
            "\n".join(
                (
                    "import json",
                    "from json import dumps as jd",
                    "from dataclasses import dataclass",
                    "",
                    "@dataclass",
                    "class InventoryItem:",
                    "    name: str",
                    "    unit_price: float",
                    "    quantity: int = 0",
                    "    active: bool = True",
                    "",
                    "class Caller:",
                    "    def dump_one(self, item: InventoryItem) -> str:",
                    "        return json.dumps(item)",
                    "",
                    "    def dump_pretty(self, item: InventoryItem) -> str:",
                    "        return jd(item, indent=2)",
                    "",
                    "    def load_one(self, text: str) -> InventoryItem:",
                    "        return InventoryItem.from_json(text)",
                    "",
                    "    def dump_scalars(self) -> str:",
                    '        return json.dumps("hi") + json.dumps(3) + json.dumps(1.5) + json.dumps(True)',
                    "",
                )
            )
        )
        item_j = _class_output(outputs, "InventoryItem")
        host_j = _class_output(outputs, "Caller")
        self.assertIn(
            ".method public static from_json(Ljava/lang/String;)LInventoryItem;",
            item_j,
        )
        self.assertIn("new org/json/JSONObject", item_j)
        self.assertIn("invokevirtual org/json/JSONObject/getString(Ljava/lang/String;)Ljava/lang/String;", item_j)
        self.assertIn("invokevirtual org/json/JSONObject/getDouble(Ljava/lang/String;)D", item_j)
        self.assertIn("d2f", item_j)
        self.assertIn("invokevirtual org/json/JSONObject/has(Ljava/lang/String;)Z", item_j)
        self.assertIn("invokevirtual org/json/JSONObject/isNull(Ljava/lang/String;)Z", item_j)
        self.assertIn("f2d", host_j)
        self.assertIn("invokevirtual org/json/JSONObject/put(Ljava/lang/String;D)Lorg/json/JSONObject;", host_j)
        self.assertIn("pop", host_j)
        self.assertIn("invokevirtual org/json/JSONObject/toString()Ljava/lang/String;", host_j)
        self.assertIn("invokevirtual org/json/JSONObject/toString(I)Ljava/lang/String;", host_j)
        self.assertIn("invokestatic InventoryItem/from_json(Ljava/lang/String;)LInventoryItem;", host_j)
        self.assertIn("invokestatic json/dumps(", host_j)

    def test_compiles_json_across_files_and_stdlib_cache(self) -> None:
        from Py2APK.stdlib_cache import ensure_stdlib_jasmin

        with tempfile.TemporaryDirectory() as temporary:
            cache_dir = Path(temporary) / "stdlib_j"
            built = ensure_stdlib_jasmin(cache=cache_dir)
            self.assertTrue((built / "json.j").is_file())
            project = Path(temporary) / "app"
            app_src = project / "src"
            app_src.mkdir(parents=True)
            _ = (project / "AndroidManifest.xml").write_text("<manifest />")
            _ = (app_src / "InventoryItem.py").write_text(
                "\n".join(
                    (
                        "from dataclasses import dataclass",
                        "",
                        "@dataclass",
                        "class InventoryItem:",
                        "    name: str",
                        "    unit_price: float",
                        "    quantity: int = 0",
                        "",
                    )
                )
            )
            _ = (app_src / "Host.py").write_text(
                "\n".join(
                    (
                        "import json",
                        "from .InventoryItem import InventoryItem",
                        "",
                        "class Host:",
                        "    def round_trip(self) -> InventoryItem:",
                        '        text = json.dumps(InventoryItem("bolt", 2.5))',
                        "        return InventoryItem.from_json(text)",
                        "",
                    )
                )
            )
            _alias_catalog(project / "jars.db")
            self.assertEqual(compile_project(project), 0)
            host_j = (project / ".py2apk" / "j" / "Host.j").read_text(encoding="utf-8")
            self.assertIn("org/json/JSONObject", host_j)
            self.assertIn("invokestatic InventoryItem/from_json(Ljava/lang/String;)LInventoryItem;", host_j)

    def test_rejects_unsupported_json_shapes(self) -> None:
        cases = (
            (
                "plain_class_dumps",
                "import json\n\nclass Box:\n    x: int\n\nclass Host:\n    def run(self, b: Box) -> str:\n        return json.dumps(b)\n",
                "json.dumps does not support LBox;",
            ),
            (
                "user_defined_from_json",
                "from dataclasses import dataclass\n\n@dataclass\nclass Bad:\n    x: int\n\n    def from_json(self, s: str) -> str:\n        return s\n",
                "dataclass cannot define from_json",
            ),
            (
                "unsupported_keyword",
                "import json\nfrom dataclasses import dataclass\n\n@dataclass\nclass Item:\n    x: int\n\nclass Host:\n    def run(self, item: Item) -> str:\n        return json.dumps(item, sort_keys=True)\n",
                "json.dumps only supports keyword indent",
            ),
            (
                "non_int_indent",
                'import json\nfrom dataclasses import dataclass\n\n@dataclass\nclass Item:\n    x: int\n\nclass Host:\n    def run(self, item: Item) -> str:\n        return json.dumps(item, indent="2")\n',
                "json.dumps indent must be int",
            ),
            (
                "wrong_arg_count",
                "import json\n\nclass Host:\n    def run(self) -> str:\n        return json.dumps(1, 2)\n",
                "json.dumps expects one positional argument",
            ),
        )
        for label, source, expected in cases:
            with self.subTest(case=label):
                _expect_compile_error(self, source, expected)

    def _drive(self, outputs: dict[str, str], *steps: str) -> list[str]:
        """Run the Java ``steps`` with the compiled classes, and return the lines."""
        import subprocess

        tools = _find_jvm_tools()
        if tools is None:
            self.skipTest("jasmin or JDK not available")
        jasmin_jar, javac_bin, java_bin = tools
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            shim_dir = root / "org" / "json"
            shim_dir.mkdir(parents=True)
            _ = (shim_dir / "JSONObject.java").write_text(_ORG_JSON_SHIM, encoding="utf-8")
            subprocess.run([javac_bin, str(shim_dir / "JSONObject.java"), "-d", str(root)], check=True)  # noqa: S603
            for filename, content in outputs.items():
                j_path = root / filename
                _ = j_path.write_text(content, encoding="utf-8")
                subprocess.run([java_bin, "-jar", str(jasmin_jar), "-d", str(root), str(j_path)], check=True, capture_output=True)  # noqa: S603
            driver = root / "Driver.java"
            _ = driver.write_text(
                "\n".join(
                    (
                        "public class Driver {",
                        "    public static void main(String[] args) {",
                        *steps,
                        "    }",
                        "}",
                    )
                ),
                encoding="utf-8",
            )
            subprocess.run([javac_bin, "-cp", str(root), str(driver), "-d", str(root)], check=True)  # noqa: S603
            run = subprocess.run([java_bin, "-Xverify:all", "-cp", str(root), "Driver"], check=True, capture_output=True, text=True)  # noqa: S603
            return run.stdout.splitlines()

    def test_jvm_round_trip_with_json_shim(self) -> None:
        outputs = _compiled_outputs(
            "\n".join(
                (
                    "import json",
                    "from dataclasses import dataclass",
                    "",
                    "@dataclass",
                    "class InventoryItem:",
                    "    name: str",
                    "    unit_price: float",
                    "    quantity: int = 7",
                    "    active: bool = True",
                    "",
                    "class Caller:",
                    "    def dump(self, item: InventoryItem) -> str:",
                    "        return json.dumps(item)",
                    "",
                    "    def dump_indent(self, item: InventoryItem) -> str:",
                    "        return json.dumps(item, indent=2)",
                    "",
                    "    def load(self, text: str) -> InventoryItem:",
                    "        return InventoryItem.from_json(text)",
                    "",
                )
            )
        )
        printed = self._drive(
            outputs,
            "        Caller h = new Caller();",
            '        InventoryItem a = new InventoryItem("bolt", 2.5f, 3, false);',
            "        String raw = h.dump(a);",
            "        InventoryItem b = h.load(raw);",
            '        if (!b.name.equals("bolt") || b.unit_price != 2.5f || b.quantity != 3 || b.active) throw new AssertionError(raw);',
            r'        InventoryItem c = h.load("{\"name\":\"nut\",\"unit_price\":1.25,\"quantity\":null}");',
            '        if (!c.name.equals("nut") || c.unit_price != 1.25f || c.quantity != 7 || !c.active) throw new AssertionError("defaults");',
            "        String pretty = h.dump_indent(a);",
            r'        if (!pretty.contains("\n")) throw new AssertionError(pretty);',
            '        System.out.println("JVM_JSON_OK");',
        )
        self.assertEqual(printed, ["JVM_JSON_OK"])

    def test_jvm_keeps_none_in_an_optional_field(self) -> None:
        outputs = _compiled_outputs(
            "\n".join(
                (
                    "import json",
                    "from dataclasses import dataclass",
                    "",
                    "@dataclass",
                    "class Draft:",
                    "    count: int | None",
                    "    title: str | None",
                    "    rate: float | None = 1.5",
                    "    sent: bool | None = None",
                    "",
                    "class Caller:",
                    "    def again(self, text: str) -> str:",
                    "        return json.dumps(Draft.from_json(text))",
                    "",
                )
            )
        )
        printed = self._drive(
            outputs,
            "        Caller h = new Caller();",
            r'        System.out.println(h.again("{\"count\":null,\"title\":null}"));',
            r'        System.out.println(h.again("{\"count\":2,\"title\":\"a\",\"rate\":null,\"sent\":true}"));',
            r'        try { h.again("{\"title\":\"a\"}"); throw new AssertionError("missing"); }',
            r'        catch (RuntimeException e) { System.out.println(e.getMessage()); }',
        )
        self.assertEqual(
            printed,
            [
                '{"count":null,"title":null,"rate":1.5,"sent":null}',
                '{"count":2,"title":"a","rate":null,"sent":true}',
                "No value for count",
            ],
        )


    def test_jvm_round_trip_of_double_and_long_fields(self) -> None:
        outputs = _compiled_outputs(
            "\n".join(
                (
                    "import json",
                    "from dataclasses import dataclass",
                    "",
                    "@dataclass",
                    "class Wide:",
                    "    price: double",
                    "    size: long",
                    "    rate: double | None",
                    "    seen: long | None",
                    "    scale: double = 0.1",
                    "    limit: long = 5000000000",
                    "    low: double | None = 1.5",
                    "    high: long | None = 7",
                    "",
                    "@dataclass",
                    "class Six:",
                    "    a: double",
                    "    b: double",
                    "    c: double",
                    "    d: double",
                    "    e: double",
                    "    f: double",
                    "",
                    "class Caller:",
                    "    def wide(self, text: str) -> str:",
                    "        return json.dumps(Wide.from_json(text))",
                    "",
                    "    def six(self, text: str) -> str:",
                    "        return json.dumps(Six.from_json(text))",
                    "",
                )
            )
        )
        printed = self._drive(
            outputs,
            "        Caller h = new Caller();",
            r'        System.out.println(h.wide("{\"price\":0.1,\"size\":9000000000,\"rate\":null,\"seen\":null}"));',
            r'        System.out.println(h.wide("{\"price\":2,\"size\":1,\"rate\":0.2,\"seen\":3,\"scale\":4.5,\"limit\":6,\"low\":null,\"high\":null}"));',
            r'        System.out.println(h.six("{\"a\":1.0,\"b\":2.0,\"c\":3.0,\"d\":4.0,\"e\":5.0,\"f\":6.5}"));',
            r'        try { h.six("{\"a\":1.0}"); throw new AssertionError("missing"); }',
            r'        catch (RuntimeException e) { System.out.println(e.getMessage()); }',
        )
        self.assertEqual(
            printed,
            [
                '{"price":0.1,"size":9000000000,"rate":null,"seen":null,"scale":0.1,"limit":5000000000,"low":1.5,"high":7}',
                '{"price":2.0,"size":1,"rate":0.2,"seen":3,"scale":4.5,"limit":6,"low":null,"high":null}',
                '{"a":1.0,"b":2.0,"c":3.0,"d":4.0,"e":5.0,"f":6.5}',
                "No value for b",
            ],
        )


class ModuleConstantsTests(unittest.TestCase):
    def test_constants_only_and_cross_module_reads(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            src = root / "src"
            src.mkdir()
            _ = (src / "consts.py").write_text(
                "\n".join(
                    (
                        "AF_INET: int = 2",
                        "ERR: int = -1",
                        "READY: bool = True",
                        "TIMEOUT: float = 1.5",
                        "OFFSET: float = -0.5",
                        'LABEL: str = "tcp"',
                        'CRLF: bytes = b"\\r\\n"',
                        "",
                    )
                ),
                encoding="utf-8",
            )
            _ = (src / "reader.py").write_text(
                "\n".join(
                    (
                        "import consts",
                        "from consts import AF_INET, CRLF, LABEL, OFFSET, READY, TIMEOUT",
                        "from consts import ERR as ERROR_CODE",
                        "",
                        "def read_attr() -> int:",
                        "    return consts.AF_INET + consts.ERR",
                        "",
                        "def read_float() -> float:",
                        "    return TIMEOUT + OFFSET",
                        "",
                        "def read_imported() -> str:",
                        "    if READY and AF_INET > ERROR_CODE:",
                        '        return f"{LABEL}:{AF_INET}:{ERROR_CODE}:{len(CRLF)}"',
                        '    return ""',
                        "",
                    )
                ),
                encoding="utf-8",
            )
            _ = (root / "AndroidManifest.xml").write_text("<manifest />", encoding="utf-8")
            _alias_catalog(root / "jars.db")
            self.assertEqual(compile_project(root), 0)
            out = root / ".py2apk" / "j"
            consts_j = (out / "consts.j").read_text(encoding="utf-8")
            reader_j = (out / "reader.j").read_text(encoding="utf-8")
            for field_line in (
                '.field public static final "AF_INET" I',
                '.field public static final "ERR" I',
                '.field public static final "READY" Z',
                '.field public static final "TIMEOUT" F',
                '.field public static final "OFFSET" F',
                '.field public static final "LABEL" Ljava/lang/String;',
                '.field public static final "CRLF" [B',
                ".method static <clinit>()V",
                "    .limit stack 4",
                "    putstatic consts/AF_INET I",
                "    putstatic consts/ERR I",
                "    putstatic consts/CRLF [B",
            ):
                self.assertIn(field_line, consts_j)
            for load_line in (
                "    getstatic consts/AF_INET I",
                "    getstatic consts/ERR I",
                "    getstatic consts/READY Z",
                "    getstatic consts/TIMEOUT F",
                "    getstatic consts/OFFSET F",
                "    getstatic consts/LABEL Ljava/lang/String;",
                "    getstatic consts/CRLF [B",
            ):
                self.assertIn(load_line, reader_j)

    def test_same_module_reads_and_constants_with_class(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            src = root / "src"
            src.mkdir()
            _ = (src / "sock.py").write_text(
                "\n".join(
                    (
                        "AF_INET: int = 2",
                        "SOCK_STREAM: int = 1",
                        "",
                        "class Socket:",
                        "    def family(self) -> int:",
                        "        return AF_INET",
                        "",
                        "    def kind(self) -> int:",
                        "        return SOCK_STREAM",
                        "",
                    )
                ),
                encoding="utf-8",
            )
            _ = (src / "app.py").write_text(
                "\n".join(
                    (
                        "from sock import AF_INET, Socket",
                        "",
                        "def check() -> int:",
                        "    s = Socket()",
                        "    return s.family() + s.kind() + AF_INET",
                        "",
                    )
                ),
                encoding="utf-8",
            )
            _ = (root / "AndroidManifest.xml").write_text("<manifest />", encoding="utf-8")
            _alias_catalog(root / "jars.db")
            self.assertEqual(compile_project(root), 0)
            out = root / ".py2apk" / "j"
            sock_j = (out / "sock.j").read_text(encoding="utf-8")
            cls_j = (out / "Socket.j").read_text(encoding="utf-8")
            app_j = (out / "app.j").read_text(encoding="utf-8")
            self.assertIn('.field public static final "AF_INET" I', sock_j)
            self.assertIn(".class public sock/Socket", cls_j)
            self.assertIn("    .limit stack 1", sock_j)
            self.assertIn("    getstatic sock/AF_INET I", cls_j)
            self.assertIn("    getstatic sock/SOCK_STREAM I", cls_j)
            self.assertIn("    getstatic sock/AF_INET I", app_j)

    def test_module_constant_rejections(self) -> None:
        cases: tuple[tuple[str, dict[str, str], str], ...] = (
            (
                "bool_as_int",
                {"bad.py": "AF_INET: int = True\n"},
                "unsupported module statement",
            ),
            (
                "int_as_bool",
                {"bad.py": "FLAG: bool = 1\n"},
                "unsupported module statement",
            ),
            (
                "duplicate_constant",
                {"bad.py": "AF_INET: int = 2\nAF_INET: int = 3\n"},
                "duplicate module constant",
            ),
            (
                "reassign_attr",
                {
                    "consts.py": "AF_INET: int = 2\n",
                    "caller.py": (
                        "import consts\n\n"
                        "def f() -> None:\n"
                        "    consts.AF_INET = 3\n"
                    ),
                },
                "cannot assign to the constant",
            ),
            (
                "reassign_imported",
                {
                    "consts.py": "AF_INET: int = 2\n",
                    "caller.py": (
                        "from consts import AF_INET\n\n"
                        "def f() -> None:\n"
                        "    AF_INET = 3\n"
                    ),
                },
                "cannot reassign constant",
            ),
            (
                "reassign_same_module",
                {
                    "consts.py": (
                        "AF_INET: int = 2\n\n"
                        "def f() -> None:\n"
                        "    AF_INET = 3\n"
                    )
                },
                "cannot reassign constant",
            ),
        )
        import contextlib
        import io

        for label, files, expected in cases:
            with (
                self.subTest(case=label),
                tempfile.TemporaryDirectory() as temporary,
            ):
                root = Path(temporary)
                src = root / "src"
                src.mkdir()
                _ = (root / "AndroidManifest.xml").write_text(
                    "<manifest />", encoding="utf-8"
                )
                _alias_catalog(root / "jars.db")
                for name, content in files.items():
                    _ = (src / name).write_text(content, encoding="utf-8")
                buffer = io.StringIO()
                try:
                    with (
                        contextlib.redirect_stdout(buffer),
                        contextlib.redirect_stderr(buffer),
                    ):
                        exit_code = compile_project(root)
                except JasminCompilerError as exc:
                    self.assertIn(expected, str(exc))
                    continue
                self.assertNotEqual(exit_code, 0)
                self.assertIn(expected, buffer.getvalue())

    def test_jvm_round_trip_module_constants(self) -> None:
        import subprocess

        tools = _find_jvm_tools()
        if tools is None:
            self.skipTest("jasmin or JDK not available")
        jasmin_jar, javac_bin, java_bin = tools
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            src = root / "src"
            out = root / "j"
            classes = root / "classes"
            src.mkdir()
            classes.mkdir()
            _ = (src / "consts.py").write_text(
                "\n".join(
                    (
                        "AF_INET: int = 2",
                        "ERR: int = -1",
                        "READY: bool = True",
                        "TIMEOUT: float = 1.5",
                        "OFFSET: float = -0.5",
                        'LABEL: str = "tcp"',
                        'CRLF: bytes = b"\\r\\n"',
                        "",
                        "def own_sum() -> int:",
                        "    return AF_INET + ERR",
                        "",
                    )
                ),
                encoding="utf-8",
            )
            _ = (src / "reader.py").write_text(
                "\n".join(
                    (
                        "import consts",
                        "from consts import AF_INET, CRLF, LABEL, OFFSET, READY, TIMEOUT",
                        "from consts import ERR as ERROR_CODE",
                        "",
                        "def total_timeout() -> float:",
                        "    return TIMEOUT + OFFSET",
                        "",
                        "def summary() -> str:",
                        "    if READY and AF_INET > ERROR_CODE:",
                        '        return f"{LABEL}:{consts.AF_INET}:{AF_INET}:{ERROR_CODE}:{consts.own_sum()}:{len(CRLF)}"',
                        '    return "bad"',
                        "",
                    )
                ),
                encoding="utf-8",
            )
            _ = (root / "AndroidManifest.xml").write_text("<manifest />", encoding="utf-8")
            _alias_catalog(root / "jars.db")
            self.assertEqual(compile_project(root), 0)
            out = root / ".py2apk" / "j"
            for j_path in sorted(out.rglob("*.j")):
                assembled = subprocess.run(  # noqa: S603
                    [java_bin, "-jar", str(jasmin_jar), "-d", str(classes), str(j_path)],
                    check=True,
                    capture_output=True,
                    text=True,
                )
                self.assertEqual(assembled.stderr, "", assembled.stderr)
            driver = root / "Driver.java"
            _ = driver.write_text(
                "\n".join(
                    (
                        "public class Driver {",
                        "    public static void main(String[] args) {",
                        "        String s = reader.summary();",
                        '        if (!s.equals("tcp:2:2:-1:1:2")) throw new AssertionError(s);',
                        '        if (reader.total_timeout() != 1.0f) throw new AssertionError("float");',
                        '        if (consts.CRLF.length != 2 || consts.CRLF[0] != 13 || consts.CRLF[1] != 10) throw new AssertionError("crlf");',
                        '        System.out.println("JVM_CONST_OK");',
                        "    }",
                        "}",
                    )
                ),
                encoding="utf-8",
            )
            subprocess.run(  # noqa: S603
                [javac_bin, "-cp", str(classes), str(driver), "-d", str(classes)],
                check=True,
            )
            run = subprocess.run(  # noqa: S603
                [java_bin, "-Xverify:all", "-cp", str(classes), "Driver"],
                check=True,
                capture_output=True,
                text=True,
            )
            self.assertEqual(run.stdout.strip(), "JVM_CONST_OK")


_SOCKET_LOOPBACK_CLIENT = "\n".join(
    (
        "import _socket",
        "import socket",
        "",
        "def round_trip_ip(ip: str) -> str:",
        "    return socket.inet_ntoa(socket.inet_aton(ip))",
        "",
        "def parse_ip(ip: str) -> bytes:",
        "    return socket.inet_aton(ip)",
        "",
        "def format_ip(raw: bytes) -> str:",
        "    return socket.inet_ntoa(raw)",
        "",
        "def constants_sum() -> int:",
        "    return socket.AF_INET + socket.AF_INET6 + socket.SOCK_STREAM + socket.SOCK_DGRAM",
        "",
        "def make_error(msg: str) -> socket.gaierror:",
        "    return socket.gaierror(msg)",
        "",
        "def make_raw_error(msg: str) -> _socket.gaierror:",
        "    return _socket.gaierror(msg)",
        "",
        "def bad_timeout(seconds: int) -> None:",
        "    with socket.socket() as s:",
        "        s.settimeout(seconds)",
        "",
        "def bad_recv(size: int) -> bytes:",
        "    with socket.socket() as s:",
        "        return s.recv(size)",
        "",
        "def exchange(host: str, port: int) -> bytes:",
        "    with socket.socket() as s:",
        "        s.settimeout(5)",
        "        s.connect(host, port)",
        '        sent = s.send(b"ping")',
        "        if sent != 4:",
        '            return b""',
        "        return s.recv(16)",
        "",
    )
)

_SOCKET_LOOPBACK_DRIVER = "\n".join(
    (
        "import java.io.IOException;",
        "import java.io.InputStream;",
        "import java.io.OutputStream;",
        "import java.net.InetAddress;",
        "import java.net.ServerSocket;",
        "import java.net.Socket;",
        "import java.net.UnknownHostException;",
        "import java.nio.charset.StandardCharsets;",
        "import java.util.concurrent.atomic.AtomicReference;",
        "",
        "public class Driver {",
        "    private static void expectIO(Runnable action, String label) {",
        "        try {",
        "            action.run();",
        '            throw new AssertionError("expected IOException: " + label);',
        "        } catch (Throwable err) {",
        "            if (!(err instanceof IOException)) {",
        '                throw new AssertionError("wrong error for " + label + ": " + err);',
        "            }",
        "        }",
        "    }",
        "",
        "    public static void main(String[] args) throws Exception {",
        '        if (!echo_client.round_trip_ip("127.0.0.1").equals("127.0.0.1")) {',
        '            throw new AssertionError("ip");',
        "        }",
        '        expectIO(() -> echo_client.parse_ip(""), "empty");',
        '        expectIO(() -> echo_client.parse_ip("evil.example"), "hostname");',
        '        expectIO(() -> echo_client.parse_ip("256.0.0.1"), "bad-octet");',
        '        expectIO(() -> echo_client.format_ip(new byte[16]), "ipv6-bytes");',
        '        expectIO(() -> echo_client.format_ip(new byte[3]), "short-bytes");',
        '        expectIO(() -> echo_client.bad_timeout(0), "timeout-zero");',
        '        expectIO(() -> echo_client.bad_timeout(-1), "timeout-neg");',
        '        expectIO(() -> echo_client.bad_timeout(2147484), "timeout-overflow");',
        '        expectIO(() -> echo_client.bad_recv(-1), "recv-neg");',
        "        if (echo_client.bad_recv(0).length != 0) {",
        '            throw new AssertionError("recv-zero");',
        "        }",
        "        if (echo_client.constants_sum() != 15) {",
        '            throw new AssertionError("consts");',
        "        }",
        '        UnknownHostException err = echo_client.make_error("no host");',
        '        UnknownHostException rawErr = echo_client.make_raw_error("no host");',
        "        if (err.getClass() != rawErr.getClass()) {",
        '            throw new AssertionError("gaierror identity mismatch");',
        "        }",
        '        if (!"no host".equals(err.getMessage())) {',
        '            throw new AssertionError("gaierror: " + err.getMessage());',
        "        }",
        '        try (ServerSocket server = new ServerSocket(0, 1, InetAddress.getByName("127.0.0.1"))) {',
        "            int port = server.getLocalPort();",
        "            AtomicReference<Throwable> serverError = new AtomicReference<>();",
        "            Thread worker = new Thread(() -> {",
        "                try (Socket client = server.accept()) {",
        "                    InputStream in = client.getInputStream();",
        "                    byte[] buf = new byte[4];",
        "                    int got = 0;",
        "                    while (got < 4) {",
        "                        int n = in.read(buf, got, 4 - got);",
        "                        if (n < 0) break;",
        "                        got += n;",
        "                    }",
        '                    String req = new String(buf, 0, got, StandardCharsets.UTF_8);',
        '                    if ("ping".equals(req)) {',
        "                        OutputStream out = client.getOutputStream();",
        '                        out.write("pong".getBytes(StandardCharsets.UTF_8));',
        "                        out.flush();",
        "                    }",
        "                } catch (Throwable exc) {",
        "                    serverError.set(exc);",
        "                }",
        "            });",
        "            worker.start();",
        '            byte[] reply = echo_client.exchange("127.0.0.1", port);',
        "            worker.join(5000);",
        "            if (serverError.get() != null) {",
        '                throw new AssertionError("server error", serverError.get());',
        "            }",
        '            String text = new String(reply, StandardCharsets.UTF_8);',
        '            if (!"pong".equals(text)) {',
        '                throw new AssertionError("reply=" + text);',
        "            }",
        "        }",
        '        System.out.println("JVM_SOCKET_OK");',
        "    }",
        "}",
    )
)


class SocketLoweringTests(unittest.TestCase):
    def test_compiles_socket_and_caches_stdlib_jasmin(self) -> None:
        from Py2APK.module_resolve import resolve_module, stdlib_root
        from Py2APK.stdlib_cache import ensure_stdlib_jasmin

        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            resolved = resolve_module("socket", root)
            self.assertEqual(resolved, stdlib_root() / "socket.py")
            cache_dir = root / "stdlib_j"
            built = ensure_stdlib_jasmin(cache=cache_dir)
            raw_j = (built / "_socket.j").read_text(encoding="utf-8")
            self.assertIn(
                "invokestatic java/net/InetAddress/getByName(Ljava/lang/String;)Ljava/net/InetAddress;",
                raw_j,
            )
            self.assertIn(
                "invokestatic java/net/InetAddress/getByAddress([B)Ljava/net/InetAddress;",
                raw_j,
            )
            wrapper_j = (built / "socket.j").read_text(encoding="utf-8")
            self.assertIn('.field public static final "AF_INET" I', wrapper_j)
            self.assertIn("putstatic socket/AF_INET I", wrapper_j)
            self.assertIn(
                "invokestatic _socket/inet_aton(Ljava/lang/String;)[B",
                wrapper_j,
            )
            project = root / "app"
            src = project / "src"
            src.mkdir(parents=True)
            _ = (project / "AndroidManifest.xml").write_text("<manifest />", encoding="utf-8")
            _ = (src / "Client.py").write_text(
                "\n".join(
                    (
                        "import socket",
                        "from socket import AF_INET, SOCK_STREAM, gaierror, inet_aton, inet_ntoa",
                        "from socket import socket as Sock",
                        "",
                        "def probe(ip: str) -> str:",
                        "    packed = socket.inet_aton(ip)",
                        "    same = inet_aton(ip)",
                        "    family = socket.AF_INET + AF_INET + SOCK_STREAM",
                        "    s1 = socket.socket()",
                        "    s1.settimeout(family)",
                        "    s1.close()",
                        "    s2 = Sock()",
                        "    s2.close()",
                        '    err = socket.gaierror("bad")',
                        '    err2 = gaierror("worse")',
                        "    if len(same) == len(packed):",
                        "        return inet_ntoa(packed) + err.getMessage() + err2.getMessage()",
                        '    return ""',
                        "",
                    )
                ),
                encoding="utf-8",
            )
            _alias_catalog(project / "jars.db")
            self.assertEqual(compile_project(project), 0)
            client_j = (project / ".py2apk" / "j" / "Client.j").read_text(encoding="utf-8")
            self.assertIn("getstatic socket/AF_INET I", client_j)
            self.assertIn("getstatic socket/SOCK_STREAM I", client_j)
            self.assertIn("invokestatic socket/inet_aton(Ljava/lang/String;)[B", client_j)
            self.assertIn("invokestatic socket/inet_ntoa([B)Ljava/lang/String;", client_j)
            self.assertIn("new _socket/socket", client_j)
            self.assertIn("new _socket/gaierror", client_j)

    def test_rejects_unsupported_socket_apis(self) -> None:
        from Py2APK.compiler_j import compile_py2j, index_project_types
        from Py2APK.jar_index import JarCatalog
        from Py2APK.module_resolve import stdlib_root

        cases = (
            (
                "from_import_bind",
                "from socket import bind\n\ndef run() -> None:\n    pass\n",
                "unsupported import socket.bind",
            ),
            (
                "method_bind",
                'import socket\n\ndef run() -> None:\n    s = socket.socket()\n    s.bind("127.0.0.1", 80)\n',
                "unknown method signature",
            ),
            (
                "method_listen",
                "import socket\n\ndef run() -> None:\n    s = socket.socket()\n    s.listen(1)\n",
                "unknown method signature",
            ),
            (
                "method_makefile",
                "import socket\n\ndef run() -> None:\n    s = socket.socket()\n    s.makefile()\n",
                "unknown method signature",
            ),
        )
        stdlib_files = [stdlib_root() / "_socket.py", stdlib_root() / "socket.py"]
        for label, source, expected in cases:
            with self.subTest(case=label), tempfile.TemporaryDirectory() as temporary:
                root = Path(temporary)
                src = root / "src"
                src.mkdir()
                host = src / "Host.py"
                _ = host.write_text(source, encoding="utf-8")
                db = root / "jars.db"
                _alias_catalog(db)
                project = index_project_types(src, stdlib_files)
                catalog = JarCatalog(db)
                try:
                    with self.assertRaises(JasminCompilerError) as raised:
                        _ = compile_py2j(host, root / "Host.j", catalog, project)
                    self.assertIn(expected, str(raised.exception))
                finally:
                    catalog.close()

    def test_disambiguates_root_and_packaged_class_output_filenames(self) -> None:
        with tempfile.TemporaryDirectory() as temporary:
            project = Path(temporary) / "app"
            src = project / "src"
            pkg = src / "pkg"
            pkg.mkdir(parents=True)
            _ = (project / "AndroidManifest.xml").write_text("<manifest />", encoding="utf-8")
            _ = (src / "Foo.py").write_text(
                'class Foo:\n    def tag(self) -> str:\n        return "root"\n',
                encoding="utf-8",
            )
            _ = (pkg / "mod.py").write_text(
                'def helper() -> int:\n    return 1\n\nclass Foo:\n    def tag(self) -> str:\n        return "pkg"\n',
                encoding="utf-8",
            )
            _alias_catalog(project / "jars.db")
            self.assertEqual(compile_project(project), 0)
            out = project / ".py2apk" / "j"
            root_j = (out / "Foo.j").read_text(encoding="utf-8")
            pkg_j = (out / "pkg" / "pkg$mod$Foo.j").read_text(encoding="utf-8")
            self.assertIn(".class public Foo", root_j)
            self.assertIn(".class public pkg/mod/Foo", pkg_j)
            self.assertFalse((out / "pkg" / "Foo.j").exists())

    def test_jvm_round_trip_socket_loopback(self) -> None:
        import subprocess

        from _compile_helpers import _compile_and_assemble, _run_verified_class

        tools = _find_jvm_tools()
        if tools is None:
            self.skipTest("jasmin, javac, or java not available")
        jasmin_jar, javac_bin, java_bin = tools
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            classes = _compile_and_assemble(
                root, {"echo_client.py": _SOCKET_LOOPBACK_CLIENT}, jasmin_jar, java_bin
            )
            driver = root / "Driver.java"
            _ = driver.write_text(_SOCKET_LOOPBACK_DRIVER, encoding="utf-8")
            _ = subprocess.run(  # noqa: S603
                [javac_bin, "-cp", str(classes), str(driver), "-d", str(classes)],
                check=True,
            )
            run = _run_verified_class(java_bin, classes, "Driver")
            self.assertEqual(run.stdout.strip(), "JVM_SOCKET_OK")

    def test_jvm_round_trip_parse_float_errors(self) -> None:
        import subprocess

        from _compile_helpers import _compile_and_assemble, _run_verified_class

        tools = _find_jvm_tools()
        if tools is None:
            self.skipTest("jasmin, javac, or java not available")
        jasmin_jar, javac_bin, java_bin = tools
        bad_inputs = ("", ".", "1__0", "1e", "1e+", "1_", "1.2_", "_1", "1e_2", "abc")
        source = (
            "def try_parse(raw: str) -> str:\n"
            "    try:\n"
            "        return str(float(raw))\n"
            "    except ValueError as err:\n"
            '        return "ERR:" + str(err)\n'
        )
        driver_lines = [
            "public class Driver {",
            "    public static void main(String[] args) {",
        ]
        for idx, raw in enumerate(bad_inputs):
            escaped = raw.replace("\\", "\\\\").replace('"', '\\"')
            driver_lines.append(
                f'        System.out.println("{idx}=" + parse_case.try_parse("{escaped}"));'
            )
        driver_lines.extend(
            [
                "        boolean nullBad = false;",
                "        try {",
                "            py2apk.parse_float(null);",
                "        } catch (ClassCastException exc) {",
                "            nullBad = true;",
                "        }",
                '        System.out.println("null=" + nullBad);',
                "    }",
                "}",
            ]
        )
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary)
            classes = _compile_and_assemble(
                root, {"parse_case.py": source}, jasmin_jar, java_bin
            )
            driver = root / "Driver.java"
            _ = driver.write_text("\n".join(driver_lines) + "\n", encoding="utf-8")
            _ = subprocess.run(  # noqa: S603
                [javac_bin, "-cp", str(classes), str(driver), "-d", str(classes)],
                check=True,
            )
            run = _run_verified_class(java_bin, classes, "Driver")
            lines = dict(
                line.split("=", 1) for line in run.stdout.strip().splitlines()
            )
            for idx, raw in enumerate(bad_inputs):
                self.assertEqual(
                    lines[str(idx)],
                    f"ERR:could not convert string to float: {raw!r}",
                    f"raw={raw!r}",
                )
            self.assertEqual(lines["null"], "true")


class TypeNameResolutionTests(unittest.TestCase):
    def test_dotted_module_exception_and_nested_java_class(self) -> None:
        source = (
            "import requests\n"
            "from java.util import Map\n\n"
            "def catch_timeout() -> str:\n"
            "    try:\n"
            "        return 'ok'\n"
            "    except requests.exceptions.Timeout:\n"
            "        return 'timeout'\n"
            "    except requests.exceptions.JSONDecodeError:\n"
            "        return 'json'\n\n"
            "def entry_type(item: Map.Entry) -> Map.Entry:\n"
            "    return item\n"
        )
        jasmin = _compiled_with_stdlib(source)
        self.assertIn(".catch requests/exceptions/Timeout", jasmin)
        self.assertIn(".catch json/JSONDecodeError", jasmin)
        self.assertIn("Ljava/util/Map$Entry;", jasmin)

    def test_unknown_type_in_known_python_module_fails_with_location(self) -> None:
        cases = {
            "asyncio_nope": (
                "import asyncio\n\n"
                "def check() -> int:\n"
                "    try:\n"
                "        return 1\n"
                "    except asyncio.Nope:\n"
                "        return 0\n",
                ":6:",
                "asyncio.Nope",
            ),
            "requests_exceptions_nope": (
                "import requests\n\n"
                "def check() -> int:\n"
                "    try:\n"
                "        return 1\n"
                "    except requests.exceptions.Nope:\n"
                "        return 0\n",
                ":6:",
                "requests.exceptions.Nope",
            ),
        }
        for label, (source, line_marker, name) in cases.items():
            with self.subTest(case=label):
                with self.assertRaises(JasminCompilerError) as context:
                    _ = _compiled_with_stdlib(source)
                message = str(context.exception)
                self.assertIn(line_marker, message)
                self.assertIn(name, message)
