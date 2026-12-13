#!/usr/bin/env python3
"""text_replace: replace exact literal bytes in a file, once, idempotently.

Supports:
  text_replace.py --json   (reads JSON object on stdin)
  text_replace.py PATH OLD_FILE NEW_FILE check|apply
"""

from __future__ import annotations

import json
import os
import shutil
import sys
import tempfile
from pathlib import Path
from typing import Any


def _write_atomic(path: Path, data: bytes) -> None:
    """Write data atomically to path while preserving permissions."""
    fd, tmp_name = tempfile.mkstemp(dir=path.resolve().parent)
    tmp_path = Path(tmp_name)
    with os.fdopen(fd, "wb") as handle:
        handle.write(data)
    shutil.copymode(path, tmp_path)
    tmp_path.replace(path)


def _apply_edit(
    raw_path: str, old: bytes, new: bytes, mode: str, label: str
) -> None:
    path = Path(raw_path)
    text = path.read_bytes()
    if not old:
        sys.exit(f"{raw_path}: the old text ({label}) is empty")
    done = new in text if new else old not in text
    if done:
        sys.stdout.write("ok\n")
        return
    count = text.count(old)
    if count != 1:
        sys.exit(
            f"{raw_path}: the old text ({label}) is there {count} times; "
            "it must be there once"
        )
    if mode == "apply":
        _write_atomic(path, text.replace(old, new))
    sys.stdout.write("changed\n")


def _run_json(req: dict[str, Any]) -> None:
    raw_path = req.get("path")
    mode = req.get("mode", "apply")
    if not isinstance(raw_path, str) or mode not in ("check", "apply"):
        sys.exit("text_replace: invalid path or mode")

    if req.get("old") is not None and req.get("new") is not None:
        old = Path(req["old"]).read_bytes()
        new = Path(req["new"]).read_bytes()
        label = str(req["old"])
    elif req.get("old_text") is not None and req.get("new_text") is not None:
        old = str(req["old_text"]).encode("utf-8")
        new = str(req["new_text"]).encode("utf-8")
        label = "old_text"
    else:
        sys.exit(f"{raw_path}: provide either old/new or old_text/new_text")

    _apply_edit(raw_path, old, new, mode, label)


if __name__ == "__main__":
    if len(sys.argv) == 2 and sys.argv[1] == "--json":
        _run_json(json.loads(sys.stdin.read()))
    elif len(sys.argv) == 5 and sys.argv[4] in ("check", "apply"):
        _apply_edit(
            sys.argv[1],
            Path(sys.argv[2]).read_bytes(),
            Path(sys.argv[3]).read_bytes(),
            sys.argv[4],
            sys.argv[2],
        )
    else:
        sys.exit(__doc__)
