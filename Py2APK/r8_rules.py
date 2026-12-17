from __future__ import annotations

import re
import tempfile
import xml.etree.ElementTree as stdlib_et
from pathlib import Path

import defusedxml.ElementTree as ET
from defusedxml import DefusedXmlException

ANDROID_NS = "http://schemas.android.com/apk/res/android"
_APPLICATION_ATTRS = (
    "name",
    "backupAgent",
    "appComponentFactory",
    "manageSpaceActivity",
)
_COMPONENT_TAGS = frozenset({"activity", "service", "receiver", "provider"})
_SEGMENT_RE = re.compile(r"[A-Za-z_$][A-Za-z0-9_$]*", re.ASCII)


def _android_attr(name: str) -> str:
    return f"{{{ANDROID_NS}}}{name}"


def _is_valid_binary_name(name: str) -> bool:
    if not name:
        return False
    return all(_SEGMENT_RE.fullmatch(part) is not None for part in name.split("."))


def _format_attr_error(
    manifest_path: Path,
    element: str,
    attribute: str,
    raw_value: str,
    reason: str,
) -> str:
    return (
        f"{manifest_path}: <{element}> {attribute}={raw_value!r}: {reason}"
    )


def _require_package(
    package: str | None,
    manifest_path: Path,
    element: str,
    attribute: str,
    raw_value: str,
) -> str:
    if not package:
        raise ValueError(
            _format_attr_error(
                manifest_path,
                element,
                attribute,
                raw_value,
                "missing manifest package for relative class name",
            )
        )
    if not _is_valid_binary_name(package):
        raise ValueError(
            _format_attr_error(
                manifest_path,
                element,
                attribute,
                raw_value,
                f"invalid manifest package {package!r}",
            )
        )
    return package


def _resolve_class_name(
    raw_value: str,
    package: str | None,
    manifest_path: Path,
    element: str,
    attribute: str,
) -> str:
    if not raw_value:
        raise ValueError(
            _format_attr_error(
                manifest_path,
                element,
                attribute,
                raw_value,
                "invalid class name",
            )
        )
    if raw_value.startswith("."):
        valid_pkg = _require_package(
            package, manifest_path, element, attribute, raw_value
        )
        resolved = f"{valid_pkg}{raw_value}"
    elif "." not in raw_value:
        valid_pkg = _require_package(
            package, manifest_path, element, attribute, raw_value
        )
        resolved = f"{valid_pkg}.{raw_value}"
    else:
        resolved = raw_value

    if not _is_valid_binary_name(resolved):
        raise ValueError(
            _format_attr_error(
                manifest_path,
                element,
                attribute,
                raw_value,
                f"invalid class name {resolved!r}",
            )
        )
    return resolved


def _parse_manifest_root(manifest_path: Path) -> stdlib_et.Element:
    if not manifest_path.is_file():
        raise ValueError(f"{manifest_path}: missing AndroidManifest.xml")
    try:
        with manifest_path.open("rb") as handle:
            tree = ET.parse(handle)
    except ET.ParseError as exc:
        line, col = exc.position
        loc = f":{line}:{col}" if line is not None and col is not None else ""
        raise ValueError(f"{manifest_path}{loc}: malformed XML: {exc}") from exc
    except DefusedXmlException as exc:
        raise ValueError(f"{manifest_path}: unsafe XML: {exc}") from exc
    except OSError as exc:
        raise ValueError(f"{manifest_path}: cannot read manifest: {exc}") from exc

    root = tree.getroot()
    if root is None or root.tag != "manifest":
        actual = root.tag if root is not None else "<empty>"
        raise ValueError(
            f"{manifest_path}: expected <manifest> root element, got <{actual}>"
        )
    return root


def _collect_application_classes(
    app: stdlib_et.Element,
    package: str | None,
    manifest_path: Path,
    classes: set[str],
) -> None:
    for attr_name in _APPLICATION_ATTRS:
        raw = app.attrib.get(_android_attr(attr_name))
        if raw is None:
            continue
        classes.add(
            _resolve_class_name(
                raw, package, manifest_path, "application", f"android:{attr_name}"
            )
        )

    name_key = _android_attr("name")
    target_key = _android_attr("targetActivity")
    for child in app:
        if child.tag in _COMPONENT_TAGS:
            raw = child.attrib.get(name_key)
            if raw is None:
                continue
            classes.add(
                _resolve_class_name(
                    raw, package, manifest_path, child.tag, "android:name"
                )
            )
        elif child.tag == "activity-alias":
            raw = child.attrib.get(target_key)
            if raw is None:
                continue
            classes.add(
                _resolve_class_name(
                    raw,
                    package,
                    manifest_path,
                    "activity-alias",
                    "android:targetActivity",
                )
            )


def manifest_component_classes(project_root: Path) -> tuple[str, ...]:
    manifest_path = project_root / "AndroidManifest.xml"
    root = _parse_manifest_root(manifest_path)
    package = root.attrib.get("package")
    classes: set[str] = set()
    for app in root.findall("application"):
        _collect_application_classes(app, package, manifest_path, classes)
    return tuple(sorted(classes))


def _render_keep_rules(classes: tuple[str, ...]) -> bytes:
    if not classes:
        return b""
    lines = [f"-keep class {name} {{ *; }}\n" for name in classes]
    return "".join(lines).encode("utf-8")


def _read_override_bytes(project_root: Path) -> bytes:
    override_path = project_root / "proguard-rules.pro"
    if not override_path.exists() and not override_path.is_symlink():
        return b""
    if not override_path.is_file():
        raise ValueError(f"{override_path}: proguard-rules.pro is not a file")
    try:
        with override_path.open("rb") as handle:
            return handle.read()
    except OSError as exc:
        raise ValueError(
            f"{override_path}: cannot read proguard-rules.pro: {exc}"
        ) from exc


def write_r8_config(project_root: Path) -> Path:
    classes = manifest_component_classes(project_root)
    content = _render_keep_rules(classes) + _read_override_bytes(project_root)

    out_dir = project_root / ".py2apk"
    out_dir.mkdir(parents=True, exist_ok=True)
    out_path = out_dir / "r8.pro"

    if out_path.is_file():
        with out_path.open("rb") as handle:
            if handle.read() == content:
                return out_path

    tmp_path: Path | None = None
    try:
        with tempfile.NamedTemporaryFile(
            mode="wb",
            dir=out_dir,
            prefix=".r8.pro.",
            suffix=".tmp",
            delete=False,
        ) as handle:
            tmp_path = Path(handle.name)
            handle.write(content)
        tmp_path.replace(out_path)
    except OSError:
        if tmp_path is not None:
            tmp_path.unlink(missing_ok=True)
        raise
    return out_path
