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
- **Total Goals**: 8
- 🟡 **Ready to Execute (Pending)**: 4 (4 independent ⚡, 0 unblocked 🔗)
- ⛔ **Blocked on Prerequisites**: 3
- 🟢 **Implemented**: 1 (0 verified 📜, 1 stale ⚠️, 0 unverified)
- 🎯 **By Tier**: 1 immediate (Tier 1), 6 roadmap (Tier 2), 1 nice-to-have (Tier 3), 0 wont-fix (Tier 4)
- 📋 **Execution Tasks Progress**: 34/197 completed (17%)

---

## 🟡 Ready to Execute (Pending Goals)

| Goal Package | Tier | Mode & Sequence | Dependencies | Focus & Description | Launch Command |
| :--- | :---: | :---: | :--- | :--- | :--- |
| [`generator-try-except`](generator-try-except/goal.md) | `🎯 Immediate` | `🚢 SHIP ⚡ Independent (#20)` | - | Repair `try`/`except` in a generator — A generator with `try`/`except` does not work today. The compiler stops with a `... | `/goal goals/generator-try-except/goal.md` |
| [`async-pool`](async-pool/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#21)` | - | A fast async pool: ready threads, a ceiling, no deadlock — Apps made with Py2APK must be fast on a small phone. Now each `async def` call t... | `/goal goals/async-pool/goal.md` |
| [`requests-client`](requests-client/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#22)` | - | Implement simple requests HTTP client over HttpURLConnection — Ship a packaged `requests` module backed by `java.net.HttpURLConnection`. After ... | `/goal goals/requests-client/goal.md` |
| [`async-with`](async-with/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#23)` | - | Compile async with, and add asyncio.Lock and Semaphore — Compile `async with` in `Py2APK/compiler_j`, for any class with an async `__aent... | `/goal goals/async-with/goal.md` |
| [`aiohttp-client`](aiohttp-client/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#24)` | Prereqs: async-pool, requests-client, async-with | Implement an aiohttp client on top of requests — Make normal `aiohttp` client code compile, and run on the JVM and on Android. Th... | `/goal goals/aiohttp-client/goal.md` |
| [`async-suspend`](async-suspend/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#25)` | Prereqs: async-pool, generator-try-except | `await` gives its thread back (very challenging) — Now a task that waits keeps its thread. After this goal, a task that waits keeps... | `/goal goals/async-suspend/goal.md` |
| [`async-nio`](async-nio/goal.md) | `✨ Nice-to-Have` | `🚢 SHIP ⛔ Blocked (#26)` | Prereqs: async-suspend, aiohttp-client | Non-blocking network with one `select` thread — Use `java.nio.channels.Selector` for the network. One thread waits for all socke... | `/goal goals/async-nio/goal.md` |

---

## 🟢 Implemented

| Goal Package | Mode | Shape | Verification | Task / Ref | Commit |
| :--- | :---: | :--- | :---: | :--- | :--- |
| [`re-alias`](re-alias/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `72bb133` |
