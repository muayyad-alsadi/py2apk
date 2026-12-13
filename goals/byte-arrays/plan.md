# Plan: Lower bytes to byte[]

Design is fixed in [`facts.md`](facts.md). Execute in order. Type
every new function. Return early from a failing guard.

## Phase 1 — Descriptor and constant typing

- [x] In `Py2APK/compiler_j/types.py`, add `"bytes": "[B"` to
      `_BUILTIN_TYPES`, `"B": "byte"` to `_NEWARRAY`, and
      `"B": "baload"` / `"B": "bastore"` to `_ARRAY_LOAD` and
      `_ARRAY_STORE`.
- [x] In `Py2APK/compiler_j/calls.py` (`_type_of_constant`) and
      `Py2APK/compiler_j/collections.py` (`_preview_type`), return
      `"[B"` when `isinstance(value, bytes)`.

## Phase 2 — Literals, index reads, and safety guards

- [x] In `_constant` (`Py2APK/compiler_j/base.py`), accept `bytes`
      (including empty `b""` and high-bit bytes `0x80..0xff`). Emit
      `self._emit_int(len(value))`, `newarray byte`, then `dup`, index,
      byte value, `bastore` per byte. Return `"[B"`.
- [x] In `Py2APK/compiler_j/collections.py`:
      - `_subscript_load`: for `sequence == "[B"`, emit `baload`,
        `self._emit_int(255)` (`sipush 255`), `iand`, and return `"I"`.
      - `_type_of_subscript`: for `sequence == "[B"`, return `"I"`.
      - `_subscript_store`: reject `sequence == "[B"` with a clear error.
      - `_type_of_subscript_slice`: reject `sequence == "[B"` (reserved
        for `goals/byte-slice`).
- [x] In `Py2APK/compiler_j/compare.py`, reject `==` / `!=` when either
      operand is `"[B"` (prevents silent `Object.equals` reference-only
      comparison); keep `is` / `is not` with `None` working, and verify
      `len` / `if data:` emit `arraylength`.
- [x] In `Py2APK/compiler_j/loops.py`, reject `for` over `"[B"` with a
      clear error (avoids unmasked signed `"B"` loop locals).

## Phase 3 — Proof and docs

- [x] Extend `tests/test_cli_compile_stdlib.py` with table-driven tests:
      - Pass cases: `b"hi"`, empty `b""`, high-bit `b"\x80\xff"`, `bytes`
        parameter/return annotation, `data[0] + 1` (verifying `baload`,
        `sipush 255`, `iand`), `len(data)` (`arraylength`), `if data:`,
        and `data is not None`.
      - Rejection cases: `data[0] = 1`, `data[:1]`, `b"a" + b"b"`,
        `b"a" == b"a"`, `for x in data:`, and `bytearray`.
      - Verify emitted Jasmin assembles cleanly (no invalid opcodes).
- [x] Run `python3 -m unittest tests.test_cli_compile_stdlib -v`,
      `just check`, `just lint`, and `ripwire . --doc-drift --legend=compact`.
- [x] In `docs/covered.md`, document `bytes` (`[B`), `b"..."`, index read
      (masked `0..255`), `len`, and truthiness. In `docs/not-covered.md`,
      remove the blanket `bytes` rejection and list what stays out
      (index store, slice, `for`, `==`/`!=`, `+`, `bytearray`).
- [x] Write `goals/byte-arrays/evidence.md` with a standalone
      `Verdict: PASS` line and the `sila/memory-writes/v1` block.
