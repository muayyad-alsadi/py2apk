from __future__ import annotations

import contextlib
import io
import shutil
import sqlite3
import tempfile
import unittest
import zipfile
from pathlib import Path
from types import SimpleNamespace
from unittest import mock

from Py2APK.cli_build import (
    _copy_dex_outputs,
    _jar_directories,
    _run_command,
    _single_jar,
    build_project,
)
from Py2APK.cli_fetch_platform import cache_root
from Py2APK.jar_index import write_project_database
from Py2APK.r8_rules import MAX_INPUT_BYTES

ANDROID_XMLNS = 'xmlns:android="http://schemas.android.com/apk/res/android"'
VIEW_RULE = (
    b"-keepclasseswithmembers class * extends android.view.View "
    b"{ <init>(android.content.Context, android.util.AttributeSet); }\n"
)


class _BuildTestCase(unittest.TestCase):
    """Project fixtures and a fake toolchain. A test sets these to steer the build."""

    debug = False
    r8_status = 0
    dex_names: tuple[str, ...] = ("classes.dex",)

    def make_project(self, root: Path) -> None:
        _ = (root / "AndroidManifest.xml").write_text("<manifest package='new' />")
        _ = (root / "apktool.yml").write_text(
            "apkFileName: app.apk\nsdkInfo:\n  minSdkVersion: 21\n"
        )
        (root / "src").mkdir()
        jasmin = root / ".py2apk" / "j" / "com" / "example"
        jasmin.mkdir(parents=True)
        _ = (jasmin / "Main.j").write_text("; jasmin\n")

    def _build_until_signed(
        self,
        root: Path,
        r8_commands: list[list[str]],
        extra_patches: dict[str, object] | None = None,
        mock_compile: bool = True,
    ) -> int:
        tools = SimpleNamespace(
            apktool=Path("/tools/apktool.jar"),
            jasmin=Path("/tools/jasmin.jar"),
            r8=Path("/tools/r8.jar"),
            signer=Path("/tools/uber-apk-signer.jar"),
        )

        def run_stage(command: list[str], project_root: Path, visible: list[str] | None = None) -> int:
            _ = visible
            self.assertEqual(project_root, root.resolve())
            if "com.android.tools.r8.R8" in command:
                r8_commands.append(command)
                mapping = root / ".py2apk/r8-mapping.txt"
                self.assertFalse(mapping.exists())
                if "--pg-map-output" in command:
                    _ = mapping.write_bytes(b"new mapping")
                for name in self.dex_names:
                    _ = (root / ".py2apk/dex" / name).write_bytes(name.encode())
                return self.r8_status
            if "--ks" in command:
                signed_dir = root / ".py2apk/sign"
                signed_dir.mkdir(parents=True, exist_ok=True)
                _ = (signed_dir / "app-aligned-signed.apk").write_bytes(b"signed")
            elif "-d" in command:
                class_file = root / ".py2apk/classes/com/example/Main.class"
                class_file.parent.mkdir(parents=True)
                _ = class_file.write_bytes(b"class")
            else:
                apk = root / "dist/app.apk"
                apk.parent.mkdir(parents=True)
                _ = apk.write_bytes(b"apk")
            return 0

        keystore = root / "default.keystore"
        _ = keystore.write_bytes(b"keystore")
        _ = (root / "default.keystore.pass").write_text("secret\n", encoding="utf-8")
        with contextlib.ExitStack() as stack:
            if mock_compile:
                _ = stack.enter_context(mock.patch("Py2APK.cli_build.compile_project", return_value=0))
            _ = stack.enter_context(mock.patch("Py2APK.cli_build._find_toolchain", return_value=tools))
            _ = stack.enter_context(mock.patch("Py2APK.cli_build.ensure_keystore", return_value=keystore))
            _ = stack.enter_context(mock.patch("Py2APK.cli_build._run_command", side_effect=run_stage))
            for target, patch in (extra_patches or {}).items():
                _ = stack.enter_context(mock.patch(target, new=patch))
            return build_project(root, debug=self.debug)

    def _add_cached_dependency(self, root: Path) -> None:
        jars = root / "jars"
        jars.mkdir()
        _ = (jars / "okhttp.jar").write_bytes(b"jar")
        platform = root / "platform" / "android.jar"
        platform.parent.mkdir()
        _ = platform.write_bytes(b"android")
        _ = (root / "apktool.yml").write_text(
            "apkFileName: app.apk\nsdkInfo:\n  minSdkVersion: 23\n",
            encoding="utf-8",
        )
        connection = sqlite3.connect(root / "jars.db")
        _ = connection.execute("CREATE TABLE jars (filename TEXT, kind TEXT)")
        _ = connection.executemany(
            "INSERT INTO jars VALUES (?, ?)",
            [
                ("jars/okhttp.jar", "direct"),
                ("platform/android.jar", "platform"),
            ],
        )
        connection.commit()
        connection.close()


class BuildCommandTests(_BuildTestCase):
    def test_compile_failure_stops_build(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            with (
                mock.patch("Py2APK.cli_build.fetch_jars", return_value=0),
                mock.patch("Py2APK.cli_build.compile_project", return_value=1),
                mock.patch("Py2APK.cli_build._run_command") as run_command,
            ):
                status = build_project(root)

            self.assertEqual(status, 1)
            run_command.assert_not_called()

    def test_missing_index_fetches_jars_before_compile(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            self.make_project(root)
            order: list[str] = []

            def fetch(project_root: Path) -> int:
                self.assertEqual(project_root, root.resolve())
                order.append("fetch")
                _ = (project_root / "jars.db").write_bytes(b"")
                return 0

            def compile_first(project_root: Path) -> int:
                order.append("compile")
                return 1

            with (
                mock.patch("Py2APK.cli_build.fetch_jars", side_effect=fetch),
                mock.patch("Py2APK.cli_build.compile_project", side_effect=compile_first),
            ):
                status = build_project(root)

            self.assertEqual(status, 1)
            self.assertEqual(order, ["fetch", "compile"])

    def test_missing_toolchain_reports_setup_destination(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            self.make_project(root)
            assets = root / "assets"
            jars_dir = assets / "jars"
            jars_dir.mkdir(parents=True)
            errors = io.StringIO()

            with (
                mock.patch("Py2APK.cli_build.fetch_jars", return_value=0),
                mock.patch("Py2APK.cli_build.compile_project", return_value=0),
                mock.patch(
                    "Py2APK.cli_build.asset_directories",
                    return_value=[assets],
                ),
                contextlib.redirect_stderr(errors),
            ):
                status = build_project(root)

            self.assertEqual(status, 1)
            self.assertIn(str(jars_dir.resolve()), errors.getvalue())
            self.assertIn(
                f"py2apk setup -d {jars_dir.resolve()}",
                errors.getvalue(),
            )

    def test_runs_compile_jasmin_r8_and_apktool(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            self.make_project(root)
            tools = SimpleNamespace(
                apktool=Path("/tools/apktool.jar"),
                jasmin=Path("/tools/jasmin.jar"),
                r8=Path("/tools/r8.jar"),
                signer=Path("/tools/uber-apk-signer.jar"),
            )
            events: list[str] = []
            r8_commands: list[list[str]] = []
            self._add_cached_dependency(root)

            def compile_first(project_root: Path) -> int:
                self.assertEqual(project_root, root.resolve())
                events.append("compile")
                return 0

            def run_stage(command: list[str], project_root: Path, visible: list[str] | None = None) -> int:
                self.assertEqual(project_root, root.resolve())
                if "-d" in command:
                    events.append("jasmin")
                    class_file = root / ".py2apk/classes/com/example/Main.class"
                    class_file.parent.mkdir(parents=True)
                    _ = class_file.write_bytes(b"class")
                elif "com.android.tools.r8.R8" in command:
                    events.append("r8")
                    r8_commands.append(command)
                    _ = (root / ".py2apk/dex/classes.dex").write_bytes(b"dex")
                elif "--ks" in command:
                    events.append("sign")
                    self.assertIn(str(root / "default.keystore"), command)
                    self.assertEqual(command[command.index("--ksPass") + 1], "secret")
                    self.assertIsNotNone(visible)
                    assert visible is not None
                    self.assertEqual(visible[visible.index("--ksPass") + 1], "***")
                    self.assertNotIn("secret", visible)
                    signed_dir = root / ".py2apk/sign"
                    signed_dir.mkdir(parents=True, exist_ok=True)
                    _ = (signed_dir / "app-aligned-signed.apk").write_bytes(b"signed")
                else:
                    events.append("apktool")
                    apk = root / "dist/app.apk"
                    apk.parent.mkdir(parents=True)
                    _ = apk.write_bytes(b"apk")
                    _ = (apk.parent / "app-aligned-signed.apk").write_bytes(b"signed")
                return 0

            keystore = root / "default.keystore"
            _ = keystore.write_bytes(b"keystore")
            _ = (root / "default.keystore.pass").write_text("secret\n", encoding="utf-8")
            output = io.StringIO()
            errors = io.StringIO()
            with (
                mock.patch("Py2APK.cli_build.fetch_jars", return_value=0),
                mock.patch("Py2APK.cli_build.compile_project", side_effect=compile_first),
                mock.patch("Py2APK.cli_build._find_toolchain", return_value=tools),
                mock.patch("Py2APK.cli_build.ensure_keystore", return_value=keystore),
                mock.patch("Py2APK.cli_build._run_command", side_effect=run_stage),
                contextlib.redirect_stdout(output),
                contextlib.redirect_stderr(errors),
            ):
                status = build_project(root)

            self.assertEqual(status, 0)
            self.assertEqual(errors.getvalue(), "")
            self.assertEqual(events, ["compile", "jasmin", "r8", "apktool", "sign"])
            self.assertIn("built: dist/app.apk", output.getvalue())
            self.assertIn("signed: dist/app.signed.apk", output.getvalue())
            self.assertNotIn("secret", output.getvalue())
            self.assertNotIn("app-aligned-signed.apk", output.getvalue())
            self.assertEqual((root / "dist/app.signed.apk").read_bytes(), b"signed")
            self.assertTrue((root / "classes.dex").is_file())
            self.assertEqual(len(r8_commands), 1)
            work = root / ".py2apk"
            self.assertEqual(
                r8_commands[0],
                [
                    "java",
                    "-cp",
                    "/tools/r8.jar",
                    "com.android.tools.r8.R8",
                    "--release",
                    "--dex",
                    "--output",
                    str(work / "dex"),
                    "--lib",
                    str(root / "platform" / "android.jar"),
                    "--min-api",
                    "23",
                    "--pg-conf",
                    str(work / "r8.pro"),
                    "--pg-map-output",
                    str(work / "r8-mapping.txt"),
                    "--no-data-resources",
                    str(work / "classes/com/example/Main.class"),
                    str(root / "jars" / "okhttp.jar"),
                ],
            )

    def test_missing_platform_jar_is_fetched_before_r8(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            self.make_project(root)
            self._add_cached_dependency(root)
            platform = root / "platform" / "android.jar"
            platform.unlink()
            r8_commands: list[list[str]] = []

            def restore(project_root: Path, cache: Path | None = None) -> Path:
                self.assertEqual(r8_commands, [])
                self.assertEqual(project_root, root.resolve())
                self.assertIsNone(cache)
                _ = platform.write_bytes(b"android")
                return platform

            status = self._build_until_signed(
                root,
                r8_commands,
                extra_patches={
                    "Py2APK.cli_build.fetch_jars": mock.Mock(return_value=0),
                    "Py2APK.cli_build.fetch_platform": mock.Mock(side_effect=restore),
                },
            )

            self.assertEqual(status, 0)
            self.assertEqual(r8_commands[0][r8_commands[0].index("--lib") + 1], str(platform))

    def test_cold_start_fetches_platform_before_r8(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            self.make_project(root)
            self.assertFalse((root / "jars.db").exists())
            platform = root / "cache" / "android.jar"
            calls: list[str] = []

            def download_platform(project_root: Path, cache: Path | None = None) -> Path:
                _ = cache
                self.assertEqual(project_root, root.resolve())
                calls.append("platform")
                platform.parent.mkdir(parents=True)
                with zipfile.ZipFile(platform, "w"):
                    pass
                return platform

            r8_commands: list[list[str]] = []
            status = self._build_until_signed(
                root,
                r8_commands,
                extra_patches={
                    "Py2APK.cli_fetch_jars.fetch_platform": mock.Mock(side_effect=download_platform),
                },
                mock_compile=False,
            )

            self.assertEqual(status, 0)
            self.assertEqual(calls, ["platform"])
            self.assertTrue(platform.is_file())
            self.assertTrue((root / "jars.db").is_file())
            library = r8_commands[0][r8_commands[0].index("--lib") + 1]
            self.assertEqual(Path(library), platform.resolve())
            self.assertTrue(Path(library).is_file())

    def test_broken_dependency_symlink_fetches_again(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            self.make_project(root)
            self._add_cached_dependency(root)
            jar = root / "jars" / "okhttp.jar"
            jar.unlink()
            jar.symlink_to(root / "missing" / "okhttp.jar")
            self.assertTrue(jar.is_symlink())
            self.assertFalse(jar.is_file())
            fetched: list[Path] = []

            def repair(project_root: Path) -> int:
                fetched.append(project_root)
                broken = project_root / "jars" / "okhttp.jar"
                broken.unlink()
                _ = broken.write_bytes(b"jar")
                return 0

            r8_commands: list[list[str]] = []
            status = self._build_until_signed(
                root,
                r8_commands,
                extra_patches={"Py2APK.cli_build.fetch_jars": mock.Mock(side_effect=repair)},
            )

            self.assertEqual(status, 0)
            self.assertEqual(fetched, [root.resolve()])
            self.assertIn(str(jar), r8_commands[0])

    def test_missing_dependency_jar_asks_for_fetch(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            self.make_project(root)
            self._add_cached_dependency(root)
            (root / "jars" / "okhttp.jar").unlink()
            tools = SimpleNamespace(
                apktool=Path("/tools/apktool.jar"),
                jasmin=Path("/tools/jasmin.jar"),
                r8=Path("/tools/r8.jar"),
                signer=Path("/tools/uber-apk-signer.jar"),
            )

            def compile_first(project_root: Path) -> int:
                _ = project_root
                return 0

            def run_stage(command: list[str], project_root: Path, visible: list[str] | None = None) -> int:
                _ = visible
                self.assertEqual(project_root, root.resolve())
                self.assertNotIn("com.android.tools.r8.R8", command)
                class_file = root / ".py2apk/classes/com/example/Main.class"
                class_file.parent.mkdir(parents=True)
                _ = class_file.write_bytes(b"class")
                return 0

            errors = io.StringIO()
            with (
                mock.patch("Py2APK.cli_build.fetch_jars", return_value=0),
                mock.patch("Py2APK.cli_build.compile_project", side_effect=compile_first),
                mock.patch("Py2APK.cli_build._find_toolchain", return_value=tools),
                mock.patch("Py2APK.cli_build._run_command", side_effect=run_stage),
                contextlib.redirect_stderr(errors),
            ):
                status = build_project(root)

            self.assertEqual(status, 1)
            self.assertIn("py2apk fetch_jars", errors.getvalue())
            self.assertIn("dependency jar is missing", errors.getvalue())
            self.assertIn("okhttp.jar", errors.getvalue())


class R8PackagingTests(_BuildTestCase):
    def _ready_project(self) -> Path:
        temporary = tempfile.TemporaryDirectory()
        self.addCleanup(temporary.cleanup)
        root = Path(temporary.name).resolve()
        self.make_project(root)
        self._add_cached_dependency(root)
        return root

    def _assert_build_fails(
        self,
        root: Path,
        message: str,
        r8_runs: int = 0,
    ) -> None:
        r8_commands: list[list[str]] = []
        errors = io.StringIO()
        with contextlib.redirect_stderr(errors):
            status = self._build_until_signed(root, r8_commands)
        self.assertEqual(status, 1)
        self.assertEqual(len(r8_commands), r8_runs)
        self.assertIn(message, errors.getvalue())
        self.assertFalse((root / "dist").exists())

    def test_debug_command_ignores_keep_rules(self) -> None:
        root = self._ready_project()
        work = root / ".py2apk"
        _ = (work / "r8-mapping.txt").write_bytes(b"old mapping")
        # A directory is a broken override. Debug must not read it.
        (root / "proguard-rules.pro").mkdir()
        r8_commands: list[list[str]] = []

        self.debug = True
        status = self._build_until_signed(root, r8_commands)

        self.assertEqual(status, 0)
        self.assertEqual(
            r8_commands,
            [
                [
                    "java",
                    "-cp",
                    "/tools/r8.jar",
                    "com.android.tools.r8.R8",
                    "--debug",
                    "--no-tree-shaking",
                    "--no-minification",
                    "--map-diagnostics:MissingDefinitionsDiagnostic",
                    "error",
                    "warning",
                    "--dex",
                    "--output",
                    str(work / "dex"),
                    "--lib",
                    str(root / "platform" / "android.jar"),
                    "--min-api",
                    "23",
                    "--no-data-resources",
                    str(work / "classes/com/example/Main.class"),
                    str(root / "jars" / "okhttp.jar"),
                ]
            ],
        )
        self.assertFalse((work / "r8.pro").exists())
        self.assertFalse((work / "r8-mapping.txt").exists())

    def test_release_writes_keep_rules_and_mapping(self) -> None:
        root = self._ready_project()
        _ = (root / "AndroidManifest.xml").write_text(
            f'<manifest {ANDROID_XMLNS} package="com.demo"><application>'
            '<activity android:name=".Main" /></application></manifest>'
        )
        override = b"-dontwarn com.optional.**\n"
        _ = (root / "proguard-rules.pro").write_bytes(override)
        mapping = root / ".py2apk/r8-mapping.txt"
        _ = mapping.write_bytes(b"old mapping")

        self.assertEqual(self._build_until_signed(root, []), 0)

        self.assertEqual(
            (root / ".py2apk/r8.pro").read_bytes(),
            b"-keep class com.demo.Main { *; }\n" + VIEW_RULE + override,
        )
        self.assertEqual(mapping.read_bytes(), b"new mapping")

    def test_bad_keep_rule_inputs_stop_release_before_r8(self) -> None:
        def bad_manifest(root: Path, _victim: Path) -> None:
            _ = (root / "AndroidManifest.xml").write_text("<manifest>")

        def linked_override(root: Path, victim: Path) -> None:
            (root / "proguard-rules.pro").symlink_to(victim)

        def large_override(root: Path, _victim: Path) -> None:
            _ = (root / "proguard-rules.pro").write_bytes(b"#" * (MAX_INPUT_BYTES + 1))

        def linked_config(root: Path, victim: Path) -> None:
            (root / ".py2apk/r8.pro").symlink_to(victim)

        cases = [
            (bad_manifest, "malformed XML"),
            (linked_override, "proguard-rules.pro must not be a symlink"),
            (large_override, "larger than"),
            (linked_config, "r8.pro must not be a symlink"),
        ]
        for prepare, message in cases:
            with self.subTest(case=prepare.__name__):
                root = self._ready_project()
                victim = root / "victim"
                _ = victim.write_bytes(b"keep me")
                prepare(root, victim)
                self._assert_build_fails(root, message)
                self.assertEqual(victim.read_bytes(), b"keep me")

    def test_unsafe_mapping_path_stops_both_modes_before_r8(self) -> None:
        def linked_work(root: Path, _victim: Path) -> None:
            _ = (root / ".py2apk").rename(root / "elsewhere")
            (root / ".py2apk").symlink_to(root / "elsewhere", target_is_directory=True)

        def linked_mapping(root: Path, victim: Path) -> None:
            (root / ".py2apk/r8-mapping.txt").symlink_to(victim)

        def broken_mapping_link(root: Path, _victim: Path) -> None:
            (root / ".py2apk/r8-mapping.txt").symlink_to(root / "absent")

        def directory_mapping(root: Path, _victim: Path) -> None:
            (root / ".py2apk/r8-mapping.txt").mkdir()

        cases = [
            (linked_work, ".py2apk must not be a symlink"),
            (linked_mapping, "r8-mapping.txt must be a regular file"),
            (broken_mapping_link, "r8-mapping.txt must be a regular file"),
            (directory_mapping, "r8-mapping.txt must be a regular file"),
        ]
        for self.debug in (False, True):
            for prepare, message in cases:
                with self.subTest(case=prepare.__name__, debug=self.debug):
                    root = self._ready_project()
                    victim = root / "victim"
                    _ = victim.write_bytes(b"keep me")
                    prepare(root, victim)
                    self._assert_build_fails(root, message)
                    self.assertEqual(victim.read_bytes(), b"keep me")

    def test_r8_failure_removes_partial_mapping(self) -> None:
        root = self._ready_project()
        self.r8_status = 1
        self._assert_build_fails(root, "", r8_runs=1)
        self.assertFalse((root / ".py2apk/r8-mapping.txt").exists())
        self.assertFalse((root / "classes.dex").exists())

    def test_dependency_without_dex_sidecar_does_not_fetch(self) -> None:
        root = self._ready_project()
        self.assertEqual(list((root / "jars").glob("*.dex")), [])
        fetch = mock.Mock(return_value=1)
        status = self._build_until_signed(
            root, [], extra_patches={"Py2APK.cli_build.fetch_jars": fetch}
        )
        self.assertEqual(status, 0)
        fetch.assert_not_called()

    def test_bad_min_sdk_stops_both_modes_before_r8(self) -> None:
        cases = {
            "no_sdk_info": "",
            "no_min_sdk": "sdkInfo:\n  targetSdkVersion: 34\n",
            "text_min_sdk": "sdkInfo:\n  minSdkVersion: abc\n",
            "null_min_sdk": "sdkInfo:\n  minSdkVersion:\n",
            "list_sdk_info": "sdkInfo:\n  - minSdkVersion\n",
        }
        for self.debug in (False, True):
            for label, sdk_info in cases.items():
                with self.subTest(case=label, debug=self.debug):
                    root = self._ready_project()
                    _ = (root / "apktool.yml").write_text(f"apkFileName: app.apk\n{sdk_info}")
                    self._assert_build_fails(root, "invalid minSdkVersion")

    def test_apktool_config_that_is_not_a_mapping_is_an_error(self) -> None:
        root = self._ready_project()
        _ = (root / "apktool.yml").write_text("- apkFileName\n")
        self._assert_build_fails(root, "invalid apktool configuration")

    def test_missing_dex_output_stops_build(self) -> None:
        root = self._ready_project()
        self.dex_names = ()
        self._assert_build_fails(root, "R8 produced no classes.dex", r8_runs=1)

    def test_multidex_outputs_replace_stale_root_dex(self) -> None:
        root = self._ready_project()
        for name in ("classes.dex", "classes2.dex", "classes3.dex"):
            _ = (root / name).write_bytes(b"stale")

        self.dex_names = ("classes.dex", "classes2.dex")
        status = self._build_until_signed(root, [])

        self.assertEqual(status, 0)
        found = {path.name: path.read_bytes() for path in root.glob("*.dex")}
        self.assertEqual(
            found, {"classes.dex": b"classes.dex", "classes2.dex": b"classes2.dex"}
        )

    def test_irregular_root_dex_is_rejected_before_removal(self) -> None:
        for kind in ("symlink", "directory"):
            with self.subTest(kind=kind):
                root = self._ready_project()
                _ = (root / "classes.dex").write_bytes(b"old")
                bad = root / "classes2.dex"
                if kind == "symlink":
                    bad.symlink_to(root / "classes.dex")
                else:
                    bad.mkdir()
                self._assert_build_fails(root, "not a regular file", r8_runs=1)
                self.assertEqual((root / "classes.dex").read_bytes(), b"old")
                self.assertTrue(bad.exists())

    def test_copy_dex_outputs_rejects_links_and_reports_os_errors(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            root = Path(temporary_directory)
            dex_root = root / "dex"
            dex_root.mkdir()
            _ = (dex_root / "classes.dex").write_bytes(b"dex")
            errors = io.StringIO()
            with (
                mock.patch("Py2APK.cli_build.shutil.copy2", side_effect=OSError("disk full")),
                contextlib.redirect_stderr(errors),
            ):
                self.assertEqual(_copy_dex_outputs(dex_root, root), 1)
            self.assertIn("disk full", errors.getvalue())

            (dex_root / "classes2.dex").symlink_to(dex_root / "classes.dex")
            with contextlib.redirect_stderr(errors):
                self.assertEqual(_copy_dex_outputs(dex_root, root), 1)
            self.assertIn("not a regular file", errors.getvalue())
            self.assertFalse((root / "classes.dex").exists())


SMOKE_SOURCE = """from __future__ import annotations

from android.app import Activity
from android.content import Context
from android.os import Bundle
from android.util import AttributeSet
from android.view import View


class MainActivity(Activity):
    def onCreate(self, state: Bundle) -> None:
        super().onCreate(state)


class LayoutView(View):
    def __init__(self, context: Context, attributes: AttributeSet) -> None:
        super().__init__(context, attributes)


class OptionalDependency:
    def answer(self) -> int:
        return 42


class UnusedHelper:
    def answer(self) -> int:
        return OptionalDependency().answer()
"""


class RealR8Tests(unittest.TestCase):
    def _tools(self, root: Path) -> tuple[SimpleNamespace, Path]:
        """Return the cached tools and platform jar, or skip the test."""
        if shutil.which("java") is None:
            self.skipTest("java is not installed")
        directories = [path for path in _jar_directories(root) if path.is_dir()]
        jasmin = [_single_jar(path, "jasmin-*-jar-with-dependencies.jar") for path in directories]
        r8 = [_single_jar(path, "r8-*.jar") for path in directories]
        found = [next((jar for jar in jars if jar is not None), None) for jars in (jasmin, r8)]
        platforms = sorted((cache_root() / "platforms").glob("*/android.jar"))
        if None in found or not platforms:
            self.skipTest("Jasmin, R8, or the platform jar is not cached")
        tools = SimpleNamespace(
            apktool=Path("/tools/apktool.jar"),
            jasmin=found[0],
            r8=found[1],
            signer=Path("/tools/uber-apk-signer.jar"),
        )
        return tools, platforms[-1]

    def _build(self, root: Path, debug: bool) -> bytes:
        tools, platform = self._tools(root)
        _ = (root / "AndroidManifest.xml").write_text(
            f'<manifest {ANDROID_XMLNS} package="com.demo"><application>'
            '<activity android:name=".MainActivity" /></application></manifest>'
        )
        _ = (root / "apktool.yml").write_text(
            "apkFileName: app.apk\nsdkInfo:\n  minSdkVersion: 23\n"
        )
        source = root / "src/com/demo/MainActivity.py"
        source.parent.mkdir(parents=True)
        _ = source.write_text(SMOKE_SOURCE)
        write_project_database(root / "jars.db", [(platform, "platform", "platform:android")])

        def run_stage(command: list[str], project_root: Path) -> int:
            if str(tools.jasmin) in command:
                status = _run_command(command, project_root)
                # Now UnusedHelper names a class that R8 cannot find.
                (root / ".py2apk/classes/com/demo/OptionalDependency.class").unlink()
                return status
            if str(tools.apktool) not in command:
                return _run_command(command, project_root)
            (root / "dist").mkdir()
            _ = (root / "dist/app.apk").write_bytes(b"apk")
            return 0

        with (
            mock.patch("Py2APK.cli_build._find_toolchain", return_value=tools),
            mock.patch("Py2APK.cli_build._run_command", side_effect=run_stage),
            mock.patch(
                "Py2APK.cli_build._sign_apk", return_value=root / "dist/app.signed.apk"
            ),
        ):
            self.assertEqual(build_project(root, debug=debug), 0)
        return (root / "classes.dex").read_bytes()

    def test_release_strips_unused_classes_and_debug_keeps_them(self) -> None:
        for debug in (False, True):
            with (
                self.subTest(debug=debug),
                tempfile.TemporaryDirectory() as temporary_directory,
            ):
                root = Path(temporary_directory).resolve()
                dex = self._build(root, debug)
                self.assertIn(b"Lcom/demo/MainActivity;", dex)
                self.assertIn(b"Lcom/demo/LayoutView;", dex)
                self.assertEqual(b"Lcom/demo/UnusedHelper;" in dex, debug)
                mapping = root / ".py2apk/r8-mapping.txt"
                self.assertEqual(mapping.is_file(), not debug)
                if not debug:
                    text = mapping.read_text(encoding="utf-8")
                    self.assertIn("com.demo.MainActivity -> com.demo.MainActivity", text)
                    self.assertNotIn("com.demo.UnusedHelper ->", text)


if __name__ == "__main__":
    _ = unittest.main()
