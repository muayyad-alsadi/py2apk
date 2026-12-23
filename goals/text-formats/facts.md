# Facts: `str.format`, `format()`, `format_map`, and `%` forms as f-strings

## Measured

2026-12-24, commit `d13c7a4`, OpenJDK 25.0.5.1, with `_run_program` of
`tests/test_python_idioms.py` (60+ JVM probes against CPython).

| Program | CPython output | Result now |
|---|---|---|
| `"{0:04d} {1}".format(7, "a")` | `0007 a` | `unsupported expression Call` |
| `format(3.5, ".2f")` / `format(7)` | `3.50` / `7` | `unsupported builtin format` |
| `"%(name)s!" % m` (`dict[str, object]`) | `ok!` | `mapping keys in percent formatting are not supported` (and `%` tuple fails on `Object`) |
| `"%*d\|" % (4, 7)` / `"%*d\|" % (-4, 7)` | `   7\|` / `7   \|` | `'*' width in percent formatting is not supported` |
| `f"{x:{spec}}"` (`spec: str`) | formatted | `nested format width requires int, got Ljava/lang/String;` |
| `f"{x!r}"` (`x: str \| None = None`) | `None` | **Existing bug:** `NullPointerException` in `fmt_repr_str` |
| `"%r" % (1.5,)` | `1.5` | `percent conversion %r is not supported for float` |
| Unannotated `def f(): return "{}".format(1)` | `1` | `functions require a return annotation` (`infer.py` `_Reader` does not type `.format()` / `format()`) |

## Current State

- `ast-passes` is complete.
- f-strings compile with the format mini-language and `int`-only nested
  width/precision (`Py2APK/compiler_j/types.py:820`, `expr.py:569`).
  `py2apk.fmt_nonneg` (`Py2APK/stdlib/py2apk.py:964`) raises on `< 0`.
- `string.Formatter().parse` and `_string.formatter_field_name_split` of
  CPython parse `str.format` templates and field paths (`{0.attr}`,
  `{0[key]}`, `{0[0]}`).
- `ROADMAP.md:133`, `README.md:113`, and `docs/ast-passes.md:19` still
  list `str.format` / `format()` as out of scope.

## Rules from CPython

- **Evaluation order & unused args:** `str.format`, `%` tuples, and
  mappings evaluate every argument left-to-right, once each (including
  unused arguments). Putting `:=` inside the f-string runs out-of-order
  fields in the wrong order and skips unused args. Instead, hold
  non-trivial arguments first via the tuple idiom:
  `((h1 := f()), (h2 := g()), f"{h2} {h1}")[-1]`. It compiles and
  matches CPython with mixed types, in lambdas, and in loops (verify in
  generators and `async def` in Phase 1).
- **Field paths & numbering:** In `{d[key]}`, an unquoted key is a
  string constant (`d["key"]`); only digits are an `int` index (`a[0]`).
  In `{:{}}`, the outer field is numbered before the nested spec. Mixing
  auto `{}` and manual `{0}` numbering is an error.
- **Shadowing:** Do not rewrite `format(...)` when the module defines or
  imports its own `format`, and never touch `String.format(...)` or any
  non-literal receiver.
- **Mapping `%` and `format_map`:** Lower to f-strings (not `%` tuples)
  so mixed `dict[str, object]` works. Hold non-`Name` mapping once.
  Support arbitrary keys (e.g. `%(a-b)s`) and all flags/widths/specs.
  Reject mixed `%(k)s` + `%s` and `%(k)*d`.
- **`%*` and `%.*` rules (operands run width, precision, value):**
  - `%5s` aligns right (`>` in f-strings); `%-*s` aligns left (`<`).
  - Map `%i`/`%u` -> `d`, `%r`/`%a`/`%s` -> `!r`/`!a`/`!s` (with `>`
    default alignment); wrap float `%*d` in `int(...)`.
  - **Width without `0` flag:** format without width, then pad text so
    negative width aligns left (matching CPython, avoiding `fmt_nonneg`).
  - **Width with `0` flag (`%0*d`):** use `{n:0{w}d}` (reject literal
    negative width; document runtime error for dynamic negative width).
  - **`%.*f` / `%*.*f`:** clamp precision with `max(p, 0)` (CPython
    treats negative precision as `0`) and wrap `int` values in `float()`.
  - **`%.*d`:** keep clear error (f-strings have no integer precision).
  - Skip C length modifiers (`%ld`, `%hd`, `%Lf`) in `_parse_percent_spec`.
- The `n` and `z` format options are valid Python options that Py2APK
  does not support yet.

## Non-Goals

- Non-literal dynamic format spec (`format(x, spec_var)` /
  `f"{x:{spec_var}}"`): tracked in
  [dynamic-format-spec](../dynamic-format-spec/goal.md).
- Module-constant format templates (`FMT.format(...)` / `FMT % x`):
  tracked in [const-format-templates](../const-format-templates/goal.md).
- `*args` / `**kwargs` in `str.format`, `"%d %s" % tuple_name`,
  `string.Template`, and `n`/`z` format options.

## Git Pin Points
- goal created: `903184c`
- goal first verification passed: `f74bdd6`
- goal last verification passed: `f74bdd6`
