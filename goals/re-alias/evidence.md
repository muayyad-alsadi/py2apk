# Evidence: Map Python re onto java.util.regex

Verdict: PASS

## Implementation Summary

- `Py2APK/stdlib/re.py` translates a Python pattern and a replacement at run
  time. It has `compile`, `match`, `search`, `fullmatch`, `sub`, `split`,
  `findall`, `finditer`, `escape`, `Pattern`, `Match`, `error`, and the flags.
- `Py2APK/stdlib_cache.py`, `ty-stubs/java/util/regex.pyi`, and
  `ty-stubs/java/lang/__init__.pyi` have the Java members that it uses.
- `Py2APK/compiler_j` compiles `dict[K, V]` annotations, `|`, `&`, and `^` on
  `int`, `append(None)`, and `append` on a field that is not a list.
- `Py2APK/cli_compile.py` writes `re$Match.j`, so a project `Match.py` keeps
  its own output. `Py2APK/cli_stubs.py` links the packaged `re.py` into
  `typings/`, so `py2apk check` knows `group_name`.
  Later change: `group`, `start`, and `end` take a number or a name, as in
  CPython. `group_name`, `start_name`, and `end_name` are gone.
- Phase 6 follows the type system of PR #18, which is newer than the plan. It
  adds `Match.groupdict` and `Match.__bool__`, and tests the new idioms.
- Phase 7 removes three limits of `compiler_j`: `name := value` compiles, a
  `@dataclass` field can be `T | None` with the default `None`, and a field can
  be read from each expression, such as `items[1].text`.
- "Departures from this design" in `goals/re-alias/facts.md` lists each point
  that is different from the plan, with the reason.

## Verification Results

- `just check`: exit 0. `just lint`: exit 0.
- `python3 -m unittest discover -s tests`: 341 tests, OK. Before: 320.
- `tests/test_re_stdlib.py` runs the same case tables on the JVM with
  `-Xverify:all` and in CPython 3.15.2, and compares the results. It also
  compiles and type checks a project against the real `android.jar` with
  `minSdkVersion` 21.
- One-time random comparison, not in the repository: 2,500 patterns. The JVM
  and CPython rejected the same patterns. 41 results were different, and all
  41 come from the empty-match rule in `docs/not-covered.md`. This ran before
  Phase 6, which adds two methods to `Match` and does not change a pattern.
- `tests/test_python_idioms.py` and `tests/test_cli_compile_stdlib.py` run the
  Phase 7 code on the JVM with `-Xverify:all`. The same programs also ran in
  CPython. One line is different: a local that was a `float` first keeps that
  type, so `(wide := 2) + wide` prints `4.0`, and CPython prints `4`.
- `ripwire . --quality-delta`: one gating row, `short-horizon-churn` on the
  class `_ModuleCoreMixin`. It counts recent edits. It does not name a defect.
- `ripwire . --doc-drift`: `drift="0"`.
- `sila facts verify`: exit 0, 103 / 103 blocks.

## Found And Fixed After Phase 7

- `finally` and `__exit__` did not run on `return`, `break`, and `continue`.
  Commit `7ab545a` fixes this. `tests/test_try_exits.py` compares each way out
  with the output of CPython.

## Not Verified

- The JSON test uses a small copy of `org.json.JSONObject`, not the Android
  class.
- No test ran on an Android device or emulator. Android uses ICU, and the tests
  use the regular expressions of OpenJDK 25.

## Memory Writes

`sila prime` ran at 2026-12-19T20:26:11+03:00.

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "re-alias",
  "prime": {"ran": true},
  "recall": [
    {"query": "Python re java.util.regex", "matches": 5},
    {"query": "return None reference type", "matches": 5},
    {"query": "stdlib cache stale", "matches": 5}
  ],
  "memos": [],
  "lessons": [{"id": "fact_c4515f1b"}, {"id": "fact_2dc906ee"}],
  "cases": [{"id": "fact_1d206128"}],
  "facts_verify": {"exit_code": 0},
  "handoff": {"id": "hoff_7e6182048868"}
}
```
