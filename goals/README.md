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
- **Total Goals**: 16
- 🟡 **Ready to Execute (Pending)**: 1 (1 independent ⚡, 0 unblocked 🔗)
- 🔵 **In Progress (Claimed)**: 1
- ⛔ **Blocked on Prerequisites**: 9
- 🟢 **Implemented**: 2 (1 verified 📜, 1 stale ⚠️, 0 unverified)
- 🎯 **By Tier**: 2 immediate (Tier 1), 13 roadmap (Tier 2), 1 nice-to-have (Tier 3), 0 wont-fix (Tier 4)
- 📋 **Execution Tasks Progress**: 60/336 completed (17%)

---

## 🔵 In Progress (Claimed Goals)

| Goal Package | Tier | Mode | Agent | Status & Note | Started |
| :--- | :---: | :---: | :--- | :--- | :--- |
| [`ast-passes`](ast-passes/goal.md) | `🎯 Immediate` | `⚡ Indep` | `@agent` | in progress | 2026-12-22 10:26Z |

---

## 🟡 Ready to Execute (Pending Goals)

| Goal Package | Tier | Mode & Sequence | Dependencies | Focus & Description | Launch Command |
| :--- | :---: | :---: | :--- | :--- | :--- |
| [`generator-try-except`](generator-try-except/goal.md) | `🎯 Immediate` | `🚢 SHIP ⚡ Independent (#20)` | - | Repair `try`/`except` in a generator — A generator with `try`/`except` does not work today. The compiler stops with a `... | `/goal goals/generator-try-except/goal.md` |
| [`async-pool`](async-pool/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#21)` | - | A fast async pool: ready threads, a ceiling, no deadlock — Apps made with Py2APK must be fast on a small phone. Now each `async def` call t... | `/goal goals/async-pool/goal.md` |
| [`math-special-floats`](math-special-floats/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#32)` | - | Support math.inf, math.nan, and float('inf')/'nan' — Emit valid Jasmin bytecode for IEEE 754 infinity and NaN constants (math.inf, ma... | `/goal goals/math-special-floats/goal.md` |
| [`print-eval-order`](print-eval-order/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#33)` | - | Evaluate all print() arguments before printing — Fix print(1, f(2)) printing earlier arguments before calling later ones so outpu... | `/goal goals/print-eval-order/goal.md` |
| [`async-with`](async-with/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#23)` | Prereqs: ast-passes | Compile async with, and add asyncio.Lock and Semaphore — Compile `async with` in `Py2APK/compiler_j`, for any class with an async `__aent... | `/goal goals/async-with/goal.md` |
| [`async-suspend`](async-suspend/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#25)` | Prereqs: async-pool, ast-passes, generator-try-except | `await` gives its thread back (challenging) — Now a task that waits keeps its thread. After this goal, a task that waits keeps... | `/goal goals/async-suspend/goal.md` |
| [`closures`](closures/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#27)` | Prereqs: ast-passes | Functions in functions, nonlocal, global, and generator values — These forms do not compile today. Processors of `ast-passes` move each one to th... | `/goal goals/closures/goal.md` |
| [`call-forms`](call-forms/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#28)` | Prereqs: ast-passes | `*args`, `**kwargs`, keyword-only parameters, and other defaults — These parameter forms do not compile today. Processors of `ast-passes` write eac... | `/goal goals/call-forms/goal.md` |
| [`text-formats`](text-formats/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#29)` | Prereqs: ast-passes | `str.format`, `format()`, and more `%` forms, as f-strings — f-strings compile now, with the full format mini-language. These other forms do ... | `/goal goals/text-formats/goal.md` |
| [`typed-rewrites`](typed-rewrites/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#30)` | Prereqs: ast-passes | Property setter, set operators, and slice assignment — These forms do not compile today. Each one becomes a method call or a helper cal... | `/goal goals/typed-rewrites/goal.md` |
| [`writer-scans`](writer-scans/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#31)` | Prereqs: ast-passes, generator-try-except | The scans of the Jasmin writer move to pass 2 — Before the Jasmin writer writes a function, it scans the function several times.... | `/goal goals/writer-scans/goal.md` |
| [`aiohttp-client`](aiohttp-client/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#24)` | Prereqs: async-pool, async-with | Implement an aiohttp client on top of requests — Make normal `aiohttp` client code compile, and run on the JVM and on Android. Th... | `/goal goals/aiohttp-client/goal.md` |
| [`async-nio`](async-nio/goal.md) | `✨ Nice-to-Have` | `🚢 SHIP ⛔ Blocked (#26)` | Prereqs: async-suspend, aiohttp-client | Non-blocking network with one `select` thread — Use `java.nio.channels.Selector` for the network. One thread waits for all socke... | `/goal goals/async-nio/goal.md` |

---

## 🟢 Implemented

| Goal Package | Mode | Shape | Verification | Task / Ref | Commit |
| :--- | :---: | :--- | :---: | :--- | :--- |
| [`re-alias`](re-alias/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `72bb133` |
| [`requests-client`](requests-client/goal.md) | `⚡ Indep` | 🚢 SHIP | reviewed 📜 (L1) | Git Commit | `856736e` |
