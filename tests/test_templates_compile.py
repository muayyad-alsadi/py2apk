"""Every packaged template must compile against its real jars."""

from __future__ import annotations

import io
import tempfile
import unittest
from contextlib import redirect_stderr, redirect_stdout
from pathlib import Path
from unittest.mock import patch

from Py2APK.cli_compile import compile_project
from Py2APK.cli_fetch_jars import fetch_jars
from Py2APK.cli_init import init_project
from Py2APK.downloader import DownloadError

_TEMPLATES = Path(__file__).resolve().parent.parent / "templates"
# Not a real HTTP status. It marks a download that the test blocks.
_NOT_CACHED = 599


def _no_network(jobs: list[tuple[str, Path]], on_complete: object = None) -> list[str]:
    _ = on_complete
    raise DownloadError(jobs[0][0], _NOT_CACHED)


def _compile_template(test: unittest.TestCase, name: str, root: Path) -> None:
    """Create and compile one template. Skip when a jar is not cached."""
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
        compiled = compile_project(root)
    test.assertEqual((created, fetched, compiled), (0, 0, 0), output.getvalue())


class TemplateTests(unittest.TestCase):
    def test_each_template_compiles(self) -> None:
        names = sorted(path.name for path in _TEMPLATES.iterdir() if path.is_dir())
        self.assertIn("chart", names)
        for name in names:
            with (
                self.subTest(template=name),
                tempfile.TemporaryDirectory() as temporary,
            ):
                _compile_template(self, name, Path(temporary) / name)


if __name__ == "__main__":
    unittest.main()
