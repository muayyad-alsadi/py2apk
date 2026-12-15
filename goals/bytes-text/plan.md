# Plan: Decode bytes as text

Design is fixed in [`facts.md`](facts.md). Depends on `byte-arrays`.

## Phase 1 — The call (shipped in `b8b5487`)

- [x] Lower `value.decode()` and `value.decode("utf-8", errors=...)`
      when `value` is `[B` in `Py2APK/compiler_j/calls.py`
      (`_lower_bytes_call`, `_type_bytes_call`, `_bytes_decode_mode`).
      Reject other encodings, other `errors` values, dynamic arguments,
      bad keywords, and other `bytes` methods at compile time.
- [x] Emit inline `CharsetDecoder` bytecode in `_emit_bytes_decode`
      (Android API 1+). `strict` uses `CodingErrorAction.REPORT` and
      throws on malformed UTF-8. `replace` uses
      `CodingErrorAction.REPLACE` and inserts `U+FFFD`.

## Phase 2 — Proof (shipped in `b8b5487`)

- [x] Add table-driven pass and rejection tests in
      `tests/test_cli_compile_stdlib.py` (`BytesLoweringTests`). Assert
      `java/lang/String`, `CharsetDecoder` instructions, and no
      `unsupported builtin`.
- [x] Confirm no `Py2APK/stdlib/py2apk.py` change is needed (if a helper
      is ever added there, run `touch Py2APK/stdlib`).
- [x] Run `python3 -m unittest discover -s tests -p test_cli_compile_stdlib.py -v`,
      full `python3 -m unittest discover -s tests -q`, `just check`, and
      `just lint`.
- [x] Document `bytes.decode` and its limits in `docs/covered.md` and
      `docs/not-covered.md`.
- [x] Write `goals/bytes-text/evidence.md` with a standalone
      `Verdict: PASS` line and `sila/memory-writes/v1` block, then
      certify and reconcile `goals/README.md`.

## Phase 3 — UTF-8 alias hardening and stale re-verification

- [x] Accept case-insensitive UTF-8 literal aliases (`"UTF-8"`, `"utf8"`,
      `"utf_8"`) in `_bytes_decode_mode` (`Py2APK/compiler_j/calls.py`)
      and add table-driven pass cases in
      `tests/test_print_call_and_bytes_text.py`. Keep non-UTF-8 and dynamic
      encodings rejected.
- [x] Run `python3 -m unittest discover -s tests -p test_print_call_and_bytes_text.py -v`,
      `python3 -m unittest discover -s tests -v`, `just check`, and
      `just lint`.
- [x] Update `goals/bytes-text/evidence.md`, re-certify with
      `sila goals certify bytes-text --evidence=goals/bytes-text/evidence.md`
      (or `sila goals audit bytes-text`), run `sila goals`, and confirm
      `sila goals --json` reports `verification_status: "verified"` and
      `unverified_count: 0`.
