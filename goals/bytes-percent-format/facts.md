# Facts: Support bytes percent formatting including %b

## Current State (Verified)

- `_parse_percent_spec` (`Py2APK/compiler_j/types.py:1303`) rejects `%b`.
  In CPython, `"%b" % 5` raises `ValueError`, while `b"%b" % b"ok"` is
  valid PEP 461 bytes interpolation.
- `tests/test_cli_compile_fstring.py:701` currently asserts that
  `b"%d" % count` is rejected with `bytes percent`.
- `docs/not-covered.md:146` lists `bytes` with numeric specs and `%b`
  as unsupported.

## Design & Constraints

- Hard prerequisite (why split from `pass2-syntax-chores`): `bytes %`
  requires a separate byte-buffer formatting pipeline and ASCII encoding
  helpers in `Py2APK/stdlib/py2apk.py` (do not emit UTF-16 `String`
  concatenation for arbitrary non-UTF-8 `bytes` payloads).
- Keep `"%b"` on `str` rejected to preserve CPython parity.
- Touch `Py2APK/stdlib` after editing `Py2APK/stdlib/py2apk.py`.

## Git Pin Points
- goal first verification passed: `2ee89a1`
- goal last verification passed: `2ee89a1`
