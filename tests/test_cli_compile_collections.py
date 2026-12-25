from __future__ import annotations

import tempfile
import unittest
from pathlib import Path

from _compile_helpers import (
    _alias_catalog,
    _collection_catalog,
    _compiled_class,
    _compiled_indexed,
)

from Py2APK.compiler_j import JasminCompilerError, compile_py2j
from Py2APK.jar_index import JarCatalog


class NumberKeyTests(unittest.TestCase):
    def test_finds_the_form_of_a_key_only_when_types_can_differ(self) -> None:
        cases = (
            ("d: dict[object, int], k: object", "d[k]", True),
            ("d: dict[object, int], k: object", "d.get(k)", True),
            ("d: dict[int, int], k: float", "d.get(k)", True),
            ("d: dict[int, int], k: object", "k in d", True),
            ("d: set[int], k: float", "k in d", True),
            ("d: set[object], k: int", "d.add(k)", True),
            ("d: dict[object, int], k: object", "{k: 1, **d}", True),
            ("d: dict[object, int], k: str", "d[k]", False),
            ("d: dict[int, int], k: int", "d[k]", False),
            ("d: dict[str, int], k: str", "d.get(k, 0)", False),
            ("d: set[int], k: int", "k in d", False),
            ("d: set[int], k: int", "d.add(k)", False),
            ("d: dict[double, int], k: int", "d[k]", False),
        )
        for parameters, text, wanted in cases:
            with self.subTest(parameters=parameters, text=text):
                source = f"def run({parameters}) -> None:\n    print({text})\n"
                if ".add(" in text:
                    source = source.replace(f"print({text})", text)
                body = _compiled_class(source, collections=True)
                self.assertEqual("py2apk/find_key(" in body, wanted)


class AliasLoweringTests(unittest.TestCase):
    def test_lowers_lists_and_maps(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            database = root / "jars.db"
            _alias_catalog(database)
            _collection_catalog(database)
            source = root / "src" / "Host.py"
            source.parent.mkdir(parents=True)
            _ = source.write_text(
                "\n".join(
                    (
                        "from android.app import Activity",
                        "",
                        "class Host(Activity):",
                        "    def direct(self) -> None:",
                        '        self.requestPermissions(["android.permission.ACCESS_COARSE_LOCATION"], 1)',
                        "",
                        "    def stored(self) -> None:",
                        '        items = ["a", "b"]',
                        "        count = len(items)",
                        "        numbers = [1, 2, 3]",
                        '        pairs = {"a": 1}',
                        "",
                        "    def changed(self) -> None:",
                        '        values = ["a", "b"]',
                        '        values.append("c")',
                        "        if not values:",
                        "            pass",
                        "        self.requestPermissions(values, 1)",
                        "",
                    )
                )
            )
            output = root / ".py2apk" / "j" / "Host.j"
            catalog = JarCatalog(database)
            try:
                compile_py2j(source, output, catalog, {})
            finally:
                catalog.close()
            jasmin = output.read_text()
            direct = jasmin.split(".method public direct", 1)[1].split(
                ".end method", 1
            )[0]
            stored = jasmin.split(".method public stored", 1)[1].split(
                ".end method", 1
            )[0]
            changed = jasmin.split(".method public changed", 1)[1].split(
                ".end method", 1
            )[0]
            self.assertIn("anewarray java/lang/String", direct)
            self.assertNotIn("ArrayList", direct)
            self.assertNotIn("toArray", direct)
            self.assertIn("anewarray java/lang/String", stored)
            self.assertIn("arraylength", stored)
            self.assertIn("newarray int", stored)
            self.assertIn("new java/util/LinkedHashMap", stored)
            self.assertIn(
                "invokevirtual java/util/LinkedHashMap/put(Ljava/lang/Object;Ljava/lang/Object;)Ljava/lang/Object;",
                stored,
            )
            self.assertNotIn("ArrayList", stored)
            self.assertIn("new java/util/ArrayList", changed)
            self.assertIn(
                "invokevirtual java/util/ArrayList/add(Ljava/lang/Object;)Z", changed
            )
            self.assertIn("invokevirtual java/util/ArrayList/size()I", changed)
            self.assertIn(
                "invokevirtual java/util/ArrayList/toArray([Ljava/lang/Object;)[Ljava/lang/Object;",
                changed,
            )
            self.assertIn("checkcast [Ljava/lang/String;", changed)


def _collection_source(body: str, preamble: str = "") -> str:
    lines = ["class Host:", "    def run(self) -> None:"]
    lines.extend(f"        {line}" if line else "" for line in body.splitlines())
    joined = "\n".join(lines)
    return f"{preamble}{joined}\n"


class SetLiteralTests(unittest.TestCase):
    def test_lowers_a_string_set(self) -> None:
        jasmin = _compiled_class(
            _collection_source('values = {"a", "b"}'), collections=True
        )
        self.assertIn("new java/util/HashSet", jasmin)
        self.assertEqual(
            jasmin.count(
                "invokevirtual java/util/HashSet/add(Ljava/lang/Object;)Z"
            ),
            2,
        )
        self.assertNotIn("anewarray", jasmin)
        self.assertNotIn("ArrayList", jasmin)

    def test_boxes_int_elements(self) -> None:
        jasmin = _compiled_class(
            _collection_source("values = {1, 2}"), collections=True
        )
        self.assertIn(
            "invokestatic java/lang/Integer/valueOf(I)Ljava/lang/Integer;", jasmin
        )
        self.assertEqual(jasmin.count("Integer/valueOf"), 2)

    def test_a_mixed_set_has_items_of_any_type(self) -> None:
        for values in ('{1, "a"}', "{None}"):
            source = _collection_source(f"values = {values}")
            jasmin = _compiled_class(source, collections=True)
            self.assertIn("java/util/HashSet/add", jasmin)

    def test_rejects_unpacking(self) -> None:
        with self.assertRaises(JasminCompilerError) as raised:
            _compiled_class(_collection_source("values = {*items}"), collections=True)
        self.assertIn("set unpacking is unsupported", str(raised.exception))

    def test_len_and_truth_use_size(self) -> None:
        jasmin = _compiled_class(
            _collection_source(
                "\n".join(
                    (
                        'values = {"a", "b"}',
                        "count = len(values)",
                        "if not values:",
                        "    pass",
                        "if values:",
                        "    pass",
                    )
                )
            ),
            collections=True,
        )
        self.assertIn("invokevirtual java/util/HashSet/size()I", jasmin)
        self.assertIn("ifne", jasmin)
        self.assertIn("ifeq", jasmin)

    def test_set_builtin_stays_unsupported(self) -> None:
        with self.assertRaises(JasminCompilerError) as raised:
            _compiled_class(_collection_source("values = set()"), collections=True)
        self.assertIn("unsupported builtin set", str(raised.exception))

    def test_stores_a_set_on_a_hashset_field(self) -> None:
        source = "\n".join(
            (
                "from java.util import HashSet",
                "",
                "class Host:",
                "    items: HashSet",
                "    def run(self) -> None:",
                '        self.items = {"a", "b"}',
                "",
            )
        )
        jasmin = _compiled_class(source, collections=True)
        self.assertIn("new java/util/HashSet", jasmin)
        self.assertIn("putfield Host/items Ljava/util/HashSet;", jasmin)

    def test_passes_a_set_as_object(self) -> None:
        jasmin = _compiled_class(
            _collection_source(
                "\n".join(
                    (
                        'values = {"a", "b"}',
                        "Objects.requireNonNull(values)",
                    )
                ),
                preamble="from java.util import Objects\n\n",
            ),
            collections=True,
        )
        self.assertIn(
            "invokestatic java/util/Objects/requireNonNull(Ljava/lang/Object;)Ljava/lang/Object;",
            jasmin,
        )


class SliceValueTests(unittest.TestCase):
    def test_string_step_one_uses_substring(self) -> None:
        jasmin = _compiled_class(
            _collection_source(
                "\n".join(
                    (
                        'text = "abcdefghij"',
                        "tail = text[1:]",
                        "head = text[:10]",
                        "middle = text[1:10]",
                        "whole = text[:]",
                        "neg = text[-2:]",
                        "back = text[5:2]",
                    )
                )
            )
        )
        self.assertIn("substring(II)Ljava/lang/String;", jasmin)
        self.assertIn("slice_start", jasmin)
        self.assertIn("slice_stop", jasmin)
        guard = jasmin.index("if_icmpgt")
        self.assertLess(guard, jasmin.index("substring", guard))

    def test_reversed_string_gathers_chars(self) -> None:
        jasmin = _compiled_class(_collection_source('text = "abcd"\nrev = text[::-1]\nstepped = text[::2]'))
        self.assertIn("charAt", jasmin)
        self.assertIn("newarray char", jasmin)
        self.assertIn("String/<init>([C)V", jasmin)
        self.assertNotIn("substring", jasmin)
        self.assertIn("if_icmple", jasmin)

    def test_runtime_string_step_gathers(self) -> None:
        jasmin = _compiled_class(
            _collection_source('step = 2\ntext = "abcd"\ntaken = text[::step]')
        )
        self.assertIn("charAt", jasmin)
        self.assertIn("IllegalArgumentException", jasmin)
        self.assertNotIn("substring", jasmin)

    def test_zero_step_is_rejected(self) -> None:
        with self.assertRaises(JasminCompilerError) as raised:
            _compiled_class(_collection_source('text = "abcd"\ntaken = text[::0]'))
        self.assertIn("slice step cannot be zero", str(raised.exception))

    def test_non_int_step_is_rejected(self) -> None:
        with self.assertRaises(JasminCompilerError) as raised:
            _compiled_class(_collection_source('text = "abcd"\ntaken = text[::"a"]'))
        self.assertIn("slice bound must be int", str(raised.exception))

    def test_int_array_step_one_copies(self) -> None:
        jasmin = _compiled_class(_collection_source("items = [1, 2, 3, 4]\ntaken = items[:2]"))
        self.assertIn("copyOfRange", jasmin)
        self.assertIn("slice_start", jasmin)
        self.assertNotIn("ArrayList", jasmin)

    def test_string_array_copies_and_casts(self) -> None:
        jasmin = _compiled_class(_collection_source('names = ["a", "b", "c"]\nhead = names[:2]'))
        self.assertIn("copyOfRange", jasmin)
        self.assertIn("checkcast [Ljava/lang/String;", jasmin)

    def test_array_list_slice_gathers(self) -> None:
        jasmin = _compiled_class(
            _collection_source("items = [1, 2, 3]\nitems.append(4)\ntaken = items[:2]"),
            collections=True,
        )
        self.assertIn("new java/util/ArrayList", jasmin)
        self.assertIn("add", jasmin)
        self.assertNotIn("subList", jasmin)
        self.assertNotIn("copyOfRange", jasmin)

    def test_reversed_int_array_gathers(self) -> None:
        jasmin = _compiled_class(_collection_source("items = [1, 2, 3]\nrev = items[::-1]"))
        self.assertIn("newarray int", jasmin)
        self.assertIn("iaload", jasmin)
        self.assertIn("iastore", jasmin)
        self.assertIn("if_icmple", jasmin)
        self.assertNotIn("copyOfRange", jasmin)

    def test_slice_store_lowers_on_grown_list(self) -> None:
        jasmin = _compiled_class(
            _collection_source("items = [1, 2, 3]\nxs = [4, 5]\nitems[1:3] = xs"),
            collections=True,
        )
        self.assertIn("new java/util/ArrayList", jasmin)
        self.assertIn("py2apk/list_slice_assign", jasmin)

    def test_hashset_slice_is_rejected(self) -> None:
        with self.assertRaises(JasminCompilerError) as raised:
            _compiled_class(
                _collection_source(
                    "\n".join(('values = {"a", "b"}', "taken = values[1:]"))
                ),
                collections=True,
            )
        self.assertIn(
            "subscript needs an array, a list, or a string", str(raised.exception)
        )

    def test_for_over_a_slice_does_not_copy(self) -> None:
        jasmin = _compiled_class(
            _collection_source("items = [1, 2, 3, 4]\nfor item in items[1:]:\n    pass")
        )
        self.assertNotIn("copyOfRange", jasmin)
        self.assertIn("slice_start", jasmin)

    def test_rejects_readonly_property_assign(self) -> None:
        cases = (
            (
                "instance",
                "\n".join(
                    (
                        "class Box:",
                        "    @property",
                        "    def v(self) -> int:",
                        "        return 1",
                        "def f(b: Box) -> None:",
                        "    b.v = 2",
                    )
                ),
            ),
            (
                "self",
                "\n".join(
                    (
                        "class Box:",
                        "    @property",
                        "    def v(self) -> int:",
                        "        return 1",
                        "    def f(self) -> None:",
                        "        self.v = 2",
                    )
                ),
            ),
        )
        for name, source in cases:
            with (
                self.subTest(case=name),
                self.assertRaises(JasminCompilerError) as raised,
            ):
                _compiled_indexed(source)
            self.assertIn("property 'v' has no setter", str(raised.exception))

    def test_rejects_wrong_setter_value_type(self) -> None:
        source = "\n".join(
            (
                "class Box:",
                "    _v: int",
                "    def __init__(self) -> None:",
                "        self._v = 0",
                "    @property",
                "    def v(self) -> int:",
                "        return self._v",
                "    @v.setter",
                "    def v(self, value: int) -> None:",
                "        self._v = value",
                "def f(b: Box) -> None:",
                '    b.v = "bad"',
            )
        )
        with self.assertRaises(JasminCompilerError):
            _compiled_indexed(source)

    def test_rejects_fixed_array_and_stepped_slice_assign(self) -> None:
        cases = (
            (
                "stepped",
                _collection_source("items = [1, 2, 3]\nitems[::2] = [1]"),
            ),
        )
        for name, source in cases:
            with (
                self.subTest(case=name),
                self.assertRaises(JasminCompilerError),
            ):
                _compiled_class(source, collections=True)

    def test_cross_file_property_setter(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            database = root / "jars.db"
            _alias_catalog(database)
            _collection_catalog(database)
            src = root / "src"
            src.mkdir()
            box_py = src / "Box.py"
            user_py = src / "User.py"
            _ = box_py.write_text(
                "\n".join(
                    (
                        "class Box:",
                        "    _v: int",
                        "    def __init__(self) -> None:",
                        "        self._v = 0",
                        "    @property",
                        "    def v(self) -> int:",
                        "        return self._v",
                        "    @v.setter",
                        "    def v(self, value: int) -> None:",
                        "        self._v = value * 2",
                    )
                )
                + "\n",
                encoding="utf-8",
            )
            _ = user_py.write_text(
                "\n".join(
                    (
                        "from Box import Box",
                        "def set_box(b: Box) -> None:",
                        "    b.v = 5",
                    )
                )
                + "\n",
                encoding="utf-8",
            )
            from Py2APK.compiler_j import index_project_types

            out = root / "User.j"
            project = index_project_types(src)
            catalog = JarCatalog(database)
            try:
                compile_py2j(user_py, out, catalog, project)
            finally:
                catalog.close()
            self.assertIn("invokevirtual Box/$set$v(I)V", out.read_text())

    def test_pop_and_view_rejections(self) -> None:
        operands = "a set operator needs a set or d.keys"
        rejected = {
            "d.popitem(1)": "unknown method signature java/util/LinkedHashMap.popitem",
            "s.pop(1)": "unknown method signature java/util/HashSet.pop",
            "d.items().add((1, 2))": r"dict.items\(\) has no add",
            "frozenset([1]).add(2)": r"frozenset has no add\(\)",
            "min(1, 2, default=3)": "accepts default= only with one iterable",
            "len(5)": r"len\(\) does not accept I",
            "_ = [1] + (2, 3)": r"a tuple has \+ only with another tuple",
            "_ = (1, 'a') + [2]": r"a tuple has \+ only with another tuple",
            "d.keys().add(1)": r"dict.keys\(\) has no add",
            "d.keys().union(s)": r"dict.keys\(\) has no union",
            "d.keys().pop()": r"dict.keys\(\) has no pop",
            "_ = d.values() - s": operands,
            "_ = {1} | [1]": operands,
            "_ = s | d": operands,
            "s |= [1]": operands,
            "s |= []": operands,
            "s |= {}": operands,
            "_ = s + s": "a set has the operators",
            "_ = set() | set()": "two empty sets",
        }
        for line, needle in rejected.items():
            source = f"def f(d: dict[int, int], s: set[int]) -> None:\n    {line}\n"
            with self.subTest(line=line), self.assertRaisesRegex(JasminCompilerError, needle):
                _ = _compiled_class(source, "Host", collections=True)

    def test_view_update_makes_a_new_set(self) -> None:
        source = "def f(d: dict[int, int], s: set[int]) -> None:\n    s |= {}\n"
        view = _compiled_class(source.format("d.keys()"), "Host", collections=True)
        self.assertIn("py2apk/set_union(Ljava/util/Set;Ljava/util/Collection;)", view)
        other = _compiled_class(source.format("{1}"), "Host", collections=True)
        self.assertIn("java/util/HashSet/addAll", other)

    def test_list_iadd_and_dict_merge_bytecode_and_rejections(self) -> None:
        iadd_j = _compiled_class(
            "def f() -> list[int]:\n"
            "    a = [1]\n"
            "    a += [2]\n"
            "    a *= 2\n"
            "    return a\n",
            "Host",
            collections=True,
        )
        self.assertIn("invokevirtual java/util/ArrayList/addAll", iadd_j)
        self.assertIn("invokestatic py2apk/list_irepeat(Ljava/util/ArrayList;I)V", iadd_j)

        tuple_j = _compiled_class(
            "def f() -> int:\n"
            "    t = (1, 2)\n"
            "    t += (3,)\n"
            "    return len(t)\n",
            "Host",
            collections=True,
        )
        self.assertNotIn("ArrayList/addAll", tuple_j)

        dict_j = _compiled_class(
            "def f(d: dict[str, int]) -> None:\n"
            "    d |= {'a': 1}\n",
            "Host",
            collections=True,
        )
        self.assertIn("invokeinterface java/util/Map/putAll(Ljava/util/Map;)V 2", dict_j)

        rejected = {
            "dict_and": ("def f(a: dict[str, int], b: dict[str, int]) -> None:\n    _ = a & b\n", "merge operator"),
            "dict_sub": ("def f(a: dict[str, int], b: dict[str, int]) -> None:\n    _ = a - b\n", "merge operator"),
            "dict_xor": ("def f(a: dict[str, int], b: dict[str, int]) -> None:\n    _ = a ^ b\n", "merge operator"),
            "dict_or_int": ("def f(a: dict[str, int]) -> None:\n    _ = a | 3\n", "needs two dicts"),
            "int_or_dict": ("def f(a: dict[str, int]) -> None:\n    _ = 3 | a\n", "needs two dicts"),
            "mixed_keys": ("def f(a: dict[str, int], b: dict[int, int]) -> None:\n    _ = a | b\n", "one key type"),
            "readonly_prop": (
                "class C:\n"
                "    _d: dict[str, int]\n"
                "    def __init__(self) -> None:\n        self._d = {'a': 1}\n"
                "    @property\n"
                "    def d(self) -> dict[str, int]:\n        return self._d\n"
                "def f(c: C) -> None:\n    c.d |= {'b': 2}\n",
                "has no setter",
            ),
        }
        for label, (src, needle) in rejected.items():
            with self.subTest(case=label), self.assertRaisesRegex(JasminCompilerError, needle):
                _ = _compiled_class(src, "Host", collections=True)
