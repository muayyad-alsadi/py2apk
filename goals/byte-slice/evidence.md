# Evidence: Slice a byte array

Verdict: PASS

## Verification Summary

- `python3 -m unittest discover -s tests -p test_byte_slice.py -v`: 5 tests OK (table-driven step-1 slices, strided/reversed/dynamic-step gather slices, `data[:300].decode("utf-8", errors="replace")` composition, rejection cases, and JVM round-trip).
- `test_jvm_round_trip_bytes_slice`: assembled `ByteSliceOps.j` and `py2apk.j` with `jasmin` (empty stderr), compiled `Driver.java` with `javac`, and ran `java -Xverify:all -cp <classes> Driver` -> `JVM_BYTE_SLICE_OK`, verifying clamping (`data[:300]`), range (`data[1:3]`), full copy (`data[:]`), negative bounds (`data[-2:]`), empty slices (`data[5:2]`, `b""[:3]`), strided (`data[::2]`), reversed (`data[::-1]`), unsigned high bytes (`b"\x80\xff\x01\xfe"`), dynamic zero step throwing `IllegalArgumentException`, and `data[:300].decode("utf-8", errors="replace")`.
- `python3 -m unittest discover -s tests -q`: 178 tests OK.
- `just check` (`ty check --error-on-warning Py2APK tests`): All checks passed.
- `ruff check Py2APK/compiler_j/collections.py Py2APK/compiler_j/base.py tests/_compile_helpers.py tests/test_cli_compile_stdlib.py tests/test_byte_slice.py`: All checks passed (0 errors on touched files; repo-wide `just lint` under `ruff 0.17.7` reports 6 pre-existing errors in untouched files outside this branch's scope).

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "byte-slice",
  "prime": {
    "ran": true
  },
  "recall": [
    {"query": "bytes slice", "matches": 5}
  ],
  "memos": [],
  "lessons": [],
  "cases": [{"id": "fact_57798ebb"}],
  "facts_verify": {
    "exit_code": 1
  },
  "handoff": {
    "id": "hoff_ec400afaf3cd"
  }
}
```
