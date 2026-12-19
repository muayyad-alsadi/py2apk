"""Write type stubs for every Java class that a project can import.

Each Java package becomes ``typings/<package>/__init__.pyi``. A nested class
such as ``AlertDialog.Builder`` stays inside its outer class. The stubs agree
with the compiler: where it accepts a ``lambda`` for an interface, or a
``str`` for a ``CharSequence``, the stub accepts it too.
"""

from __future__ import annotations

import keyword
import re
import sys
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

from Py2APK.jar_index import JarCatalog, JavaClass, JavaMethod

# Change this number when the text of the stubs changes.
STUBS_VERSION = 1
STAMP = ".py2apk"
MARK = "# Written by py2apk. Run `py2apk stubs` to write it again.\n"

_OBJECT = "java/lang/Object"
_SIMPLE_TYPES = {
    "V": "None",
    "Z": "_b.bool",
    "B": "_b.int",
    "S": "_b.int",
    "I": "_b.int",
    "J": "_b.int",
    "F": "_b.float",
    "D": "_b.float",
    "C": "_b.str",
    "[B": "_b.bytes",
    "Ljava/lang/String;": "_b.str",
}
# The other Python values that the compiler accepts for a Java parameter.
_ALSO_ACCEPTED = {
    "java/lang/CharSequence": "_b.str",
    "java/lang/Comparable": "_b.str",
    "java/io/Serializable": "_b.str",
    "java/lang/Iterable": "_b.list[_t.Any]",
    "java/util/Collection": "_b.list[_t.Any]",
    "java/util/List": "_b.list[_t.Any]",
    "java/util/ArrayList": "_b.list[_t.Any]",
    "java/util/Map": "_b.dict[_t.Any, _t.Any]",
    "java/util/Set": "_b.set[_t.Any]",
    "java/util/Iterator": "_abc.Iterator[_t.Any]",
}
# Java finds the result type of these methods from the place of the call.
_GENERIC_RESULTS = {"findViewById", "requireViewById"}
# Android calls a method with such a name, and an app overrides it.
_CALLBACK = re.compile(r"(on|do|handle|dispatch|should)[A-Z]")
_CONTAINERS = {"java/util/Collection", "java/util/Map"}


def write_stubs(project_root: Path) -> int:
    """Write ``typings/`` from ``jars.db``, when the database is newer."""
    database = project_root / "jars.db"
    if not database.is_file():
        print("jars.db is missing. Run py2apk fetch_jars.", file=sys.stderr)
        return 1
    typings = project_root / "typings"
    stamp = typings / STAMP
    state = f"{STUBS_VERSION} {database.stat().st_mtime_ns}\n"
    if stamp.is_file() and stamp.read_text(encoding="utf-8") == state:
        return 0
    catalog = JarCatalog(database)
    try:
        classes = catalog.every_class()
    finally:
        catalog.close()
    _remove_old_stubs(typings)
    for package, text in _render_packages(classes):
        destination = typings / package / "__init__.pyi"
        destination.parent.mkdir(parents=True, exist_ok=True)
        _ = destination.write_text(text, encoding="utf-8")
    typings.mkdir(exist_ok=True)
    _ = stamp.write_text(state, encoding="utf-8")
    return 0


def _remove_old_stubs(typings: Path) -> None:
    """Delete the stubs that this module wrote. Keep a stub that a person wrote."""
    for stub in typings.rglob("__init__.pyi"):
        with stub.open(encoding="utf-8") as lines:
            written_here = lines.readline() == MARK
        if written_here:
            stub.unlink()


def _render_packages(classes: dict[str, JavaClass]) -> Iterator[tuple[str, str]]:
    """Yield each package path with the text of its stub."""
    nested: dict[str, list[str]] = {}
    packages: dict[str, list[str]] = {}
    for internal in classes:
        if not _importable(internal):
            continue
        outer, dollar, _name = internal.rpartition("$")
        if dollar and outer in classes:
            nested.setdefault(outer, []).append(internal)
        elif not dollar:
            packages.setdefault(internal.rpartition("/")[0], []).append(internal)
    for package, members in packages.items():
        writer = _PackageWriter(classes, nested)
        blocks = ["\n".join(writer.class_lines(name)) for name in members]
        yield package, "\n\n".join([MARK + writer.header(), *blocks]) + "\n"


def _importable(internal: str) -> bool:
    """Return whether Python can name the class. The JVM allows more names."""
    parts = re.split(r"[/$]", internal)
    return "/" in internal and all(map(_is_name, parts))


def _is_name(name: str) -> bool:
    return name.isidentifier() and not keyword.iskeyword(name)


@dataclass
class _PackageWriter:
    """Write the classes of one package, and collect the modules they name.

    A member of a class hides a module name, because ``File`` has a method
    ``list``. So each type is written with a prefix that no member has.
    """

    classes: dict[str, JavaClass]
    nested: dict[str, list[str]]
    modules: set[str] = field(default_factory=set)

    def header(self) -> str:
        lines = [
            "import builtins as _b",
            "import collections.abc as _abc",
            "import typing as _t",
        ]
        lines.extend(
            f"import {module.replace('/', '.')} as {_alias(module)}"
            for module in sorted(self.modules)
        )
        return "\n".join(lines)

    def class_lines(self, internal: str) -> list[str]:
        java = self.classes[internal]
        bases = ", ".join(self._bases(java))
        lines = [f"class {re.split(r'[/$]', internal)[-1]}({bases}):"]
        for inner in self.nested.get(internal, []):
            lines.extend(f"    {line}" for line in self.class_lines(inner))
        inner_names = {name.rpartition("$")[2] for name in self.nested.get(internal, [])}
        lines.extend(
            f"    {name}: {self.result(descriptor)}"
            for name, descriptor in java.fields
            if _is_name(name) and name not in inner_names
        )
        lines.extend(self._methods(java))
        if internal in _CONTAINERS:
            lines.append("    def __contains__(self, item: _b.object, /) -> _b.bool: ...")
        if len(lines) == 1:
            lines.append("    ...")
        return lines

    def _bases(self, java: JavaClass) -> list[str]:
        if java.internal == _OBJECT:
            return ["_b.object"]
        if java.internal == "java/lang/Throwable":
            return [self.name(_OBJECT), "_b.Exception"]
        parents = [
            parent
            for parent in (java.super_name or _OBJECT, *java.interfaces)
            if parent in self.classes and _importable(parent)
        ]
        # A base that another base already has would give an invalid order.
        needed = [
            parent
            for parent in dict.fromkeys(parents)
            if not any(
                parent in self._ancestors(other) for other in parents if other != parent
            )
        ]
        return [self.name(parent) for parent in needed] or ["_b.object"]

    def _ancestors(self, internal: str) -> set[str]:
        found: set[str] = set()
        waiting = [internal]
        while waiting:
            java = self.classes.get(waiting.pop())
            if java is None:
                continue
            for parent in (java.super_name or _OBJECT, *java.interfaces):
                if parent not in found:
                    found.add(parent)
                    waiting.append(parent)
        return found

    def _methods(self, java: JavaClass) -> Iterator[str]:
        groups: dict[str, dict[str, bool]] = {}
        results: dict[str, set[str]] = {}
        for method in java.methods:
            name = "__init__" if method.name == "<init>" else method.name
            if _is_name(name):
                line = f"def {name}({self._parameters(java, method)})"
                result = self._method_result(method)
                results.setdefault(name, set()).add(result)
                groups.setdefault(name, {})[f"{line} -> {result}: ..."] = method.is_static
        for name, signatures in groups.items():
            if len(signatures) > 1 and _CALLBACK.match(name):
                # An app overrides one of them. Python would ask for all.
                result = " | ".join(sorted(results[name]))
                yield f"    def {name}(self, *args: _t.Any, **kwargs: _t.Any) -> {result}: ..."
                continue
            for signature, is_static in signatures.items():
                if len(signatures) > 1:
                    yield "    @_t.overload"
                if is_static:
                    yield "    @_b.staticmethod"
                yield f"    {signature}"

    def _method_result(self, method: JavaMethod) -> str:
        result = self.result(method.result)
        return "_t.Any" if method.name in _GENERIC_RESULTS else result

    def _parameters(self, java: JavaClass, method: JavaMethod) -> str:
        """Return the parameter list of ``method``.

        An app overrides a callback with its own parameter names, so these
        have no names. Their types accept ``None`` without a need to repeat it
        in the app. Every other Java reference can be ``None``.
        """
        callback = bool(_CALLBACK.match(method.name))
        unnamed = callback or (java.is_interface and not method.is_static)
        names = method.parameter_names
        if len(set(names)) != len(method.parameters) or not all(map(_is_name, names)):
            names = tuple(f"arg{index}" for index in range(len(method.parameters)))
        extra = "_t.Any" if callback else "" if unnamed else "None"
        items = [] if method.is_static else ["self"]
        for name, descriptor in zip(names, method.parameters, strict=True):
            types = [self.result(descriptor)] if callback else self.accepted(descriptor)
            if extra and descriptor.startswith(("L", "[")):
                types.append(extra)
            items.append(f"{name}: {' | '.join(types)}")
        if unnamed and method.parameters:
            items.append("/")
        return ", ".join(items)

    def accepted(self, descriptor: str) -> list[str]:
        """Return the types that a parameter accepts."""
        if descriptor == f"L{_OBJECT};":
            return ["_b.object"]
        if descriptor.startswith(("[L", "[[")):
            # A list of one type is not a list of its base. A sequence is.
            return [f"_abc.Sequence[{' | '.join(self.accepted(descriptor[1:]))}]"]
        types = [self.result(descriptor)]
        internal = descriptor[1:-1]
        also = _ALSO_ACCEPTED.get(internal) if descriptor.startswith("L") else None
        if also is not None:
            types.append(also)
        java = self.classes.get(internal)
        if java is not None and java.is_interface:
            types.extend(self._lambdas(java))
        return types

    def _lambdas(self, java: JavaClass) -> Iterable[str]:
        """Yield the function types that can replace the interface ``java``."""
        methods = [method for method in java.methods if not method.is_static]
        counts = [len(method.parameters) for method in methods]
        for method in methods:
            if counts.count(len(method.parameters)) == 1:
                parameters = ", ".join(map(self.result, method.parameters))
                yield f"_abc.Callable[[{parameters}], _t.Any]"

    def result(self, descriptor: str) -> str:
        """Return the type of a value that comes from Java."""
        simple = _SIMPLE_TYPES.get(descriptor)
        if simple is not None:
            return simple
        if descriptor.startswith("["):
            return f"_b.list[{self.result(descriptor[1:])}]"
        internal = descriptor[1:-1]
        known = internal in self.classes and _importable(internal)
        if internal == _OBJECT or not known:
            return "_t.Any"
        return self.name(internal)

    def name(self, internal: str) -> str:
        package, _slash, name = internal.rpartition("/")
        self.modules.add(package)
        return f"{_alias(package)}.{name.replace('$', '.')}"


def _alias(package: str) -> str:
    return "_" + package.replace("_", "__").replace("/", "_")
