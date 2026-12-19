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
- Templates ship `minSdkVersion: 21`. In the Android platform API table,
  `Pattern.UNICODE_CHARACTER_CLASS` is API 24 (verified since="24" in
  `api-versions.xml`), while `Pattern.UNIX_LINES`, `CASE_INSENSITIVE`,
  `UNICODE_CASE`, `MULTILINE`, `DOTALL`, `Pattern.quote`, `Matcher.region`,
  `useAnchoringBounds`, `useTransparentBounds`,
  `appendReplacement(StringBuffer, String)`, `appendTail(StringBuffer)`,
  and `StringBuffer` are API 1. Do not reference
  `UNICODE_CHARACTER_CLASS` in compiled `re.py`; translate Unicode classes
  to API-1-safe Java constructs instead.
- `Matcher.region(start, end)` throws `IndexOutOfBoundsException` for
  out-of-range bounds and defaults to anchoring/opaque bounds (`^` matches
  at `pos`). Python clamps `pos`/`endpos` to `[0, len(string)]` and uses
  non-anchoring, transparent bounds (`useAnchoringBounds(false)`,
  `useTransparentBounds(true)`, both API 1).
- Tuple values are still rejected (`point = (1, 2)`). There is no general
  multi-type union (`str | int`), dict value union, `*args`, or
  keyword-only parameter support. Classes, fields, methods, lists,
  `try`/`raise`/`with`,
  loops, `str` indexing (returns code point ints), `chr`, `cast`, imports,
  generators, and `Iterator[T]` compile. `CharSequence` is recognized by
  compiler compatibility checks.
- `Py2APK/stdlib_cache.py` compiles every stdlib `.py` against
  `_runtime_catalog`. Any `java.util.regex` or Java StringBuffer
  class, method, or static field used by `Py2APK/stdlib/re.py` must be
  added to `_RUNTIME_CLASSES`, `_RUNTIME_INTERFACES`, `_RUNTIME_METHODS`,
  and `_RUNTIME_FIELDS` with exact descriptors (including Pattern flag
  fields and `Throwable.getMessage`). `ty-stubs/` needs matching
  `java/util/regex.pyi` and `CharSequence`/`StringBuffer`/`Throwable`
  entries in `java/lang.pyi` for `just check`.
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
    descriptor (`L...;` or `[...`), including inside type arguments such
    as `list[str | None]` and `dict[str, str | None]`. Reject primitive
    unions (`int | None`, `bool | None`, `float | None`) and non-`None`
    unions (`str | int`).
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
  and matching `ty-stubs/java/util/regex.pyi` + `ty-stubs/java/lang/__init__.pyi`:
  - `Pattern`: static fields `UNIX_LINES`, `CASE_INSENSITIVE`,
    `MULTILINE`, `DOTALL`, `UNICODE_CASE` (API 1; never
    `UNICODE_CHARACTER_CLASS`, API 24), static methods
    `compile(String,I)Pattern` and `quote(String)String`, and methods
    `matcher(CharSequence)Matcher`, `pattern()String`, `flags()I`.
    `Pattern.matcher` takes `CharSequence`; add `String`/`CharSequence`
    compatibility rows (and matching stubs) so `str` calls typecheck and
    compile.
  - `Matcher`: `find()Z`, `lookingAt()Z`, `matches()Z`, `group()String`,
    `group(I)String`, `groupCount()I`, `start()I`, `start(I)I`, `end()I`,
    `end(I)I`, `region(II)Matcher`, `useAnchoringBounds(Z)Matcher`,
    `useTransparentBounds(Z)Matcher`, `replaceAll(String)String`,
    `replaceFirst(String)String`,
    `appendReplacement(StringBuffer,String)Matcher`,
    `appendTail(StringBuffer)StringBuffer`.
  - `StringBuffer`: `<init>()V`, `toString()String`.
  - `PatternSyntaxException(IllegalArgumentException)`,
    `Throwable.getMessage()String` for diagnostic messages, and any
    needed `CharSequence`/`String` compatibility rows. Verify `re.py`
    compiles in the stdlib cache and passes `just check`.
  - Import Java classes under aliases in `re.py` (for example
    `Pattern as JavaPattern`) because the module defines Python wrapper
    classes named `Pattern` and `Match`.
- Android API constraints:
  - Templates ship `minSdkVersion: 21`; `Pattern.UNICODE_CHARACTER_CLASS`
    is API 24. Do not use it. Without that flag, translate Python Unicode
    class escapes and word boundaries to API-1-safe Java regex constructs:
    `\d`/`\D` via `\p{Nd}`/`\P{Nd}`, `\w`/`\W` via the Unicode
    letter/number/underscore class, `\s`/`\S` via an explicit Python
    whitespace class, and `\b`/`\B` via fixed-width lookaround boundaries.
    If a negated escape inside a character class cannot be expressed
    safely, reject it with `re.error` and document the limit. Never emit
    a reference to `Pattern.UNICODE_CHARACTER_CLASS` in cached `re.j`.
  - Always add `Pattern.UNIX_LINES` so Java `.`, `^`, and `$` treat only
    `\n` as a line terminator, matching Python. Java otherwise treats
    `\r`, `\u0085`, `\u2028`, and `\u2029` as line terminators too.
    Tests must cover those characters in `.` and multiline anchors.
- Python API:
  - Module functions: `compile(pattern: str, flags: int = 0) -> Pattern`,
    `match`, `search`, `fullmatch` (`pattern: str, string: str,
    flags: int = 0 -> Match | None`),
    `sub(pattern: str, repl: str, string: str, count: int = 0,
    flags: int = 0) -> str`,
    `split(pattern: str, string: str, maxsplit: int = 0,
    flags: int = 0) -> list[str | None]`,
    `findall(pattern: str, string: str, flags: int = 0) -> list[str]`,
    `finditer(pattern: str, string: str, flags: int = 0) -> Iterator[Match]`,
    and `escape(pattern: str) -> str`. Export `Pattern`, `Match`, `error`,
    and all flag constants plus single-letter aliases.
  - `Pattern` stores original `pattern: str`, effective Python
    `flags: int`, capturing group count `groups: int`, and a
    `groupindex: dict[str, int]` copy as fields, plus a separate internal
    group name-to-index mapping so mutating `groupindex` cannot change
    matching. Methods:
    `match/search/fullmatch(string: str, pos: int = 0, endpos: int = 2147483647) -> Match | None`,
    `sub(repl: str, string: str, count: int = 0) -> str`,
    `split(string: str, maxsplit: int = 0) -> list[str | None]`,
    `findall(string: str, pos: int = 0, endpos: int = 2147483647) -> list[str]`,
    and `finditer(string: str, pos: int = 0, endpos: int = 2147483647) -> Iterator[Match]`.
    `2147483647` is the default-`endpos` sentinel because `int | None`
    is unsupported. Clamp `pos` and `endpos` to `[0, len(string)]` for
    every call (including negative values), treat a default sentinel as
    `len(string)`, and if clamped `pos > endpos` return no match/empty
    results without calling `region`. Configure
    `useAnchoringBounds(False)` and `useTransparentBounds(True)` when a
    sub-region is active. Store the clamped effective `pos`/`endpos` in
    `Match`.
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
    Omit `span`, `groups`, and `subn` (tuple values are unsupported),
    omit `groupdict` (its optional `None` default needs union defaults not
    in the subset), and omit `lastindex` (primitive `int` cannot be
    `None`). Unmatched groups return `None` from `group`/`group_name` and
    `-1` from `start`/`end`; invalid group indices or unknown names raise
    a clear exception (`IndexError` / `re.error`).
- Flags use Python numeric values plus standard single-letter aliases:
  `NOFLAG=0`, `IGNORECASE=2` (`I=2`), `LOCALE=4` (`L=4`),
  `MULTILINE=8` (`M=8`), `DOTALL=16` (`S=16`), `UNICODE=32` (`U=32`),
  `VERBOSE=64` (`X=64`), `DEBUG=128`, `ASCII=256` (`A=256`).
  `compile` accepts `IGNORECASE`, `MULTILINE`, `DOTALL`, `UNICODE`,
  `ASCII`, and `VERBOSE` (`X`). Reject `LOCALE`/`L`, `DEBUG`, unknown
  bits, and `ASCII|UNICODE` together with `re.error` (note CPython raises
  `ValueError` for `ASCII|UNICODE`; document this difference if kept).
  Map `IGNORECASE` to `CASE_INSENSITIVE`, adding `UNICODE_CASE` only when
  `ASCII` is absent; map `MULTILINE` to `MULTILINE`, `DOTALL` to
  `DOTALL`, and always add `UNIX_LINES`. Do not pass Python flag integers
  directly to Java, and do not use `UNICODE_CHARACTER_CLASS`.
  `Pattern.flags` returns effective Python flags: the input flags plus
  `UNICODE` (32) unless `ASCII` is set (so default reports 32, `I`
  reports 34, `A` reports 256). Support `VERBOSE` by stripping unescaped
  whitespace and `#` comments outside character classes in the pattern
  scanner; preserve escaped whitespace/`#` and class contents, and do not
  rely on Java `COMMENTS` semantics.
- Pattern translation uses one single-pass scanner tracking escapes (`\`)
  and character classes (`[...]` including leading `]`/`^]`):
  - Validate Python group names (`[A-Za-z_][A-Za-z0-9_]*`, no duplicates),
    record `name -> 1-based group index`, and emit synthetic Java-legal
    names `(?<p0>...)`, `(?<p1>...)` so Python names containing `_` work
    on the JVM. Translate `(?P=name)` to `\k<pN>` (rejecting unknown or
    forward-referenced names with `re.error`). Non-ASCII Python group
    names are rejected with a clear `re.error` and documented as a
    limitation.
  - Translate Python `\Z` (outside character classes) to Java `\z`, and
    translate Unicode class escapes/word boundaries as above (or reject
    unsupported negated forms inside classes).
  - Validate/normalize escapes from input patterns instead of passing
    them through blindly: allow Python escapes with matching Java meaning
    (`\a`, `\f`, `\n`, `\r`, `\t`, `\v`, `\\`, `\xhh`, `\uhhhh`,
    `\Uhhhhhhhh`, `\N{...}`, character-class escapes, numeric group refs,
    and octal forms after confirming translation), and reject Java-only
    syntax that Python rejects or treats literally (`\p{...}`, `\P{...}`,
    `\x{...}`, `\Q...\E`, `\G`, `\R`, `\X`, `\k<...>`,
    `\h`/`\H`/`\V`/`\cX`, `(?<name>...)` beyond lookbehind, `&&` class
    intersection, POSIX `[[:...:]]`). Reject unsupported Python
    constructs (`(?(id)...)`, inline flags, and `(?#...)` if not stripped)
    with `re.error`. Java `PatternSyntaxException` becomes `re.error`
    with its message. Keep the original pattern in `Pattern.pattern`.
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
- `split` preserves captures, including `None` for unmatched capturing
  groups (`re.split(r'(a)?b', 'b') == ['', None, '']`), advances properly
  on zero-length matches, and uses `maxsplit` Python semantics (`0`
  unlimited, positive limits splits, negative performs no split). Return
  `list[str | None]`. `findall` returns `list[str]` for zero or one
  capturing group and treats unmatched optional groups as `""`; patterns
  with more than one capturing group raise `re.error` because tuple
  values are unsupported. `finditer` yields stable `Match` objects.
  `escape` calls `Pattern.quote`; document that the output text can
  differ from CPython while matching the same literal.
- Keep `re.error` as the caught error for bad syntax and unsupported
  forms. Define `error` as a subclass of Java `Exception` with a message
  (or reusable `getMessage`), catch Java PatternSyntaxException, and
  re-raise `re.error` including `getMessage()`. Add a test for the
  message and catalog/stub row for `Throwable.getMessage`.
- Table-driven compile tests and JVM round-trip tests with
  `java -Xverify:all` (skipped when JDK/Jasmin is absent). Also assert
  cached `re.j` contains no API-24 `UNICODE_CHARACTER_CLASS` reference
  and no API-34 `StringBuilder` matcher overload. Update `docs/covered.md`,
  `docs/not-covered.md`, and `ROADMAP.md`.
- Quality gate: small helpers, early returns, no nesting explosion.

## Proof and rejection paths

- Compile tests assert `T | None` / `None | T` lowering top-level and in
  type arguments (`list[str | None]`, `dict[str, str | None]`), explicit
  `return None` for reference descriptors, rejection of bare `return`,
  primitive unions (`int | None`), multi-type unions (`str | int`), and
  `return None` on primitive return types.
- Compile tests assert `import re` resolves `Py2APK/stdlib/re.py`,
  module and `Pattern` methods use the expected Java descriptors
  (including `StringBuffer` `appendReplacement`/`appendTail`,
  `useAnchoringBounds`/`useTransparentBounds`, `UNIX_LINES`, and flag
  fields), no `UNICODE_CHARACTER_CLASS` field appears, and `just check`
  passes.
- Pattern translation tests cover named groups with and without
  underscores (`(?P<first_name>...)`), non-ASCII name rejection,
  duplicate/invalid names, named backrefs, `\Z`, escape normalization,
  rejection of Java-only syntax (`\p{...}`, `\x{...}`, `\Q...\E`, `&&`,
  `(?<name>...)`, etc.), character classes (`[(?P<x>)]`), API-1-safe
  Unicode class/word-boundary translations, `UNIX_LINES` line-terminator
  behavior for `.`/`^`/`$`, and ASCII flag mapping.
- Flags tests cover accepted combinations (including single-letter aliases
  `I`/`M`/`S`/`U`/`A`/`X` and `VERBOSE` syntax stripping), effective
  `Pattern.flags` including default `UNICODE`, and rejected
  `LOCALE`/`L`, `DEBUG`, unknown bits, and `ASCII|UNICODE`.
- Rejection tests cover host fallback, bytes patterns/strings, callable
  replacement, unsupported flags, inline flags, malformed patterns,
  malformed replacements, bad group refs, multi-group `findall`, and
  unsupported `span`/`groups`/`groupdict`/`subn`/`lastindex`.
- JVM round-trip tests cover `match`/`search`/`fullmatch` distinction with
  `None` on failure and `is None` checks, `pos`/`endpos` default and
  negative clamping, `pos > endpos`, `^` anchor behavior with `pos > 0`,
  Unicode `\d`/`\w`/`\s`/`\b` and `UNIX_LINES`, named groups with
  underscores (`group_name`, `start_name`, `end_name`,
  `Pattern.groupindex`), named backrefs, replacement backrefs, literal
  `$`, `sub` with `count=0`, `count=2` (including self-matching
  replacement `"a" -> "aa"`), and `count=-1`, `Match.expand`, `split`
  captures including unmatched `None` and `maxsplit`, `findall` shapes,
  `finditer` stability after more matches, flags/verbose patterns, syntax
  errors with messages, and `escape`.
- Run targeted test, `just check`, `just lint`, full unit suite, and
  quality/doc-drift checks.

## Departures from this design

These points replace the text above. Each one keeps the stated behavior.
The text above is older than PR #18, which changed the type system. Phase 6 of
the plan checks its limits again.

- Phase 0 was done before this goal started (commit `3258507`), and it does
  more: `int | None` is a Java `Integer`. It is not rejected. A type such as
  `str | int` is.
- The Java pattern has numbered groups, not `(?<p0>...)` and `\k<p0>`. ICU got
  named groups in version 55. Android 5 (API 21 and 22) has ICU 53, and the
  templates have `minSdkVersion: 21`.
- `escape` does not call `Pattern.quote`. The scanner must reject `\Q...\E`,
  so `re.compile(re.escape(x))` would always fail. The text is now the same as
  in CPython.
- `Match.groupdict(default=None)` ships. The design omits it because `None` had
  no default, and commit `3258507` changed that. `endpos` keeps its `int`
  default, as in CPython.
- `Match.__bool__` ships, so `if found:` compiles.
- `lastindex` can have the type `int | None` now. It is still omitted, because
  the Java `Matcher` does not tell which group closed last.
- `span`, `groups`, `subn`, and `group("name")` are still omitted. Tuple types
  and `str | int` do not compile after that commit.
- `sub` uses `replaceAll` only when the replacement has no group. With a group,
  it uses `appendReplacement` for each `count`, because the text of each match
  is different.
- A negated category in a set, such as `[^\W_]`, is translated, not rejected.
- `(?#...)` is removed from the pattern, not rejected.
- `re.finditer` is a generator. Only a generator tells the compiler the type of
  its items.
- The compiler got four small additions that callers need: `dict[K, V]`
  annotations, `|`, `&`, and `^` on `int`, `append(None)`, and `append` on a
  field that is not a list, such as a `StringBuilder`.
- The Jasmin file of a packaged class has its module in the name
  (`re$Match.j`). Before, a project file `Match.py` replaced that class.
- `write_stubs` links the packaged `re.py` into `typings/`, so `py2apk check`
  knows `group_name`.

- Phase 7 adds three things to the compiler that `re` callers need:
  `name := value`, `T | None` fields in a `@dataclass`, and a field read from
  each expression. `json.dumps` writes `JSONObject.NULL` for `None`, because
  `JSONObject.put` removes the key for a Java null.

## Git Pin Points
- goal claimed: `86c81b5`
- goal first verification passed: `056ced4`
- goal last verification passed: `63237ec`
