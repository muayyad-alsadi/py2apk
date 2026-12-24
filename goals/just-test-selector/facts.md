# Facts: Make `just test` select the related tests, and repair 3 tests that fail on `main`

## Measured

2026-12-25, commit `7931c01`, ripwire 0.7.3-dev:
- The recipe `test` in `justfile` runs `ripwire . --affected --legend=compact`
  with `check=False`. That command exits with 1. The help says that
  `--affected` needs a value: `--affected=F1,F2|SYM`. So the recipe finds
  only test files that changed themselves.
- `PYTHONPATH=tests python3 -m unittest test_cli_compile_arithmetic`: 2 of 7
  fail, `test_float_mod_uses_floor_product` and
  `test_lowers_float_floor_div`. They look for `Math.floor` and `fdiv`. The
  compiler now calls `py2apk.double_floordiv` and a mod helper.
- `test_number_widening`: 1 of 7 fails, `test_widened_values_on_the_jvm`. It
  expects `1.0E-7` and `3.0E9`. The JVM now prints `1e-07` and
  `3000000000.0`, as CPython does. `math-special-floats` made both changes.

## Constraints

- When ripwire gives an error, the recipe fails and shows the message. It
  must not pass with no test.
- When a compiler or stdlib file changed and no test was selected, the
  recipe fails too.
- Compare the 3 tests with CPython before you change what they expect. If the
  compiler is wrong, repair the compiler.
- No new dependency.

## Git Pin Points
- goal created: `7931c01`
