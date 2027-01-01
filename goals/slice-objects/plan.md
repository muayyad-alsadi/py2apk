# Plan: Support first-class runtime slice objects and tuple subscripts

Read [facts.md](facts.md) first.

## Phase 1 — Baseline and tests

- [ ] Claim the goal lock, run `sila prime` and `sila recall`, and take
      a `PYTHONHASHSEED=0 just jasmin-snapshot`.
- [ ] Add `tests/idioms/slice_objects.py` covering `s = slice(...)`,
      `xs[s]`, `xs[s] = rhs`, `del xs[s]`, `s.start`/`stop`/`step`,
      `s.indices(n)`, `s1 == s2`, and `a[1, 2]` on dicts/custom
      `__getitem__`.

## Phase 2 — Implementation

- [ ] Add `Slice` runtime class in `Py2APK/stdlib/py2apk.py` and
      register `slice` type in `Py2APK/compiler_j/types.py` and
      `infer.py`.
- [ ] Dispatch runtime `Slice` subscripts (load, store, delete) and
      tuple subscripts (`a[1, 2]`) in `Py2APK/compiler_j/collections.py`
      and `expr.py`. Run `touch Py2APK/stdlib`.

## Phase 3 — Verification and closure

- [ ] Run `just jasmin-diff`, update `docs/covered.md` and
      `docs/not-covered.md`, run `just check`, `just lint`, targeted
      `just test` (`test_cli_compile_collections.py`,
      `test_pythonic_types.py`), and close via Sila.
