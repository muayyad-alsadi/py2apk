# Evidence: Decode bytes as text

Verdict: PASS

## Verification Summary

- `python3 -m unittest discover -s tests -p test_cli_compile_stdlib.py -v`: 17 tests OK (including table-driven pass and rejection cases for `bytes.decode`).
- `python3 -m unittest discover -s tests -q`: 161 tests OK.
- `jasmin-3.0.3-jar-with-dependencies.jar` + `javac` + `java`: assembled `Host.j` and executed `strict_decode("hello")`, `default_decode(b"")`, `literal_utf8()` (`b"caf\xc3\xa9"` -> `"café"`), `replace_decode(b"a\xffb")` (`"a\ufffdb"`), and confirmed `strict_decode(b"a\xffb")` throws `CharacterCodingException` -> `JVM_BYTES_DECODE_OK`.
- `just check` (`ty check --error-on-warning Py2APK tests`): All checks passed.
- `just lint` (`ruff check .`): 0 errors.
- `Py2APK/stdlib/py2apk.py` was not modified because the inline `CharsetDecoder` sequence in `Py2APK/compiler_j/calls.py` handles both `REPORT` and `REPLACE` directly at Android API 1+.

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
