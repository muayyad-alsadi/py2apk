# Facts: Lower the f-string format spec mini-language

## Priority
Top-5 #4. `ROADMAP.md` devotes a section to format specs not covered;
`docs/not-covered.md` shows the rejected forms (`:+d`, `!r`, `{user.name}`,
`{count:{width}d}`, `"n=%04d" % count`) and says the format mini-language
is its own phase. F-strings are core language surface for Android apps.

## Current state (verified)

- `Py2APK/compiler_j/expr.py` `_joined_string` parses `ast.JoinedStr`
  pieces in `_string_pieces`. `_format_spec` accepts only a constant string
  or a `JoinedStr` of constants (no nested fields) and rejects anything
  else.
- `_string_pieces` rejects `FormattedValue.conversion != -1` with
  `format conversions are not supported`.
- `_ExprMixin._check_format_type` validates `d` needs int and `f` needs
  float/double; `%s` accepts supported descriptors. `_format_pattern` in
  `Py2APK/compiler_j/types.py` returns Java format patterns only for
  `s`, `(?:0\d+|\d+)?d`, and `(?:0\d+|\d+)?\.\d+f`; every other spec
  returns `None` and raises `format spec ... is not supported`.
- `_format_string` converts pieces into a Java `String.format` pattern and
  object array; literal `%` in a specced f-string is emitted as `%%`.
  `_builder_string` lowers no-spec f-strings to `StringBuilder.append`.
- `%` formatting is not implemented: `ast.BinOp` with `Mod` goes through
  `_numeric_kind`, which requires numeric operands; a string left side is
  rejected. No `%` format parser exists.
- Existing tests in `tests/test_cli_compile_fstring.py` cover plain
  f-strings, `:04d`, `:.2f`, `:s`, escaped `%`, `String.format` emission,
  conversions, etc. Preserve these outputs unless extending them.
- The typed subset supports int (Java `I`), float (`F`), double (`D`),
  bool (`Z`), str (`Ljava/lang/String;`), bytes (`[B`), objects/arrays,
  `len`, comparisons, loops, exceptions, classes, and calls. It does not
  have Python general `repr` protocol for arbitrary objects; primitive
  representations need explicit mapping.

## Design constraints and invariants

- Parse Python format specs with the documented grammar order
  `[[fill]align][sign][z?][#][0][width][grouping][.precision][type]`
  (reject unsupported `z` if not mapped). Validate type compatibility by
  descriptor (int/bool/float/double/str/object) before code emission and
  give source-located errors.
- Prefer Java `String.format` with exact `%` conversion/flag translation
  when Java semantics match. For features Java Formatter cannot express
  (arbitrary fill characters, Python grouping `_`, Python-specific
  alignment with non-space fill, Python float rounding differences, etc.),
  add small helper methods in `Py2APK/stdlib/py2apk.py` (compiled through
  the stdlib cache) or emit equivalent bytecode/loops. Keep helpers
  documented and test them on JVM. Do not silently change semantics.
- Fill/alignment: `<`, `>`, `^` with default spaces and explicit fill
  characters; zero-padding interaction with sign/align; width counts Python
  characters as Java UTF-16 chars unless documented otherwise (match
  existing subset string behavior).
- Sign: `+`, `-`, space. Alternate `#` for `0x`/`0o`/`0b` prefixes and
  uppercase `X`. Grouping `,` and `_` by locale-independent grouping.
- Type codes: `s`, `d`, `b`, `o`, `x`, `X`, `e`, `E`, `g`, `G`, `f`, `F`,
  `%`, `c` where type/descriptor allows; reject unsupported/ambiguous
  combinations. Preserve existing `:s`, `:d`, width/precision behavior.
- Conversions: `!s` uses `str`/`String.valueOf` semantics; `!r` and `!a`
  implement Python `repr`/ascii escaping for supported primitives/`str`/
  `None` and reject arbitrary Java objects without a repr mapping (or
  clearly map documented supported set). Conversion applies before spec
  formatting.
- Nested fields `{i:{width}d}`: evaluate the nested expr once in Python
  order, build the dynamic spec/width, and format the value; reject nested
  fields that need unsupported features. For attribute/index fields
  `{user.name}`/`{seq[0]}`, use existing expression lowering when supported;
  reject unsupported field access with a clear error instead of misparsing.
- `%` formatting: implement printf-style `%` formatting for supported
  operand types/format specs (`%s`, `%r`, `%d`, `%i`, `%u`, `%o`, `%x`,
  `%X`, `%f`, `%F`, `%e`, `%E`, `%g`, `%G`, `%c`, `%%`, width/precision,
  `-`/`+`/`space`/`0`/`#` flags, `*` if supported) with Python rounding and
  error behavior where JavaScript differs; reject `%` on non-string left
  operand and unsupported patterns. Map safe cases to `String.format` with
  `%%` literal escaping and Python-to-Java conversion translation.
- Avoid double evaluation of operands: evaluate each field/expression once,
  store in locals, then format; preserve evaluation order left-to-right.
- Add `Py2APK/stdlib/py2apk.py` helpers only if needed; touch
  `Py2APK/stdlib` after edits and update any runtime catalog entries in
  `Py2APK/stdlib_cache.py` (add catalog rows only if helpers use new Java
  APIs; include in files if changed).
- Keep quality gate clean: small helpers, early returns, table-driven
  tests, errors with source line/column via existing `self.error`.

## Proof and rejection paths

- Extend `tests/test_cli_compile_fstring.py` with table-driven compile
  assertions for every supported spec family, sign/grouping/alternate/
  alignment/fill, conversions, nested fields, attribute/index fields, and
  `%` formatting. Assert `String.format` patterns or helper calls and that
  operands are evaluated once.
- Add JVM round-trip tests (skipped when JDK/Jasmin absent) comparing
  generated f-string/`%` results against expected strings for ints, bools,
  str, float/double edge cases, negative values, zero, large width, and
  escaped `%`.
- Rejection table covers unsupported type/spec combinations, non-constant
  invalid specs, duplicate/unmapped conversions, unsupported object repr,
  malformed `%` formats, non-string `%` left side, nested field errors, and
  `{user.name}`/`{seq[0]}` unsupported forms.
- Update `docs/covered.md`, `docs/not-covered.md`, and `ROADMAP.md`: move
  shipped spec forms into covered, keep remaining intentional gaps,
  and keep doc-drift clean.
