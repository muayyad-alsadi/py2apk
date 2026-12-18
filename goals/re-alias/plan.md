# Plan: Map Python re onto java.util.regex

Design is fixed in [`facts.md`](facts.md). Depends on
`function-defaults` for optional Python-facing arguments. The first slice
uses runtime translation in `Py2APK/stdlib/re.py`; it does not add a
compiler pattern parser.

## Phase 0 — Nullable reference returns

- [ ] Run `sila prime` and `sila recall "Python re java.util.regex"`. Claim
      the goal. Run `ripwire . --impact=SYM --legend=compact` for
      `_emit_plain_return` and build/compile check paths.
- [ ] In `Py2APK/compiler_j/module.py` `_emit_plain_return`, allow a bare
      `return` or `return None` for reference result descriptors (`L...;`
      and `[...`). Emit `aconst_null` plus `areturn`. Keep `-> None`
      behavior and primitive result errors unchanged.
- [ ] Add compile tests for functions and methods returning `None`,
      callers checking `is None`, and rejection of `return None` for
      primitive results. Update `docs/covered.md` and
      `docs/not-covered.md`.

## Phase 1 — Runtime catalog, stubs, and stdlib module skeleton

- [ ] Add `java.util.regex` classes, interfaces, and exact method
      descriptors to `Py2APK/stdlib_cache.py` `_runtime_catalog`:
      `Pattern`, `Matcher`, `PatternSyntaxException`, and needed
      `CharSequence` compatibility rows. Add `ty-stubs/java/util/regex.pyi`
      for type checking.
- [ ] Add `Py2APK/stdlib/re.py` with flag constants, `error`,
      `Pattern`, and `Match` wrappers, compiled through the stdlib cache
      without importing host `re`. Add `finditer` as a generator and keep
      `Match` snapshots independent of the scanning `Matcher`.
- [ ] Touch `Py2APK/stdlib` after adding or editing stdlib files.

## Phase 2 — Pattern translation and core operations

- [ ] Implement runtime pattern translation in `re.py`: named groups
      `(?P<name>...)` to Java named groups, named backrefs `(?P=name)`,
      `\Z` to `\z`, flag mapping, and rejection of inline flags and
      unsupported Python-only constructs.
- [ ] Implement flags with Python numeric values. Accept
      `IGNORECASE`, `MULTILINE`, `DOTALL`, `UNICODE`, and `ASCII`; reject
      `LOCALE`, `VERBOSE`, `DEBUG`, unknown bits, and `ASCII|UNICODE`.
      Map flags to Java masks and add `UNICODE_CHARACTER_CLASS` unless
      `ASCII` is set.
- [ ] Implement `compile` and module-level `match`, `search`, and
      `fullmatch` -> `lookingAt`, `find`, and `matches`. Return `None` on
      failure. Implement `Pattern` methods with optional `pos`.
- [ ] Implement `Match` methods `group(index=0)`, `group_name(name)`,
      `start(index=0)`, and `end(index=0)` with stable snapshots. Reject
      invalid group indices clearly. Omit `span`, `groups`, and `groupdict`
      and document the reason (tuple/dict values are unsupported).

## Phase 3 — sub, split, findall, finditer, escape

- [ ] Implement runtime replacement translation for `\\`, `\n`, `\t`,
      `\r`, numeric refs, and `\g<number|name>`, escaping literal `$` and
      `\` for Java. Implement module and `Pattern` `sub` with Python
      `count` behavior. Reject callable replacements, bytes inputs, and
      unsupported escapes.
- [ ] Implement `split` with captured groups, empty-match behavior, and
      Python `maxsplit` semantics (0, positive, negative). Do not delegate
      calls with captures to Java `String.split`.
- [ ] Implement `findall` for zero or one capturing group with `list[str]`
      results and `""` for unmatched optional groups. Raise `re.error` for
      patterns with more than one capturing group. Implement `finditer`
      as a generator of stable `Match` objects.
- [ ] Implement `escape` through `Pattern.quote`; document that the
      output text differs from CPython while it matches the same literal.
- [ ] Convert Java `PatternSyntaxException` and translation errors into
      `re.error`.

## Phase 4 — Proof in `tests/test_re_stdlib.py`

- [ ] Add compile tests for `import re`, `from re import ...`, module
      functions, `Pattern` methods, `finditer`, flag constants, the
      nullable reference return, and catalog descriptors.
- [ ] Add rejection tests for host fallback, bytes patterns, callable
      replacement, `VERBOSE`/`LOCALE`/`DEBUG`/`ASCII|UNICODE`, inline
      flags, malformed patterns and replacements, bad group refs, and
      multi-group `findall`.
- [ ] Add JVM round-trip tests with `java -Xverify:all` (skipped when
      JDK/Jasmin absent) covering match/search/fullmatch with `None` and
      `is None`, Unicode `\d`, named groups and `group_name`, named
      backrefs, replacement backrefs and literal `$`, split captures and
      `maxsplit`, findall shapes, finditer stability, flags, syntax
      errors, and escape.
- [ ] Run `python3 -m unittest tests.test_re_stdlib -v`, `just check`,
      `just lint`, and the full unit suite.

## Phase 5 — Documentation and closeout

- [ ] Update `docs/covered.md` re section, `docs/not-covered.md`
      remaining regex gaps and nullable return notes, and `ROADMAP.md` re
      section. Remove stale attribute/index rejection claims.
- [ ] Run `ripwire . --quality-delta --legend=compact` and
      `ripwire . --doc-drift --legend=compact`; fix reported issues.
- [ ] Run `sila facts verify`, write `goals/re-alias/evidence.md` with a
      standalone `Verdict: PASS` line and `## Memory Writes`, commit with
      `[goal: re-alias]`, certify, run `sila goals`, and run `sila handoff`.
