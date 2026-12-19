# pyright: reportMissingModuleSource=false

"""Build an initialized Py2APK project into a signed APK."""

from __future__ import annotations

import os
import re
import shutil
import subprocess
import sys
from collections.abc import Sequence
from dataclasses import dataclass
from pathlib import Path
from typing import cast

import yaml

from Py2APK.cli_compile import compile_project
from Py2APK.cli_fetch_jars import fetch_jars
from Py2APK.cli_fetch_platform import fetch_platform, min_sdk
from Py2APK.cli_setup import KEY_ALIAS, asset_directories, ensure_keystore
from Py2APK.jar_index import dex_jars, library_jars
from Py2APK.r8_rules import write_r8_config

_DEX_NAME_RE = re.compile(r"classes[0-9]*\.dex", re.ASCII)
# Debug keeps all library code, also code that names a class that is not in the
# project. No keep rule can hide that, so a missing class is only a warning.
_R8_DEBUG_MODE = (
    "--debug",
    "--no-tree-shaking",
    "--no-minification",
    "--map-diagnostics:MissingDefinitionsDiagnostic",
    "error",
    "warning",
)


@dataclass(frozen=True)
class _Toolchain:
    apktool: Path
    jasmin: Path
    r8: Path
    signer: Path


@dataclass(frozen=True)
class _R8Inputs:
    min_api: int
    libraries: list[Path]
    class_files: list[Path]
    dependencies: list[Path]


def _jar_directories(project_root: Path) -> list[Path]:
    directories: list[Path] = []
    configured = os.environ.get("PY2APK_JARS")
    if configured:
        directories.append(Path(configured).expanduser())
    directories.append(project_root / "jars")
    directories.extend(assets / "jars" for assets in asset_directories())

    unique: list[Path] = []
    for directory in directories:
        if directory not in unique:
            unique.append(directory)
    return unique


def _toolchain(project_root: Path) -> tuple[_Toolchain | None, Path]:
    directories = _jar_directories(project_root)
    fallback = next((path for path in directories if path.is_dir()), directories[0])
    for directory in directories:
        if not directory.is_dir():
            continue
        found = _find_toolchain(directory)
        if found is not None:
            return found, directory
    return None, fallback


def _single_jar(directory: Path, pattern: str) -> Path | None:
    matches = sorted(directory.glob(pattern))
    if len(matches) == 1:
        return matches[0]
    return None


def _find_toolchain(jars_dir: Path) -> _Toolchain | None:
    if not jars_dir.is_dir():
        return None
    apktool = _single_jar(jars_dir, "apktool_*.jar")
    jasmin = _single_jar(jars_dir, "jasmin-*-jar-with-dependencies.jar")
    r8 = _single_jar(jars_dir, "r8-*.jar")
    signer = _single_jar(jars_dir, "uber-apk-signer-*.jar")
    if apktool and jasmin and r8 and signer:
        return _Toolchain(apktool.resolve(), jasmin.resolve(), r8.resolve(), signer.resolve())
    return None


def _apk_output(project_root: Path) -> Path:
    config_path = project_root / "apktool.yml"
    try:
        config = cast(object, yaml.safe_load(config_path.read_text()))
    except (OSError, yaml.YAMLError) as error:
        raise ValueError(f"could not read {config_path}: {error}") from error

    if not isinstance(config, dict):
        raise TypeError(f"invalid apktool configuration: {config_path}")
    values = cast(dict[str, object], config)
    filename = values.get("apkFileName")
    if not isinstance(filename, str) or not filename:
        raise ValueError(f"apkFileName is missing from {config_path}")
    return project_root / "dist" / filename


def _run_command(
    command: Sequence[str],
    project_root: Path,
    visible: Sequence[str] | None = None,
) -> int:
    shown = command if visible is None else visible
    print(f"+ {' '.join(shown)}")
    try:
        completed = subprocess.run(command, cwd=project_root, check=False)
    except OSError as error:
        print(f"error: could not run {command[0]!r}: {error}", file=sys.stderr)
        return 1
    if completed.returncode != 0:
        message = (
            f"error: command failed with exit code {completed.returncode}: "
            f"{' '.join(command)}"
        )
        print(message, file=sys.stderr)
    return completed.returncode


def _needs_fetch(project_root: Path) -> bool:
    """True when the project has no index, or a recorded jar is not a real file.

    ``Path.is_file`` is false for a missing cache file and for a broken symlink.
    """
    database = project_root / "jars.db"
    if not database.is_file():
        return True
    recorded = [*library_jars(database), *dex_jars(database)]
    return any(not jar.is_file() for jar in recorded)


def build_project(project_root: Path | None = None, debug: bool = False) -> int:
    root = (Path.cwd() if project_root is None else project_root).resolve()

    if _needs_fetch(root) and fetch_jars(root) != 0:
        return 1

    if compile_project(root) != 0:
        return 1

    work = root / ".py2apk"
    try:
        apk = _apk_output(root)
    except (TypeError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1

    toolchain, jars_dir = _toolchain(root)
    if toolchain is None:
        print(f"error: required JARs are missing from {jars_dir}", file=sys.stderr)
        print(f"run: py2apk setup -d {jars_dir}", file=sys.stderr)
        return 1

    jasmin_files = sorted((work / "j").rglob("*.j"))
    if not jasmin_files:
        print("error: compile produced no Jasmin files", file=sys.stderr)
        return 1

    classes_root = work / "classes"
    dex_root = work / "dex"
    shutil.rmtree(classes_root, ignore_errors=True)
    shutil.rmtree(dex_root, ignore_errors=True)
    classes_root.mkdir(parents=True)
    dex_root.mkdir(parents=True)

    jasmin_command = [
        "java",
        "-jar",
        str(toolchain.jasmin),
        "-d",
        str(classes_root),
        *(str(path) for path in jasmin_files),
    ]
    if _run_command(jasmin_command, root) != 0:
        return 1

    class_files = sorted(classes_root.rglob("*.class"))
    if not class_files:
        print("error: Jasmin produced no class files", file=sys.stderr)
        return 1
    return _package_apk(root, toolchain, apk, class_files, debug)


def _platform_libraries(root: Path) -> list[Path] | None:
    """Return the platform jars, fetched again when one is absent."""
    libraries = library_jars(root / "jars.db")
    if all(library.is_file() for library in libraries):
        return libraries
    try:
        _ = fetch_platform(root)
    except (OSError, RuntimeError, LookupError) as error:
        print(f"error: {error}", file=sys.stderr)
        return None
    libraries = library_jars(root / "jars.db")
    missing = [library for library in libraries if not library.is_file()]
    if missing:
        print(f"error: platform jar is missing: {missing[0]}", file=sys.stderr)
        print("run: py2apk fetch_platform", file=sys.stderr)
        return None
    return libraries


def _r8_inputs(root: Path, class_files: list[Path]) -> _R8Inputs | None:
    """Collect the checked R8 inputs, or print the error and return None."""
    dependencies = dex_jars(root / "jars.db")
    missing = [jar for jar in dependencies if not jar.is_file()]
    if missing:
        print(f"error: dependency jar is missing: {missing[0]}", file=sys.stderr)
        print("run: py2apk fetch_jars", file=sys.stderr)
        return None
    libraries = _platform_libraries(root)
    if libraries is None:
        return None
    try:
        min_api = min_sdk(root)
    except (RuntimeError, TypeError, ValueError) as error:
        print(f"error: invalid minSdkVersion: {error}", file=sys.stderr)
        return None
    return _R8Inputs(min_api, libraries, class_files, dependencies)


def _r8_command(r8: Path, work: Path, inputs: _R8Inputs, debug: bool) -> list[str]:
    """Return the R8 argv. Debug does not shrink, rename, or read keep rules."""
    command = ["java", "-cp", str(r8), "com.android.tools.r8.R8"]
    command.extend(_R8_DEBUG_MODE if debug else ("--release",))
    command.extend(("--dex", "--output", str(work / "dex")))
    for library in inputs.libraries:
        command.extend(("--lib", str(library)))
    command.extend(("--min-api", str(inputs.min_api)))
    if not debug:
        command.extend(("--pg-conf", str(work / "r8.pro")))
        command.extend(("--pg-map-output", str(work / "r8-mapping.txt")))
    command.append("--no-data-resources")
    command.extend(str(path) for path in inputs.class_files)
    command.extend(str(path) for path in inputs.dependencies)
    return command


def _is_regular(path: Path) -> bool:
    return path.is_file() and not path.is_symlink()


def _prepare_mapping_path(work: Path) -> Path:
    """Remove a stale R8 mapping file and return its path."""
    if work.is_symlink():
        raise ValueError(f"{work}: .py2apk must not be a symlink")
    mapping = work / "r8-mapping.txt"
    if not mapping.exists() and not mapping.is_symlink():
        return mapping
    if not _is_regular(mapping):
        raise ValueError(f"{mapping}: r8-mapping.txt must be a regular file")
    mapping.unlink()
    return mapping


def _run_r8(root: Path, r8: Path, inputs: _R8Inputs, debug: bool) -> int:
    work = root / ".py2apk"
    try:
        mapping = _prepare_mapping_path(work)
        if not debug:
            _ = write_r8_config(root)
    except (OSError, ValueError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    if _run_command(_r8_command(r8, work, inputs, debug), root) == 0:
        return 0
    try:
        mapping.unlink(missing_ok=True)
    except OSError as error:
        print(f"error: {error}", file=sys.stderr)
    return 1


def _copy_dex_outputs(dex_root: Path, root: Path) -> int:
    """Replace the root ``classes*.dex`` files with the files R8 wrote."""
    produced = sorted(dex_root.glob("classes*.dex"))
    existing = sorted(root.glob("classes*.dex"))
    irregular = [path for path in [*produced, *existing] if not _is_regular(path)]
    if irregular:
        print(f"error: dex path is not a regular file: {irregular[0]}", file=sys.stderr)
        return 1
    if dex_root / "classes.dex" not in produced:
        print("error: R8 produced no classes.dex", file=sys.stderr)
        return 1
    try:
        for path in existing:
            if _DEX_NAME_RE.fullmatch(path.name):
                path.unlink()
        for path in produced:
            if _DEX_NAME_RE.fullmatch(path.name):
                _ = shutil.copy2(path, root / path.name)
    except OSError as error:
        print(f"error: could not copy dex files: {error}", file=sys.stderr)
        return 1
    return 0


def _package_apk(
    root: Path,
    toolchain: _Toolchain,
    apk: Path,
    class_files: list[Path],
    debug: bool,
) -> int:
    inputs = _r8_inputs(root, class_files)
    if inputs is None:
        return 1
    if _run_r8(root, toolchain.r8, inputs, debug) != 0:
        return 1
    if _copy_dex_outputs(root / ".py2apk" / "dex", root) != 0:
        return 1

    apktool_command = [
        "java",
        "-jar",
        str(toolchain.apktool),
        "b",
        str(root),
    ]
    if _run_command(apktool_command, root) != 0:
        return 1

    if not apk.is_file():
        print(f"error: apktool produced no APK at {apk}", file=sys.stderr)
        return 1
    try:
        signed = _sign_apk(toolchain, apk, root)
    except (OSError, RuntimeError) as error:
        print(f"error: {error}", file=sys.stderr)
        return 1
    if signed is None:
        return 1
    print(f"built: {apk.relative_to(root)}")
    print(f"signed: {signed.relative_to(root)}")
    return 0


def _sign_apk(toolchain: _Toolchain, apk: Path, project_root: Path) -> Path | None:
    """Sign ``apk`` with the setup keystore and return ``name.signed.apk``."""
    keystore = ensure_keystore()
    password = keystore.with_name("default.keystore.pass").read_text(encoding="utf-8").strip()
    if not password:
        raise RuntimeError(f"keystore password file is empty: {keystore.with_name('default.keystore.pass')}")
    out_dir = project_root / ".py2apk" / "sign"
    shutil.rmtree(out_dir, ignore_errors=True)
    out_dir.mkdir(parents=True)
    command = [
        "java",
        "-jar",
        str(toolchain.signer),
        "-a",
        str(apk),
        "--ks",
        str(keystore),
        "--ksAlias",
        KEY_ALIAS,
        "--ksPass",
        password,
        "--ksKeyPass",
        password,
        "--out",
        str(out_dir),
        "--allowResign",
    ]
    visible: list[str] = []
    skip_next = False
    for part in command:
        if skip_next:
            visible.append("***")
            skip_next = False
            continue
        visible.append(part)
        if part in ("--ksPass", "--ksKeyPass"):
            skip_next = True
    if _run_command(command, project_root, visible) != 0:
        return None
    produced = sorted(out_dir.glob("*.apk"))
    if len(produced) != 1:
        print(f"error: uber-apk-signer produced no single APK in {out_dir}", file=sys.stderr)
        return None
    signed = apk.with_name(f"{apk.stem}.signed.apk")
    signed.unlink(missing_ok=True)
    _ = shutil.move(produced[0], signed)
    return signed
