"""Names from a sibling module, and functions kept in a field."""

from __future__ import annotations

import unittest

from _compile_helpers import _run_jvm_case

_LETTERS = """\
from collections.abc import Iterator
from dataclasses import dataclass

PREFIX: str = "Re: "

@dataclass
class Letter:
    title: str

def titles(first: str, second: str) -> Iterator[str]:
    yield f"{PREFIX}{first}"
    yield f"{PREFIX}{second}"
"""

# This file has only a class, so the class is directly in the package.
_NOTICE = """\
from __future__ import annotations
from collections.abc import Callable

class Notice:
    on_text: Callable[[str], None]

    def __init__(self, on_text: Callable[[str], None]) -> None:
        self.on_text = on_text

    def send(self, text: str) -> None:
        self.on_text(text)
"""

_MARKS = """\
from collections.abc import Iterator
from contextlib import contextmanager

@contextmanager
def marked(text: str) -> Iterator[str]:
    print("open")
    yield text
    print("close")
"""

_SCREEN = """\
from .letters import PREFIX, Letter, titles as make_titles
from .marks import marked
from .notice import Notice

class Screen:
    last: str

    def show(self, text: str) -> None:
        self.last = f"shown {text}"

    def run(self) -> None:
        notice = Notice(self.show)
        for title in make_titles("a", "b"):
            notice.send(title)
            print(self.last)
        letter = Letter(title=PREFIX)
        print(letter.title)
        with marked("body") as text:
            print(text)
"""

_MAIN = """\
from demo import Screen

def main(args: list[str]) -> None:
    Screen().run()
"""

_OUTPUT = ["shown Re: a", "shown Re: b", "Re: ", "open", "body", "close"]


class SiblingModuleTests(unittest.TestCase):
    def test_imports_classes_functions_and_constants(self) -> None:
        files = {
            "Main.py": _MAIN,
            "demo/letters.py": _LETTERS,
            "demo/marks.py": _MARKS,
            "demo/notice.py": _NOTICE,
            "demo/screen.py": _SCREEN,
        }
        _run_jvm_case(self, files, _OUTPUT)

    def test_rejects_a_name_that_the_sibling_does_not_have(self) -> None:
        files = {
            "demo/letters.py": _LETTERS,
            "demo/screen.py": "from .letters import missing\n",
        }
        with self.assertRaisesRegex(AssertionError, "compile_project failed"):
            _run_jvm_case(self, files, [])


if __name__ == "__main__":
    unittest.main()
