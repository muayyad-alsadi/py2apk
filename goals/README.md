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
- **Total Goals**: 27
- 🟡 **Ready to Execute (Pending)**: 15 (12 independent ⚡, 3 unblocked 🔗)
- ⛔ **Blocked on Prerequisites**: 4
- 🟢 **Implemented**: 8 (1 verified 📜, 7 stale ⚠️, 0 unverified)
- 🎯 **By Tier**: 2 immediate (Tier 1), 24 roadmap (Tier 2), 1 nice-to-have (Tier 3), 0 wont-fix (Tier 4)
- 📋 **Execution Tasks Progress**: 206/441 completed (46%)

---

## 🟡 Ready to Execute (Pending Goals)

| Goal Package | Tier | Mode & Sequence | Dependencies | Focus & Description | Launch Command |
| :--- | :---: | :---: | :--- | :--- | :--- |
| [`async-pool`](async-pool/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#21)` | - | A fast async pool: ready threads, a ceiling, no deadlock — Apps made with Py2APK must be fast on a small phone. Now each `async def` call t... | `/goal goals/async-pool/goal.md` |
| [`math-special-floats`](math-special-floats/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#32)` | - | Support math.inf, math.nan, and float('inf')/'nan' — Emit valid Jasmin bytecode for IEEE 754 infinity and NaN constants (math.inf, ma... | `/goal goals/math-special-floats/goal.md` |
| [`print-eval-order`](print-eval-order/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#33)` | - | Evaluate all print() arguments before printing — Fix print(1, f(2)) printing earlier arguments before calling later ones so outpu... | `/goal goals/print-eval-order/goal.md` |
| [`try-loop-local-reset`](try-loop-local-reset/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#34)` | - | Stop _run_body from resetting try-born locals in loops — Fix silent wrong output in ordinary functions where _run_body/_define_born reset... | `/goal goals/try-loop-local-reset/goal.md` |
| [`builtin-next`](builtin-next/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#35)` | - | Support next(it) and next(it, default) builtin — Implement Python's sync next(iterator) and next(iterator, default) builtin for i... | `/goal goals/builtin-next/goal.md` |
| [`keyerror-message`](keyerror-message/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#36)` | - | Support KeyError(msg) with a message argument — Allow raising KeyError(msg) with a message argument (matching CPython formatting... | `/goal goals/keyerror-message/goal.md` |
| [`list-iadd-inplace`](list-iadd-inplace/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#38)` | - | Mutate lists in place for a += b instead of rebinding — Fix silent aliasing bug where b = a; a += [2] leaves b unchanged on the JVM (pri... | `/goal goals/list-iadd-inplace/goal.md` |
| [`set-comparisons`](set-comparisons/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#39)` | - | Support set comparison operators <=, <, >=, > — Support subset and superset comparisons (a <= b, a < b, a >= b, a > b) on sets m... | `/goal goals/set-comparisons/goal.md` |
| [`dict-merge-op`](dict-merge-op/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#40)` | - | Support dict merge operators d1 | d2 and d1 |= d2 — Support PEP 584 dict union (d1 | d2) and in-place dict update (d1 |= d2) instead... | `/goal goals/dict-merge-op/goal.md` |
| [`chained-list-assign`](chained-list-assign/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#41)` | - | Support chained list assignment with mutation (a = b = [1]; a.append(2)) — Allow chained assignment of a list literal (a = b = [1]) followed by append or o... | `/goal goals/chained-list-assign/goal.md` |
| [`list-param-alias`](list-param-alias/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#42)` | - | Preserve aliasing when passing an ArrayList to a list parameter — Fix silent wrong output when a growable local list (ArrayList) is passed to a fu... | `/goal goals/list-param-alias/goal.md` |
| [`dynamic-format-spec`](dynamic-format-spec/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#43)` | - | Support dynamic format spec strings in format(x, spec) and f-strings — Allow non-literal string format specs (format(x, spec_var) and f'{x:{spec_var}}'... | `/goal goals/dynamic-format-spec/goal.md` |
| [`call-forms`](call-forms/goal.md) | `🗺️ Roadmap` | `🚢 SHIP 🔗 Ready (#28)` | Deps met: ast-passes | `*args`, `**kwargs`, keyword-only parameters, and other defaults — These parameter forms do not compile today. Processors of `ast-passes` write eac... | `/goal goals/call-forms/goal.md` |
| [`text-formats`](text-formats/goal.md) | `🗺️ Roadmap` | `🚢 SHIP 🔗 Ready (#29)` | Deps met: ast-passes | `str.format`, `format()`, `format_map`, and `%` forms as f-strings — f-strings compile now, with the full format mini-language. These other formattin... | `/goal goals/text-formats/goal.md` |
| [`generator-close`](generator-close/goal.md) | `🗺️ Roadmap` | `🚢 SHIP 🔗 Ready (#37)` | Deps met: generator-try-except | Support generator close() and consumer early-break cleanup — Run a generator's active finally and with cleanup when close() is called or when... | `/goal goals/generator-close/goal.md` |
| [`const-format-templates`](const-format-templates/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#44)` | Prereqs: text-formats | Support module-constant format templates (FMT.format(...) and FMT % x) — Allow str.format() and % formatting when the template is a module-level string c... | `/goal goals/const-format-templates/goal.md` |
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
| [`closures`](closures/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `fb9dc00` |
| [`typed-rewrites`](typed-rewrites/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `d15107e` |
| [`writer-scans`](writer-scans/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `ae972e3` |
| [`async-with`](async-with/goal.md) | `🔗 Dep` | 🚢 SHIP | reviewed 📜 (L1) | Git Commit | `d13c7a4` |
