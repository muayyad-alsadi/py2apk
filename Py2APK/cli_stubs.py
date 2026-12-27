"""Write type stubs for the Java classes that a project can import.

The stubs of a jar depend only on that jar. So they are written one time,
beside the jar in the cache, and every project shares them. ``typings/`` in a
project holds only symlinks to them.

Each Java package becomes ``<package>/__init__.pyi``. A nested class such as
``AlertDialog.Builder`` stays inside its outer class. The stubs agree with the
compiler: where it accepts a ``lambda`` for an interface, or a ``str`` for a
``CharSequence``, the stub accepts it too.
"""

from __future__ import annotations

import glob
import keyword
import os
import re
import shutil
import sys
import tempfile
from collections.abc import Iterable, Iterator
from dataclasses import dataclass, field
from pathlib import Path

from Py2APK.classfile import CAN_BE_NULL, NOT_NULL
from Py2APK.jar_index import (
    JavaClass,
    JavaMethod,
    dex_jars,
    jar_classes,
    library_jars,
    missing_jar,
)

# Change this number when the text of the stubs changes.
STUBS_VERSION = 4
STAMP = ".py2apk"
MARK = "# Written by py2apk. Do not edit it: the projects share this file.\n"
_PY2APK_STUB = (
    MARK
    + """from collections.abc import Awaitable, Callable, Generator
from typing import Any, Generic, TypeVar

_T = TypeVar("_T")


class Error(Exception):
    cause: BaseException | None

    def __init__(self, message: str = "") -> None: ...


class Promise(Awaitable[_T], Generic[_T]):
    def __init__(self) -> None: ...
    def complete(self, value: _T) -> None: ...
    def fail(self, error: BaseException) -> None: ...
    def get(self) -> _T: ...
    def is_done(self) -> bool: ...
    def done(self) -> bool: ...
    def cancel(self) -> bool: ...
    def cancelled(self) -> bool: ...
    def result(self) -> _T: ...
    def exception(self) -> BaseException | None: ...
    def add_done_callback(self, callback: Callable[[Any], None]) -> None: ...
    def __await__(self) -> Generator[Any, None, _T]: ...


def resolved(value: _T) -> Promise[_T]: ...
def rejected(error: BaseException) -> Promise[Any]: ...
def submit(task: Callable[[], None]) -> None: ...
"""
)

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
    # The compiler reads `int | None` as Integer.
    "Ljava/lang/Integer;": "_b.int | None",
    "Ljava/lang/Long;": "_b.int | None",
    "Ljava/lang/Float;": "_b.float | None",
    "Ljava/lang/Double;": "_b.float | None",
    "Ljava/lang/Boolean;": "_b.bool | None",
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
    """Link ``typings/`` to the shared stubs of the jars of this project."""
    database = project_root / "jars.db"
    if not database.is_file():
        print("jars.db is missing. Run py2apk fetch_jars.", file=sys.stderr)
        return 1
    missing = missing_jar(database)
    if missing is not None:
        print(f"{missing} is missing. Run py2apk fetch_jars.", file=sys.stderr)
        return 1
    roots = [jar_stubs(jar) for jar in (*library_jars(database), *dex_jars(database))]
    typings = project_root / "typings"
    stamp = typings / STAMP
    state = "".join(f"{root}\n" for root in roots) + f"py2apk-{STUBS_VERSION}\n"
    if stamp.is_file() and stamp.read_text(encoding="utf-8") == state:
        return 0
    _remove_old_stubs(typings)
    typings.mkdir(exist_ok=True)
    _link_stubs(roots, typings)
    py2apk_stub = typings / "py2apk.pyi"
    if not py2apk_stub.exists():
        _ = py2apk_stub.write_text(_PY2APK_STUB, encoding="utf-8")
    _ = stamp.write_text(state, encoding="utf-8")
    return 0


def jar_stubs(jar_path: Path) -> Path:
    """Return the folder with the stubs of one jar. Write it when it is missing."""
    jar = jar_path.resolve()
    folder = jar.with_suffix(f".stubs-{STUBS_VERSION}")
    if folder.is_dir() and folder.stat().st_mtime_ns >= jar.stat().st_mtime_ns:
        return folder
    # Another project can do the same now. So write aside, and rename once.
    aside = Path(tempfile.mkdtemp(prefix=f"{jar.stem}.", suffix=".part", dir=jar.parent))
    try:
        for package, text in _render_packages(jar_classes(jar)):
            destination = aside / package / "__init__.pyi"
            destination.parent.mkdir(parents=True, exist_ok=True)
            _ = destination.write_text(text, encoding="utf-8")
        aside.chmod(0o755)
        os.utime(aside)
        for old in jar.parent.glob(f"{glob.escape(jar.stem)}.stubs-*"):
            shutil.rmtree(old, ignore_errors=True)
        _ = aside.rename(folder)
    except OSError:
        # The other project was first. Its folder has the same content.
        if not folder.is_dir():
            raise
    finally:
        shutil.rmtree(aside, ignore_errors=True)
    return folder


def _link_stubs(sources: list[Path], target: Path) -> None:
    """Link each name in ``sources`` below ``target``.

    A package of one jar is one link. When many jars have the same package,
    its folder is real, and its ``__init__.pyi`` has the classes of them all.
    """
    found: dict[str, list[Path]] = {}
    for source in sources:
        for entry in sorted(source.iterdir()):
            found.setdefault(entry.name, []).append(entry)
    for name, entries in found.items():
        place = target / name
        if len(entries) == 1 and not place.exists():
            place.symlink_to(entries[0])
        elif name == "__init__.pyi":
            _ = place.write_text(_merged(entries), encoding="utf-8")
        else:
            place.mkdir(exist_ok=True)
            _link_stubs(entries, place)


def _merged(stubs: list[Path]) -> str:
    """Return one stub with the imports and the classes of ``stubs``."""
    imports: dict[str, None] = {}
    classes: list[str] = []
    for stub in stubs:
        header, _line, body = stub.read_text(encoding="utf-8").partition("\n\n")
        imports.update(dict.fromkeys(header.splitlines()))
        classes.append(body.rstrip("\n"))
    return "\n\n".join(["\n".join(imports), *classes]) + "\n"


def _remove_old_stubs(typings: Path) -> None:
    """Delete what this module wrote. Keep a stub that a person wrote."""
    for folder, names, files in os.walk(typings, topdown=False):
        for name in (*names, *files):
            path = Path(folder, name)
            if _is_ours(path):
                path.unlink()
        if Path(folder) != typings and not any(Path(folder).iterdir()):
            Path(folder).rmdir()


def _is_ours(path: Path) -> bool:
    if path.is_symlink():
        target = path.readlink()
        # An older py2apk also linked its own ``re.py``.
        return ".stubs-" in str(target) or target.parts[-2:] == ("stdlib", "re.py")
    if path.name not in ("__init__.pyi", "py2apk.pyi"):
        return False
    with path.open(encoding="utf-8") as lines:
        return lines.readline().startswith("# Written by py2apk.")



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
        blocks = [
            "\n".join([*writer.class_lines(name), writer.argument_alias(classes[name])])
            for name in members
        ]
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
            lines.append(f"    {self.argument_alias(self.classes[inner])}")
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
            if _importable(parent)
        ]
        if len(parents) > 1:
            parents = [parent for parent in parents if parent != _OBJECT]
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
        if method.name in _GENERIC_RESULTS:
            return "_t.Any"
        return self.given(method.result, method.nullness[-1])

    def given(self, descriptor: str, mark: str) -> str:
        """Return the type of a value that Java gives to Python.

        Without an annotation nobody knows if it can be null. As in Kotlin,
        the app decides if it wants to test such a value.
        """
        result = self.result(descriptor)
        if mark == NOT_NULL:
            return result.removesuffix(" | None")
        can_be_null = mark == CAN_BE_NULL and descriptor.startswith(("L", "["))
        return f"{result} | None" if can_be_null and "None" not in result else result

    def _parameters(self, java: JavaClass, method: JavaMethod) -> str:
        """Return the parameter list of ``method``.

        Each Java reference can be ``None``, unless `@NonNull` says no. An app
        overrides a callback with its own parameter names, so these have no
        names. There, only `@Nullable` asks the app to accept ``None``.
        """
        callback = bool(_CALLBACK.match(method.name))
        unnamed = callback or (java.is_interface and not method.is_static)
        names = method.parameter_names
        if len(set(names)) != len(method.parameters) or not all(map(_is_name, names)):
            names = tuple(f"arg{index}" for index in range(len(method.parameters)))
        unknown = "_t.Any" if callback else "" if unnamed else "None"
        items = [] if method.is_static else ["self"]
        for name, descriptor, mark in zip(
            names, method.parameters, method.nullness[:-1], strict=True
        ):
            types = [self.result(descriptor)] if callback else self.accepted(descriptor)
            if mark == NOT_NULL:
                types[0] = types[0].removesuffix(" | None")
            extra = {NOT_NULL: "", CAN_BE_NULL: "None"}.get(mark, unknown)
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
        internal = descriptor[1:-1]
        if not descriptor.startswith("L") or descriptor in _SIMPLE_TYPES:
            return [self.result(descriptor)]
        if not _importable(internal):
            return ["_t.Any"]
        outer, _dot, name = self.name(internal).rpartition(".")
        types = [f"{outer}._{name}"]
        also = _ALSO_ACCEPTED.get(internal)
        return types if also is None else [*types, also]

    def argument_alias(self, java: JavaClass) -> str:
        """Return the line that names what a parameter of type ``java`` accepts.

        Another jar cannot see if ``java`` is an interface. So the jar that
        has the class says it, and each parameter uses that name.
        """
        types = [self.name(java.internal)]
        if java.is_interface:
            types.extend(self._lambdas(java))
        name = re.split(r"[/$]", java.internal)[-1]
        return f"_{name}: _t.TypeAlias = {' | '.join(types)}"

    def _lambdas(self, java: JavaClass) -> Iterable[str]:
        """Yield the function types that can replace the interface ``java``."""
        methods = [method for method in java.methods if not method.is_static]
        counts = [len(method.parameters) for method in methods]
        for method in methods:
            if counts.count(len(method.parameters)) == 1:
                parameters = ", ".join(
                    map(self.given, method.parameters, method.nullness[:-1])
                )
                yield f"_abc.Callable[[{parameters}], _t.Any]"

    def result(self, descriptor: str) -> str:
        """Return the type of a value that comes from Java."""
        simple = _SIMPLE_TYPES.get(descriptor)
        if simple is not None:
            return simple
        if descriptor.startswith("["):
            return f"_b.list[{self.result(descriptor[1:])}]"
        internal = descriptor[1:-1]
        if internal == _OBJECT or not _importable(internal):
            return "_t.Any"
        return self.name(internal)

    def name(self, internal: str) -> str:
        package, _slash, name = internal.rpartition("/")
        self.modules.add(package)
        return f"{_alias(package)}.{name.replace('$', '.')}"


def _alias(package: str) -> str:
    return "_" + package.replace("_", "__").replace("/", "_")
