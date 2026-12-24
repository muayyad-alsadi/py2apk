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
- **Total Goals**: 32
- 🟡 **Ready to Execute (Pending)**: 4 (4 independent ⚡, 0 unblocked 🔗)
- ⛔ **Blocked on Prerequisites**: 5
- 🟢 **Implemented**: 23 (8 verified 📜, 15 stale ⚠️, 0 unverified)
- 🎯 **By Tier**: 3 immediate (Tier 1), 28 roadmap (Tier 2), 1 nice-to-have (Tier 3), 0 wont-fix (Tier 4)
- 📋 **Execution Tasks Progress**: 429/574 completed (74%)

---

## 🟡 Ready to Execute (Pending Goals)

| Goal Package | Tier | Mode & Sequence | Dependencies | Focus & Description | Launch Command |
| :--- | :---: | :---: | :--- | :--- | :--- |
| [`compiler-rebuild-stamp`](compiler-rebuild-stamp/goal.md) | `🎯 Immediate` | `🚢 SHIP ⚡ Independent (#20)` | - | Compile again when the compiler changes, and after a failed stdlib build — Now a new Py2APK keeps the old `.j` files of a project and of the stdlib cache. ... | `/goal goals/compiler-rebuild-stamp/goal.md` |
| [`sequence-ordering`](sequence-ordering/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#45)` | - | Support lexicographical ordering <, <=, >, >= on list, tuple, and bytes — Implement item-by-item lexicographical comparisons (<, <=, >, >=) on lists, tupl... | `/goal goals/sequence-ordering/goal.md` |
| [`object-number-equality`](object-number-equality/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#46)` | - | Fix boxed numeric equality (1 == 1.0), >2^53 int order, and wide int pow — Fix silent wrong answers on boxed numeric equality (1 == 1.0 and {1} == {1.0}), ... | `/goal goals/object-number-equality/goal.md` |
| [`collection-pop-and-views`](collection-pop-and-views/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#47)` | - | Support dict.popitem(), set.pop(), and dict.keys() set operations — Implement missing dict.popitem(), set.pop(), and dict.keys() set operations (d.k... | `/goal goals/collection-pop-and-views/goal.md` |
| [`async-pool`](async-pool/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#21)` | Prereqs: compiler-rebuild-stamp | A fast async pool: ready threads, a ceiling, no deadlock — Apps made with Py2APK must be fast on a small phone. Now each `async def` call t... | `/goal goals/async-pool/goal.md` |
| [`async-call-forms`](async-call-forms/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#27)` | Prereqs: async-pool | Compile more async forms: module-level run, captured locks, and kept tasks that fail — Three forms of normal asyncio code differ from CPython after `async-pool`: 1. `X... | `/goal goals/async-call-forms/goal.md` |
| [`aiohttp-client`](aiohttp-client/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#24)` | Prereqs: async-pool | Implement an aiohttp client on top of requests — Make normal `aiohttp` client code compile, and run on the JVM and on Android. Th... | `/goal goals/aiohttp-client/goal.md` |
| [`async-suspend`](async-suspend/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#25)` | Prereqs: async-pool | `await` gives its thread back (challenging) — Now a task that waits keeps its thread. After this goal, a task that waits keeps... | `/goal goals/async-suspend/goal.md` |
| [`async-nio`](async-nio/goal.md) | `✨ Nice-to-Have` | `🚢 SHIP ⛔ Blocked (#26)` | Prereqs: async-suspend, aiohttp-client | Non-blocking network with one `select` thread — Use `java.nio.channels.Selector` for the network. One thread waits for all socke... | `/goal goals/async-nio/goal.md` |

---

## 🟢 Implemented

| Goal Package | Mode | Shape | Verification | Task / Ref | Commit |
| :--- | :---: | :--- | :---: | :--- | :--- |
| [`generator-try-except`](generator-try-except/goal.md) | `⚡ Indep` | 🚢 SHIP | stale ⚠️ | Git Commit | `a982b82` |
| [`re-alias`](re-alias/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `72bb133` |
| [`ast-passes`](ast-passes/goal.md) | `⚡ Indep` | 🚢 SHIP | stale ⚠️ | Git Commit | `ba98199` |
| [`requests-client`](requests-client/goal.md) | `⚡ Indep` | 🚢 SHIP | stale ⚠️ | Git Commit | `856736e` |
| [`math-special-floats`](math-special-floats/goal.md) | `⚡ Indep` | 🚢 SHIP | reviewed 📜 (L1) | Git Commit | `b12cdbb` |
| [`print-eval-order`](print-eval-order/goal.md) | `⚡ Indep` | 🚢 SHIP | reviewed 📜 (L1) | Git Commit | `b12cdbb` |
| [`try-loop-local-reset`](try-loop-local-reset/goal.md) | `⚡ Indep` | 🚢 SHIP | stale ⚠️ | Git Commit | `8a2b216` |
| [`builtin-next`](builtin-next/goal.md) | `⚡ Indep` | 🚢 SHIP | reviewed 📜 (L1) | Git Commit | `b12cdbb` |
| [`list-iadd-inplace`](list-iadd-inplace/goal.md) | `⚡ Indep` | 🚢 SHIP | stale ⚠️ | Git Commit | `8a2b216` |
| [`set-comparisons`](set-comparisons/goal.md) | `⚡ Indep` | 🚢 SHIP | reviewed 📜 (L1) | Git Commit | `b12cdbb` |
| [`dict-merge-op`](dict-merge-op/goal.md) | `⚡ Indep` | 🚢 SHIP | stale ⚠️ | Git Commit | `8a2b216` |
| [`chained-list-assign`](chained-list-assign/goal.md) | `⚡ Indep` | 🚢 SHIP | reviewed 📜 (L1) | Git Commit | `b12cdbb` |
| [`list-param-alias`](list-param-alias/goal.md) | `⚡ Indep` | 🚢 SHIP | reviewed 📜 (L1) | Git Commit | `b12cdbb` |
| [`dynamic-format-spec`](dynamic-format-spec/goal.md) | `⚡ Indep` | 🚢 SHIP | reviewed 📜 (L1) | Git Commit | `b12cdbb` |
| [`closures`](closures/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `fb9dc00` |
| [`call-forms`](call-forms/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `8a2b216` |
| [`text-formats`](text-formats/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `c164c0c` |
| [`typed-rewrites`](typed-rewrites/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `d15107e` |
| [`writer-scans`](writer-scans/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `ae972e3` |
| [`generator-close`](generator-close/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `8a2b216` |
| [`async-with`](async-with/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `d13c7a4` |
| [`keyerror-message`](keyerror-message/goal.md) | `🔗 Dep` | 🚢 SHIP | reviewed 📜 (L1) | Git Commit | `b12cdbb` |
| [`const-format-templates`](const-format-templates/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `8a2b216` |
