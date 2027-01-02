# Plan: Close trivial dataclass, property deleter, Queue[T], gzip, and doc chores

Read [facts.md](facts.md) first.

## Phase 1 — Baseline and tests first

- [x] Claim the goal lock. Run `sila prime` and `sila recall` for
      dataclass options, property setters, `asyncio.Queue`, and `gzip`;
      record queries and match counts.
- [x] Run `PYTHONHASHSEED=0 just jasmin-snapshot` before the first edit.
- [x] Add `tests/idioms/class_annotation_chores.py` covering
      `@dataclass(eq=False, repr=False, init=False)`, `@<name>.deleter`
      with `del obj.prop`, `asyncio.Queue[int]`, and
      `gzip.compress(data, compresslevel=..., mtime=...)`.
- [x] Add rejection tests: `@dataclass(order=True, eq=False)`,
      non-boolean dataclass flags, deleter with wrong signature or
      `del obj.plain_field`, `asyncio.Queue[int, str]`, and
      `gzip.compress(b"x", compresslevel=10)` raising `ValueError`.

## Phase 2 — Implementation

- [x] Item 1: Extend `_is_dataclass_def` in `Py2APK/compiler_j/types.py`,
      Pass 1 in `Py2APK/compiler_j/infer.py`, `indexer.py`, and
      `_emit_dataclass` in `Py2APK/compiler_j/module.py` for boolean
      `eq`, `init`, and `repr` options.
- [x] Item 2: Add `"deleter"` to `method_kind` in
      `Py2APK/compiler_j/ast_util.py`, track `deleters` in `indexer.py`
      and `module.py` (`$del$<name>`), add `_property_deleter` in
      `Py2APK/compiler_j/places.py`, and dispatch `del obj.prop` in
      `_delete_statement` (`Py2APK/compiler_j/containers.py`).
- [x] Item 3: Accept `asyncio.Queue[T]` in `_named_subscript_annotation`
      (`Py2APK/compiler_j/base.py`), `_named_subscript_type`
      (`Py2APK/compiler_j/indexer.py`), and `Py2APK/compiler_j/infer.py`.
- [x] Item 4: Implement `compresslevel: int = 9` and `mtime: int = 0` in
      `Py2APK/stdlib/gzip.py`, run `touch Py2APK/stdlib`, and expand
      `tests/test_gzip_decompress.py`.
- [x] Item 5: Clean up the six stale already-shipped entries in
      `ROADMAP.md` and `docs/not-covered.md`, and document the four new
      features in `docs/covered.md` and `docs/not-covered.md`.

## Phase 3 — Verification and closure

- [x] Run `PYTHONHASHSEED=0 just jasmin-diff`, verify only expected diffs,
      and delete `.py2apk/jasmin-baseline.json`.
- [x] Run `ripwire . --doc-drift --legend=dict` and confirm zero new
      drift across `ROADMAP.md`, `docs/covered.md`, and
      `docs/not-covered.md`.
- [x] Run `just check`, `just lint`, targeted `just test` on
      `tests/test_gzip_decompress.py`, `tests/test_async_await.py`,
      `tests/test_cli_compile_class.py`, `tests/test_python_idioms.py`,
      and `ripwire . --quality-delta --format=lines`.
- [x] Run `sila clean --repo --dry-run`, record a `sila lesson` or
      `sila case`, run `sila facts verify`, write `evidence.md` with
      `## Memory Writes` and standalone `Verdict: PASS`, run
      `sila handoff`, `sila gate`, commit under `feat:`, certify, and
      reconcile `sila goals`.
