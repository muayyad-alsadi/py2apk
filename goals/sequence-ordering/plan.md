# Plan: Support lexicographical ordering `<`, `<=`, `>`, `>=` on `list`, `tuple`, and `bytes`

Read [facts.md](facts.md) first.

## Phase 1 — Baseline and tests first

- [ ] Claim the goal lock, run `sila prime` and `sila recall` for sequence
      comparison, and run `ripwire . --impact=_check_compare_link --format=lines --limit=20`
      and `--impact=_ordered_jump`.
- [ ] Run `just jasmin-snapshot` before adding the failing idiom.
- [ ] Add `tests/idioms/sequence_ordering.py` covering `<`, `<=`, `>`, `>=`
      on `list`, `tuple`, and `bytes` (equal, prefix, differing element,
      empty, unsigned bytes `b"\x80" > b"\x7f"`, and chains), plus rejection
      tests in `tests/test_cli_compile_compare.py` (`[1] < (1,)`).

## Phase 2 — Implement sequence ordering

- [ ] Add lexicographical comparison helpers in `Py2APK/stdlib/py2apk.py`
      (then `touch Py2APK/stdlib`) and wire `list`, `tuple`, and `bytes` in
      `Py2APK/compiler_j/compare.py`.

## Phase 3 — Verification and closure

- [ ] Run `just jasmin-diff`, delete `.py2apk/jasmin-baseline.json`, update
      `docs/covered.md` and `docs/not-covered.md`, and run
      `ripwire . --doc-drift --legend=dict` (zero new drift).
- [ ] Run `just check`, `just lint`,
      `just test tests/test_pythonic_types.py tests/test_cli_compile_compare.py`,
      and `ripwire . --quality-delta --format=lines`.
- [ ] Run `sila clean --repo --dry-run`, record `sila case`, run
      `sila facts verify`, write `evidence.md` with `## Memory Writes`
      (`sila/memory-writes/v1`) and standalone `Verdict: PASS`, run
      `sila handoff`, `sila gate`, commit under `feat:`, certify, and
      reconcile `sila goals`.
