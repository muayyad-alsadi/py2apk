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
- 🟡 **Ready to Execute (Pending)**: 2 (0 independent ⚡, 2 unblocked 🔗)
- ⛔ **Blocked on Prerequisites**: 7
- 🟢 **Implemented**: 33 (0 verified 📜, 33 stale ⚠️, 0 unverified)
- 🎯 **By Tier**: 2 immediate (Tier 1), 40 roadmap (Tier 2), 0 nice-to-have (Tier 3), 0 wont-fix (Tier 4)
- 📋 **Execution Tasks Progress**: 651/712 completed (91%)

---

## 🟡 Ready to Execute (Pending Goals)

| Goal Package | Tier | Mode & Sequence | Dependencies | Focus & Description | Launch Command |
| :--- | :---: | :---: | :--- | :--- | :--- |
| [`pass2-syntax-chores`](pass2-syntax-chores/goal.md) | `🗺️ Roadmap` | `🚢 SHIP 🔗 Ready (#49)` | Deps met: ast-passes, closures, text-formats | Close small syntax, global, lambda, slice, and format chores — Close seven small Python-to-Jasmin gaps (plus four directly related bugs in the ... | `/goal goals/pass2-syntax-chores/goal.md` |
| [`bytes-percent-format`](bytes-percent-format/goal.md) | `🗺️ Roadmap` | `🚢 SHIP 🔗 Ready (#51)` | Deps met: text-formats | Support bytes percent formatting including %b — Support `bytes % values` templates (including `b"%b"`, `b"%s"`, `b"%d"`, `b"%x"`... | `/goal goals/bytes-percent-format/goal.md` |
| [`class-annotation-chores`](class-annotation-chores/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#50)` | Prereqs: pass2-syntax-chores | Close trivial dataclass, property deleter, Queue[T], gzip, and doc chores — Close four small class, annotation, and stdlib gaps plus clean up stale entries ... | `/goal goals/class-annotation-chores/goal.md` |
| [`slice-objects`](slice-objects/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#52)` | Prereqs: pass2-syntax-chores | Support first-class runtime slice objects and tuple subscripts — Support storing `slice(...)` objects in variables (`s = slice(1, 5, 2); xs[s]`, ... | `/goal goals/slice-objects/goal.md` |
| [`optional-slice-bounds`](optional-slice-bounds/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#53)` | Prereqs: pass2-syntax-chores | Fix runtime None slice bounds (a[:n] where n is int | None) — Fix the runtime crash when a slice bound expression has type `int | None` (boxed... | `/goal goals/optional-slice-bounds/goal.md` |
| [`cross-module-globals`](cross-module-globals/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#54)` | Prereqs: pass2-syntax-chores | Support cross-module mutable globals — Support importing and mutating a module-level global variable across modules (`f... | `/goal goals/cross-module-globals/goal.md` |
| [`callable-signatures`](callable-signatures/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#55)` | Prereqs: pass2-syntax-chores | Support lambda *args/**kwargs, keyword calls, and multi-arity Callable values — Extend first-class function values (`py2apk$fn$`) to support `lambda *args, **kw... | `/goal goals/callable-signatures/goal.md` |
| [`runtime-format-templates`](runtime-format-templates/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#56)` | Prereqs: pass2-syntax-chores | Support runtime format templates, *args/**kwargs in str.format, and dynamic tuple % args — Support non-literal runtime format templates (`local_tmpl.format(...)`, `local_t... | `/goal goals/runtime-format-templates/goal.md` |
| [`dict-operator-protocol`](dict-operator-protocol/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#57)` | Prereqs: pass2-syntax-chores | Support unannotated empty dict merge and custom __or__/__ior__ operators — Support unannotated empty dict merge (`a = {}; a |= {...}`) via alias-safe type ... | `/goal goals/dict-operator-protocol/goal.md` |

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
| [`aiohttp-client`](aiohttp-client/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `737a96c` |
| [`async-suspend`](async-suspend/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `0ac31a1` |
| [`async-nio`](async-nio/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `c40e7b1` |
