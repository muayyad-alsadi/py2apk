# Evidence: Decode bytes as text

Verdict: PASS

## Verification Summary

- `python3 -m unittest discover -s tests -p test_cli_compile_stdlib.py -v`: 17 tests OK (including table-driven pass and rejection cases for `bytes.decode`).
- `python3 -m unittest discover -s tests -q`: 161 tests OK.
- `jasmin-3.0.3-jar-with-dependencies.jar` + `javac` + `java`: assembled `Host.j` and executed `strict_decode("hello")`, `default_decode(b"")`, `literal_utf8()` (`b"caf\xc3\xa9"` -> `"café"`), `replace_decode(b"a\xffb")` (`"a\ufffdb"`), and confirmed `strict_decode(b"a\xffb")` throws `CharacterCodingException` -> `JVM_BYTES_DECODE_OK`.
- `just check` (`ty check --error-on-warning Py2APK tests`): All checks passed.
- `just lint` (`ruff check .`): 0 errors.
- `Py2APK/stdlib/py2apk.py` was not modified because the inline `CharsetDecoder` sequence in `Py2APK/compiler_j/calls.py` handles both `REPORT` and `REPLACE` directly at Android API 1+.

### Phase 3 Verification (UTF-8 Aliases)

- Normalized `encoding` case-insensitively in `_bytes_decode_mode` (`Py2APK/compiler_j/calls.py`) to accept `"utf-8"`, `"utf8"`, and `"utf_8"` (any case), while keeping non-UTF-8 charsets, dynamic encodings, and `errors="ignore"` rejected.
- `python3 -m unittest discover -s tests -p test_print_call_and_bytes_text.py -v`: 5 tests OK, including table-driven pass/rejection cases for UTF-8 aliases (`"UTF-8"`, `"Utf-8"`, `"utf8"`, `"UTF8"`, `"utf_8"`, `"UTF_8"`) and JVM runtime proof (`test_jvm_print_and_utf8_aliases` with `java -Xverify:all` confirming `"caf\u00e9|caf\u00e9|a\ufffdb"`).
- `python3 -m unittest discover -s tests -q`: 178 tests OK.
- `just check`: All checks passed.
- `ruff check Py2APK/compiler_j/calls.py tests/test_print_call_and_bytes_text.py`: All checks passed.
- `ripwire . --quality-delta --legend=compact`: `gating="0"`; complexity improved on `_bytes_decode_mode` (`21 -> 7`).

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "bytes-text",
  "prime": {
    "ran": true
  },
  "recall": [
    {"query": "bytes decode", "matches": 1}
  ],
  "memos": [],
  "lessons": [],
  "cases": [{"id": "fact_38a43193"}],
  "facts_verify": {
    "exit_code": 1
  },
  "handoff": {
    "id": "hoff_d3df01d9be9a"
  }
}
```
