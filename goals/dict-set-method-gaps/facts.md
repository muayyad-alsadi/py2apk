# Facts: Add the missing forms of dict and set methods, `frozenset`, `None` items, and the text of views

## Measured

2026-12-25, commit `7931c01`:

| Program | Compiler |
|---|---|
| `d.update(b=2)` | `unknown method signature java/util/LinkedHashMap.update` |
| `d.update([("k", 1)])` | `value has type [[Ljava/lang/Object;` |
| `dict.fromkeys(["a", "b"], 0)` | `unknown local 'dict'` |
| `{1}.union({2}, {3})` | `unsupported expression Call` |
| `frozenset([1, 2])` | `unsupported builtin frozenset` |
| `{None}`, `{None: 1}` | `a dict key and value need value types` |
| `{}.get("a")`, `{}.pop("a", 3)` | `an empty dict has no key or value type` |

`print(d.keys(), d.values(), d.items())` prints `{'x'} [1] {x=1}`. CPython
prints `dict_keys(['x']) dict_values([1]) dict_items([('x', 1)])`.

`d.setdefault(k)` with no default is reported by a reviewer, and not tested
again.

## Constraints

- A form that can be written as a form that compiles SHOULD be a processor in
  `Py2APK/compiler_j/passes`: `d.update(b=2)`, `s.union(a, b)`, and
  `dict.fromkeys`.
- `frozenset` has no `add`, and `frozenset([1]) == {1}` is `True`. It can be a
  key of a dict and an item of a set.
- The result of `{None}` is `set[object]`. `None` with other items gives
  `set[T | None]` if the compiler has this type for items.
- The text of a view needs its static type. For an `object` that holds a
  view, write a limit in `docs/not-covered.md`, or give the view its own
  class.
- Run `touch Py2APK/stdlib` after each edit there, and confirm that the
  stdlib compiled. Until `compiler-rebuild-stamp` is done, a failed build can
  leave the old code in use with no message.
- A Java method that is new to `Py2APK/stdlib/py2apk.py` needs a row in
  `Py2APK/stdlib_cache.py`.
- No new dependency.

## Git Pin Points
- goal created: `7931c01`
