# Plan: Map Python re onto java.util.regex

Design is fixed in [`facts.md`](facts.md). Depends on
`function-defaults` for optional Python-facing arguments. The first slice
uses runtime translation in `Py2APK/stdlib/re.py`; it does not add a
compiler pattern parser.

## Phase 0 — Nullable reference annotations and returns

- [ ] Run `sila prime` and `sila recall "Python re java.util.regex"`. Claim
      the goal. Run `ripwire . --impact=SYM --legend=compact` for
      `_emit_plain_return`, `_annotation`, and `_type_from_expr`.
- [ ] In `Py2APK/compiler_j/base.py` (`_annotation`) and
      `Py2APK/compiler_j/indexer.py` (`_type_from_expr`), lower `T | None`
      and `None | T` (`ast.BinOp` with `ast.BitOr`) to `T`'s descriptor
      when `T` is a reference descriptor (`L...;` or `[...`). Reject
      primitive unions (`int | None`) and non-`None` unions (`str | int`).
- [ ] In `Py2APK/compiler_j/module.py` `_emit_plain_return`, allow
      explicit `return None` (not bare `return`) for reference result
      descriptors (`L...;` and `[...`). Emit `aconst_null` plus `areturn`.
      Keep `-> None` behavior and primitive result errors unchanged.
- [ ] Add compile tests for `T | None` / `None | T`, functions and methods
      returning `None`, callers checking `is None` / `is not None`, and
      rejection of bare `return`, `int | None`, `str | int`, and
      `return None` for primitive results. Update `docs/covered.md` and
      `docs/not-covered.md`.

## Phase 1 — Runtime catalog, stubs, and stdlib module skeleton

- [ ] Add `java.util.regex` (`Pattern`, `Matcher`,
      `PatternSyntaxException`) and Java StringBuffer classes,
      interfaces, and exact method descriptors to `Py2APK/stdlib_cache.py`
      `_runtime_catalog` (including `appendReplacement(StringBuffer,
      String)`, `appendTail(StringBuffer)`, `useAnchoringBounds(Z)`,
      `useTransparentBounds(Z)`, and needed `CharSequence` compatibility
      rows). Add `ty-stubs/java/util/regex.pyi` and `StringBuffer` in
      `ty-stubs/java/lang.pyi` for type checking.
- [ ] Add `Py2APK/stdlib/re.py` with flag constants (and single-letter
      aliases `I`/`L`/`M`/`S`/`U`/`X`/`A`), `error`, `Pattern`, and
      `Match` wrappers annotated with `Match | None` / `str | None`,
      compiled through the stdlib cache without importing host `re`. Add
      `finditer` as a generator and keep `Match` snapshots independent of
      the scanning `Matcher`.
- [ ] Touch `Py2APK/stdlib` after adding or editing stdlib files.

## Phase 2 — Pattern translation and core operations

- [ ] Implement single-pass runtime pattern scanner in `re.py` tracking
      escapes and `[...]` character classes: validate Python group names
      (including underscores `_`), reject duplicates, map each name to its
      1-based index and a synthetic Java-safe name (`(?<p0>...)`),
      translate `(?P=name)` to `\k<pN>`, translate `\Z` to `\z`, and
      reject inline flags and unsupported Python-only constructs with
      `re.error`.
- [ ] Implement flags with Python numeric values and single-letter aliases
      (`I`, `L`, `M`, `S`, `U`, `X`, `A`). Accept `IGNORECASE`,
      `MULTILINE`, `DOTALL`, `UNICODE`, and `ASCII`; reject `LOCALE`,
      `VERBOSE`, `DEBUG`, unknown bits, and `ASCII|UNICODE`. Map flags to
      Java masks and add `UNICODE_CHARACTER_CLASS` unless `ASCII` is set.
- [ ] Implement `compile` and module-level `match`, `search`, and
      `fullmatch` -> `lookingAt`, `find`, and `matches`. Return `None` on
      failure. Implement `Pattern` methods with `pos=0, endpos=-1`
      (clamping bounds to `[0, len(string)]` and setting
      `useAnchoringBounds(False)` and `useTransparentBounds(True)` for
      sub-regions) and `Pattern.groups`.
- [ ] Implement `Match` snapshot fields (`string`, `re`, `pos`, `endpos`)
      and methods `group(index=0)`, `group_name(name)`, `start(index=0)`,
      `end(index=0)`, `start_name(name)`, `end_name(name)`, and
      `expand(template)`. Reject invalid group indices and unknown names
      clearly. Omit `span`, `groups`, `groupdict`, `subn`, and `lastindex`
      and document why.

## Phase 3 — sub, split, findall, finditer, escape

- [ ] Implement runtime replacement translation for `\\`, `\n`, `\t`,
      `\r`, numeric refs, and `\g<number|name>` (resolving Python names
      including underscores via `Pattern`'s name map), escaping literal
      `$` and `\` for Java. Implement module and `Pattern` `sub` with
      Python `count` behavior (`count == 0` via `replaceAll`, `count < 0`
      unchanged, `count > 0` via `StringBuffer` `appendReplacement` +
      `appendTail`). Reject callable replacements, bytes inputs, and
      unsupported escapes.
- [ ] Implement `split` with captured groups, empty-match behavior, and
      Python `maxsplit` semantics (0, positive, negative). Do not delegate
      calls with captures to Java `String.split`.
- [ ] Implement `findall` (with optional `pos`/`endpos` on `Pattern`) for
      zero or one capturing group with `list[str]` results and `""` for
      unmatched optional groups. Raise `re.error` for patterns with more
      than one capturing group. Implement `finditer` as a generator of
      stable `Match` objects.
- [ ] Implement `escape` through `Pattern.quote`; document that the
      output text differs from CPython while it matches the same literal.
- [ ] Convert Java `PatternSyntaxException` and translation errors into
      `re.error`.

## Phase 4 — Proof in `tests/test_re_stdlib.py`

- [ ] Add compile tests for `T | None` / `None | T`, nullable reference
      returns, `import re`, `from re import ...`, module functions,
      `Pattern` methods, `finditer`, flag constants and single-letter
      aliases, and catalog descriptors (including `StringBuffer` and
      anchoring/transparent bounds).
- [ ] Add rejection tests for bare `return`, `int | None`, `str | int`,
      host fallback, bytes patterns, callable replacement,
      `VERBOSE`/`X`/`LOCALE`/`L`/`DEBUG`/`ASCII|UNICODE`, inline flags,
      malformed patterns and replacements, duplicate/bad group names, bad
      group refs, and multi-group `findall`.
- [ ] Add JVM round-trip tests with `java -Xverify:all` (skipped when
      JDK/Jasmin absent) covering `match`/`search`/`fullmatch` with `None`
      and `is None`, `pos`/`endpos` clamping and `^` anchor behavior,
      Unicode `\d`, named groups with underscores (`group_name`,
      `start_name`, `end_name`), named backrefs, replacement backrefs and
      literal `$`, `sub` with `count=0`, `count=2` (self-matching
      replacement), and `count=-1`, `Match.expand`, `split` captures and
      `maxsplit`, `findall` shapes, `finditer` stability, flags and
      aliases, syntax errors, and `escape`.
- [ ] Run `python3 -m unittest tests.test_re_stdlib -v`, `just check`,
      `just lint`, and the full unit suite.

## Phase 5 — Documentation and closeout

- [ ] Update `docs/covered.md` re section and nullable `T | None` section,
      `docs/not-covered.md` remaining regex gaps and union limits, and
      `ROADMAP.md` re section. Remove stale attribute/index rejection
      claims.
- [ ] Run `ripwire . --quality-delta --legend=compact` and
      `ripwire . --doc-drift --legend=compact`; fix reported issues.
- [ ] Run `sila facts verify`, write `goals/re-alias/evidence.md` with a
      standalone `Verdict: PASS` line and `## Memory Writes`, commit with
      `[goal: re-alias]`, certify, run `sila goals`, and run `sila handoff`.
