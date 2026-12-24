# Plan: Compile again when the compiler changes, and after a failed stdlib build

Read [facts.md](facts.md) first.

## Phase 1 — Baseline and tests first

- [ ] Claim the goal lock. Run `sila prime` and `sila recall` for this
      problem, and record each query and match count.
- [ ] Run `PYTHONHASHSEED=0 just jasmin-snapshot` before the first edit.
- [ ] Add failing tests with a temporary cache and a temporary project:
      - Compile, change the stamp, compile again: all sources are rebuilt.
      - Compile two times with no change: nothing is rebuilt.
      - A stdlib with a compile error fails on the first call and on the
        second call. After the repair, the cache is good.
      - A cache with no stamp, from an older Py2APK, is rebuilt.

## Phase 2 — Implementation

- [ ] Add one shared `compiler_stamp()`, and use it in `_modified_sources`
      and in `_stale`.
- [ ] Build the stdlib cache in a temporary directory, write the stamp, and
      rename the directory. A build that fails leaves the stamp unwritten.
- [ ] Update the text on `touch Py2APK/stdlib` in `AGENTS.md` and
      `docs/agents/python.md`, if it is no longer exact.

## Phase 3 — Verification and closure

- [ ] Run `PYTHONHASHSEED=0 just jasmin-diff`, and check that only the new
      forms change. Delete `.py2apk/jasmin-baseline.json`. Update
      `docs/covered.md` and `docs/not-covered.md`, and run
      `ripwire . --doc-drift --legend=dict` (zero new drift).
- [ ] Run `just check`, `just lint`,
      `just test tests/test_pythonic_types.py tests/test_async_runtime.py tests/test_cli_compile_command.py`,
      and `ripwire . --quality-delta --format=lines`.
- [ ] Run `sila clean --repo --dry-run`, record a `sila lesson` or
      `sila case`, run `sila facts verify`, write `evidence.md` with
      `## Memory Writes` (`sila/memory-writes/v1`) and standalone
      `Verdict: PASS`, run `sila handoff`, `sila gate`, commit under
      `fix:`, certify, and reconcile `sila goals`.
