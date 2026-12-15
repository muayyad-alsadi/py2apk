# Evidence: Lower print calls

Verdict: PASS

## Verification Summary

- `python3 -m unittest discover -s tests -p test_print_call_and_bytes_text.py -v`: 5 tests OK (table-driven pass/rejection cases for `print()`, 1-arg `str`/`int`/`bool`/`float`/`double`/`None`/`Object`, multi-arg space-separated `print("n:", count, text)`, keyword/array/void rejections, and JVM runtime proof).
- `test_jvm_print_and_utf8_aliases`: assembled `demo.j` with Jasmin (empty stderr), compiled `Driver.java` with `javac`, and ran `java -Xverify:all Driver` confirming exact stdout lines (`""`, `"hi"`, `"42"`, `"true"`, `"1.5"`, `"null"`, `"n: 7 ok"`, `"JVM_PRINT_BYTES_OK"`).
- `python3 -m unittest discover -s tests -q`: 178 tests OK.
- `just check` (`ty check --error-on-warning Py2APK tests`): All checks passed.
- `ruff check Py2APK/compiler_j/calls.py tests/test_print_call_and_bytes_text.py`: All checks passed. (`just lint` reported 6 pre-existing errors in untouched files: `Py2APK/stdlib/calendar.py`, `Py2APK/stdlib/fnmatch.py`, `Py2APK/stdlib/py2apk.py`, `Py2APK/stdlib/urllib/parse.py`, `templates/helloworld/src/com/example/helloworld/MainActivity.py`, and `tests/test_jars.py`.)
- `ripwire . --quality-delta --legend=compact`: `gating="0"`; complexity improved on `_builtin_call_body` (`24 -> 8`) and `_builtin_result_body` (`31 -> 4`).
- Note on `lambda: print("ok")`: `Py2APK/compiler_j/lambdas.py` (`_emit_lambda` / `_BUILTIN_CALLS`) is outside this branch's allowed file set and currently rejects `"print"` as `unknown local 'print'` during lambda capture analysis.

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "print-call",
  "prime": {
    "ran": true
  },
  "recall": [
    {"query": "print builtin System.out", "matches": 3}
  ],
  "memos": [],
  "lessons": [],
  "cases": [{"id": "fact_d819c81d"}],
  "facts_verify": {
    "exit_code": 1
  },
  "handoff": {
    "id": "hoff_3a30a39804a7"
  }
}
```
