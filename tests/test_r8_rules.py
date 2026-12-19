from __future__ import annotations

import tempfile
import unittest
from pathlib import Path
from unittest import mock

from Py2APK.r8_rules import (
    MAX_INPUT_BYTES,
    manifest_component_classes,
    write_r8_config,
)

ANDROID_XMLNS = 'xmlns:android="http://schemas.android.com/apk/res/android"'


def _write_manifest(root: Path, xml_text: str) -> Path:
    path = root / "AndroidManifest.xml"
    path.write_text(xml_text, encoding="utf-8")
    return path


class TestManifestComponentClasses(unittest.TestCase):
    def test_valid_manifest_cases(self) -> None:
        cases: list[tuple[str, str, tuple[str, ...]]] = [
            (
                "relative_unqualified_and_qualified",
                f"""<?xml version="1.0" encoding="utf-8"?>
<manifest {ANDROID_XMLNS} package="com.example.app">
    <application>
        <activity android:name=".MainActivity" />
        <activity android:name="SecondActivity" />
        <activity android:name="com.other.Thing" />
    </application>
</manifest>
""",
                (
                    "com.example.app.MainActivity",
                    "com.example.app.SecondActivity",
                    "com.other.Thing",
                ),
            ),
            (
                "template_package_placeholder_and_inner_class",
                f"""<?xml version="1.0" encoding="utf-8"?>
<manifest {ANDROID_XMLNS} package="__PACKAGE__">
    <application>
        <activity android:name=".MainActivity" />
        <activity android:name=".MainActivity$Inner" />
        <service android:name="com.other.Outer$Worker" />
    </application>
</manifest>
""",
                (
                    "__PACKAGE__.MainActivity",
                    "__PACKAGE__.MainActivity$Inner",
                    "com.other.Outer$Worker",
                ),
            ),
            (
                "all_components_application_attrs_and_alias_target",
                f"""<?xml version="1.0" encoding="utf-8"?>
<manifest {ANDROID_XMLNS} package="com.demo">
    <application
        android:name=".MyApp"
        android:backupAgent="MyBackupAgent"
        android:appComponentFactory="androidx.core.app.CoreComponentFactory"
        android:manageSpaceActivity=".ManageSpaceActivity"
        android:label="@string/app_name">
        <activity android:name=".MainActivity">
            <intent-filter>
                <action android:name="android.intent.action.MAIN" />
                <category android:name="android.intent.category.LAUNCHER" />
            </intent-filter>
            <meta-data android:name="com.demo.META_KEY" android:value="1" />
        </activity>
        <service android:name=".SyncService" />
        <receiver android:name=".BootReceiver" />
        <provider android:name=".DataProvider" />
        <activity-alias
            android:name=".LauncherAlias"
            android:targetActivity=".MainActivity" />
        <activity-alias
            android:name=".OtherAlias"
            android:targetActivity="AliasTarget" />
        <meta-data android:name="com.demo.APP_META" android:value="2" />
    </application>
</manifest>
""",
                (
                    "androidx.core.app.CoreComponentFactory",
                    "com.demo.AliasTarget",
                    "com.demo.BootReceiver",
                    "com.demo.DataProvider",
                    "com.demo.MainActivity",
                    "com.demo.ManageSpaceActivity",
                    "com.demo.MyApp",
                    "com.demo.MyBackupAgent",
                    "com.demo.SyncService",
                ),
            ),
            (
                "duplicates_sorted_and_custom_ns_prefix",
                """<?xml version="1.0" encoding="utf-8"?>
<manifest xmlns:a="http://schemas.android.com/apk/res/android" package="com.dup">
    <application a:name=".ZApp">
        <activity a:name=".BActivity" />
        <activity a:name="com.dup.BActivity" />
        <activity a:name=".AActivity" />
        <activity-alias a:name=".Alias" a:targetActivity=".AActivity" />
    </application>
</manifest>
""",
                (
                    "com.dup.AActivity",
                    "com.dup.BActivity",
                    "com.dup.ZApp",
                ),
            ),
            (
                "empty_manifest_no_application_no_package",
                "<manifest />",
                (),
            ),
            (
                "fixture_package_java_keyword_new_empty",
                "<manifest package='new' />",
                (),
            ),
            (
                "fixture_package_java_keyword_new_with_activity",
                f"""<manifest {ANDROID_XMLNS} package="new">
    <application>
        <activity android:name=".MainActivity" />
    </application>
</manifest>
""",
                ("new.MainActivity",),
            ),
            (
                "fully_qualified_names_without_package",
                f"""<manifest {ANDROID_XMLNS}>
    <application android:name="com.fq.App">
        <activity android:name="com.fq.MainActivity" />
        <activity-alias android:name=".IgnoredAlias" android:targetActivity="com.fq.Target" />
    </application>
</manifest>
""",
                (
                    "com.fq.App",
                    "com.fq.MainActivity",
                    "com.fq.Target",
                ),
            ),
        ]

        for label, xml_text, expected in cases:
            with self.subTest(case=label), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                _write_manifest(root, xml_text)
                self.assertEqual(manifest_component_classes(root), expected)

    def test_rejection_cases(self) -> None:
        cases: list[tuple[str, str, str, str, str]] = [
            (
                "relative_missing_package",
                f'<manifest {ANDROID_XMLNS}><application><activity android:name=".MainActivity" /></application></manifest>',
                "activity",
                "android:name",
                ".MainActivity",
            ),
            (
                "unqualified_missing_package",
                f'<manifest {ANDROID_XMLNS}><application><service android:name="MyService" /></application></manifest>',
                "service",
                "android:name",
                "MyService",
            ),
            (
                "invalid_package_for_relative_name",
                f'<manifest {ANDROID_XMLNS} package="com..bad"><application><receiver android:name=".BootReceiver" /></application></manifest>',
                "receiver",
                "android:name",
                ".BootReceiver",
            ),
            (
                "whitespace_in_class_name",
                f'<manifest {ANDROID_XMLNS} package="com.demo"><application><activity android:name="com.demo.Bad Name" /></application></manifest>',
                "activity",
                "android:name",
                "com.demo.Bad Name",
            ),
            (
                "newline_injection",
                f'<manifest {ANDROID_XMLNS} package="com.demo"><application><activity android:name="com.demo.Main&#10;-dontshrink" /></application></manifest>',
                "activity",
                "android:name",
                "com.demo.Main\n-dontshrink",
            ),
            (
                "braces_injection",
                f'<manifest {ANDROID_XMLNS} package="com.demo"><application><provider android:name="com.demo.P{{*}}" /></application></manifest>',
                "provider",
                "android:name",
                "com.demo.P{*}",
            ),
            (
                "semicolon_injection",
                f'<manifest {ANDROID_XMLNS} package="com.demo"><application android:name="com.demo.App;" /></manifest>',
                "application",
                "android:name",
                "com.demo.App;",
            ),
            (
                "wildcard_star",
                f'<manifest {ANDROID_XMLNS} package="com.demo"><application android:backupAgent="com.demo.*" /></manifest>',
                "application",
                "android:backupAgent",
                "com.demo.*",
            ),
            (
                "resource_reference",
                f'<manifest {ANDROID_XMLNS} package="com.demo"><application android:appComponentFactory="@string/factory" /></manifest>',
                "application",
                "android:appComponentFactory",
                "@string/factory",
            ),
            (
                "repeated_dots",
                f'<manifest {ANDROID_XMLNS} package="com.demo"><application><activity android:name="com..demo.Main" /></application></manifest>',
                "activity",
                "android:name",
                "com..demo.Main",
            ),
            (
                "leading_double_dot",
                f'<manifest {ANDROID_XMLNS} package="com.demo"><application><activity android:name="..Main" /></application></manifest>',
                "activity",
                "android:name",
                "..Main",
            ),
            (
                "trailing_dot",
                f'<manifest {ANDROID_XMLNS} package="com.demo"><application><activity-alias android:name=".A" android:targetActivity="com.demo.Main." /></application></manifest>',
                "activity-alias",
                "android:targetActivity",
                "com.demo.Main.",
            ),
            (
                "empty_class_name",
                f'<manifest {ANDROID_XMLNS} package="com.demo"><application android:manageSpaceActivity="" /></manifest>',
                "application",
                "android:manageSpaceActivity",
                "",
            ),
        ]

        for label, xml_text, element, attribute, raw_value in cases:
            with self.subTest(case=label), tempfile.TemporaryDirectory() as tmp:
                root = Path(tmp)
                manifest_path = _write_manifest(root, xml_text)
                with self.assertRaises(ValueError) as ctx:
                    manifest_component_classes(root)
                msg = str(ctx.exception)
                self.assertIn(str(manifest_path), msg)
                self.assertIn(element, msg)
                self.assertIn(attribute, msg)
                self.assertIn(repr(raw_value), msg)

    def test_missing_malformed_unsafe_and_wrong_root_manifest(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest_path = root / "AndroidManifest.xml"
            with self.assertRaises(ValueError) as ctx:
                manifest_component_classes(root)
            self.assertIn(str(manifest_path), str(ctx.exception))

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest_path = _write_manifest(root, "<manifest><unclosed></manifest>")
            with self.assertRaises(ValueError) as ctx:
                manifest_component_classes(root)
            self.assertIn(str(manifest_path), str(ctx.exception))

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest_path = _write_manifest(
                root,
                '<!DOCTYPE manifest [<!ENTITY xxe "bad">]><manifest />',
            )
            with self.assertRaises(ValueError) as ctx:
                manifest_component_classes(root)
            self.assertIn(str(manifest_path), str(ctx.exception))

        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            manifest_path = _write_manifest(root, "<resources />")
            with self.assertRaises(ValueError) as ctx:
                manifest_component_classes(root)
            msg = str(ctx.exception)
            self.assertIn(str(manifest_path), msg)
            self.assertIn("resources", msg)


_DEMO_MANIFEST = f"""<manifest {ANDROID_XMLNS} package="com.demo">
    <application>
        <activity android:name=".MainActivity" />
    </application>
</manifest>
"""
_VIEW_RULE = (
    b"-keepclasseswithmembers class * extends android.view.View "
    b"{ <init>(android.content.Context, android.util.AttributeSet); }\n"
)
_DEMO_RULES = b"-keep class com.demo.MainActivity { *; }\n" + _VIEW_RULE


class TestInputGuards(unittest.TestCase):
    def test_unsupported_encoding_raises_value_error(self) -> None:
        for encoding in ("no-such-encoding", "utf-32", "shift_jis"):
            with (
                self.subTest(encoding=encoding),
                tempfile.TemporaryDirectory() as tmp,
            ):
                root = Path(tmp)
                manifest_path = _write_manifest(
                    root,
                    f'<?xml version="1.0" encoding="{encoding}"?><manifest />',
                )
                with self.assertRaises(ValueError) as ctx:
                    manifest_component_classes(root)
                self.assertIn(str(manifest_path), str(ctx.exception))

    def test_symlinked_manifest_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp, tempfile.TemporaryDirectory() as out:
            root = Path(tmp)
            target = _write_manifest(Path(out), "<manifest package='new' />")
            (root / "AndroidManifest.xml").symlink_to(target)
            with self.assertRaises(ValueError) as ctx:
                manifest_component_classes(root)
            self.assertIn("symlink", str(ctx.exception))

    def test_oversized_manifest_is_rejected(self) -> None:
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            padding = " " * (MAX_INPUT_BYTES + 1)
            _write_manifest(root, f"<manifest package='new'>{padding}</manifest>")
            with self.assertRaises(ValueError) as ctx:
                manifest_component_classes(root)
            self.assertIn("larger than", str(ctx.exception))


class TestWriteR8Config(unittest.TestCase):
    def _project(self, manifest: str, override: bytes | None = None) -> Path:
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        root = Path(tmp.name)
        _write_manifest(root, manifest)
        if override is not None:
            (root / "proguard-rules.pro").write_bytes(override)
        return root

    def test_writes_rules_and_creates_parent_dir(self) -> None:
        root = self._project(
            f"""<manifest {ANDROID_XMLNS} package="com.demo">
    <application android:name=".App">
        <activity android:name=".MainActivity" />
    </application>
</manifest>
"""
        )
        out_path = write_r8_config(root)
        self.assertEqual(out_path, root / ".py2apk" / "r8.pro")
        self.assertEqual(
            out_path.read_bytes(),
            b"-keep class com.demo.App { *; }\n"
            b"-keep class com.demo.MainActivity { *; }\n" + _VIEW_RULE,
        )

    def test_appends_override_bytes_verbatim(self) -> None:
        override = b"# user rules\r\n-dontwarn com.example.**\r\n-keep class Foo"
        root = self._project(_DEMO_MANIFEST, override)
        self.assertEqual(write_r8_config(root).read_bytes(), _DEMO_RULES + override)

    def test_manifest_without_components_keeps_view_rule(self) -> None:
        for override in (None, b"# only user rules\r\n-keep class Custom"):
            with self.subTest(override=override):
                root = self._project("<manifest package='new' />", override)
                self.assertEqual(
                    write_r8_config(root).read_bytes(), _VIEW_RULE + (override or b"")
                )

    def test_non_file_override_raises_value_error(self) -> None:
        root = self._project("<manifest package='new' />")
        (root / "proguard-rules.pro").mkdir()
        with self.assertRaises(ValueError) as ctx:
            write_r8_config(root)
        self.assertIn("proguard-rules.pro", str(ctx.exception))

    def test_symlinked_override_is_rejected(self) -> None:
        root = self._project("<manifest package='new' />")
        with tempfile.TemporaryDirectory() as out:
            secret = Path(out) / "secret.txt"
            secret.write_bytes(b"secret")
            (root / "proguard-rules.pro").symlink_to(secret)
            with self.assertRaises(ValueError) as ctx:
                write_r8_config(root)
        self.assertIn("symlink", str(ctx.exception))
        self.assertFalse((root / ".py2apk" / "r8.pro").exists())

    def test_oversized_override_is_rejected(self) -> None:
        root = self._project(
            "<manifest package='new' />", b"#" * (MAX_INPUT_BYTES + 1)
        )
        with self.assertRaises(ValueError) as ctx:
            write_r8_config(root)
        self.assertIn("larger than", str(ctx.exception))

    def test_symlinked_out_dir_is_rejected(self) -> None:
        root = self._project(_DEMO_MANIFEST)
        with tempfile.TemporaryDirectory() as out:
            (root / ".py2apk").symlink_to(out, target_is_directory=True)
            with self.assertRaises(ValueError) as ctx:
                write_r8_config(root)
            self.assertIn("symlink", str(ctx.exception))
            self.assertEqual(list(Path(out).iterdir()), [])

    def test_symlinked_output_file_is_rejected(self) -> None:
        root = self._project(_DEMO_MANIFEST)
        (root / ".py2apk").mkdir()
        with tempfile.TemporaryDirectory() as out:
            target = Path(out) / "victim"
            target.write_bytes(b"keep me")
            (root / ".py2apk" / "r8.pro").symlink_to(target)
            with self.assertRaises(ValueError) as ctx:
                write_r8_config(root)
            self.assertIn("symlink", str(ctx.exception))
            self.assertEqual(target.read_bytes(), b"keep me")

    def test_oversized_existing_output_is_replaced(self) -> None:
        root = self._project(_DEMO_MANIFEST)
        (root / ".py2apk").mkdir()
        old = root / ".py2apk" / "r8.pro"
        old.write_bytes(_DEMO_RULES + b"x" * (MAX_INPUT_BYTES + 1))
        self.assertEqual(write_r8_config(root).read_bytes(), _DEMO_RULES)

    def test_idempotent_skips_rewrite_when_bytes_match(self) -> None:
        root = self._project(_DEMO_MANIFEST)
        first_path = write_r8_config(root)
        first_bytes = first_path.read_bytes()
        with mock.patch.object(Path, "replace") as mock_replace:
            second_path = write_r8_config(root)
        self.assertEqual(second_path, first_path)
        self.assertEqual(second_path.read_bytes(), first_bytes)
        mock_replace.assert_not_called()


if __name__ == "__main__":
    unittest.main()
