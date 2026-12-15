# Facts: Lower print calls

The `urlopen` sample prints a header value and the decoded body. Both
are `str`. `print` is listed in `docs/not-covered.md` and is not a Java
method of the same shape.

Lowering `print` directly to `java/io/PrintStream` overloads on
`java/lang/System/out` also covers `print()`, scalar/object arguments,
and space-separated multi-argument calls with minimal code in
`Py2APK/compiler_j/calls.py`.

## Invariants

- **Jasmin instructions**:
  - Load stdout with `getstatic java/lang/System/out Ljava/io/PrintStream;`.
  - `print()` (0 arguments) emits `invokevirtual java/io/PrintStream/println()V`.
  - `print(x)` (1 argument) emits `invokevirtual java/io/PrintStream/println(<desc>)V`.
  - `print(a, b, ...)` (2+ arguments) prints each argument in left-to-right
    order with `invokevirtual java/io/PrintStream/print(<desc>)V` (and
    `println(<desc>)V` for the last argument), emitting
    `getstatic java/lang/System/out Ljava/io/PrintStream;`, `ldc " "`,
    and `invokevirtual java/io/PrintStream/print(Ljava/lang/String;)V`
    between adjacent arguments.
- **Supported argument descriptors**:
  - Primitives: `I` (`int`), `J` (`long`), `F` (`float`), `D` (`double`),
    and `Z` (`bool`).
  - Strings: `Ljava/lang/String;` (`str`).
  - Object references (`L...;`) and `None` (`"null"` from
    `_CallsMixin._type_of_constant`): lowered via `Ljava/lang/Object;`.
  - Java `PrintStream` prints `true`/`false` for `bool` and `null` for
    `None`, which matches `str()` and f-strings in this compiler.
- **Rejected forms**:
  - Any keyword argument (`sep`, `end`, `file`, `flush`): rejected with
    `keyword arguments are unsupported` in both `_CallsMixin._builtin_call_body`
    and `_CallsMixin._builtin_result_body`.
  - Array descriptors (`[...`, including `bytes` `[B` and `list[str]`
    `[Ljava/lang/String;`): rejected with `unsupported builtin print` so
    Java identity hashes like `[B@...` are not printed.
  - Void expressions (`V`, such as `print(print("a"))`): rejected with
    `unsupported builtin print`.
  - Starred arguments (`print(*items)`): stay rejected by argument typing.
- **Type-check and void-return symmetry**:
  - Both `_CallsMixin._builtin_call_body` and `_CallsMixin._builtin_result_body`
    validate `print` identically and return `"V"`.
  - `_LoopsMixin._expr_statement` skips `pop` when a call returns `"V"`.
  - `_LambdasMixin._finish_lambda_result` accepts a `"V"` body for void
    SAM targets such as `lambda: print("ok")`.
  - Assigning a `"V"` result (`x = print("a")`) is not supported by
    `print-call`; `_ModuleMixin._store` is outside `calls.py` and stays
    untouched to keep this goal disjoint from `function-import`.
- **Stack and toolchain invariants**:
  - Peak operand stack usage per `print` step is at most 3 slots
    (`PrintStream` plus a 2-slot `D` or `J`), independent of argument
    count and well within `.limit stack 32`.
  - No `jars.db` lookup is needed: `java.lang.System.out` and these
    `java.io.PrintStream` overloads exist since Java 1.0 / Android API 1.
  - No file under `Py2APK/stdlib/` changes, so `touch Py2APK/stdlib` is
    not needed.
- **Cross-goal dependencies**:
  - Required by `urlopen`.
  - Disjoint from `byte-slice`, `bytes-text` (already implemented),
    `gzip-decompress`, and `function-import`.

## Git Pin Points
- goal first verification passed: `cdb3dcd`
- goal last verification passed: `cdb3dcd`
