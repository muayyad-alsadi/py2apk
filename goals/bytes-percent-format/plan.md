# Plan: Support bytes percent formatting including %b

Read [facts.md](facts.md) first.

## Phase 1 — Baseline and tests

- [x] Claim the goal lock, run `sila prime` and `sila recall`, and take
      a `PYTHONHASHSEED=0 just jasmin-snapshot`.
- [x] Add `tests/idioms/bytes_percent_format.py` covering `b"%b"`,
      `b"%s"`, `b"%d"`, `b"%x"`, `b"%f"`, `b"%%"`, non-UTF-8 bytes, and
      tuple/mapping operands, and update
      `tests/test_cli_compile_fstring.py:701`.

## Phase 2 — Implementation

- [x] Extend percent parsing in `Py2APK/compiler_j/types.py` with a
      bytes-template mode allowing `%b` (and `%s` as bytes alias) while
      keeping `"%b"` on `str` rejected.
- [x] Add byte-buffer formatting lowering in
      `Py2APK/compiler_j/passes/text_formats.py` / `expr.py` and ASCII
      helpers in `Py2APK/stdlib/py2apk.py` (`touch Py2APK/stdlib`).

## Phase 3 — Verification and closure

- [x] Run `just jasmin-diff`, update `docs/covered.md` and
      `docs/not-covered.md`, run `just check`, `just lint`, targeted
      `just test` (`test_cli_compile_fstring.py`, `test_ast_passes.py`,
      `test_pythonic_types.py`), and close via Sila.
