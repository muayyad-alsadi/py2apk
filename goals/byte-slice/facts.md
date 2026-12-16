# Facts: Slice a byte array

The `urlopen` sample runs `data[:300].decode("utf-8", errors="replace")`
on `bytes` from `read()`. `bytes` already compiles to Java `byte[]`
(`[B`) from `byte-arrays`, and `bytes.decode` is already implemented
in `bytes-text`.

## Current state (verified)

- `_type_of_subscript_slice` (`Py2APK/compiler_j/collections.py:133`)
  explicitly rejects `"[B"` with `"bytes slicing is not supported yet"`.
  Removing that two-line guard lets `"[B"` fall through to the existing
  primitive array check because `"B"` is already in:
  - `_NEWARRAY` (`Py2APK/compiler_j/types.py:156`),
  - `_ARRAY_STORE` (`Py2APK/compiler_j/types.py:158`), and
  - `_ARRAY_LOAD` (`Py2APK/compiler_j/types.py:167`).
- `_subscript_slice_load` (`Py2APK/compiler_j/collections.py:145`)
  calls `_bind_slice_locals` (`Py2APK/compiler_j/base.py:524`) and
  then `_emit_array_slice` (`Py2APK/compiler_j/collections.py:235`).
- `_bind_slice_locals` reads `arraylength`, rejects literal `step == 0`
  at compile time (and dynamic `step == 0` at runtime with
  `IllegalArgumentException`), and normalizes `start` and `stop` with
  `slice_start` (`Py2APK/stdlib/py2apk.py:19`) and
  `slice_stop` (`Py2APK/stdlib/py2apk.py:27`). Those helpers already
  implement Python `slice.indices`: omitted bounds, negative indices,
  out-of-bounds clamping (such as `data[:300]` when `len(data) < 300`),
  and negative steps.
- For step `1` (or omitted step),
  `_emit_array_copy` (`Py2APK/compiler_j/collections.py:251`) returns
  `iconst_0; newarray byte` when `start > stop`, and otherwise calls
  `_emit_copy_of_range` (`Py2APK/compiler_j/collections.py:274`), which
  emits `invokestatic java/util/Arrays/copyOfRange([BII)[B`.
- For step `!= 1` (strided, reversed, or dynamic step),
  `_emit_array_gather` (`Py2APK/compiler_j/collections.py:296`)
  allocates `newarray byte` and runs
  `_emit_array_unit` (`Py2APK/compiler_j/collections.py:318`), which
  loads with `baload`, holds the element in a temp local, and stores
  with `bastore`.
- Latent bug in `_load_opcode` (`Py2APK/compiler_j/base.py:400`) and
  `_store_opcode` (`Py2APK/compiler_j/base.py:412`): both only match
  `{"I", "Z"}` and fall through to `aload` / `astore` for `"B"`. On the
  JVM, `baload` pushes `int` and `bastore` pops `int`, so storing a `"B"`
  temp with `astore` causes a `VerifyError`. Adding `"B"` to both sets
  fixes gather slices for `[B`.
- `tests/_compile_helpers.py` seeds `java/util/Arrays.copyOfRange` for
  `[Z`, `[I`, `[F`, `[D`, `[J`, and `[Ljava/lang/Object;`, but omits
  `([BII)[B`. Real JDK and Android API 9+ `java.util.Arrays` already
  provide `copyOfRange(byte[], int, int)`.
- `test_rejects_unsupported_bytes_operations` (`tests/test_cli_compile_stdlib.py:308`)
  currently asserts that `data[:1]` fails with
  `"bytes slicing is not supported yet"`.
- No changes to `Py2APK/stdlib/py2apk.py` are required.

## Invariants

- Every `bytes` slice expression (`data[:n]`, `data[i:j]`, `data[:]`,
  `data[-n:]`, `data[::k]`, `data[::-1]`) returns a new `[B` copy and
  follows Python `slice.indices` clamping.
- Step `1` (or omitted step) lowers to `Arrays.copyOfRange([BII)[B`
  with an empty-slice guard (`iconst_0; newarray byte` when
  `start > stop`).
- Non-unit and dynamic steps lower to the existing gather loop with
  `newarray byte`, `baload`, `istore`/`iload`, and `bastore`.
- High byte values (`0x80`..`0xff`) keep their raw bit patterns across
  both `copyOfRange` and gather slices; subsequent `data[i]` reads still
  mask to `0..255`.
- Slice assignment (`data[:2] = b"ab"`) stays rejected in
  `_subscript_store` (`Py2APK/compiler_j/collections.py:90`).
- `for` over `bytes` and `for` over a `bytes` slice (`for b in data[:3]:`)
  stay rejected in `_for_statement` (`Py2APK/compiler_j/loops.py:165`).
- Zero step (`data[::0]`), non-`int` slice bounds (`data["a":]`),
  `slice()`, and comma slices stay rejected.
- `data[:n].decode("utf-8", errors="replace")` composes cleanly because
  the slice result type is `"[B"`.
- Prerequisite: `byte-arrays` (already implemented; its verification
  receipt is currently stale, which does not block this goal).
- Downstream consumer: `urlopen` depends on `byte-slice` and
  `bytes-text`.

## Git Pin Points
- goal first verification passed: `cdb3dcd`
- goal last verification passed: `cdb3dcd`
