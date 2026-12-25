from __future__ import annotations

import contextlib
import io
import tempfile
import unittest
from pathlib import Path
from unittest import mock

from Py2APK import cli


class CliTests(unittest.TestCase):
    def run_cli(self, *args: str) -> tuple[int, str, str]:
        output = io.StringIO()
        errors = io.StringIO()
        with contextlib.redirect_stdout(output), contextlib.redirect_stderr(errors):
            status = cli.main(args)
        return status, output.getvalue(), errors.getvalue()

    def test_no_command_prints_help(self) -> None:
        status, output, errors = self.run_cli()

        self.assertEqual(status, 0)
        self.assertEqual(errors, "")
        self.assertIn("COMMAND", output)
        self.assertIn("setup", output)
        self.assertIn("init", output)
        self.assertIn("compile", output)
        self.assertIn("build", output)

    def test_setup_forwards_destination(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            destination = Path(temporary_directory) / "jars"
            with mock.patch("Py2APK.cli.download_jars", return_value=0) as download_jars:
                status, output, errors = self.run_cli("setup", "--dst", str(destination))

        self.assertEqual(status, 0)
        self.assertEqual(output, "")
        self.assertEqual(errors, "")
        download_jars.assert_called_once_with(destination)

    def test_init_recursively_copies_template(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            destination = Path(temporary_directory) / "helloworld2"
            status, output, errors = self.run_cli(
                "init",
                "--template",
                "helloworld",
                "--icon",
                "file.svg",
                "--pkg",
                "com.example.myapp",
                "--name",
                "My First App",
                str(destination),
            )

            self.assertEqual(status, 0)
            self.assertEqual(errors, "")
            self.assertIn(f"initialized: {destination}", output)
            self.assertIn("template: helloworld", output)
            self.assertIn("icon: file.svg", output)
            self.assertIn("package: com.example.myapp", output)
            self.assertIn("name: My First App", output)
            self.assertTrue(
                (
                    destination
                    / "src/com/example/myapp/main_activity.py"
                ).is_file()
            )
            self.assertTrue((destination / "apktool.yml").is_file())
            self.assertFalse((destination / "target").exists())

    def test_init_creates_a_welcome_activity(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            destination = Path(temporary_directory) / "blank-project"
            status, _output, errors = self.run_cli(
                "init",
                "--template",
                "blank",
                "--icon",
                "file.svg",
                "--pkg",
                "com.example.blank",
                "--name",
                "Blank",
                str(destination),
            )

            self.assertEqual(status, 0)
            self.assertEqual(errors, "")
            activity = destination / "src/com/example/blank/main_activity.py"
            self.assertIn("Welcome to my first app", activity.read_text(encoding="utf-8"))
            self.assertIn(
                'package="com.example.blank"',
                (destination / "AndroidManifest.xml").read_text(encoding="utf-8"),
            )
            self.assertIn(
                "<string name=\"app_name\">Blank</string>",
                (destination / "res/values/strings.xml").read_text(encoding="utf-8"),
            )
            self.assertEqual((destination / "deps.txt").read_text(encoding="utf-8"), "")

    def test_init_leaves_template_images_unchanged(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            destination = Path(temporary_directory) / "kitchensink"
            status, _output, errors = self.run_cli(
                "init",
                "--template",
                "kitchensink",
                "--pkg",
                "com.example.kitchensink",
                "--name",
                "Demo App",
                str(destination),
            )

            picture = destination / "assets/alhambra.jpg"
            source = destination / "src/com/example/kitchensink/actions.py"
            self.assertEqual(status, 0)
            self.assertEqual(errors, "")
            self.assertFalse((destination / "src/__PACKAGE__").exists())
            self.assertEqual(picture.read_bytes()[:3], b"\xff\xd8\xff")
            self.assertIn("com.example.kitchensink.MAIL_SENT", source.read_text(encoding="utf-8"))
            self.assertIn(
                "Demo App",
                (destination / "res/values/strings.xml").read_text(encoding="utf-8"),
            )

    def test_init_refuses_an_existing_destination(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            destination = Path(temporary_directory) / "existing"
            destination.mkdir()
            marker = destination / "keep.txt"
            _ = marker.write_text("keep")

            status, output, errors = self.run_cli(
                "init",
                "--template",
                "helloworld",
                "--icon",
                "file.svg",
                "--pkg",
                "com.example.myapp",
                "--name",
                "My First App",
                str(destination),
            )

            self.assertEqual(status, 1)
            self.assertEqual(output, "")
            self.assertIn("destination already exists", errors)
            self.assertEqual(marker.read_text(), "keep")

    def test_init_rejects_an_unknown_template(self) -> None:
        with tempfile.TemporaryDirectory() as temporary_directory:
            destination = Path(temporary_directory) / "unknown"
            status, output, errors = self.run_cli(
                "init",
                "--template",
                "missing",
                "--icon",
                "file.svg",
                "--pkg",
                "com.example.myapp",
                "--name",
                "My First App",
                str(destination),
            )

            self.assertEqual(status, 1)
            self.assertEqual(output, "")
            self.assertIn("unknown template 'missing'", errors)
            self.assertFalse(destination.exists())

    def test_build_defaults_to_current_directory(self) -> None:
        with mock.patch("Py2APK.cli.build_project", return_value=0) as build_project:
            status, output, errors = self.run_cli("build")

        self.assertEqual(status, 0)
        self.assertEqual(output, "")
        self.assertEqual(errors, "")
        build_project.assert_called_once_with(Path(), debug=False, checked_int=False)

    def test_build_forwards_debug(self) -> None:
        for arguments in (("--debug", "app"), ("app", "--debug")):
            with (
                self.subTest(arguments=arguments),
                mock.patch("Py2APK.cli.build_project", return_value=0) as build_project,
            ):
                status, _output, errors = self.run_cli("build", *arguments)

                self.assertEqual(status, 0)
                self.assertEqual(errors, "")
                build_project.assert_called_once_with(
                    Path("app"), debug=True, checked_int=False
                )


if __name__ == "__main__":
    _ = unittest.main()
