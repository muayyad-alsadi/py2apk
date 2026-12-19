# Plan: Map Python re onto java.util.regex

Design is fixed in [`facts.md`](facts.md). Depends on
`function-defaults` for optional Python-facing arguments. The first slice
uses runtime translation in `Py2APK/stdlib/re.py`; it does not add a
compiler pattern parser. Where the result departs from a task below, see
"Departures from this design" in [`facts.md`](facts.md).

## Phase 0 — Nullable reference annotations and returns

- [x] Run `sila prime` and `sila recall "Python re java.util.regex"`. Claim
      the goal. Run `ripwire . --impact=SYM --legend=compact` for
      `_emit_plain_return`, `_annotation`, and `_type_from_expr`.
- [x] In `Py2APK/compiler_j/base.py` (`_annotation`) and
      `Py2APK/compiler_j/indexer.py` (`_type_from_expr`), lower `T | None`
      and `None | T` (`ast.BinOp` with `ast.BitOr`) to `T`'s descriptor
      when `T` is a reference descriptor (`L...;` or `[...`), including
      inside type arguments such as `list[str | None]` and
      `dict[str, str | None]`. Reject primitive unions (`int | None`) and
      non-`None` unions (`str | int`).
- [x] In `Py2APK/compiler_j/module.py` `_emit_plain_return`, allow
      explicit `return None` (not bare `return`) for reference result
      descriptors (`L...;` and `[...`). Emit `aconst_null` plus `areturn`.
      Keep `-> None` behavior and primitive result errors unchanged.
- [x] Add compile tests for `T | None` / `None | T`, nested nullable type
      arguments (`list[str | None]`, `dict[str, str | None]`), functions
      and methods returning `None`, callers checking `is None` /
      `is not None`, and rejection of bare `return`, `int | None`,
      `str | int`, and `return None` for primitive results. Update
      `docs/covered.md` and `docs/not-covered.md`.

## Phase 1 — Runtime catalog, stubs, and stdlib module skeleton

- [x] Add `java.util.regex` (`Pattern`, `Matcher`,
      `PatternSyntaxException`) and Java StringBuffer classes,
      interfaces, static fields, and exact method descriptors to
      `Py2APK/stdlib_cache.py` `_runtime_catalog`: `Pattern` API-1 flag
      fields (`UNIX_LINES`, `CASE_INSENSITIVE`, `MULTILINE`, `DOTALL`,
      `UNICODE_CASE`; never `UNICODE_CHARACTER_CLASS`),
      `appendReplacement(StringBuffer, String)`, `appendTail(StringBuffer)`,
      `useAnchoringBounds(Z)`, `useTransparentBounds(Z)`,
      `Throwable.getMessage()String`, and needed `CharSequence`/`String`
      compatibility rows. Add `ty-stubs/java/util/regex.pyi` with matching
      overloads/fields and `CharSequence`, `StringBuffer`, and
      `Throwable.getMessage` in `ty-stubs/java/lang/__init__.pyi` for type checking.
- [x] Add `Py2APK/stdlib/re.py` with flag constants (and single-letter
      aliases `I`/`L`/`M`/`S`/`U`/`X`/`A`), `error` (subclass of Java
      `Exception`), `Pattern`, and `Match` wrappers annotated with
      `Match | None`, `str | None`, and `list[str | None]`, compiled
      through the stdlib cache without importing host `re`. Import Java
      `Pattern`/`Matcher` under aliases to avoid shadowing the Python
      wrappers. Add `finditer` as a generator and keep `Match` snapshots
      independent of the scanning `Matcher`.
- [x] Touch `Py2APK/stdlib` after adding or editing stdlib files.

## Phase 2 — Pattern translation and core operations

- [x] Implement single-pass runtime pattern scanner in `re.py` tracking
      escapes and `[...]` character classes. Validate Python group names
      (`[A-Za-z_][A-Za-z0-9_]*`, including underscores; reject non-ASCII
      names and duplicates with `re.error`), map each name to its 1-based
      index and a synthetic Java-safe name (`(?<p0>...)`), translate
      `(?P=name)` to `\k<pN>`, and translate `\Z` to `\z`.
- [x] In the scanner, validate/normalize Python escapes and reject
      Java-only syntax that changes meaning (`\p{...}`, `\P{...}`,
      `\x{...}`, `\Q...\E`, `\G`, `\R`, `\X`, `\k<...>`,
      `\h`/`\H`/`\V`/`\cX`, `(?<name>...)` beyond lookbehind, `&&` inside
      character classes, POSIX `[[:...:]]`), inline flags, and
      unsupported Python constructs (`(?(id)...)`, `(?#...)` if not
      stripped) with `re.error`. Translate Unicode class escapes and word
      boundaries to API-1-safe Java constructs (`\p{Nd}`, `\p{L}`/`\p{N}`,
      explicit whitespace class, fixed-width word-boundary lookarounds; no
      `Pattern.UNICODE_CHARACTER_CLASS`), rejecting any negated class form
      that cannot be translated safely.
- [x] Implement flags with Python numeric values and single-letter aliases
      (`I`, `L`, `M`, `S`, `U`, `X`, `A`). Accept `IGNORECASE`,
      `MULTILINE`, `DOTALL`, `UNICODE`, `ASCII`, and `VERBOSE` (`X`);
      reject `LOCALE`/`L`, `DEBUG`, unknown bits, and `ASCII|UNICODE` with
      `re.error`. Map `IGNORECASE` to `CASE_INSENSITIVE` (adding
      `UNICODE_CASE` only without `ASCII`), map `MULTILINE`/`DOTALL`, and
      always add `UNIX_LINES`; never use `UNICODE_CHARACTER_CLASS`. Store
      effective Python flags (`INPUT | UNICODE` unless `ASCII`) for
      `Pattern.flags`. In `VERBOSE` mode strip unescaped whitespace and
      `#` comments outside character classes while preserving escaped
      whitespace/`#` and class contents.
- [x] Implement `compile` and module-level `match`, `search`, and
      `fullmatch` -> `lookingAt`, `find`, and `matches`. Return `None` on
      failure. Implement `Pattern` methods with `pos=0` and default
      `endpos=2147483647` sentinel; clamp `pos`/`endpos` to
      `[0, len(string)]` (negative values clamp to 0), return no match when
      clamped `pos > endpos`, and set `useAnchoringBounds(False)` and
      `useTransparentBounds(True)` for sub-regions. Store `Pattern.groups`
      and an immutable-copy `Pattern.groupindex` (kept separate from the
      internal mapping).
- [x] Implement `Match` snapshot fields (`string`, `re`, clamped `pos`,
      `endpos`) and methods `group(index=0)`, `group_name(name)`,
      `start(index=0)`, `end(index=0)`, `start_name(name)`,
      `end_name(name)`, and `expand(template)`. Reject invalid group
      indices and unknown names clearly. Omit `span`, `groups`, `groupdict`,
      `subn`, and `lastindex` and document why.

## Phase 3 — sub, split, findall, finditer, escape

- [x] Implement runtime replacement translation for `\\`, `\n`, `\t`,
      `\r`, numeric refs, and `\g<number|name>` (resolving Python names
      including underscores via `Pattern`'s name map), escaping literal
      `$` and `\` for Java. Implement module and `Pattern` `sub` with
      Python `count` behavior (`count == 0` via `replaceAll`, `count < 0`
      unchanged, `count > 0` via `StringBuffer` `appendReplacement` +
      `appendTail`). Reject callable replacements, bytes inputs, and
      unsupported escapes.
- [x] Implement `split` with captured groups (including `None` for
      unmatched groups, return `list[str | None]`), empty-match behavior,
      and Python `maxsplit` semantics (0, positive, negative). Do not
      delegate calls with captures to Java `String.split`.
- [x] Implement `findall` (with optional `pos`/`endpos` on `Pattern`) for
      zero or one capturing group with `list[str]` results and `""` for
      unmatched optional groups. Raise `re.error` for patterns with more
      than one capturing group. Implement `finditer` as a generator of
      stable `Match` objects.
- [x] Implement `escape` through `Pattern.quote`; document that the
      output text differs from CPython while it matches the same literal.
- [x] Convert Java `PatternSyntaxException` and translation errors into
      `re.error`, and include `getMessage()` in the wrapped error message.
      Add a `Throwable.getMessage` catalog/stub row and test the message.

## Phase 4 — Proof in `tests/test_re_stdlib.py`

- [x] Add compile tests for `T | None` / `None | T` including
      `list[str | None]`/`dict[str, str | None]`, nullable reference
      returns, `import re`, `from re import ...`, module functions,
      `Pattern` methods, `finditer`, flag constants and single-letter
      aliases, `Pattern.groupindex`, and catalog descriptors (including
      `Pattern` flag fields, `StringBuffer`,
      `appendReplacement`/`appendTail`, `UNIX_LINES`, and
      anchoring/transparent bounds). Assert cached `re.j` has no API-24
      Unicode-character-class field and no API-34 `StringBuilder`
      matcher overload.
- [x] Add rejection tests for bare `return`, `int | None`, `str | int`,
      host fallback, bytes patterns/strings, callable replacement,
      `LOCALE`/`L`/`DEBUG`/`ASCII|UNICODE`, inline flags, malformed
      patterns and replacements, duplicate/bad/non-ASCII group names, bad
      group refs, Java-only syntax (`\p{...}`, `\x{...}`, `\Q...\E`,
      `&&`, `(?<name>...)`, POSIX classes), and multi-group `findall`.
- [x] Add JVM round-trip tests with `java -Xverify:all` (skipped when
      JDK/Jasmin absent) covering `match`/`search`/`fullmatch` with `None`
      and `is None`, `pos`/`endpos` default and negative clamping,
      `pos > endpos`, `^` anchor behavior, Unicode `\d`/`\w`/`\s`/`\b`
      and `UNIX_LINES` line terminators, named groups with underscores
      (`group_name`, `start_name`, `end_name`, `Pattern.groupindex`),
      named backrefs, replacement backrefs and literal `$`, `sub` with
      `count=0`, `count=2` (self-matching replacement), and `count=-1`,
      `Match.expand`, `split` captures including `None` and `maxsplit`,
      `findall` shapes, `finditer` stability, flags/`VERBOSE` patterns and
      effective `Pattern.flags`, syntax error messages, and `escape`.
- [x] Run `python3 -m unittest tests.test_re_stdlib -v`, `just check`,
      `just lint`, and the full unit suite.

## Phase 5 — Documentation and closeout

- [x] Update `docs/covered.md` re section, nullable `T | None` (including
      type arguments), `UNIX_LINES`/API compatibility, `VERBOSE`, and
      `groupindex`; update `docs/not-covered.md` remaining regex gaps
      (ASCII-only group names, unsupported Java-only syntax, module
      functions accepting compiled `Pattern`, tuple/dict APIs, callable
      replacements, unsupported flags) and union limits; update
      `ROADMAP.md` re section. Remove stale attribute/index rejection
      claims.
- [x] Run `ripwire . --quality-delta --legend=compact` and
      `ripwire . --doc-drift --legend=compact`; fix reported issues.
- [x] Run `sila facts verify`, write `goals/re-alias/evidence.md` with a
      standalone `Verdict: PASS` line and `## Memory Writes`, commit with
      `[goal: re-alias]`, certify, run `sila goals`, and run `sila handoff`.

## Phase 6 — Follow the new type system (PR #18)

This plan is older than the pull request that changed the type system. This
phase checks each limit of the plan again, and uses what compiles now.

- [x] Probe each omitted API again: `None` defaults, `int | None`,
      `dict[K, V]` results, tuple types, and `str | int` parameters.
- [x] Add `Match.groupdict(default=None)`, because a `str | None` parameter can
      have the default `None` now. Read `groupdict` and `groupindex` with
      `.get(name)` into a `str | None` or an `int | None`.
- [x] Add `Match.__bool__`, so `if found:` and `if not re.match(...)` compile.
- [x] Run the new idioms with `re` on the JVM: `finditer` in a list and in a
      dict comprehension and in `enumerate`, `in` on `findall`, a
      `re.Match | None` field, and `flags |= re.M`.
- [x] Type check a project that uses the module, with `py2apk check` stubs.
- [x] Correct the reasons in `facts.md`, `docs/covered.md`, and
      `docs/not-covered.md`.

These stay out, because the new type system does not have them: `span`,
`groups`, and `subn` (tuple types), and `group("name")` (`str | int`).
`lastindex` stays out, because Java does not tell which group closed last.

## Phase 7 — Compiler limits left from the type system change

Phase 6 found three limits in `compiler_j`. They are not part of `re`, but
code that uses `re` meets them. The user asked to fix them in this goal.

- [x] Compile `name := value` in a condition, a loop test, a comprehension, a
      `lambda`, a generator, and with `await`.
- [x] Accept `T | None` and the default `None` for a `@dataclass` field. Keep
      `None` in `from_json` and `json.dumps`.
- [x] Read a field from each expression that has a project class type, such as
      `items[1].text`, `self.page.title`, and `load().size`.
- [x] Add tests that run on the JVM, rejection tests, and the docs.
