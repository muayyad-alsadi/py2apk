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
- `Py2APK/compiler_j/module.py` `_emit_plain_return` rejects
  `return None` for every non-`None` return type. It must allow `return
  None` for reference descriptors (`L...;` and `[...`) so `re.match`,
  `re.search`, `re.fullmatch`, and `Match.group` can return `None`.
  Primitive and `None` return rules stay unchanged.
- Tuple values are still rejected (`point = (1, 2)`). There is no union
  annotation (`str | None`). There is no general dict value, `*args`, or
  keyword-only parameter support. Classes, fields, methods, lists,
  `try`/`raise`/`with`, loops, `str` indexing (returns code point ints),
  `chr`, `cast`, imports, generators, and `Iterator[T]` compile.
  `CharSequence` is recognized by compiler compatibility checks.
- `Py2APK/stdlib_cache.py` compiles every stdlib `.py` against
  `_runtime_catalog`. Any `java.util.regex` class/method used by
  `Py2APK/stdlib/re.py` must be added to `_RUNTIME_CLASSES` and
  `_RUNTIME_METHODS` with exact descriptors. `ty-stubs/` needs a matching
  `java/util/regex.pyi` for `just check`.
- The project JVM runtime includes `java.util.regex.Pattern`,
  `Matcher`, `PatternSyntaxException`, and platform `android.jar` classes.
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

- Add one small compiler change in `Py2APK/compiler_j/module.py`
  `_emit_plain_return`: a bare `return` or `return None` emits
  `aconst_null` plus `areturn` when the method result descriptor starts
  with `L` or `[`. Keep `return` for `-> None` as `return`. Keep the error
  for primitive results. Add tests for functions and methods that return
  `None` and callers that test `is None`. Document nullable reference
  returns in `docs/covered.md` and `docs/not-covered.md`.
- Ship `Py2APK/stdlib/re.py` as a runtime-translated Python module compiled
  against `_runtime_catalog`. Do not compile the host `re` package or its C accelerator. Add
  `Py2APK/stdlib/re.py` by adding the file and touching `Py2APK/stdlib`.
- Pattern and replacement translation run at runtime in `re.py`. Patterns
  and replacements may be dynamic `str` values. Do not restrict them to
  literals.
- Add exact `java.util.regex` catalog rows and `ty-stubs/java/util/regex.pyi`:
  `Pattern.compile(String,I)Pattern`, `Pattern.matcher(CharSequence)Matcher`,
  `Pattern.quote(String)String`, `Pattern.pattern()String`,
  `Pattern.flags()I`, `Matcher.find()Z`, `Matcher.lookingAt()Z`,
  `Matcher.matches()Z`, `Matcher.group()String`,
  `Matcher.group(I)String`, `Matcher.group(String)String`,
  `Matcher.groupCount()I`, `Matcher.start()I`, `Matcher.start(I)I`,
  `Matcher.end()I`, `Matcher.end(I)I`, `Matcher.region(II)Matcher`, and
  `Matcher.replaceAll(String)String`, `Matcher.replaceFirst(String)String`.
  Add `PatternSyntaxException(IllegalArgumentException)` and any needed
  `CharSequence`/`String` compatibility rows. Verify `re.py` compiles in
  the stdlib cache.
- Python API:
  - Module functions: `compile(pattern, flags=0) -> Pattern`,
    `match`, `search`, `fullmatch` (`pattern, string, flags=0 -> Match`),
    `sub(pattern, repl, string, count=0, flags=0) -> str`,
    `split(pattern, string, maxsplit=0, flags=0) -> list[str]`,
    `findall(pattern, string, flags=0) -> list[str]`,
    `finditer(pattern, string, flags=0) -> Iterator[Match]`, and
    `escape(pattern: str) -> str`. Export `Pattern`, `Match`, `error`, and
    flag constants.
  - `Pattern` stores the original `pattern: str` and Python `flags: int`
    and exposes them as fields. Methods: `match/search/fullmatch(string,
    pos=0) -> Match`, `sub(repl, string, count=0) -> str`,
    `split(string, maxsplit=0) -> list[str]`,
    `findall(string) -> list[str]`, and
    `finditer(string) -> Iterator[Match]`. Omit `endpos`.
  - `Match` is a stable snapshot or owns a private `Matcher` with its own
    region. Never expose or share the scanning `Matcher`. Methods:
    `group(index: int = 0) -> str`, `group_name(name: str) -> str`,
    `start(index: int = 0) -> int`, `end(index: int = 0) -> int`.
    `group_name` is a documented Py2APK extension because union parameter
    types are unsupported. Omit `span`, `groups`, `groupdict`, `lastindex`,
    and `expand` because tuple/dict values are unsupported. Unmatched
    groups return `None`; invalid group indices raise a clear exception.
- Flags use Python numeric values: `NOFLAG=0`, `IGNORECASE=2`,
  `LOCALE=4`, `MULTILINE=8`, `DOTALL=16`, `UNICODE=32`, `VERBOSE=64`,
  `DEBUG=128`, `ASCII=256`. `compile` accepts `IGNORECASE`, `MULTILINE`,
  `DOTALL`, `UNICODE`, and `ASCII`. Reject `LOCALE`, `VERBOSE`, `DEBUG`,
  unknown bits, and `ASCII|UNICODE` together with `re.error`. Always add
  Java `UNICODE_CHARACTER_CLASS` unless `ASCII` is set. Map `IGNORECASE`
  to `CASE_INSENSITIVE|UNICODE_CASE`, `MULTILINE` to `MULTILINE`, and
  `DOTALL` to `DOTALL`. Do not pass Python flag integers directly to Java.
- Pattern translation: translate `(?P<name>...)` to `(?<name>...)` and
  `(?P=name)` to `\k<name>`. Preserve escapes and character classes.
  Translate Python `\Z` to Java `\z`. Reject inline flag groups and
  unsupported Python-only constructs with `re.error`. Java compile failures
  become `re.error`. Keep the original pattern in `Pattern.pattern`.
- Replacement translation: support `\\`, `\n`, `\t`, `\r`, numeric group
  refs `\1`..`\99`, `\g<number>`, and `\g<name>` (including `\g<0>`).
  Escape literal `$` and `\` for Java. Reject malformed or unsupported
  escapes, callable replacements, and bytes inputs with `re.error` or a
  clear error. Tests cover adjacent digits and literal `$`.
- `split` preserves captures and uses `maxsplit` Python semantics:
  `0` is unlimited, positive limits splits, and negative performs no
  split. `findall` returns `list[str]` for zero or one capturing group and
  treats unmatched optional groups as `""`. Patterns with more than one
  capturing group raise `re.error` because tuple values are unsupported.
  `finditer` yields stable `Match` objects. `sub` uses Python `count`
  semantics. `escape` calls `Pattern.quote`; document that the output text
  can differ from CPython while matching the same literal.
- Keep `re.error` as the caught error for bad syntax and unsupported
  forms. Catch Java `PatternSyntaxException` and raise `re.error`.
- Table-driven compile tests and JVM round-trip tests with
  `java -Xverify:all` (skipped when JDK/Jasmin is absent). Update
  `docs/covered.md`, `docs/not-covered.md`, and `ROADMAP.md`.
- Quality gate: small helpers, early returns, no nesting explosion.

## Proof and rejection paths

- Compile tests assert `import re` resolves `Py2APK/stdlib/re.py`,
  module and Pattern methods use the expected Java descriptors, and the
  nullable-return compiler change works.
- Pattern translation tests cover named groups, named backrefs, `\Z`,
  escapes, character classes, Unicode classes, and ASCII flag mapping.
- Flags tests cover accepted combinations and rejected `VERBOSE`,
  `LOCALE`, `DEBUG`, unknown bits, and `ASCII|UNICODE`.
- Rejection tests cover host fallback, bytes patterns, callable
  replacement, unsupported flags, inline flags, malformed patterns,
  malformed replacements, bad group refs, multi-group `findall`,
  `span`/`groups`/`groupdict` use, and `endpos`.
- JVM round-trip tests cover match/search/fullmatch distinction with
  `None` on failure and `is None` checks, Unicode `\d`, named groups and
  `group_name`, replacement backrefs and literal `$`, split captures and
  `maxsplit`, findall shapes, finditer stability after more matches,
  flags, syntax errors, and `escape`.
- Run targeted test, `just check`, `just lint`, full unit suite, and
  quality/doc-drift checks.
