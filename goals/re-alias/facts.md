# Facts: Map Python re onto java.util.regex

## Priority
Top-5 #5. `ROADMAP.md` has a dedicated section on Python `re` versus
`java.util.regex`, and `docs/not-covered.md` records that `re.compile` is
not lowered. Regex is a common app need and Python `re` source currently
fails to compile. Depends on `function-defaults` because stdlib `re`
signatures use optional `flags=0`, `count=0`, and `maxsplit=0`.

## Current state (verified)

- `Py2APK/stdlib/` contains Python fallbacks for stdlib modules. `re` is
  not present, so `import re` resolves the host CPython package which does
  not compile in the subset. `docs/not-covered.md` lists `re.compile` and
  the semantic differences.
- `function-defaults` and `super-init` are shipped. Project functions,
  methods, constructors, generators, async generators, and
  `@contextmanager` callables accept trailing literal defaults.
  `super().__init__` works for Java and project bases.
- `just check` runs `ty check --error-on-warning Py2APK tests`, which
  typechecks `Py2APK/stdlib/re.py`. `Py2APK/compiler_j/module.py`
  `_emit_plain_return` rejects `return None` for every non-`None` return
  type, and `Py2APK/compiler_j/base.py:_annotation` and
  `Py2APK/compiler_j/indexer.py:_type_from_expr` do not yet accept
  `T | None` (or `None | T`) union syntax. Supporting `T | None` for
  reference descriptors (`L...;` and `[...`) plus explicit `return None`
  lets `re.py` and user callers pass `ty` cleanly without `# type: ignore`.
- Verified on OpenJDK 25: `java.util.regex.Pattern` rejects underscores
  `_` in named capturing groups (`Pattern.compile("(?<a_b>x)")` throws
  `PatternSyntaxException`). Java named groups allow only
  `[a-zA-Z][a-zA-Z0-9]*`, whereas Python identifiers allow underscores.
- `Matcher.appendReplacement(StringBuilder, String)` was added in Android
  API 34; `Matcher.appendReplacement(StringBuffer, String)` and
  `Matcher.appendTail(StringBuffer)` have existed since Android API 1 and
  are required to implement `re.sub` with `count > 1` safely.
- `Matcher.region(start, end)` throws `IndexOutOfBoundsException` for
  out-of-range bounds and defaults to anchoring/opaque bounds (`^` matches
  at `pos`). Python clamps `pos`/`endpos` to `[0, len(string)]` and uses
  non-anchoring, transparent bounds (`useAnchoringBounds(false)`,
  `useTransparentBounds(true)`, both API 1).
- Tuple values are still rejected (`point = (1, 2)`). There is no general
  multi-type union (`str | int`), dict value, `*args`, or keyword-only
  parameter support. Classes, fields, methods, lists, `try`/`raise`/`with`,
  loops, `str` indexing (returns code point ints), `chr`, `cast`, imports,
  generators, and `Iterator[T]` compile. `CharSequence` is recognized by
  compiler compatibility checks.
- `Py2APK/stdlib_cache.py` compiles every stdlib `.py` against
  `_runtime_catalog`. Any `java.util.regex` or Java StringBuffer
  class/method used by `Py2APK/stdlib/re.py` must be added to
  `_RUNTIME_CLASSES` and `_RUNTIME_METHODS` with exact descriptors.
  `ty-stubs/` needs matching `java/util/regex.pyi` and `StringBuffer` in
  `java/lang.pyi` for `just check`.
- The project JVM runtime includes `java.util.regex.Pattern`,
  `Matcher`, `PatternSyntaxException`, Java StringBuffer, and
  platform `android.jar` classes.
- `ROADMAP.md` documents the required semantic differences:
  - Python `re.match` is start-anchored (`Matcher.lookingAt`), `re.search`
    finds anywhere (`Matcher.find`), `re.fullmatch` is whole string
    (`Matcher.matches`); Java names are flipped relative to Python.
  - Python `re.sub` replacement mostly literal (`\1`, `\g<name>`), Java
    `replaceAll` treats `$` and `\` specially.
  - Named groups Python `(?P<name>...)` vs Java `(?<name>...)` (plus Java
    disallows `_` in group names).
  - Python `\d` Unicode default; Java ASCII unless
    `UNICODE_CHARACTER_CLASS` is set.
  - Python `re.split` keeps captured group text; Java `String.split`
    drops it.
  - Python returns immutable `re.Match`; Java `Matcher` is stateful and not
    safe to share.
  - `findall` has no direct Java method of the same shape.
  - `re.escape` maps to `Pattern.quote` (not an automatic compiler alias).

## Design constraints and invariants

- Compiler Phase 0 (nullable reference types and returns):
  - In `Py2APK/compiler_j/base.py:_annotation` and
    `Py2APK/compiler_j/indexer.py:_type_from_expr`, lower `T | None` and
    `None | T` (`ast.BinOp` with `ast.BitOr` where one side is `None`) to
    the underlying JVM descriptor when `T` resolves to a reference
    descriptor (`L...;` or `[...`). Reject primitive unions (`int | None`,
    `bool | None`, `float | None`) and non-`None` unions (`str | int`).
  - In `Py2APK/compiler_j/module.py:_emit_plain_return`, allow explicit
    `return None` (not bare `return`) for reference result descriptors
    (`L...;` and `[...`), emitting `aconst_null` plus `areturn`. Keep
    `-> None` behavior (both bare `return` and `return None` emit
    `return`) and primitive result errors unchanged.
  - Add compile tests for `T | None` / `None | T` annotations, functions
    and methods returning `None`, callers checking `is None` / `is not
    None`, and rejection of bare `return`, `int | None`, `str | int`, and
    `return None` for primitive results. Document nullable reference
    annotations and returns in `docs/covered.md` and `docs/not-covered.md`.
- Ship `Py2APK/stdlib/re.py` as a runtime-translated Python module compiled
  against `_runtime_catalog`. Do not compile the host `re` package or its
  C accelerator. Add `Py2APK/stdlib/re.py` by adding the file and touching
  `Py2APK/stdlib`.
- Pattern and replacement translation run at runtime in `re.py`. Patterns
  and replacements may be dynamic `str` values. Do not restrict them to
  literals.
- Add exact `java.util.regex` and Java StringBuffer catalog rows
  and matching `ty-stubs/java/util/regex.pyi` + `ty-stubs/java/lang.pyi`:
  - `Pattern`: `compile(String,I)Pattern`, `matcher(CharSequence)Matcher`,
    `quote(String)String`, `pattern()String`, `flags()I`.
  - `Matcher`: `find()Z`, `lookingAt()Z`, `matches()Z`, `group()String`,
    `group(I)String`, `groupCount()I`, `start()I`, `start(I)I`, `end()I`,
    `end(I)I`, `region(II)Matcher`, `useAnchoringBounds(Z)Matcher`,
    `useTransparentBounds(Z)Matcher`, `replaceAll(String)String`,
    `replaceFirst(String)String`,
    `appendReplacement(StringBuffer,String)Matcher`,
    `appendTail(StringBuffer)StringBuffer`.
  - `StringBuffer`: `<init>()V`, `toString()String`.
  - `PatternSyntaxException(IllegalArgumentException)` and any needed
    `CharSequence`/`String` compatibility rows. Verify `re.py` compiles in
    the stdlib cache and passes `just check`.
- Python API:
  - Module functions: `compile(pattern: str, flags: int = 0) -> Pattern`,
    `match`, `search`, `fullmatch` (`pattern: str, string: str,
    flags: int = 0 -> Match | None`),
    `sub(pattern: str, repl: str, string: str, count: int = 0,
    flags: int = 0) -> str`,
    `split(pattern: str, string: str, maxsplit: int = 0,
    flags: int = 0) -> list[str]`,
    `findall(pattern: str, string: str, flags: int = 0) -> list[str]`,
    `finditer(pattern: str, string: str, flags: int = 0) -> Iterator[Match]`,
    and `escape(pattern: str) -> str`. Export `Pattern`, `Match`, `error`,
    and all flag constants plus single-letter aliases.
  - `Pattern` stores original `pattern: str`, Python `flags: int`, and
    capturing group count `groups: int` as fields, plus internal group
    name-to-index mapping. Methods:
    `match/search/fullmatch(string: str, pos: int = 0, endpos: int = -1) -> Match | None`,
    `sub(repl: str, string: str, count: int = 0) -> str`,
    `split(string: str, maxsplit: int = 0) -> list[str]`,
    `findall(string: str, pos: int = 0, endpos: int = -1) -> list[str]`,
    and `finditer(string: str, pos: int = 0, endpos: int = -1) -> Iterator[Match]`.
    Treat `endpos < 0` as `len(string)` (default sentinel because
    `int | None` is unsupported), clamp `pos` and `endpos` to
    `[0, len(string)]`, and configure `useAnchoringBounds(False)` and
    `useTransparentBounds(True)` when a sub-region is active.
  - `Match` is an immutable snapshot (storing captured group strings,
    start/end offsets, `string: str`, `re: Pattern`, `pos: int`,
    `endpos: int`, and group name lookup from `Pattern`). Never expose or
    share the scanning `Matcher`. Methods:
    `group(index: int = 0) -> str | None`,
    `group_name(name: str) -> str | None`,
    `start(index: int = 0) -> int`, `end(index: int = 0) -> int`,
    `start_name(name: str) -> int`, `end_name(name: str) -> int`, and
    `expand(template: str) -> str`.
    `group_name`, `start_name`, and `end_name` are documented Py2APK
    extensions because `int | str` union parameter types are unsupported.
    Omit `span`, `groups`, `groupdict`, and `subn` (tuple/dict values are
    unsupported) and omit `lastindex` (primitive `int` cannot be `None`).
    Unmatched groups return `None` from `group`/`group_name` and `-1` from
    `start`/`end`; invalid group indices or unknown names raise a clear
    exception (`IndexError` / `re.error`).
- Flags use Python numeric values plus standard single-letter aliases:
  `NOFLAG=0`, `IGNORECASE=2` (`I=2`), `LOCALE=4` (`L=4`),
  `MULTILINE=8` (`M=8`), `DOTALL=16` (`S=16`), `UNICODE=32` (`U=32`),
  `VERBOSE=64` (`X=64`), `DEBUG=128`, `ASCII=256` (`A=256`).
  `compile` accepts `IGNORECASE`, `MULTILINE`, `DOTALL`, `UNICODE`, and
  `ASCII`. Reject `LOCALE`, `VERBOSE`, `DEBUG`, unknown bits, and
  `ASCII|UNICODE` together with `re.error`. Always add Java
  `UNICODE_CHARACTER_CLASS` unless `ASCII` is set. Map `IGNORECASE` to
  `CASE_INSENSITIVE|UNICODE_CASE`, `MULTILINE` to `MULTILINE`, and
  `DOTALL` to `DOTALL`. Do not pass Python flag integers directly to Java.
- Pattern translation uses one single-pass scanner tracking escapes (`\`)
  and character classes (`[...]` including leading `]`/`^]`):
  - Validate Python group names (`[A-Za-z_][A-Za-z0-9_]*`, no duplicates),
    record `name -> 1-based group index`, and emit synthetic Java-legal
    names `(?<p0>...)`, `(?<p1>...)` so Python names containing `_` work
    on the JVM. Translate `(?P=name)` to `\k<pN>` (rejecting unknown or
    forward-referenced names with `re.error`).
  - Translate Python `\Z` (outside character classes) to Java `\z`.
  - Reject inline flag groups (`(?i)`, `(?i:...)`, `(?-i:...)`) and
    unsupported Python-only constructs (`(?(id)...)`, `(?#...)` if not
    stripped) with `re.error`. Java `PatternSyntaxException` becomes
    `re.error`. Keep the original pattern in `Pattern.pattern`.
- Replacement translation: support `\\`, `\n`, `\t`, `\r`, numeric group
  refs `\1`..`\99`, `\g<number>`, and `\g<name>` (including `\g<0>`,
  resolving `<name>` through `Pattern`'s name map to the synthetic Java
  name or group index). Escape literal `$` and `\` for Java. Reject
  malformed or unsupported escapes, unknown group names, out-of-range
  group numbers, callable replacements, and bytes inputs with `re.error`
  or a clear error. Tests cover adjacent digits (`\g<1>0`), underscores in
  names, and literal `$`.
- `sub` uses Python `count` semantics: `count == 0` replaces all
  (`replaceAll`), `count < 0` returns `string` unchanged, `count > 0`
  loops up to `count` matches using `StringBuffer` with
  `appendReplacement` and `appendTail` (safe when replacement text matches
  the pattern, and compatible with Android API 1+).
- `split` preserves captures, advances properly on zero-length matches,
  and uses `maxsplit` Python semantics (`0` unlimited, positive limits
  splits, negative performs no split). `findall` returns `list[str]` for
  zero or one capturing group and treats unmatched optional groups as
  `""`; patterns with more than one capturing group raise `re.error`
  because tuple values are unsupported. `finditer` yields stable `Match`
  objects. `escape` calls `Pattern.quote`; document that the output text
  can differ from CPython while matching the same literal.
- Keep `re.error` as the caught error for bad syntax and unsupported
  forms. Catch Java `PatternSyntaxException` and raise `re.error`.
- Table-driven compile tests and JVM round-trip tests with
  `java -Xverify:all` (skipped when JDK/Jasmin is absent). Update
  `docs/covered.md`, `docs/not-covered.md`, and `ROADMAP.md`.
- Quality gate: small helpers, early returns, no nesting explosion.

## Proof and rejection paths

- Compile tests assert `T | None` / `None | T` lowering, explicit
  `return None` for reference descriptors, rejection of bare `return`,
  primitive unions (`int | None`), multi-type unions (`str | int`), and
  `return None` on primitive return types.
- Compile tests assert `import re` resolves `Py2APK/stdlib/re.py`,
  module and `Pattern` methods use the expected Java descriptors
  (including `StringBuffer` `appendReplacement`/`appendTail` and
  `useAnchoringBounds`/`useTransparentBounds`), and `just check` passes.
- Pattern translation tests cover named groups with and without
  underscores (`(?P<first_name>...)`), duplicate/invalid names, named
  backrefs, `\Z`, escapes, character classes (`[(?P<x>)]`), Unicode
  classes, and ASCII flag mapping.
- Flags tests cover accepted combinations (including single-letter aliases
  `I`/`M`/`S`/`U`/`A`) and rejected `VERBOSE`/`X`, `LOCALE`/`L`, `DEBUG`,
  unknown bits, and `ASCII|UNICODE`.
- Rejection tests cover host fallback, bytes patterns, callable
  replacement, unsupported flags, inline flags, malformed patterns,
  malformed replacements, bad group refs, multi-group `findall`, and
  unsupported `span`/`groups`/`groupdict`/`subn`/`lastindex`.
- JVM round-trip tests cover `match`/`search`/`fullmatch` distinction with
  `None` on failure and `is None` checks, `pos`/`endpos` clamping and
  `^` anchor behavior with `pos > 0`, Unicode `\d`, named groups with
  underscores (`group_name`, `start_name`, `end_name`), named backrefs,
  replacement backrefs, literal `$`, `sub` with `count=0`, `count=2`
  (including self-matching replacement `"a" -> "aa"`), and `count=-1`,
  `Match.expand`, `split` captures and `maxsplit`, `findall` shapes,
  `finditer` stability after more matches, flags, syntax errors, and
  `escape`.
- Run targeted test, `just check`, `just lint`, full unit suite, and
  quality/doc-drift checks.
