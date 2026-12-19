"""Every packaged template must compile against its real jars."""

from __future__ import annotations

import io
import shutil
import subprocess
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from Py2APK.cli_compile import compile_project
from Py2APK.cli_fetch_jars import fetch_jars
from Py2APK.cli_init import init_project
from Py2APK.cli_stubs import write_stubs
from Py2APK.downloader import DownloadError

_TEMPLATES = Path(__file__).resolve().parent.parent / "templates"
# Not a real HTTP status. It marks a download that the test blocks.
_NOT_CACHED = 599


def _no_network(jobs: list[tuple[str, Path]], on_complete: object = None) -> list[str]:
    _ = on_complete
    raise DownloadError(jobs[0][0], _NOT_CACHED)


def create_template(test: unittest.TestCase, name: str, root: Path) -> None:
    """Create one template with its jars. Skip when a jar is not cached."""
    output = io.StringIO()
    with (
        redirect_stdout(output),
        redirect_stderr(output),
        patch("Py2APK.cli_init._template_root", return_value=_TEMPLATES),
        patch("Py2APK.cli_fetch_jars.download_files", _no_network),
        patch("Py2APK.cli_fetch_platform.download_files", _no_network),
    ):
        created = init_project(name, None, "com.example.demo", "Demo", root)
        fetched = fetch_jars(root)
        if fetched != 0 and str(_NOT_CACHED) in output.getvalue():
            test.skipTest(f"the jars of template {name} are not cached")
    test.assertEqual((created, fetched), (0, 0), output.getvalue())


def _compile_template(test: unittest.TestCase, name: str, root: Path) -> None:
    create_template(test, name, root)
    output = io.StringIO()
    with redirect_stdout(output), redirect_stderr(output):
        compiled = compile_project(root)
    test.assertEqual(compiled, 0, output.getvalue())


def _run_tool(test: unittest.TestCase, root: Path, *command: str) -> None:
    if shutil.which(command[0]) is None:
        test.skipTest(f"{command[0]} is not installed")
    ran = subprocess.run(  # noqa: S603
        command, cwd=root, check=False, capture_output=True, text=True
    )
    test.assertEqual(ran.returncode, 0, ran.stdout + ran.stderr)
    test.assertNotIn("warning[", ran.stdout)


def _template_names() -> list[str]:
    return sorted(path.name for path in _TEMPLATES.iterdir() if path.is_dir())


# Each line has a mistake that only the types of Android can show.
_MISTAKES = """\
from android.app import Activity, AlertDialog
from android.widget import Button


class Wrong(Activity):
    def onDestroy(self, extra: int) -> None: ...


def wrong(button: Button, activity: Activity) -> None:
    button.setTextt("x")
    button.setText([])
    button.setPadding(1, 2, 3)
    button.setOnClickListener(lambda view, extra: None)
    AlertDialog.Builder(activity).setTitlee("x")
"""

_CORRECT = """\
from android.app import Activity, AlertDialog
from android.content import Intent
from android.os import Bundle
from android.widget import Button, TextView
from java.lang import Integer
from java.util import ArrayList


class Right(Activity):
    def onCreate(self, state: Bundle | None) -> None:
        super().onCreate(state)

    def onActivityResult(self, request: int, result: int, data: Intent) -> None:
        super().onActivityResult(request, result, data)


def right(button: Button, activity: Activity) -> None:
    button.setPadding(left=1, top=2, right=3, bottom=4)
    button.setOnClickListener(None)
    size: int | None = Integer.valueOf(3)
    Integer.valueOf(3 if size is None else size)
    button.setOnClickListener(lambda view: view.getId())
    label: TextView = activity.findViewById(1)
    label.setText(button.getText())
    AlertDialog.Builder(activity).setItems(["a"], None).show()
    names = ArrayList()
    print("a" in names)
"""


class TemplateTests(unittest.TestCase):
    def test_each_template_compiles(self) -> None:
        self.assertIn("chart", _template_names())
        for name in _template_names():
            with (
                self.subTest(template=name),
                tempfile.TemporaryDirectory() as temporary,
            ):
                _compile_template(self, name, Path(temporary) / name)

    def test_each_template_passes_its_own_check_and_lint(self) -> None:
        for name in _template_names():
            with (
                self.subTest(template=name),
                tempfile.TemporaryDirectory() as temporary,
            ):
                root = Path(temporary) / name
                create_template(self, name, root)
                self.assertEqual(write_stubs(root), 0)
                _run_tool(self, root, "ty", "check", "src")
                _run_tool(self, root, "ruff", "check", ".")
                _run_tool(self, root, "ruff", "format", "--check", ".")

    def test_the_templates_share_the_tool_files(self) -> None:
        for name in ("justfile", "pyproject.toml", ".gitignore"):
            texts = {
                (_TEMPLATES / template / name).read_text(encoding="utf-8")
                for template in _template_names()
            }
            self.assertEqual(len(texts), 1, name)

    def test_the_stubs_find_mistakes_and_accept_correct_calls(self) -> None:
        if shutil.which("ty") is None:
            self.skipTest("ty is not installed")
        with tempfile.TemporaryDirectory() as temporary:
            root = Path(temporary) / "app"
            create_template(self, "blank", root)
            self.assertEqual(write_stubs(root), 0)
            _ = (root / "src" / "right.py").write_text(_CORRECT, encoding="utf-8")
            _run_tool(self, root, "ty", "check", "src")
            _ = (root / "src" / "wrong.py").write_text(_MISTAKES, encoding="utf-8")
            ran = subprocess.run(
                ["ty", "check", "--output-format", "concise", "src"],  # noqa: S607
                cwd=root,
                check=False,
                capture_output=True,
                text=True,
            )
        lines = [int(line.split(":")[1]) for line in ran.stdout.splitlines() if ".py:" in line]
        self.assertEqual(lines, [6, 10, 11, 12, 13, 14], ran.stdout)


if __name__ == "__main__":
    unittest.main()
