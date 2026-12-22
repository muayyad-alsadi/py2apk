import sys
import unittest
from pathlib import Path

_REPO = Path(__file__).resolve().parent.parent


def _listed_packages() -> set[str]:
    if sys.version_info < (3, 11):
        raise unittest.SkipTest("tomllib requires Python 3.11+")
    import tomllib

    data = tomllib.loads((_REPO / "pyproject.toml").read_text(encoding="utf-8"))
    packages: list[str] = data["tool"]["setuptools"]["packages"]
    return set(packages)


class PackagingTests(unittest.TestCase):
    def test_all_py2apk_subpackages_are_listed_in_pyproject(self) -> None:
        pkg_root = _REPO / "Py2APK"
        expected = {
            path.parent.relative_to(_REPO).as_posix().replace("/", ".")
            for path in pkg_root.rglob("*.py")
            if "__pycache__" not in path.parts
        }
        listed = _listed_packages()
        missing = sorted(expected - listed)
        self.assertEqual(
            missing,
            [],
            f"Missing packages in pyproject.toml [tool.setuptools]: {missing}",
        )


if __name__ == "__main__":
    unittest.main(verbosity=2)
