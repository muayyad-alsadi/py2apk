"""SQLite indexes of jar members and the merged project ``jars.db``."""

from __future__ import annotations

import hashlib
import sqlite3
import sys
import zipfile
from collections.abc import Sequence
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

MEMBER_SCHEMA = """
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
"""

PROJECT_SCHEMA = """
CREATE TABLE jars (
    id INTEGER PRIMARY KEY,
    filename TEXT NOT NULL,
    coordinate TEXT,
    kind TEXT NOT NULL,
    sha256 TEXT NOT NULL
);
CREATE TABLE classes (
    jar_id INTEGER NOT NULL,
    internal TEXT NOT NULL,
    super_internal TEXT,
    is_interface INTEGER NOT NULL
);
CREATE TABLE class_interfaces (
    jar_id INTEGER NOT NULL,
    owner TEXT NOT NULL,
    interface TEXT NOT NULL
);
CREATE TABLE methods (
    jar_id INTEGER NOT NULL,
    owner TEXT NOT NULL,
    name TEXT NOT NULL,
    params TEXT NOT NULL,
    result TEXT NOT NULL,
    is_static INTEGER NOT NULL,
    opcode TEXT NOT NULL,
    param_names TEXT NOT NULL DEFAULT ''
);
CREATE TABLE fields (
    jar_id INTEGER NOT NULL,
    owner TEXT NOT NULL,
    name TEXT NOT NULL,
    descriptor TEXT NOT NULL,
    is_static INTEGER NOT NULL
);
CREATE TABLE api_levels (
    jar_id INTEGER NOT NULL,
    owner TEXT NOT NULL,
    member TEXT NOT NULL,
    since INTEGER NOT NULL
);
CREATE INDEX idx_api_levels_owner_member ON api_levels (owner, member);
"""

API_CLASS_MEMBER = "<class>"
API_TABLE_VERSION = 2

API_SCHEMA = """
CREATE TABLE api_levels (
    owner TEXT NOT NULL,
    member TEXT NOT NULL,
    since INTEGER NOT NULL
);
"""


def api_database_path(jar_path: Path) -> Path:
    """Return ``android.api.sqlite`` beside ``android.jar``."""
    return jar_path.resolve().with_suffix(".api.sqlite")


def api_table_version(database_path: Path, *, timeout: float = 5.0) -> int:
    """Return the SQLite ``user_version`` marker of ``database_path``.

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
    if database_path.is_file() and not _index_is_current(database_path):
        database_path.unlink()
    if (
        database_path.is_file()
        and database_path.stat().st_mtime_ns >= real_jar.stat().st_mtime_ns
    ):
        return database_path
    with zipfile.ZipFile(real_jar) as archive:
        names = [info.filename for info in archive.infolist() if info.filename.endswith(".class")]
        connection = sqlite3.connect(database_path)
        try:
            _ = connection.executescript(MEMBER_SCHEMA)
            _ = connection.execute("DELETE FROM fields")
            _ = connection.execute("DELETE FROM methods")
            _ = connection.execute("DELETE FROM class_interfaces")
            _ = connection.execute("DELETE FROM classes")
            with _progress(names, desc=f"Indexing {jar_path.name}", unit="class") as progress:
                for name in progress:
                    try:
                        parsed = parse_class(archive.read(name))
                    except ClassFileError:
                        continue
                    _insert_class(connection, parsed, jar_id=None)
            connection.commit()
        finally:
            connection.close()
    return database_path


def write_project_database(
    database_path: Path,
    jars: Sequence[tuple[Path, str, str | None]],
) -> None:
    """Rewrite ``jars.db`` from ``(jar, kind, coordinate)`` rows."""
    temporary = database_path.with_name(database_path.name + ".part")
    temporary.unlink(missing_ok=True)
    connection = sqlite3.connect(temporary)
    try:
        _ = connection.executescript(PROJECT_SCHEMA)
        for jar_path, kind, coordinate in jars:
            digest = hashlib.sha256(jar_path.read_bytes()).hexdigest()
            filename = _project_filename(database_path.parent, jar_path)
            cursor = connection.execute(
                "INSERT INTO jars (filename, coordinate, kind, sha256) VALUES (?, ?, ?, ?)",
                (filename, coordinate, kind, digest),
            )
            row_id = cursor.lastrowid
            if row_id is None:
                raise sqlite3.DatabaseError("insert into jars returned no row id")
            jar_id = row_id
            member_db = index_jar(jar_path)
            source = sqlite3.connect(member_db)
            try:
                _copy_members(connection, source, jar_id, jar_path.name)
            finally:
                source.close()
            if kind == "platform":
                _copy_api_levels(connection, jar_id, api_database_path(jar_path))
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
    """Read-only view of a project ``jars.db``."""

    def __init__(self, database_path: Path) -> None:
        self.connection = sqlite3.connect(database_path)
        self._has_param_names = _table_has_column(self.connection, "methods", "param_names")
        self._has_api_levels = _table_exists(self.connection, "api_levels")

    def close(self) -> None:
        self.connection.close()

    def api_since(self, owner: str, member: str) -> int | None:
        """Return the API level that introduced ``member``, or ``None`` if unlisted."""
        if not self._has_api_levels:
            return None
        row = self.connection.execute(
            "SELECT MIN(since) FROM api_levels WHERE owner = ? AND member = ?",
            (owner, member),
        ).fetchone()
        if row is None or row[0] is None:
            return None
        return int(row[0])

    def class_since(self, owner: str) -> int | None:
        """Return the API level that introduced ``owner``, or ``None`` if unlisted."""
        return self.api_since(owner, API_CLASS_MEMBER)

    def super_of(self, internal: str) -> str | None:
        row = self.connection.execute(
            "SELECT super_internal FROM classes WHERE internal = ? LIMIT 1",
            (internal,),
        ).fetchone()
        if row is None or row[0] is None:
            return None
        return str(row[0])

    def is_interface(self, internal: str) -> bool:
        row = self.connection.execute(
            "SELECT is_interface FROM classes WHERE internal = ? LIMIT 1",
            (internal,),
        ).fetchone()
        return bool(row and row[0])

    def interfaces_of(self, internal: str) -> list[str]:
        return [
            str(row[0])
            for row in self.connection.execute(
                "SELECT interface FROM class_interfaces WHERE owner = ?",
                (internal,),
            )
        ]

    def interface_methods(self, owner: str) -> list[tuple[str, str, str]]:
        """Return instance methods declared on one interface."""
        return [
            (str(name), str(params), str(result))
            for name, params, result, is_static in self.connection.execute(
                "SELECT name, params, result, is_static FROM methods WHERE owner = ?",
                (owner,),
            )
            if not is_static and str(name) not in {"<init>", "<clinit>"}
        ]

    def methods(
        self, owner: str, name: str
    ) -> list[tuple[str, str, str, bool, str, tuple[str, ...]]]:
        if self._has_param_names:
            query = (
                "SELECT params, result, owner, is_static, opcode, param_names "
                "FROM methods WHERE owner = ? AND name = ?"
            )
        else:
            query = (
                "SELECT params, result, owner, is_static, opcode "
                "FROM methods WHERE owner = ? AND name = ?"
            )
        found: list[tuple[str, str, str, bool, str, tuple[str, ...]]] = []
        for row in self.connection.execute(query, (owner, name)):
            names = _split_param_names(row[5]) if self._has_param_names else ()
            found.append(
                (str(row[0]), str(row[1]), str(row[2]), bool(row[3]), str(row[4]), names)
            )
        return found

    def field(self, owner: str, name: str) -> tuple[str, bool] | None:
        row = self.connection.execute(
            "SELECT descriptor, is_static FROM fields WHERE owner = ? AND name = ? LIMIT 1",
            (owner, name),
        ).fetchone()
        if row is None:
            return None
        return str(row[0]), bool(row[1])



    def methods_of(self, owner: str) -> list[tuple[str, str, str, bool]]:
        """Return ``(name, params, result, is_static)`` for one class."""
        return [
            (str(name), str(params), str(result), bool(is_static))
            for name, params, result, is_static in self.connection.execute(
                """
                SELECT name, params, result, is_static
                FROM methods
                WHERE owner = ? AND name != '<clinit>'
                GROUP BY name, params, result, is_static
                ORDER BY name, params
                """,
                (owner,),
            )
        ]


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
        rows = connection.execute(
            f"SELECT filename FROM jars WHERE kind IN ({marks}) ORDER BY filename",
            kinds,
        ).fetchall()
    finally:
        connection.close()
    root = database_path.parent
    return [root / str(row[0]) for row in rows]


def _progress(items, *, desc: str, unit: str):
    """A stderr bar that updates while a jar is indexed or merged."""
    return tqdm(
        items,
        desc=desc,
        unit=unit,
        file=sys.stderr,
        mininterval=0.2,
        dynamic_ncols=True,
        leave=True,
    )


def _copy_members(
    destination: sqlite3.Connection,
    source: sqlite3.Connection,
    jar_id: int,
    label: str,
) -> None:
    tables = (
        (
            "classes",
            "internal, super_internal, is_interface",
            "?, ?, ?",
        ),
        (
            "class_interfaces",
            "owner, interface",
            "?, ?",
        ),
        (
            "methods",
            "owner, name, params, result, is_static, opcode, param_names",
            "?, ?, ?, ?, ?, ?, ?",
        ),
        (
            "fields",
            "owner, name, descriptor, is_static",
            "?, ?, ?, ?",
        ),
    )
    total = 0
    for table, _columns, _marks in tables:
        total += int(source.execute(f"SELECT COUNT(*) FROM {table}").fetchone()[0])
    progress = tqdm(
        total=total,
        desc=f"Merging {label}",
        unit="row",
        file=sys.stderr,
        mininterval=0.2,
        dynamic_ncols=True,
        leave=True,
    )
    copied = 0
    try:
        for table, columns, marks in tables:
            cursor = source.execute(f"SELECT {columns} FROM {table}")
            batch: list[tuple[object, ...]] = []
            while True:
                rows = cursor.fetchmany(1000)
                if not rows:
                    break
                batch.extend((jar_id, *row) for row in rows)
                if len(batch) >= 1000:
                    _ = destination.executemany(
                        f"INSERT INTO {table} (jar_id, {columns}) VALUES (?, {marks})",
                        batch,
                    )
                    copied += len(batch)
                    progress.update(len(batch))
                    batch = []
            if batch:
                _ = destination.executemany(
                    f"INSERT INTO {table} (jar_id, {columns}) VALUES (?, {marks})",
                    batch,
                )
                copied += len(batch)
                progress.update(len(batch))
    finally:
        progress.close()
    if copied != total:
        raise RuntimeError(f"merged {copied} rows from {label}, expected {total}")


def _copy_api_levels(destination: sqlite3.Connection, jar_id: int, api_path: Path) -> None:
    """Merge ``android.api.sqlite`` rows into ``jars.db``; a missing file adds none."""
    if not api_path.is_file():
        return
    source = sqlite3.connect(api_path)
    try:
        rows = source.execute("SELECT owner, member, since FROM api_levels").fetchall()
    finally:
        source.close()
    _ = destination.executemany(
        "INSERT INTO api_levels (jar_id, owner, member, since) VALUES (?, ?, ?, ?)",
        [(jar_id, *row) for row in rows],
    )


def _table_exists(connection: sqlite3.Connection, table: str) -> bool:
    row = connection.execute(
        "SELECT 1 FROM sqlite_master WHERE type = 'table' AND name = ?",
        (table,),
    ).fetchone()
    return row is not None


def _insert_class(connection: sqlite3.Connection, parsed: ParsedClass, jar_id: int | None) -> None:
    prefix: tuple[object, ...] = () if jar_id is None else (jar_id,)
    columns = "" if jar_id is None else "jar_id, "
    marks = "" if jar_id is None else "?, "
    _ = connection.execute(
        f"INSERT INTO classes ({columns}internal, super_internal, is_interface, null_default) "
        f"VALUES ({marks}?, ?, ?, ?)",
        (
            *prefix,
            parsed.internal,
            parsed.super_internal,
            int(parsed.is_interface),
            parsed.null_default,
        ),
    )
    _ = connection.executemany(
        f"INSERT INTO class_interfaces ({columns}owner, interface) VALUES ({marks}?, ?)",
        [(*prefix, parsed.internal, name) for name in parsed.interfaces],
    )
    method_rows = []
    for method in parsed.methods:
        params, result = split_method_descriptor(method.descriptor)
        method_rows.append(
            (
                *prefix,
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
        f"INSERT INTO methods ({columns}owner, name, params, result, is_static, opcode, param_names, nullness) "
        f"VALUES ({marks}?, ?, ?, ?, ?, ?, ?, ?)",
        method_rows,
    )
    _ = connection.executemany(
        f"INSERT INTO fields ({columns}owner, name, descriptor, is_static) VALUES ({marks}?, ?, ?, ?)",
        [
            (*prefix, field.owner, field.name, field.descriptor, int(field.is_static))
            for field in parsed.fields
        ],
    )


def _table_has_column(connection: sqlite3.Connection, table: str, column: str) -> bool:
    rows = connection.execute(f"PRAGMA table_info({table})").fetchall()
    return any(str(row[1]) == column for row in rows)


def _index_is_current(database_path: Path) -> bool:
    connection = sqlite3.connect(database_path)
    try:
        return _table_has_column(connection, "methods", "nullness")
    except sqlite3.DatabaseError:
        return False
    finally:
        connection.close()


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
