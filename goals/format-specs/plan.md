# Plan: Lower the f-string format spec mini-language

Design is fixed in [`facts.md`](facts.md). This is a top-5 priority goal.

## Phase 1 — Spec parser and Java format lowering

- [ ] Run `sila prime` and `sila recall "format spec f-string Java format"`.
      Claim the goal. Run `ripwire . --impact=SYM --legend=compact` for
      each function to edit.
- [ ] Replace/extend `_format_pattern` in `Py2APK/compiler_j/types.py`
      with a typed parser for the Python format-spec grammar and a
      translation to Java `String.format` patterns or helper descriptors.
      Validate fill/align/sign/alternate/zero/width/grouping/precision/type
      against the operand descriptor.
- [ ] Extend `Py2APK/compiler_j/expr.py` `_string_pieces`,
      `_format_spec`, `_check_format_type`, `_format_string`, and
      `_builder_string` to lower supported specs and preserve existing
      output for current specs.
- [ ] Add helpers in `Py2APK/stdlib/py2apk.py` for semantics Java Formatter
      cannot express (arbitrary fill, grouping `_`, Python rounding/repr if
      needed), update runtime catalog/stubs if those helpers call new Java
      APIs, and `touch Py2APK/stdlib`.

## Phase 2 — Conversions, nested/attribute fields, and % formatting

- [ ] Implement `!s`, `!r`, `!a` conversion lowering for supported
      primitive/str/None types; reject objects without repr mapping.
- [ ] Support nested fields `{i:{width}d}` by evaluating width/precision
      expressions once and building the dynamic spec; support
      attribute/index fields where existing expression lowering handles
      them and reject unsupported forms cleanly.
- [ ] Implement string-left `%` formatting in `expr.py` (new lowering path
      before numeric binop): parse literal format strings, map supported
      conversions/flags/width/precision, escape `%%`, reject malformed or
      non-string cases, evaluate operands once in order.
- [ ] Ensure evaluation order and no double evaluation; add table-driven
      rejection tests for unsupported combinations.

## Phase 3 — Proof in `tests/test_cli_compile_fstring.py`

- [ ] Add compile assertions for fill/alignment, sign, grouping, alternate,
      zero-pad, width/precision, all type codes, conversions, nested fields,
      attribute/index fields, and `%` formatting; preserve existing tests.
- [ ] Add JVM round-trip tests guarded on JDK/Jasmin comparing output
      against expected Python strings for edge cases (negative, zero,
      floats, bool, str, unicode, escaped %).
- [ ] Add rejection table tests for bad type/spec combinations, malformed
      `%`, unsupported conversions/objects, nested field errors, and
      attribute/index errors.
- [ ] Run `python3 -m unittest tests.test_cli_compile_fstring -v`,
      `just check`, `just lint`, and full unit suite.

## Phase 4 — Documentation and closeout

- [ ] Update `docs/covered.md`, `docs/not-covered.md`, and `ROADMAP.md` with
      the shipped format-spec slice and remaining intentional gaps.
- [ ] Run `ripwire . --quality-delta --legend=compact` and
      `ripwire . --doc-drift --legend=compact`; fix reported issues.
- [ ] Run `sila facts verify`, write `goals/format-specs/evidence.md` with
      a standalone `Verdict: PASS` line and `## Memory Writes`, commit with
      `[goal: format-specs]`, certify, run `sila goals`, and run
      `sila handoff`.
