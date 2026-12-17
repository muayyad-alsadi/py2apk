# Facts: Map Python re onto java.util.regex

## Priority
Top-5 #5. `ROADMAP.md` has a dedicated section on Python `re` versus
`java.util.regex`, and `docs/not-covered.md` records that `re.compile` is
not lowered. Regex is a common app need and Python `re` source currently
fails to compile. Depends on `function-defaults` because stdlib `re`
signatures use optional `flags=0`, `count=0`, `maxsplit=0`, and group
defaults.

## Current state (verified)

- `Py2APK/stdlib/` contains Python fallbacks for stdlib modules; `re` is
  not present, so `import re` resolves the host CPython package which does
  not compile in the subset. `docs/not-covered.md` lists `re.compile` and
  the semantic differences.
- `Py2APK/stdlib_cache.py` compiles every stdlib `.py` against
  `_runtime_catalog`. Any `java.util.regex` class/method used by
  `Py2APK/stdlib/re.py` must be added to `_RUNTIME_CLASSES` and
  `_RUNTIME_METHODS` with exact descriptors. `ty-stubs/` needs a matching
  `java/util/regex.pyi` for `just check`.
- Module functions and classes can share one stdlib `.py` file; symbols
  compile to static methods/classes on the module. `module-constants`
  supports annotated literal module constants for flags (`IGNORECASE`,
  `MULTILINE`, `DOTALL`, etc.). `function-defaults` (this goal's
  dependency) is needed for optional parameters in Python-facing stdlib
  functions/methods.
- Current compiler supports `str` methods (`replace`, `find`, `split`,
  `lower`, `upper`, `strip`, etc.), indexing returning char codepoint
  ints, `chr` helper, loops, classes, raise/try, and lists. Avoid features
  not in the subset (dicts mixed, `*args`, `re` recursion, host modules).
- The project JVM runtime includes standard `java.util.regex.Pattern`,
  `Matcher`, `PatternSyntaxException`, and Java `String` regex methods.
- `ROADMAP.md` documents the required semantic differences:
  - Python `re.match` is start-anchored (`Matcher.lookingAt`), `re.search`
    finds anywhere (`Matcher.find`), `re.fullmatch` is whole string
    (`Matcher.matches`); Java names are flipped relative to Python.
  - Python `re.sub` replacement mostly literal (`\1`, `\g<name>`), Java
    `replaceAll` treats `$` and `\` specially.
  - Named groups Python `(?P<name>...)` vs Java `(?<name>...)`.
  - Python `\d` Unicode default; Java ASCII unless
    `UNICODE_CHARACTER_CLASS` is set.
  - Python `re.split` keeps captured group text; Java `String.split`
    drops it.
  - Python returns immutable `re.Match`; Java `Matcher` is stateful and not
    safe to share.
  - `findall` has no direct Java method of the same shape.
  - `re.escape` maps to `Pattern.quote` (not an automatic compiler alias).

## Design constraints and invariants

- Ship `Py2APK/stdlib/re.py` compiled against `_runtime_catalog`; do not
  compile host `re`/`_sre`. Register `Py2APK/stdlib/re.py` in stdlib cache
  automatically by adding the file and touching `Py2APK/stdlib`. Add
  `java/util/regex` classes/methods used by it to `_runtime_catalog` and
  `ty-stubs/java/util/regex.pyi`.
- Provide module-level Python API for a documented conservative slice:
  `compile(pattern, flags=0) -> Pattern`, `match`, `search`, `fullmatch`,
  `sub`, `split`, `findall`, `escape`, and flag constants
  `IGNORECASE`, `MULTILINE`, `DOTALL` (reject unsupported flags like
  `ASCII`/`VERBOSE` or document). `Pattern` wrappers expose
  `match`, `search`, `fullmatch`, `sub`, `split`, `findall`, `pattern`.
  `Match` wrapper exposes `group`, `start`, `end`, `span` if tuple support
  permits; otherwise reject/omit unimplemented methods clearly. Avoid
  exposing raw mutable `Matcher`.
- Anchor semantics: Python `match` uses `lookingAt`, `search` uses `find`,
  `fullmatch` uses `matches`. Do not use Java `matches` for Python
  `match` or `find` for `fullmatch`. `findall` returns Python-shaped
  strings/tuples (a single group -> strings; no groups -> whole matches;
  multiple groups -> tuples if tuple/array support permits; reject or
  document limits rather than returning Java lists mismatched).
- Pattern translation: translate Python named-group syntax
  `(?P<name>...)` to Java `(?<name>...)` (and backreference
  `(?P=name)` if supported) safely, preserving literal escapes; reject
  constructs Java cannot match rather than silently changing meaning.
  Apply `Pattern.UNICODE_CHARACTER_CLASS` by default so `\d`/`\w`/`\s`
  are Unicode like Python; map `IGNORECASE` to `CASE_INSENSITIVE |
  UNICODE_CASE`, `MULTILINE` and `DOTALL` to Java flags.
- Replacement translation: Python replacement `\1`, `\g<name>` become
  Java `$1`/`${name}`; literal `$` and `\` in Python replacement are
  escaped for Java. Validate malformed replacement/backreferences with
  clear errors. `sub` with callable replacement stays rejected (function
  values/callable protocol not required in first slice).
- Split: implement Python `re.split` with captured groups preserved by
  iterating matches or `Matcher` and collecting groups; do not delegate to
  Java `String.split` when captures are present. Respect maxsplit if
  supported; reject `maxsplit`/flags combinations not implemented. Keep
  Python behavior for empty matches reasonable and tested.
- `Match` snapshot semantics: avoid returning a wrapper that changes when
  the same matcher advances. Snapshot text/group values or ensure each
  `Match` owns an unshared Matcher. `findall`/iteration must not leak
  mutable Matcher state.
- `re.escape` lowers to `Pattern.quote` (document any difference if
  pattern characters differ; tests cover punctuation). `compile` errors
  propagate Java `PatternSyntaxException` or wrap/rethrow in the subset's
  error style; keep raise/try compatibility.
- Do not compile host `re`, `_sre`, or `sre_*`; avoid new dependencies.
- Table-driven tests and JVM round-trip tests with `java -Xverify:all`
  (skipped when JDK/Jasmin absent). Update docs/covered.md re section,
  docs/not-covered.md remaining regex gaps, and ROADMAP.md re section.
- Quality gate: small helpers, early returns, no nesting explosion.

## Proof and rejection paths

- Compile tests assert `import re` resolves `Py2APK/stdlib/re.py`,
  `re.compile` emits `java/util/regex/Pattern`, pattern translation uses
  `UNICODE_CHARACTER_CLASS`, anchors call `lookingAt`/`find`/`matches`,
  replacement translation emits `$` references, split/findall lower
  without `String.split` capture bugs, and `escape` uses `Pattern.quote`.
- Rejection table covers host re fallback, unsupported flags/features
  (callable sub, bytes patterns, unsupported `finditer`/verbose/ascii),
  invalid replacement escapes, bad group refs, and unsupported pattern
  constructs.
- JVM round-trip tests cover match/search/fullmatch distinction, Unicode
  `\d`, named groups, replacement with backrefs and literal `$`, split with
  captures, findall shapes, flags, compile error raising, and re.escape.
- Run targeted test, `just check`, `just lint`, full unit suite, and
  quality/doc-drift checks.
