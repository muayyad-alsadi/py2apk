# Plan: Map Python re onto java.util.regex

Design is fixed in [`facts.md`](facts.md). Depends on
`function-defaults` for optional Python-facing arguments.

## Phase 1 — Runtime catalog, stubs, and stdlib module skeleton

- [ ] Run `sila prime` and `sila recall "Python re java.util.regex"`. Claim
      the goal. Run `ripwire . --impact=SYM --legend=compact` for each
      function to edit.
- [ ] Add used `java.util.regex` classes, interfaces, and method
      descriptors to `Py2APK/stdlib_cache.py` `_runtime_catalog` and add
      `ty-stubs/java/util/regex.pyi` for type checking.
- [ ] Add `Py2APK/stdlib/re.py` marker/classes/functions compiled through
      the stdlib cache without importing host `re`. Add flag constants and
      `Pattern`/`Match` wrappers.

## Phase 2 — Semantic lowering in stdlib re

- [ ] Implement pattern translation: named groups `(?P<name>...)` to Java
      named groups, Unicode `\d`/`\w`/`\s` flags, flag mapping, and
      validation/rejection for unsupported constructs.
- [ ] Implement anchors (`match` -> `lookingAt`, `search` -> `find`,
      `fullmatch` -> `matches`) and `Match` snapshot methods (`group`,
      `start`, `end`, `span` where supported; reject unsupported overloads).
- [ ] Implement `sub` with Python-to-Java replacement translation for
      backrefs and literal `$`/`\`; reject callable replacement.
- [ ] Implement `split` preserving captured groups via match iteration,
      `findall` shape, and `escape` -> `Pattern.quote`.
- [ ] Ensure invalid patterns/replacements raise clear errors; touch
      `Py2APK/stdlib` after editing stdlib.

## Phase 3 — Proof in `tests/test_re_stdlib.py`

- [ ] Add compile tests for `import re`, module functions, `from re
      import ...`, `Pattern` methods, catalog descriptors, pattern
      translation, flag constants, and `Pattern.quote`.
- [ ] Add rejection table tests for unsupported flags/features, callable
      replacement, bytes patterns, bad escapes/group refs, malformed
      patterns, and host fallback prevention.
- [ ] Add JVM round-trip tests with `java -Xverify:all` (skipped when
      JDK/Jasmin absent) covering match/search/fullmatch distinction,
      Unicode `\d`, named groups, replacement backrefs/literal `$`, split
      captures, findall shapes, flags, syntax errors, and escape.
- [ ] Run `python3 -m unittest tests.test_re_stdlib -v`, `just check`,
      `just lint`, and full unit suite.

## Phase 4 — Documentation and closeout

- [ ] Update `docs/covered.md` re section, `docs/not-covered.md` remaining
      regex gaps, and `ROADMAP.md` re section. Check doc-drift.
- [ ] Run `ripwire . --quality-delta --legend=compact` and
      `ripwire . --doc-drift --legend=compact`; fix reported issues.
- [ ] Run `sila facts verify`, write `goals/re-alias/evidence.md` with a
      standalone `Verdict: PASS` line and `## Memory Writes`, commit with
      `[goal: re-alias]`, certify, run `sila goals`, and run
      `sila handoff`.
