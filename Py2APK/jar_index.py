"""SQLite indexes of jar members, and the project ``jars.db`` that lists the jars."""

from __future__ import annotations

import contextlib
import hashlib
import os
import sqlite3
import sys
import tempfile
import zipfile
from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from pathlib import Path

from tqdm.auto import tqdm

from Py2APK.classfile import (
    UNKNOWN,
    ClassFileError,
    ParsedClass,
    parameter_descriptors,
    parse_class,
    split_method_descriptor,
)

# Increase this when the schema or the content of a jar index changes.
INDEX_VERSION = 1

MEMBER_SCHEMA = f"""
PRAGMA user_version = {INDEX_VERSION};
CREATE TABLE IF NOT EXISTS classes (
    internal TEXT PRIMARY KEY,
    super_internal TEXT,
    is_interface INTEGER NOT NULL,
    null_default TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS class_interfaces (
    owner TEXT NOT NULL,
    interface TEXT NOT NULL
);
CREATE TABLE IF NOT EXISTS methods (
    owner TEXT NOT NULL,
    name TEXT NOT NULL,
    params TEXT NOT NULL,
    result TEXT NOT NULL,
    is_static INTEGER NOT NULL,
    opcode TEXT NOT NULL,
    param_names TEXT NOT NULL DEFAULT '',
    nullness TEXT NOT NULL DEFAULT ''
);
CREATE TABLE IF NOT EXISTS fields (
    owner TEXT NOT NULL,
    name TEXT NOT NULL,
    descriptor TEXT NOT NULL,
    is_static INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS interfaces_by_owner ON class_interfaces (owner);
CREATE INDEX IF NOT EXISTS methods_by_owner ON methods (owner, name);
CREATE INDEX IF NOT EXISTS fields_by_owner ON fields (owner, name);
"""

PROJECT_SCHEMA = """
CREATE TABLE jars (
    id INTEGER PRIMARY KEY,
    filename TEXT NOT NULL,
    coordinate TEXT,
    kind TEXT NOT NULL,
    sha256 TEXT NOT NULL
);
"""

API_CLASS_MEMBER = "<class>"
API_TABLE_VERSION = 3

API_SCHEMA = """
CREATE TABLE api_levels (
    owner TEXT NOT NULL,
    member TEXT NOT NULL,
    since INTEGER NOT NULL
);
CREATE INDEX api_levels_by_owner ON api_levels (owner, member);
"""


def api_database_path(jar_path: Path) -> Path:
    """Return ``android.api.sqlite`` beside ``android.jar``."""
    return jar_path.resolve().with_suffix(".api.sqlite")


def api_table_version(database_path: Path, *, timeout: float = 5.0) -> int:
    """Return the SQLite ``user_version`` stamp of an API table or a jar index.

    A missing file, a file without a stamp, or a file that is not a SQLite
    database reads as 0, so the caller rebuilds it. A locked file or a
    file that cannot be opened raises ``sqlite3.OperationalError``.
    ``timeout`` is the SQLite busy timeout in seconds. A lock that lasts
    longer raises ``sqlite3.OperationalError``.
    """
    if not database_path.is_file():
        return 0
    connection = sqlite3.connect(database_path, timeout=timeout)
    try:
        row = connection.execute("PRAGMA user_version").fetchone()
    except sqlite3.OperationalError:
        raise
    except sqlite3.DatabaseError:
        return 0
    finally:
        connection.close()
    return int(row[0]) if row is not None and row[0] is not None else 0


def write_api_table(rows: Sequence[tuple[str, str, int]], database_path: Path) -> None:
    """Write ``(owner, member, since)`` rows atomically to ``database_path``."""
    temporary = database_path.with_name(database_path.name + ".part")
    temporary.unlink(missing_ok=True)
    connection = sqlite3.connect(temporary)
    try:
        _ = connection.executescript(API_SCHEMA)
        _ = connection.executemany(
            "INSERT INTO api_levels (owner, member, since) VALUES (?, ?, ?)",
            rows,
        )
        _ = connection.execute(f"PRAGMA user_version = {API_TABLE_VERSION}")
        connection.commit()
    finally:
        connection.close()
    temporary.replace(database_path)


def index_jar(jar_path: Path) -> Path:
    """Write ``jar.sqlite`` beside the cached jar and return that database path.

    ``jar_path`` may be a project symlink. The database is stored next to the
    real file, in the same cache directory as a Maven ``.pom``, so the slow
    class scan runs once per cached jar.
    """
    real_jar = jar_path.resolve()
    database_path = real_jar.with_suffix(".sqlite")
    stray = jar_path.with_suffix(".sqlite")
    if stray.resolve() != database_path:
        if stray.is_file() and not database_path.is_file():
            database_path.parent.mkdir(parents=True, exist_ok=True)
            stray.replace(database_path)
        elif stray.is_file():
            stray.unlink()
    if (
        database_path.is_file()
        and database_path.stat().st_mtime_ns >= real_jar.stat().st_mtime_ns
        and _index_is_current(database_path)
    ):
        return database_path
    # Other projects read this index now. So write aside, and rename once.
    handle, name = tempfile.mkstemp(
        prefix=f"{real_jar.stem}.", suffix=".part", dir=real_jar.parent
    )
    os.close(handle)
    aside = Path(name)
    try:
        _write_index(real_jar, aside)
        aside.chmod(0o644)
        _ = aside.replace(database_path)
    finally:
        aside.unlink(missing_ok=True)
    return database_path


def _write_index(jar_path: Path, database_path: Path) -> None:
    with zipfile.ZipFile(jar_path) as archive:
        names = [info.filename for info in archive.infolist() if info.filename.endswith(".class")]
        connection = sqlite3.connect(database_path)
        try:
            _ = connection.executescript(MEMBER_SCHEMA)
            with _progress(names, desc=f"Indexing {jar_path.name}", unit="class") as progress:
                for name in progress:
                    try:
                        parsed = parse_class(archive.read(name))
                    except ClassFileError:
                        continue
                    _insert_class(connection, parsed)
            connection.commit()
        finally:
            connection.close()




def write_project_database(
    database_path: Path,
    jars: Sequence[tuple[Path, str, str | None]],
) -> None:
    """Rewrite ``jars.db`` from ``(jar, kind, coordinate)`` rows.

    It only lists the jars. The index of each jar stays in the cache.
    """
    temporary = database_path.with_name(database_path.name + ".part")
    temporary.unlink(missing_ok=True)
    connection = sqlite3.connect(temporary)
    try:
        _ = connection.executescript(PROJECT_SCHEMA)
        for jar_path, kind, coordinate in jars:
            digest = hashlib.sha256(jar_path.read_bytes()).hexdigest()
            filename = _project_filename(database_path.parent, jar_path)
            _ = connection.execute(
                "INSERT INTO jars (filename, coordinate, kind, sha256) VALUES (?, ?, ?, ?)",
                (filename, coordinate, kind, digest),
            )
            _ = index_jar(jar_path)
        connection.commit()
    finally:
        connection.close()
    temporary.replace(database_path)


@dataclass(frozen=True)
class JavaMethod:
    name: str
    parameters: tuple[str, ...]
    result: str
    is_static: bool
    parameter_names: tuple[str, ...]
    # One mark of `classfile` for each parameter, and then one for the result.
    nullness: str


@dataclass
class JavaClass:
    """One class of the index, with the members that its own file declares."""

    internal: str
    super_name: str | None
    is_interface: bool
    null_default: str
    interfaces: list[str] = field(default_factory=list)
    methods: list[JavaMethod] = field(default_factory=list)
    fields: list[tuple[str, str]] = field(default_factory=list)


def jar_classes(jar_path: Path) -> dict[str, JavaClass]:
    """Return the classes of one jar from its index, which the cache shares."""
    connection = sqlite3.connect(index_jar(jar_path))
    try:
        return _read_classes(connection)
    finally:
        connection.close()


def _null_default(classes: dict[str, JavaClass], internal: str) -> str:
    """Return the mark of the nearest `@NullMarked`: a class, or its package."""
    name = internal
    while name:
        java = classes.get(name)
        if java is not None and java.null_default:
            return java.null_default
        outer, _dollar, _inner = name.rpartition("$")
        name = outer
    package = classes.get(internal.rpartition("/")[0] + "/package-info")
    return package.null_default or UNKNOWN if package is not None else UNKNOWN


def _read_classes(connection: sqlite3.Connection) -> dict[str, JavaClass]:
    classes = {
        str(internal): JavaClass(internal, super_name, bool(is_interface), null_default)
        for internal, super_name, is_interface, null_default in connection.execute(
            "SELECT internal, super_internal, is_interface, null_default "
            "FROM classes ORDER BY internal"
        )
    }
    for owner, interface in connection.execute(
        "SELECT owner, interface FROM class_interfaces ORDER BY rowid"
    ):
        classes[owner].interfaces.append(interface)
    for owner, name, params, result, is_static, names, nullness in connection.execute(
        "SELECT owner, name, params, result, is_static, param_names, nullness "
        "FROM methods WHERE name != '<clinit>' ORDER BY owner, name, params"
    ):
        parameters = parameter_descriptors(params)
        marks = [
            _null_default(classes, owner) if mark == UNKNOWN else mark
            for mark in nullness or UNKNOWN * (len(parameters) + 1)
        ]
        classes[owner].methods.append(
            JavaMethod(
                name,
                parameters,
                result,
                bool(is_static),
                _split_param_names(names),
                "".join(marks),
            )
        )
    for owner, name, descriptor in connection.execute(
        "SELECT owner, name, descriptor FROM fields ORDER BY owner, name"
    ):
        classes[owner].fields.append((name, descriptor))
    return classes


class JarCatalog:
    """Read-only view of the classes in one or more SQLite indexes.

    The order of ``databases`` is the class path: the first class wins.
    """

    def __init__(self, *databases: Path) -> None:
        self._connections = [sqlite3.connect(database) for database in databases]
        self._indexes = [
            connection
            for connection in self._connections
            if _table_exists(connection, "classes")
        ]
        self._api_tables = [
            connection
            for connection in self._connections
            if _table_exists(connection, "api_levels")
        ]
        self._has_param_names = all(
            _table_has_column(connection, "methods", "param_names")
            for connection in self._indexes
        )

    @classmethod
    def of_project(cls, database_path: Path) -> JarCatalog:
        """Open the cached index of each jar that ``jars.db`` lists.

        A ``jars.db`` from an older version has all the classes in it.
        """
        with contextlib.closing(sqlite3.connect(database_path)) as connection:
            if _table_exists(connection, "classes") or not _table_exists(connection, "jars"):
                return cls(database_path)
            rows = connection.execute("SELECT filename, kind FROM jars ORDER BY id").fetchall()
        databases: list[Path] = []
        for filename, kind in rows:
            jar = database_path.parent / str(filename)
            databases.append(index_jar(jar))
            api = api_database_path(jar)
            if kind == "platform" and api.is_file():
                databases.append(api)
        return cls(*databases)

    def close(self) -> None:
        for connection in self._connections:
            connection.close()

    def _rows(self, query: str, *arguments: str) -> Iterator[tuple[object, ...]]:
        for connection in self._indexes:
            yield from connection.execute(query, arguments)

    def api_since(self, owner: str, member: str) -> int | None:
        """Return the API level that introduced ``member``, or ``None`` if unlisted."""
        for connection in self._api_tables:
            row = connection.execute(
                "SELECT MIN(since) FROM api_levels WHERE owner = ? AND member = ?",
                (owner, member),
            ).fetchone()
            if row[0] is not None:
                return int(row[0])
        return None


    def class_since(self, owner: str) -> int | None:
        """Return the API level that introduced ``owner``, or ``None`` if unlisted."""
        return self.api_since(owner, API_CLASS_MEMBER)

    def super_of(self, internal: str) -> str | None:
        row = next(
            self._rows("SELECT super_internal FROM classes WHERE internal = ?", internal),
            (None,),
        )
        return None if row[0] is None else str(row[0])

    def is_interface(self, internal: str) -> bool:
        row = next(
            self._rows("SELECT is_interface FROM classes WHERE internal = ?", internal),
            (0,),
        )
        return bool(row[0])

    def interfaces_of(self, internal: str) -> list[str]:
        query = "SELECT interface FROM class_interfaces WHERE owner = ?"
        return [str(interface) for (interface,) in self._rows(query, internal)]

    def interface_methods(self, owner: str) -> list[tuple[str, str, str]]:
        """Return instance methods declared on one interface."""
        return [
            (str(name), str(params), str(result))
            for name, params, result, is_static in self._rows(
                "SELECT name, params, result, is_static FROM methods WHERE owner = ?",
                owner,
            )
            if not is_static and str(name) not in {"<init>", "<clinit>"}
        ]


    def methods(
        self, owner: str, name: str
    ) -> list[tuple[str, str, str, bool, str, tuple[str, ...]]]:
        names = "param_names" if self._has_param_names else "''"
        query = (
            f"SELECT params, result, owner, is_static, opcode, {names} "
            "FROM methods WHERE owner = ? AND name = ?"
        )
        return [
            (
                str(params),
                str(result),
                str(declaring),
                bool(is_static),
                str(opcode),
                _split_param_names(param_names),
            )
            for params, result, declaring, is_static, opcode, param_names in self._rows(
                query, owner, name
            )
        ]

    def field(self, owner: str, name: str) -> tuple[str, bool] | None:
        query = "SELECT descriptor, is_static FROM fields WHERE owner = ? AND name = ?"
        row = next(self._rows(query, owner, name), None)
        return None if row is None else (str(row[0]), bool(row[1]))

    def methods_of(self, owner: str) -> list[tuple[str, str, str, bool]]:
        """Return ``(name, params, result, is_static)`` for one class."""
        query = (
            "SELECT name, params, result, is_static "
            "FROM methods WHERE owner = ? AND name != '<clinit>'"
        )
        return sorted(
            {
                (str(name), str(params), str(result), bool(is_static))
                for name, params, result, is_static in self._rows(query, owner)
            }
        )


def missing_jar(database_path: Path) -> Path | None:
    """Return the first jar of ``jars.db`` that is not a real file.

    ``Path.is_file`` is false for a missing cache file and for a broken symlink.
    """
    jars = [*library_jars(database_path), *dex_jars(database_path)]
    return next((jar for jar in jars if not jar.is_file()), None)




def dex_jars(database_path: Path) -> list[Path]:
    """Return project jars that R8 should compile into the dex."""
    return _jars_of_kind(database_path, ("direct", "transitive"))


def library_jars(database_path: Path) -> list[Path]:
    """Return platform jars R8 should read with ``--lib`` and not dex."""
    return _jars_of_kind(database_path, ("platform",))


def _jars_of_kind(database_path: Path, kinds: tuple[str, ...]) -> list[Path]:
    if not database_path.is_file():
        return []
    marks = ", ".join("?" for _ in kinds)
    connection = sqlite3.connect(database_path)
    try:
        if not _table_exists(connection, "jars"):
            return []
        rows = connection.execute(
            f"SELECT filename FROM jars WHERE kind IN ({marks}) ORDER BY filename",
            kinds,
        ).fetchall()
    finally:
        connection.close()
    root = database_path.parent
    return [root / str(row[0]) for row in rows]


def _progress(items, *, desc: str, unit: str):
    """A stderr bar that updates while a jar is indexed."""
    return tqdm(
        items,
        desc=desc,
        unit=unit,
        file=sys.stderr,
        mininterval=0.2,
        dynamic_ncols=True,
        leave=True,
    )



def _table_exists(connection: sqlite3.Connection, table: str) -> bool:
    row = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
        (table,),
    ).fetchone()
    return row is not None


def _insert_class(connection: sqlite3.Connection, parsed: ParsedClass) -> None:
    _ = connection.execute(
        "INSERT INTO classes (internal, super_internal, is_interface, null_default) "
        "VALUES (?, ?, ?, ?)",
        (
            parsed.internal,
            parsed.super_internal,
            int(parsed.is_interface),
            parsed.null_default,
        ),
    )
    _ = connection.executemany(
        "INSERT INTO class_interfaces (owner, interface) VALUES (?, ?)",
        [(parsed.internal, name) for name in parsed.interfaces],
    )
    method_rows = []
    for method in parsed.methods:
        params, result = split_method_descriptor(method.descriptor)
        method_rows.append(
            (
                method.owner,
                method.name,
                params,
                result,
                int(method.is_static),
                method.opcode,
                _join_param_names(method.param_names),
                method.nullness,
            )
        )
    _ = connection.executemany(
        "INSERT INTO methods "
        "(owner, name, params, result, is_static, opcode, param_names, nullness) "
        "VALUES (?, ?, ?, ?, ?, ?, ?, ?)",
        method_rows,
    )
    _ = connection.executemany(
        "INSERT INTO fields (owner, name, descriptor, is_static) VALUES (?, ?, ?, ?)",
        [
            (field.owner, field.name, field.descriptor, int(field.is_static))
            for field in parsed.fields
        ],
    )



def _table_has_column(connection: sqlite3.Connection, table: str, column: str) -> bool:
    rows = connection.execute(f"PRAGMA table_info({table})").fetchall()
    return any(str(row[1]) == column for row in rows)


def _index_is_current(database_path: Path) -> bool:
    return api_table_version(database_path) == INDEX_VERSION



def _split_param_names(text: object) -> tuple[str, ...]:
    if text is None:
        return ()
    raw = str(text)
    if raw == "":
        return ()
    return tuple(raw.split(","))


def _join_param_names(names: tuple[str, ...]) -> str:
    return ",".join(names)


def _project_filename(project_root: Path, jar_path: Path) -> str:
    """Return a project-relative path, or the cache path for a platform jar."""
    try:
        return jar_path.absolute().relative_to(project_root.absolute()).as_posix()
    except ValueError:
        return jar_path.resolve().as_posix()
