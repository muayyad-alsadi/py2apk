# Facts: Support `__lt__` and `@dataclass(order=True)` with `<`, `sorted`, `min`, and `max`

## Measured

2026-12-25, commit `7931c01`:
- A class with `def __lt__(self, o: "A") -> bool`, and `A(1) < A(2)`:
  `an order needs two numbers, two str, or two sets`. CPython prints `True`.
- `@dataclass(order=True)` and `A(1) < A(2)`: the same error.

## Constraints

- `a < b` calls `a.__lt__(b)`. When `a` has no such method, or it returns
  `NotImplemented`, it calls `b.__gt__(a)`. The same rule goes for `<=` with
  `__ge__`. With no method, it is a compile error for known types, and a
  `TypeError` for `object`.
- A dataclass with `order=True` compares its fields as a tuple, and only with
  the same class.
- `sorted` uses only `__lt__`, as CPython does, and stays stable.
- `order` in `Py2APK/stdlib/py2apk.py` must find the method on an `object`,
  so these objects also work inside a list or a tuple. Use one interface that
  the compiler adds to the class, not reflection.
- `functools.total_ordering`: add it if it is a decorator that the compiler
  can write as methods.
- Run `touch Py2APK/stdlib` after each edit there, and confirm that the
  stdlib compiled. Until `compiler-rebuild-stamp` is done, a failed build can
  leave the old code in use with no message.
- A Java method that is new to `Py2APK/stdlib/py2apk.py` needs a row in
  `Py2APK/stdlib_cache.py`.
- No new dependency.

## Git Pin Points
- goal created: `7931c01`
