# Evidence: Close the small gaps between the compiler and CPython in one pass

## Verification

- `just check`: PASS (0 diagnostics)
- `just lint`: PASS (0 errors)
- `just test` with 25 test files, with the 8 files of the plan: PASS
  (0 failed).
- `tests/idioms/compiler_gaps.py`: before the change, 45 of its 274 printed
  values were right. It now prints the same text on the JVM and on CPython.
- Rejections with a message: `min(1, 2, default=3)`, `len(5)`,
  `frozenset([1]).add(2)`, `<` on a class with no order method, and a literal
  above 64 bits. `-9223372036854775808` compiles.
- An import that is not supported, `def f(x: long = 1.5)`, an unknown type, a
  syntax error, and `asyncio.run` of the same module each give one line with
  the file and the line, and exit code 1.
- `from_json` and `json.dumps` of dataclasses with `double` and `long` fields
  run on the JVM with the `org.json` shim.
- `PYTHONHASHSEED=0 just jasmin-diff`: 28 old outputs change. The changes are
  the wrap of a tuple in a container, and `from_json` for `long` fields.
  `list_iadd` also changes in the order of the box classes, which is not
  stable between runs.
- `ripwire . --doc-drift --legend=dict`: 149 at `9fbc834` and after the change.
  Eight line numbers in the notes of older goals were corrected.
- `ripwire . --quality-delta`: 26 rows still gate, and only a human can accept
  them. 22 are `short-horizon-churn`. 4 are `dead-code`, and they are wrong:
  `getKey` and `getValue` are in a `.pyi` stub, and the compiler writes the
  calls of `set_le` and `set_lt` as text.
- `sila gate`: PASS. The `just test` line above is the test evidence.

## Decisions

- Exact arithmetic is the option `--checked-int` of `py2apk compile` and
  `py2apk build`, not the default. A loop of 100 million additions with
  `Math.addExact` was 24% slower with the C2 compiler of the JVM, and 76%
  slower with C1. The limit in the facts is 10%.
- Tuples use option B of the facts. A class for each tuple was 69% slower in
  the loop of 10 million tuples. So a tuple stays an array, and the compiler
  wraps it in `py2apk.Tuple` where it becomes an `object`, a key, or an item.
- `asyncio.run` at module level with a coroutine of the same module is a
  compile error, because the thread and the class would wait for each other.
- A list beside a tuple in `<` is a compile error when the types are known,
  and a `TypeError` for two `object` values.
- `asyncio.gather` gives a list, also for results with different types. It was
  a tuple.
- `OverflowError` and `ZeroDivisionError` are both `ArithmeticException` in
  Java, so `except ZeroDivisionError` also catches an overflow.
- `functools` in `Py2APK/stdlib` has only `total_ordering`.

## Files that the goal did not list

- `Py2APK/cli.py` and `Py2APK/cli_build.py`: the option `--checked-int`.
- `Py2APK/compiler_j/compiler.py`: takes the options as one `Target`.
- `Py2APK/compiler_j/{async_await,comprehensions,generators,loops,places,runtime}.py`:
  the type and the text of a tuple.
- `Py2APK/compiler_j/passes/__init__.py`: the list of the processors.
- `Py2APK/stdlib/functools.py`: new, for `total_ordering`.
- `tests/_compile_helpers.py`, and tests that expected the old behavior:
  `tests/test_ast_passes.py`, `tests/test_cli.py`, `tests/test_cli_build.py`,
  `tests/test_cli_compile_calls.py`, `tests/test_cli_compile_loop.py`, and
  `tests/test_super_init.py`.
- `README.md`, `docs/ast-passes.md`, and `docs/interals.md`: the option and the
  new processors.
- Line numbers in `goals/{call-forms,list-param-alias,math-special-floats,typed-rewrites}`.

`tests/test_number_widening.py` was in the list, and it did not need a change.

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "compiler-gaps",
  "prime": {"ran": true},
  "recall": [
    {"query": "dataclass from_json double field VerifyError JSONObject getDouble", "matches": 5},
    {"query": "tuple hash by value Object array dict key", "matches": 5},
    {"query": "integer overflow addExact OverflowError", "matches": 5},
    {"query": "asyncio.run in class initializer deadlock clinit", "matches": 5},
    {"query": "JasminCompilerError traceback index phase", "matches": 5}
  ],
  "memos": [{"id": "fact_65799bf0"}, {"id": "fact_97dbac01"}],
  "lessons": [{"id": "fact_9f640a80"}],
  "cases": [{"id": "fact_e66b58e2"}],
  "facts_verify": {"exit_code": 0},
  "handoff": {"id": "hoff_ab1403eadb65"}
}
```

Verdict: PASS
