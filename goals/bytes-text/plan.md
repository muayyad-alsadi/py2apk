# Plan: Decode bytes as text

Design is fixed in [`facts.md`](facts.md). Depends on `byte-arrays`.

## Phase 1 — The call

- [x] Lower `value.decode("utf-8")` and
      `value.decode("utf-8", errors="replace")` when `value` is
      `[B`. Any other encoding or `errors` value is rejected.
- [x] Emit a `String` decode. `strict` raises on a bad sequence.
      `replace` inserts the replacement character.

## Phase 2 — Proof

- [x] Compile both calls. Assert `java/lang/String` and no
      `unsupported builtin`.
- [x] `touch Py2APK/stdlib` if `py2apk.py` changed.
- [x] Run `python3 -m unittest tests.test_cli_compile_stdlib -v`,
      then `just check` and `just lint`.
- [x] Document the two `errors` values in `docs/covered.md`.
- [x] Write `goals/bytes-text/evidence.md` with a standalone
      `Verdict: PASS` line.
