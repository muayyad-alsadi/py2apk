# Plan: Lower print calls

Design is fixed in [`facts.md`](facts.md).

## Phase 1 — Lower `print` in `calls.py`

- [x] Add a helper in `Py2APK/compiler_j/calls.py` that validates
      `print` arguments and maps each accepted descriptor (`I`, `J`,
      `F`, `D`, `Z`, `Ljava/lang/String;`, `L...;`, and `"null"`) to
      its `java/io/PrintStream` parameter descriptor, rejecting arrays
      (`[...`) and `"V"` with `unsupported builtin print`.
- [x] In `_CallsMixin._builtin_call_body` (after the `node.keywords`
      guard), handle `print`: emit
      `getstatic java/lang/System/out Ljava/io/PrintStream;` and
      `invokevirtual java/io/PrintStream/println()V` for 0 arguments,
      or `print` / `" "` separator / final `println` for 1+ arguments,
      and return `"V"`.
- [x] In `_CallsMixin._builtin_result_body`, mirror the exact `print`
      check: reject `node.keywords` with
      `keyword arguments are unsupported`, run the same argument
      descriptor validation, and return `"V"`.

## Phase 2 — Table-driven tests and JVM proof

- [x] Add table-driven acceptance tests in
      `tests/test_print_call_and_bytes_text.py` for `print()`, `print(text)`
      (`str`), `print(count)` (`int`), `print(flag)` (`bool`),
      `print(ratio)` (`float`/`double`), `print(obj)` / `print(None)`,
      multi-argument `print("n:", count, text)`, and void lambda
      `lambda: print("ok")`. Assert exact `getstatic` and
      `invokevirtual` instructions and no stray `pop`.
- [x] Add a Jasmin + `java -Xverify:all` runtime test in
      `tests/test_print_call_and_bytes_text.py` (skipping when the JDK or
      Jasmin JAR is absent) that runs compiled 0-arg, 1-arg, and
      multi-arg `print` calls and checks stdout lines.
- [x] Add table-driven rejection tests in
      `tests/test_print_call_and_bytes_text.py` for keyword arguments (`sep=`,
      `end=`, `file=`, `flush=`), array arguments (`bytes`, `list[str]`),
      nested void `print(print("a"))`, and returning `print("a")` from a
      non-void function.

## Phase 3 — Docs, checks, and Sila closeout

- [ ] Update `docs/covered.md` with the supported `print(...)` forms
      (noting Java `true`/`false`/`null` formatting). Update
      `docs/not-covered.md` to remove `print(message)` while keeping
      `sep`, `end`, `file`, `flush`, and array printing as unsupported.
- [ ] Run `ripwire . --doc-drift --legend=compact` and confirm zero
      drift on touched docs.
- [ ] Run `python3 -m unittest tests.test_cli_compile_stdlib -v`,
      `just check`, `just lint`, and
      `python3 -m unittest discover -s tests -v`.
- [ ] Write `goals/print-call/evidence.md` with a standalone
      `Verdict: PASS` line and a `sila/memory-writes/v1` block, run
      `sila facts verify` and `sila gate`, commit with
      `[goal: print-call]`, certify with
      `sila goals certify print-call --evidence=goals/print-call/evidence.md`,
      and run `sila goals` to reconcile `goals/README.md`.
