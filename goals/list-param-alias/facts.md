# Facts: Preserve aliasing when passing lists to mutating `list[T]` parameters

## Measured

2026-12-24, commit `ef2b8d4` (40 JVM vs CPython probes during multi-model
critique):
- `xs[0] = 9`, `xs[0] += 1`, methods, kwargs, `*xs`, overrides, `Callable`,
  `list[str]`, closures, `async`, generators, `ys = xs`, 2-hop calls, and
  `m(xs, xs)` all fail to reflect mutations back to a caller `ArrayList`.
- `xs += [9]`, `xs *= 2`, `ys = xs; ys.append(2)`, `self.v = v` followed by
  append, and returning a parameter all produce silent wrong output.
- `append`, `sort`, `reverse`, `del`, and slice store on a `list[T]` parameter
  fail at compile time.
- `a is b` for `m(xs, xs)` prints `False` instead of `True`.

## Current State

- Signatures are built in two places: `_build_callable_signature`
  (`Py2APK/compiler_j/module.py:212`) and `_index_callable_params`
  (`Py2APK/compiler_j/indexer.py:225`). Both must read one shared parameter
  classification or cross-module calls throw `NoSuchMethodError`.
- `_fit_list` (`Py2APK/compiler_j/base.py:692`) converts `[T` -> `ArrayList`
  by copying, while `_compatible` (`Py2APK/compiler_j/base.py:491`) currently
  rejects `[T` -> `arraylist:T`.
- `_classify_lists` (`Py2APK/compiler_j/collections.py:960`),
  `_accepts_list_array` (`Py2APK/compiler_j/collections.py:1047`), and
  `_signature_for_call` (`Py2APK/compiler_j/calls.py:1782`) only check
  `obj.method(...)` positional calls, missing plain calls, constructors,
  keywords, `*args`, and fields (reverse aliasing risk on `xs = [0]; m(xs)`).
- `_normalize_param_type` (`Py2APK/compiler_j/passes/closures.py:29`) strips
  `$grown[T]` back to `list[T]`.
- `_function_interface` (`Py2APK/cli_compile.py:293`) hashes only parameter
  annotations and return type, not body-derived parameter kinds, so adding
  `xs.append(1)` to a callee body leaves callers stale.
- `Py2APK/stdlib/bisect.py` (`insort_left`) mutates its list parameter and
  must keep its `hi` contract.

## Resolved ABI Decision

- **Forbid copy-back:** copy-back cannot handle `m(xs, xs)`, list growth,
  stored/returned/captured/yielded lists, `is` identity, exceptions, or async.
- **Whole-program Pass-1 `$grown[T]` promotion:** promote a `list[T]`
  parameter to typed `ArrayList` (`$grown[T]`) in a fixed-point pass over
  project + stdlib whenever the callee mutates, aliases, stores, returns,
  captures, yields, compares with `is`, or passes it to a promoted parameter
  (always promote generator and `async` `list[T]` parameters; sync across
  Python subclass override families and `list[T]` returns).
- **Keep `[T` unchanged** for read-only parameters, `def main(args: list[str])`,
  and methods overriding Java/Android superclass/interface methods.
- **`Callable[[list[T]], R]`:** standardize on `ArrayList` with an adapter
  for `[T`-taking functions.
- **Java arrays:** allow temporary Java arrays (e.g. `"a,b".split(",")`) via
  `_compatible`; reject named real Java arrays (`args`, named Java array
  locals) passed to a mutating parameter with a clear compile error.

## Constraints

- Both caller-mutated `ArrayList` and un-grown caller literals (`xs = [0]; m(xs)`)
  preserve aliasing across single-module, cross-module, transitive, method,
  override, closure, generator, async, and `Callable` calls.
- Incremental builds recompile callers when a callee's body changes its
  computed parameter kinds.
- Run `touch Py2APK/stdlib` if `Py2APK/stdlib/bisect.py` changes.
- No new dependency.

## Known Limits (Document in `docs/not-covered.md`)

- Growing an inner list (`groups["a"].append(1)`): inner lists are stored as
  arrays (pre-documented in `list-iadd-inplace`).

## Git Pin Points
- goal created: `ae972e3`
- goal first verification passed: `b12cdbb`
- goal last verification passed: `b12cdbb`
