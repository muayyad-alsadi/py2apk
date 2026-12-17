# Plan: Lower the f-string format spec mini-language

The target matrix, non-goals, and Java differences are in
[`facts.md`](facts.md). This is a top-5 priority goal.

## Phase 1 — Lock the contract and existing behavior

- [ ] Run `sila prime` and `sila recall "format spec f-string Java Locale"`.
      Claim the goal. Run `ripwire . --impact=SYM --legend=compact` for
      every function to edit.
- [ ] Add table-driven compile tests that pin current valid output for
      `:s` on str, `:d`, `:04d`, `:.2f`, `:10.2f`, `%%`, and no-spec
      `StringBuilder`. Record the intended changes: `Locale.ROOT`,
      `:s` str-only, and bool/None text.
- [ ] Add compile tests for existing attribute, index, and call fields
      with supported specs and conversions, including `{user.name}`,
      `{seq[0]}`, and `{items[0]:04d}`. Add a CPython-oracle test helper
      that derives expected text from `format(value, spec)` and
      `pattern % value`.

## Phase 2 — Typed spec parser and validation

- [ ] Replace/extend `_format_pattern` in `Py2APK/compiler_j/types.py`
      with a typed spec model and parser for the documented grammar
      order. Cover fill, `<`/`>`/`=`/`^`, sign, reject `z`, `#`, zero
      pad, width, `,`/`_` grouping, precision, types `s`, `d`, `b`, `o`,
      `x`, `X`, `e`, `E`, `f`, `F`, `g`, `G`, `%`, `c`, and omitted
      type. Reject `n`.
- [ ] Validate the full type matrix before emission. Apply float
      coercion for `int`/`bool` float presentations, allow string
      precision, reject integer precision, reject `=` on str, and keep
      `int`/`bool` bases and `c` rules correct. Return a Java pattern
      only when Java semantics match; otherwise return a helper plan.
- [ ] Add table-driven parser tests for every accepted spec family and
      for malformed flags, duplicate flags, bad order, invalid width or
      precision, `z`, `n`, and unsupported type/spec pairs.

## Phase 3 — Python-semantics helpers and runtime catalog

- [ ] Add small helpers in `Py2APK/stdlib/py2apk.py` for alignment,
      fill, code-point width, string precision, bool/None text, scalar
      `repr`/`ascii`, bases with negative sign and alternate prefixes,
      grouping, Python float `g` and non-finite text, integer `%`
      precision, and `%c`/bool/float conversion. Use `Locale.ROOT` for
      every `String.format` call.
- [ ] Update `Py2APK/stdlib_cache.py` and the needed stubs in
      `ty-stubs/java/lang.pyi` and `ty-stubs/java/util/__init__.pyi` for
      all new Java classes, fields, and methods, including `Locale.ROOT`
      and `String.format(Locale, String, Object[])`. Add the runtime
      exception class if dynamic width validation throws. Touch
      `Py2APK/stdlib`.
- [ ] Add cache/unit tests that build the stdlib and verify the new
      catalog rows and helpers assemble.

## Phase 4 — F-string lowering

- [ ] Extend `_string_pieces`, `_format_spec`, `_check_format_type`,
      `_format_string`, and `_builder_string` in
      `Py2APK/compiler_j/expr.py` to consume the typed spec model. Emit
      `String.format(Locale.ROOT, ...)` or the helper plan.
- [ ] Implement `!s`, `!r`, and `!a` before spec validation. Convert the
      value to `str` and validate the spec against `str`; limit `!r` and
      `!a` to `str`, `int`, `bool`, and `None`, and reject other kinds.
      Keep no-spec bool and None text as `True`, `False`, and `None`.
- [ ] Support nested width and precision by evaluating the main value
      first, then nested `int` fields left to right, each once. Reject
      nested fields in other spec positions and non-int nested values.
      Preserve existing attribute/index/call expression lowering.
- [ ] Add compile tests that assert pattern or helper selection, single
      evaluation, and left-to-right order for fields and nested specs.

## Phase 5 — Literal `%` formatting

- [ ] Add a string-left `%` lowering path in `expr.py` before numeric
      `Mod`. Update `_type_of_binop` and `_numeric_kind` so a `str` left
      operand returns `str` and numeric modulo keeps arithmetic. Reject
      non-str and bytes left sides.
- [ ] Parse a constant `str` template at compile time: literal text,
      `%%`, flags `#`/`0`/`-`/space/`+`, width, precision, and
      conversions `s`, `r`, `a`, `d`, `i`, `u`, `o`, `x`, `X`, `e`, `E`,
      `f`, `F`, `g`, `G`, `c`. Reject `%b`, `%(name)s`, `*`, length
      modifiers, dynamic templates, and malformed patterns.
- [ ] Support one non-tuple operand, a one-element tuple literal for one
      placeholder, and a tuple literal with one element per placeholder.
      Validate the count at compile time and evaluate operands once left
      to right. Emit `String.format(Locale.ROOT, ...)` or helper calls;
      implement Python integer precision and float truncation.
- [ ] Add compile tests for accepted templates, helper selection, tuple
      RHS, and each rejection path.

## Phase 6 — JVM proof and closeout

- [ ] Add guarded JVM round-trip tests in
      `tests/test_cli_compile_fstring.py` using the cached Jasmin JAR
      and JDK, like the gzip round-trip pattern. Compare output with the
      CPython oracle for all supported value kinds, edge values, Unicode,
      grouping, alternate form, conversions, nested width/precision,
      tuple `%`, and escaped `%`. Run one case under a non-US locale.
- [ ] Run
      `python3 -m unittest tests.test_cli_compile_fstring -v`,
      `just check`, `just lint`, and
      `python3 -m unittest discover -s tests -v`.
- [ ] Update `docs/covered.md`, `docs/not-covered.md`, `ROADMAP.md`, and
      `README.md` with the shipped matrix, explicit non-goals, and
      remaining gaps. Remove the stale attribute/index rejection claim.
      Run `ripwire . --quality-delta --legend=compact` and
      `ripwire . --doc-drift --legend=compact`; fix reported issues.
- [ ] Run `sila facts verify`, write `goals/format-specs/evidence.md`
      with a standalone `Verdict: PASS` line and `## Memory Writes`,
      commit with `[goal: format-specs]`, certify, run `sila goals`, and
      run `sila handoff`.
