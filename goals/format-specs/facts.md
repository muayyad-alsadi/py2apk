# Facts: Lower the f-string format spec mini-language

## Priority

Top-5 #4. `ROADMAP.md` devotes a section to format specs not covered.
`docs/not-covered.md` shows rejected forms (`:+d`, `!r`,
`{count:{width}d}`, `"n=%04d" % count`) and says the format
mini-language is its own phase. F-strings are core language surface for
Android apps.

`{user.name}` and `{seq[0]}` already compile through `_expression`.
Compile checks confirmed no-spec and current `:d`/`:s` field specs work.
The claim that attribute and index fields are rejected is stale. Keep
the existing field lowering and add regression tests; do not add a
second field parser.

## Current state (verified)

- `Py2APK/compiler_j/expr.py` `_joined_string` parses `ast.JoinedStr`
  pieces in `_string_pieces`. `_format_spec` accepts only a constant
  string or a `JoinedStr` of constants (no nested fields) and rejects
  anything else.
- `_string_pieces` rejects `FormattedValue.conversion != -1` with
  `format conversions are not supported`.
- `_check_format_type` validates only `d` needs `I` and `f` needs `F` or
  `D`; `%s` accepts other boxed and reference descriptors.
  `_format_pattern` in `Py2APK/compiler_j/types.py` returns Java format
  patterns only for `s`, `(?:0\d+|\d+)?d`, and `(?:0\d+|\d+)?\.\d+f`.
  Every other spec raises `format spec ... is not supported`.
- `_format_string` converts pieces into one Java `String.format` pattern
  and `Object[]`, then calls `String.format(String, Object[])` with the
  default locale. Existing tests assert that signature. A literal `%` in
  a specced f-string is emitted as `%%`. `_builder_string` lowers no-spec
  f-strings to `StringBuilder.append`. No-spec `bool` and `None` need
  Python text (`True`, `False`, `None`), not Java text.
- `_expression` and `_type_of` support attributes, indexes, and calls.
  Compile checks confirmed `{user.name}`, `{seq[0]}`, and
  `{items[0]:04d}` compile. Simple attribute and index fields need tests,
  not new lowering.
- `%` formatting is not implemented. `ast.BinOp` with `Mod` goes through
  `_numeric_kind`; numeric operands keep arithmetic modulo, and a string
  left side fails the numeric check. No `%` format parser exists.
- The typed subset has descriptors int `I`, float `F`, double `D`, bool
  `Z`, str, None, bytes `[B`, objects, and arrays. Tuple values are
  rejected outside unpacking. No general Python `repr` protocol exists.

## Target type matrix

Python semantics are the reference for every accepted cell.

| Value kind | Allowed types | Rules |
| --- | --- | --- |
| `str` | `s` or omitted | Precision truncates to that many code points. No sign, `#`, grouping, or `=`. Width, fill, `<`, `>`, and `^` work. |
| `int` | `d`, `b`, `o`, `x`, `X`, `c`, omitted; `e`, `E`, `f`, `F`, `g`, `G`, `%` by float coercion | No `s`. No precision on integer presentations. `c` takes a code point. Sign, `#`, `0`, and grouping follow Python. |
| `bool` | Same numeric set as `int` | Omitted type gives `True` or `False`. Numeric types treat `False` and `True` as `0` and `1`. No `s`. |
| `float`, `double` | `e`, `E`, `f`, `F`, `g`, `G`, `%`, omitted | No `d`, `b`, `o`, `x`, `X`, `c`, or `s`. Non-finite text is `inf`, `nan`, `INF`, or `NAN` as Python prints it. |
| `None` | Omitted type only, with no conversion | Text is `None`. Any non-empty spec rejects. `!s`, `!r`, `!a` make `str`, then string rules apply. |
| `bytes`, objects, arrays | Existing empty-spec builder only | Reject new conversions and non-empty specs with a clear error. |

- `n` and `z` are rejected. `z` is the Python 3.11 negative-zero option;
  this goal does not map it.
- Format width, fill, and string precision count Unicode code points,
  matching Python. The existing `len(str)` still uses `String.length()`
  (UTF-16 code units); document that difference.
- Grouping: `,` and `_` work on decimal and float presentations where
  Python allows them. `_` also groups `b`, `o`, `x`, and `X` every four
  digits. Reject other combinations.
- Alternate form `#` uses `0b`, `0o`, `0x`, and `0X`. Python puts the
  prefix after the sign and before zero padding.
- `=` alignment is numeric only. Python rejects `=` for `str`.
- Conversions:
  - `!s` uses the subset text conversion for `I`, `F`, `D`, `Z`, `str`,
    and `None`. `bool` and `None` print `True`, `False`, and `None`.
    Float text keeps existing subset behavior; record that limit.
  - `!r` and `!a` support `str`, `int`, `bool`, and `None`. They reject
    `F`, `D`, `bytes`, objects, arrays, and tuples. `!r` uses Python
    string quoting and escapes; `!a` uses ASCII escapes for non-ASCII.
  - A conversion runs before spec validation. The new descriptor is
    `str`. For example, `f"{count!s:04d}"` rejects because `d` does not
    apply to `str`.
- Nested fields are supported only where width or precision is parsed.
  The nested expression must have descriptor `I`. Evaluate the main
  value first, then nested fields left to right, each once. Reject nested
  fields in fill, align, sign, `#`, `0`, grouping, and type. A runtime
  width or precision below zero raises a clear runtime error.
- Attribute, index, and call fields use existing `_expression` lowering.
  Validate the resulting descriptor against the spec matrix. Unsupported
  expressions keep their existing source-located errors.

## `%` formatting matrix

- The left operand must be a constant `str` literal. Reject dynamic `str`
  left sides, bytes, and other non-str types. Numeric `%` remains
  arithmetic modulo.
- Parse literal templates with literal text, `%%`, and
  `%[flags][width][.precision]conversion` placeholders. Flags are `#`,
  `0`, `-`, space, and `+`. Width and precision are decimal digits.
- Allowed conversions: `s`, `r`, `a`, `d`, `i`, `u`, `o`, `x`, `X`, `e`,
  `E`, `f`, `F`, `g`, `G`, and `c`. Reject `%b`, `%(name)` mapping keys,
  `*` width or precision, length modifiers, and malformed patterns.
- Right operand shapes:
  - One placeholder accepts one non-tuple expression, or a tuple literal
    with one element.
  - Several placeholders require a tuple literal with the matching count.
  - `%%` consumes no operand. A no-placeholder template rejects a
    non-empty operand; an empty tuple literal is accepted.
  - Reject starred tuple elements and any count mismatch at compile time.
- Type rules:
  - `int` and `bool`: all listed conversions. Bool text is `True` or
    `False` for `s`, `r`, and `a`; numeric conversions use `0` or `1`.
    `c` is one code point.
  - `float` and `double`: `s`, `d`, `i`, `u`, `e`, `E`, `f`, `F`, `g`,
    `G`. Reject `r`, `a`, `o`, `x`, `X`, and `c`. `d`, `i`, and `u`
    truncate toward zero as Python does.
  - `str`: `s`, `r`, `a`, and `c`. `c` requires exactly one code point.
    Reject numeric conversions.
  - `None`: `s`, `r`, and `a` print `None`. Reject all other conversions.
  - Reject bytes, objects, arrays, and tuples as operands.
- Integer precision is allowed in `%` formatting and zero-pads digits
  (`%.2d` on `3` gives `03`). Format specs reject precision on integer
  presentations.
- Evaluate right operands once, left to right. Preserve operand order.
- Parse the template fully at compile time. Emit `String.format` with
  `Locale.ROOT` only where Java semantics match; otherwise emit helpers.

## Java Formatter differences (verified on this host)

- `String.format(String, Object[])` uses the device default locale. A
  non-US locale changes decimal and grouping output. Every format call
  must use `Locale.ROOT` or a helper that does.
- Java has no Python fill or alignment (`<`, `>`, `=`, `^`, arbitrary
  fill). Helpers must implement padding and count code points.
- `%#o` prints `010`; Python prints `0o10`.
- `%x` and `%o` print two's-complement bits for negative Java ints
  (`fffffff8`); Python prints `-8`. Helpers must handle sign and
  magnitude.
- Java `%b` is boolean (`true` or `false`), not binary. Python format
  `:b` is binary; `%` formatting has no `%b`.
- Java `%g` keeps trailing zeros (`1234.50`) and prints `Infinity` and
  `NaN`; Python prints `1234.5`, `inf`, and `nan`. `#g` keeps trailing
  zeros in Python.
- Java `%s` prints a bool as `true`; Python prints `True`. Java `%d`
  rejects `Boolean` and `Double`; Python maps bool to `1` and truncates a
  float. Java `%c` accepts an int and rejects a `String`; Python `%c`
  accepts an int and a one-character string, and format `:c` accepts an
  int only.
- Java lacks precision for integer conversions. Python `%` supports it;
  format specs do not.
- Java `String.format` width and precision count UTF-16 code units.
  String helpers must count Unicode code points.

## Design constraints and invariants

- Parse the format grammar in its documented order. Return a typed spec
  model plus either one Java `String.format` pattern or a helper call
  plan. Validate type compatibility before emitting bytecode.
- Keep compile-time failures in `JasminCompilerError` through
  `self.error`, with source line and column. Reject malformed flags,
  duplicate flags, invalid order, invalid width or precision, unknown
  types, and invalid type/spec combinations.
- Use small helpers in `Py2APK/stdlib/py2apk.py` for Python semantics
  Java does not provide: alignment, padding, and code-point width;
  scalar `repr`/`ascii`; bases, prefixes, and grouping; Python float
  `g`/special values; integer `%` precision; and `%c`/bool/float
  conversion. Keep the compiler parser static and do not add a runtime
  spec parser.
- Add runtime catalog rows in `Py2APK/stdlib_cache.py` and stub entries
  in `ty-stubs/java/lang.pyi` and `ty-stubs/java/util/__init__.pyi` for
  every new Java class, field, or method. This includes `Locale.ROOT`
  and `String.format(Locale, String, Object[])`. Touch
  `Py2APK/stdlib` after edits.
- Evaluate every f-string value expression and every nested spec
  expression once. Store values in locals before building patterns or
  formatting. Do not re-evaluate an expression for width, precision, or
  conversion.
- Preserve current valid output for `:d`, `:04d`, `:.2f`, and `:10.2f`
  except that the call must become locale-safe. Correct `:s` to accept
  only `str`, matching Python. Preserve no-spec `StringBuilder` lowering
  for currently supported scalar types and fix bool/None text.
- Reject `%` on non-str and unsupported left forms. Reject dynamic
  template strings; the template parser runs only on literals.

## Proof and rejection paths

- Compile tests in `tests/test_cli_compile_fstring.py` cover every cell
  in the type matrix, every conversion, nested width and precision,
  attribute/index/call fields, tuple `%` operands, evaluation order, and
  single evaluation. Keep existing tests for plain f-strings, `:d`,
  `:04d`, `:.2f`, `:s`, `%%`, and `StringBuilder`.
- Rejection tests cover unsupported type/spec pairs, `n`, `z`, `:s` on
  non-str, integer precision in format specs, `=` on str, bool/None
  misuse, unknown/duplicate conversions, `!r`/`!a` on rejected kinds,
  nested fields outside width/precision or with non-int type, malformed
  `%` templates, `%b`, `%(name)s`, `*`, dynamic templates, non-str `%`
  left sides, bytes/object operands, and operand count mismatches.
- JVM round-trip tests, skipped when Jasmin or a JDK is absent, compare
  compiled output with a CPython oracle for int, bool, float, double,
  str, and None; negatives, zero, `-0.0`, `inf`, `nan`, large widths,
  grouping, alternate form, fill/alignment, conversions, nested fields,
  tuple `%`, escaped `%`, and BMP and non-BMP Unicode. Run one JVM case
  with a non-US default locale to prove `Locale.ROOT` behavior.
- Update `docs/covered.md`, `docs/not-covered.md`, `ROADMAP.md`, and
  `README.md`: show the shipped matrix, explicit non-goals, and the
  remaining gaps. Remove the stale attribute/index rejection claim.
- Run targeted tests, `just check`, `just lint`, and the full unit suite.
  Run `ripwire . --quality-delta --legend=compact` and
  `ripwire . --doc-drift --legend=compact`; fix every finding.

## Git Pin Points
- goal claimed: `35e776e`
- goal first verification passed: `c402c0f`
- goal last verification passed: `bb7581d`
