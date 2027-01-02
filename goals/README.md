# Goals Status & Pragmatic Execution Roadmap

This index tracks all goal packages under `goals/`, their execution mode (Independent ⚡ vs Dependent 🔗), dependencies, and progress status.

## 🤖 Agent Guide: How to Create, Claim & Execute Goals

1. **Create a Goal**: Scaffold a new goal package conforming to standards:
   ```bash
   sila goals create <slug> --title="..." --files="path/to/file.go" [--depends-on="..."] [--independent]
   ```
2. **Claim a Goal**: Lock the goal so no other agent duplicates work:
   ```bash
   sila goals claim <slug> --agent=<name> [--note="evaluating..."]
   ```
3. **Launch & Implement**: Follow `facts.md` and `plan.md` until all tests pass:
   ```bash
   /goal goals/<slug>/goal.md
   ```
4. **Progress Updates**: Report status updates during execution:
   ```bash
   sila goals report <slug> "Running e2e test suite"
   ```
5. **Commit with Goal Reference**: Include the goal path in your commit message:
   ```bash
   git commit -m "feat(scope): implement description (goals/<slug>/goal.md)"
   ```
6. **Auto-Reconciliation**: Run `sila goals` to scan commits, mark 🟢 **Implemented**, and clear the claim lock.

## Summary
- **Total Goals**: 42
- 🟡 **Ready to Execute (Pending)**: 0 (0 independent ⚡, 0 unblocked 🔗)
- 🟢 **Implemented**: 42 (8 verified 📜, 34 stale ⚠️, 0 unverified)
- 🎯 **By Tier**: 2 immediate (Tier 1), 40 roadmap (Tier 2), 0 nice-to-have (Tier 3), 0 wont-fix (Tier 4)
- 📋 **Execution Tasks Progress**: 712/712 completed (100%)

---

## 🟢 Implemented

| Goal Package | Mode | Shape | Verification | Task / Ref | Commit |
| :--- | :---: | :--- | :---: | :--- | :--- |
| [`generator-try-except`](generator-try-except/goal.md) | `⚡ Indep` | 🚢 SHIP | stale ⚠️ | Git Commit | `a982b82` |
| [`async-pool`](async-pool/goal.md) | `⚡ Indep` | 🚢 SHIP | stale ⚠️ | Git Commit | `2cc4301` |
| [`re-alias`](re-alias/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `72bb133` |
| [`ast-passes`](ast-passes/goal.md) | `⚡ Indep` | 🚢 SHIP | stale ⚠️ | Git Commit | `ba98199` |
| [`requests-client`](requests-client/goal.md) | `⚡ Indep` | 🚢 SHIP | stale ⚠️ | Git Commit | `856736e` |
| [`refactor-zero-cycles`](refactor-zero-cycles/goal.md) | `⚡ Indep` | 🚢 SHIP | stale ⚠️ | Git Commit | `409288d` |
| [`math-special-floats`](math-special-floats/goal.md) | `⚡ Indep` | 🚢 SHIP | stale ⚠️ | Git Commit | `b12cdbb` |
| [`print-eval-order`](print-eval-order/goal.md) | `⚡ Indep` | 🚢 SHIP | stale ⚠️ | Git Commit | `b12cdbb` |
| [`try-loop-local-reset`](try-loop-local-reset/goal.md) | `⚡ Indep` | 🚢 SHIP | stale ⚠️ | Git Commit | `8a2b216` |
| [`builtin-next`](builtin-next/goal.md) | `⚡ Indep` | 🚢 SHIP | stale ⚠️ | Git Commit | `b12cdbb` |
| [`list-iadd-inplace`](list-iadd-inplace/goal.md) | `⚡ Indep` | 🚢 SHIP | stale ⚠️ | Git Commit | `8a2b216` |
| [`set-comparisons`](set-comparisons/goal.md) | `⚡ Indep` | 🚢 SHIP | stale ⚠️ | Git Commit | `b12cdbb` |
| [`dict-merge-op`](dict-merge-op/goal.md) | `⚡ Indep` | 🚢 SHIP | stale ⚠️ | Git Commit | `8a2b216` |
| [`chained-list-assign`](chained-list-assign/goal.md) | `⚡ Indep` | 🚢 SHIP | stale ⚠️ | Git Commit | `b12cdbb` |
| [`list-param-alias`](list-param-alias/goal.md) | `⚡ Indep` | 🚢 SHIP | stale ⚠️ | Git Commit | `b12cdbb` |
| [`dynamic-format-spec`](dynamic-format-spec/goal.md) | `⚡ Indep` | 🚢 SHIP | stale ⚠️ | Git Commit | `b12cdbb` |
| [`object-number-equality`](object-number-equality/goal.md) | `⚡ Indep` | 🚢 SHIP | stale ⚠️ | Git Commit | `59cf418` |
| [`collection-pop-and-views`](collection-pop-and-views/goal.md) | `⚡ Indep` | 🚢 SHIP | stale ⚠️ | Git Commit | `6a12046` |
| [`closures`](closures/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `fb9dc00` |
| [`call-forms`](call-forms/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `8a2b216` |
| [`refactor-compiler-hotspots`](refactor-compiler-hotspots/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `9ab7e9a` |
| [`text-formats`](text-formats/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `c164c0c` |
| [`typed-rewrites`](typed-rewrites/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `d15107e` |
| [`writer-scans`](writer-scans/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `ae972e3` |
| [`generator-close`](generator-close/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `8a2b216` |
| [`sequence-ordering`](sequence-ordering/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `6bbadfd` |
| [`async-with`](async-with/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `d13c7a4` |
| [`keyerror-message`](keyerror-message/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `b12cdbb` |
| [`const-format-templates`](const-format-templates/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `8a2b216` |
| [`compiler-gaps`](compiler-gaps/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `370ce6f` |
| [`pass2-syntax-chores`](pass2-syntax-chores/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `92e98b3` |
| [`bytes-percent-format`](bytes-percent-format/goal.md) | `🔗 Dep` | 🚢 SHIP | reviewed 📜 (L1) | Git Commit | `2ee89a1` |
| [`aiohttp-client`](aiohttp-client/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `737a96c` |
| [`class-annotation-chores`](class-annotation-chores/goal.md) | `🔗 Dep` | 🚢 SHIP | reviewed 📜 (L1) | Git Commit | `2ee89a1` |
| [`slice-objects`](slice-objects/goal.md) | `🔗 Dep` | 🚢 SHIP | reviewed 📜 (L1) | Git Commit | `2ee89a1` |
| [`optional-slice-bounds`](optional-slice-bounds/goal.md) | `🔗 Dep` | 🚢 SHIP | reviewed 📜 (L1) | Git Commit | `2ee89a1` |
| [`cross-module-globals`](cross-module-globals/goal.md) | `🔗 Dep` | 🚢 SHIP | reviewed 📜 (L1) | Git Commit | `2ee89a1` |
| [`callable-signatures`](callable-signatures/goal.md) | `🔗 Dep` | 🚢 SHIP | reviewed 📜 (L1) | Git Commit | `2ee89a1` |
| [`runtime-format-templates`](runtime-format-templates/goal.md) | `🔗 Dep` | 🚢 SHIP | reviewed 📜 (L1) | Git Commit | `2ee89a1` |
| [`dict-operator-protocol`](dict-operator-protocol/goal.md) | `🔗 Dep` | 🚢 SHIP | reviewed 📜 (L1) | Git Commit | `2ee89a1` |
| [`async-suspend`](async-suspend/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `0ac31a1` |
| [`async-nio`](async-nio/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `c40e7b1` |
