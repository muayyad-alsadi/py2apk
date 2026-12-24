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
- **Total Goals**: 30
- 🟡 **Ready to Execute (Pending)**: 0 (0 independent ⚡, 0 unblocked 🔗)
- 🔵 **In Progress (Claimed)**: 1
- ⛔ **Blocked on Prerequisites**: 3
- 🟢 **Implemented**: 15 (6 verified 📜, 9 stale ⚠️, 0 unverified)
- 🎯 **By Tier**: 2 immediate (Tier 1), 27 roadmap (Tier 2), 1 nice-to-have (Tier 3), 0 wont-fix (Tier 4)
- 📋 **Execution Tasks Progress**: 321/549 completed (58%)

---

## 🔵 In Progress (Claimed Goals)

| Goal Package | Tier | Mode | Agent | Status & Note | Started |
| :--- | :---: | :---: | :--- | :--- | :--- |
| [`math-special-floats`](math-special-floats/goal.md) | `🗺️ Roadmap` | `⚡ Indep` | `@coordinator` | in progress | 2026-12-24 12:39Z |

---

## 🟡 Ready to Execute (Pending Goals)

| Goal Package | Tier | Mode & Sequence | Dependencies | Focus & Description | Launch Command |
| :--- | :---: | :---: | :--- | :--- | :--- |
| [`async-pool`](async-pool/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#21)` | - | A fast async pool: ready threads, a ceiling, no deadlock — Apps made with Py2APK must be fast on a small phone. Now each `async def` call t... | `/goal goals/async-pool/goal.md` |
| [`print-eval-order`](print-eval-order/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#33)` | - | Match CPython print() evaluation order and keywords — Make `print()` match CPython: evaluate all positional/starred arguments and keyw... | `/goal goals/print-eval-order/goal.md` |
| [`builtin-next`](builtin-next/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#35)` | - | Support `next()`, `iter()`, and PEP 479 generator exhaustion — Implement Python's sync `next(iterator[, default])`, `iter(iterable)`, and `iter... | `/goal goals/builtin-next/goal.md` |
| [`set-comparisons`](set-comparisons/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#39)` | - | Support set comparison operators `<=`, `<`, `>=`, `>` — Support subset and superset comparisons (`<=`, `<`, `>=`, `>`) on typed sets, `d... | `/goal goals/set-comparisons/goal.md` |
| [`chained-list-assign`](chained-list-assign/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#41)` | - | Fix chained assignment of mutable containers (`a = b = [1]`, `[]`, `{}`, `set()`) — Fix silent wrong output and compile refusals when chained targets share one muta... | `/goal goals/chained-list-assign/goal.md` |
| [`list-param-alias`](list-param-alias/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#42)` | - | Preserve aliasing when passing lists to mutating `list[T]` parameters — Fix silent wrong output when a `list[T]` parameter is mutated (`xs[0] = v`, `+=`... | `/goal goals/list-param-alias/goal.md` |
| [`dynamic-format-spec`](dynamic-format-spec/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#43)` | - | Support dynamic and composed format specs and fix format helper bugs — Support runtime and composed format specs (`format(x, spec_var)`, `f"{x:{spec_va... | `/goal goals/dynamic-format-spec/goal.md` |
| [`sequence-ordering`](sequence-ordering/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#45)` | - | Support lexicographical ordering <, <=, >, >= on list, tuple, and bytes — Implement item-by-item lexicographical comparisons (<, <=, >, >=) on lists, tupl... | `/goal goals/sequence-ordering/goal.md` |
| [`object-number-equality`](object-number-equality/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#46)` | - | Fix boxed numeric equality (1 == 1.0), >2^53 int order, and wide int pow — Fix silent wrong answers on boxed numeric equality (1 == 1.0 and {1} == {1.0}), ... | `/goal goals/object-number-equality/goal.md` |
| [`collection-pop-and-views`](collection-pop-and-views/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#47)` | - | Support dict.popitem(), set.pop(), and dict.keys() set operations — Implement missing dict.popitem(), set.pop(), and dict.keys() set operations (d.k... | `/goal goals/collection-pop-and-views/goal.md` |
| [`keyerror-message`](keyerror-message/goal.md) | `🗺️ Roadmap` | `🚢 SHIP 🔗 Ready (#36)` | Deps met: generator-close | Make `KeyError`, `LookupError`, and exception messages match CPython — `generator-close` (`8a2b216`) already added `py2apk.KeyError`, so `raise KeyErro... | `/goal goals/keyerror-message/goal.md` |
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
| [`try-loop-local-reset`](try-loop-local-reset/goal.md) | `⚡ Indep` | 🚢 SHIP | reviewed 📜 (L1) | Git Commit | `8a2b216` |
| [`list-iadd-inplace`](list-iadd-inplace/goal.md) | `⚡ Indep` | 🚢 SHIP | reviewed 📜 (L1) | Git Commit | `8a2b216` |
| [`dict-merge-op`](dict-merge-op/goal.md) | `⚡ Indep` | 🚢 SHIP | reviewed 📜 (L1) | Git Commit | `8a2b216` |
| [`closures`](closures/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `fb9dc00` |
| [`call-forms`](call-forms/goal.md) | `🔗 Dep` | 🚢 SHIP | reviewed 📜 (L1) | Git Commit | `8a2b216` |
| [`text-formats`](text-formats/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `c164c0c` |
| [`typed-rewrites`](typed-rewrites/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `d15107e` |
| [`writer-scans`](writer-scans/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `ae972e3` |
| [`generator-close`](generator-close/goal.md) | `🔗 Dep` | 🚢 SHIP | reviewed 📜 (L1) | Git Commit | `8a2b216` |
| [`async-with`](async-with/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `d13c7a4` |
| [`const-format-templates`](const-format-templates/goal.md) | `🔗 Dep` | 🚢 SHIP | reviewed 📜 (L1) | Git Commit | `8a2b216` |
