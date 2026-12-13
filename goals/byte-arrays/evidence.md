# Evidence: Lower bytes to byte[]

Verdict: PASS

## Verification Summary

- `python3 -m unittest discover -s tests -p test_cli_compile_stdlib.py -v`: 15 tests OK (including table-driven pass and rejection cases for `bytes`).
- `python3 -m unittest discover -s tests -q`: 159 tests OK.
- `jasmin-3.0.3-jar-with-dependencies.jar` + `javac` + `java`: assembled `Host.j` and executed `Host.byte_at`, `Host.high_bytes` (`b"\x80\xff"` -> `128`, `255`), `Host.empty_len` (`0`), `Host.is_nonempty`, and `Host.is_empty` (including `null` and `new byte[0]`) -> `JVM_RUNTIME_OK`.
- `just check` (`ty check --error-on-warning Py2APK tests`): All checks passed.
- `just lint` (`ruff check .`): 0 errors.
- `ripwire . --doc-drift --legend=compact`: `drift="0"`.

## Bonus Bug Caught During JVM Verification

Running the compiled class on a real JVM surfaced a pre-existing `java.lang.VerifyError: Inconsistent stack height 0 != 1` in `_truth_jump_false` (`Py2APK/compiler_j/compare.py`) when evaluating `if data:` / `if not data:`. Fixed by popping the leftover `null` reference in a dedicated `truthnull` branch before jumping or falling through to `truthdone`, and recorded as lesson fact_b49a0ad0.

## Memory Writes

```yaml
# sila/memory-writes/v1
prime:
  timestamp: "2026-12-13T11:15:19Z"
recall:
  - query: "bytes byte[] baload newarray"
    matches: 0
  - query: "compiler_j _constant _subscript_load"
    matches: 1
writes:
  - kind: case
    id: fact_bffce307
    grounded: true
    files:
      - Py2APK/compiler_j/types.py
      - Py2APK/compiler_j/base.py
      - Py2APK/compiler_j/calls.py
      - Py2APK/compiler_j/collections.py
      - Py2APK/compiler_j/compare.py
      - Py2APK/compiler_j/loops.py
  - kind: lesson
    id: fact_b49a0ad0
    grounded: true
    files:
      - Py2APK/compiler_j/compare.py
facts_verify:
  exit_code: 1
  violation_delta: 0
  note: "3 pre-existing ledger violations on blocks 24, 25, 30; both new facts grounded"
handoff:
  id: hoff_f735c4952cf2
```
