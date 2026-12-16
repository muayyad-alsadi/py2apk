# Plan: Slice a byte array

Design is fixed in [`facts.md`](facts.md). Depends on `byte-arrays`.

## Phase 1 — Enable `[B` in the array-slice pipeline

- [x] Run `sila prime` and `sila recall "bytes slice"` (record outputs
      for `evidence.md`). Claim the goal lock before editing code.
- [x] In `Py2APK/compiler_j/collections.py`, remove the `[B` rejection
      guard from `_type_of_subscript_slice` so `bytes` slices use the
      existing primitive array slice path (`_emit_array_copy` for step
      `1` and `_emit_array_gather` for other steps).
- [x] In `Py2APK/compiler_j/base.py`, add `"B"` to `_load_opcode` and
      `_store_opcode` (`{"I", "Z", "B"}`) so `_emit_array_unit` uses
      `istore`/`iload` instead of `astore`/`aload` for byte temps.
- [x] In `tests/_compile_helpers.py`, add
      `("java/util/Arrays", "copyOfRange", "[BII", "[B", 1, "invokestatic")`
      to `_alias_catalog`.

## Phase 2 — Tests and JVM verification

- [x] In `tests/test_cli_compile_stdlib.py`, update
      `test_rejects_unsupported_bytes_operations` to remove the old
      `data[:1]` rejection case and add table-driven rejection cases
      for `bytes` slice misuse: slice assignment (`data[:1] = b"a"`),
      literal zero step (`data[::0]`), non-`int` bound (`data["a":]`),
      and `for b in data[:1]: pass`.
- [x] Add table-driven compilation tests in `BytesLoweringTests`
      covering:
      - prefix (`data[:3]`), range (`data[1:3]`), full copy (`data[:]`),
        and negative bounds (`data[-2:]`) -> `py2apk/slice_start`,
        `py2apk/slice_stop`, `Arrays/copyOfRange([BII)[B`, and
        `newarray byte` empty guard;
      - strided (`data[::2]`) and reversed (`data[::-1]`) slices ->
        `newarray byte`, `baload`, `istore`/`iload` (never `astore`/`aload`
        on byte temp), and `bastore`;
      - chained `data[:300].decode("utf-8", errors="replace")` (the
        `urlopen` pattern).
- [x] Add a JVM round-trip test (skipped when Jasmin or JDK is absent)
      that assembles the compiled `.j` and `py2apk.j` and runs with
      `java -Xverify:all` to verify runtime values for:
      - `data[:300]` on a short 4-byte array (clamping without OOB),
      - `data[1:3]`, `data[:]`, `data[-2:]`,
      - empty slices (`data[5:2]`, `b""[:3]`),
      - strided (`data[::2]`) and reversed (`data[::-1]`) slices,
      - high bytes (`b"\x80\xff\x01\xfe"`) preserved unsigned on read,
      - dynamic zero step throwing `IllegalArgumentException`,
      - `data[:300].decode("utf-8", errors="replace")`.

## Phase 3 — Docs, checks, and Sila closeout

- [x] Update `docs/covered.md` to document `bytes` slicing (prefix,
      range, full copy, negative bounds, and step, matching array
      slices) and `docs/not-covered.md` to remove `slicing (b[:1])`
      from the rejected `bytes` list while keeping slice assignment and
      `for` over `bytes` slices listed as rejected.
- [x] Run `ripwire . --doc-drift --legend=compact` and fix any drift
      introduced by this goal.
- [x] Run targeted tests (`python3 -m unittest tests.test_cli_compile_stdlib tests.test_cli_compile_collections -v`),
      then `just check`, `just lint`, and the full test suite
      (`python3 -m unittest discover -s tests -v`).
- [x] Record a `sila case` (or `sila memo`) grounded to
      `Py2APK/compiler_j/collections.py` and `Py2APK/compiler_j/base.py`,
      run `sila facts verify` and `sila gate`.
- [x] Mark all tasks `- [x]` in `goals/byte-slice/plan.md`, write
      `goals/byte-slice/evidence.md` with a standalone `Verdict: PASS`
      line and `## Memory Writes` (`sila/memory-writes/v1`), commit with
      `[goal: byte-slice]`, certify with
      `sila goals certify byte-slice --evidence=goals/byte-slice/evidence.md`,
      run `sila goals` to reconcile `goals/README.md`, verify
      `sila goals --json`, and run `sila handoff`.
