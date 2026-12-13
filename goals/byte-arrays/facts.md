# Facts: Lower bytes to byte[]

`bytes` is a Java `byte[]` (`[B`). It is not a missing runtime.

## Current state (verified)

- `_constant` (`Py2APK/compiler_j/base.py:253`) accepts `None`, `bool`,
  `int`, `float`, and `str`. Any other constant, including `b"hi"`,
  raises `unsupported constant`.
- `_type_of_constant` (`Py2APK/compiler_j/calls.py:875`) and
  `_preview_type` (`Py2APK/compiler_j/collections.py:850`) mirror
  `_constant` and return `None` for `bytes`. Both must return `"[B"` so
  `len(b"hi")`, `b"hi"[0]`, `if b"hi":`, and `list[bytes]` type-check.
- `_BUILTIN_TYPES` (`Py2APK/compiler_j/types.py:42`) maps `int`, `bool`,
  `float`, `double`, `str`, and `None`. There is no `bytes` entry.
  `_type_from_expr` (`Py2APK/compiler_j/indexer.py:281`) reads
  `_BUILTIN_TYPES` directly, so adding `"bytes": "[B"` covers
  annotations automatically.
- `_NEWARRAY` (`Py2APK/compiler_j/types.py:69`) has `Z`, `I`, `F`, `D`,
  and `J`, but no `B`. `_ARRAY_LOAD` and `_ARRAY_STORE` already use
  `baload` and `bastore` for `Z`.
- `_type_of_subscript` (`Py2APK/compiler_j/collections.py:115`) returns
  `self._sequence_element(sequence)` (which would return `"B"`, not `"I"`,
  for `"[B"` unless special-cased like `_STRING`).
- `_subscript_store` (`Py2APK/compiler_j/collections.py:85`) allows
  stores on any `[` array once its element is in `_ARRAY_STORE`. It needs
  an explicit guard rejecting `sequence == "[B"`.
- `_type_of_subscript_slice` (`Py2APK/compiler_j/collections.py:126`)
  accepts any `[` array whose element is in `_NEWARRAY`. Adding `"B"` to
  `_NEWARRAY` would silently enable `[B` slicing unless guarded; keep
  `[B` slicing rejected here so `goals/byte-slice` owns it cleanly.
- `_len_accepted` (`Py2APK/compiler_j/compare.py:240`) and `_emit_len` (`Py2APK/compiler_j/compare.py:251`)
  already handle any descriptor starting with `"["` via `arraylength`
  (and `_supports_truth` delegates to `_len_accepted`), so `len(data)`
  and `if data:` work once `"[B"` types properly.
- `_reference_equality` (`Py2APK/compiler_j/compare.py:475`) emits
  `Object.equals`, which compares reference identity on Java `byte[]`
  (`b"hi" == b"hi"` would return `False` at runtime).
- `_emit_element` (`Py2APK/compiler_j/base.py:499`) and `_for_index`
  (`Py2APK/compiler_j/loops.py:278`) emit unmasked `baload` and bind the
  loop target as `"B"` instead of `"I"`.
- `docs/not-covered.md` states that a tuple value and `bytes` are
  rejected.

## Invariants

- The descriptor for `bytes` is `[B`. Do not box elements in an
  `ArrayList`.
- Emit `255` via `self._emit_int(255)` (`sipush 255`), never `iconst_255`
  (which is not a valid JVM opcode).
- `baload` sign-extends (`-128..127`). Every Python byte read as `int`
  MUST emit `baload`, `sipush 255`, `iand` and type as `"I"` (`0..255`).
- `b"..."` literals (including empty `b""` and high-bit bytes like
  `b"\x80\xff"`) allocate with `self._emit_int(len(value))` +
  `newarray byte`, then `dup`, `self._emit_int(idx)`,
  `self._emit_int(byte)`, `bastore` per byte (`bastore` takes low 8 bits).
- `bytes` is immutable at the Python level. Reject `[B` in
  `_subscript_store`, `[B` slicing in `_type_of_subscript_slice`
  (deferred to `goals/byte-slice`), `for` over `[B`, `==`/`!=` on `[B`
  (avoids silent `Object.equals` identity bug), `+` on `[B`, and
  `bytearray`.
- Downstream dependents: `socket`, `byte-slice`, `bytes-text`,
  `gzip-decompress`, and `urlopen`.

## Git Pin Points
- goal claimed: `47cae42`
