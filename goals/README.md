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
- **Total Goals**: 11
- 🟡 **Ready to Execute (Pending)**: 1 (1 independent ⚡, 0 unblocked 🔗)
- 🔵 **In Progress (Claimed)**: 1
- ⛔ **Blocked on Prerequisites**: 4
- 🟢 **Implemented**: 0 (0 verified 📜, 0 unverified)
- 🎯 **By Tier**: 0 immediate (Tier 1), 11 roadmap (Tier 2), 0 nice-to-have (Tier 3), 0 wont-fix (Tier 4)
- 📋 **Execution Tasks Progress**: 17/154 completed (11%)

---

## 🔵 In Progress (Claimed Goals)

| Goal Package | Tier | Mode | Agent | Status & Note | Started |
| :--- | :---: | :---: | :--- | :--- | :--- |
| [`promise-runtime`](promise-runtime/goal.md) | `🗺️ Roadmap` | `⚡ Indep` | `@opencode` | implementing promise-runtime goal | 0s ago |

---

## 🟡 Ready to Execute (Pending Goals)

| Goal Package | Tier | Mode & Sequence | Dependencies | Focus & Description | Launch Command |
| :--- | :---: | :---: | :--- | :--- | :--- |
| [`socket`](socket/goal.md) | `🗺️ Roadmap` | `🚢 SHIP 🔗 Ready (#3)` | Deps met: byte-arrays, module-constants | Hook import _socket onto java.net — `Py2APK/stdlib/_socket.py` is the `import _socket` hook. It calls `java.net.Inet... | `/goal goals/socket/goal.md` |
| [`r8-keep-rules`](r8-keep-rules/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#15)` | - | Generate R8 keep rules from the Android manifest — Add deterministic R8 keep-rule generation for Py2APK projects. Parse the project... | `/goal goals/r8-keep-rules/goal.md` |
| [`super-init`](super-init/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#17)` | - | Support super().__init__ on Java base classes — Allow a project `__init__` to call `super().__init__(...)` as its first statemen... | `/goal goals/super-init/goal.md` |
| [`function-defaults`](function-defaults/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#18)` | - | Support default parameter values on functions and methods — Support trailing literal default parameter values on project functions, methods,... | `/goal goals/function-defaults/goal.md` |
| [`api-level-fields`](api-level-fields/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#19)` | - | Check minSdkVersion on field reads and class references — Extend the existing `minSdkVersion` check beyond method and constructor invokes.... | `/goal goals/api-level-fields/goal.md` |
| [`format-specs`](format-specs/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#20)` | - | Lower the f-string format spec mini-language — Expand f-string format-spec lowering beyond `:s`, `:d`, decimal width on `d`, an... | `/goal goals/format-specs/goal.md` |
| [`async-await-trivial`](async-await-trivial/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#13)` | Prereqs: promise-runtime | Await promises with async def — Compile `async def` module functions and class methods and `await` expressions i... | `/goal goals/async-await-trivial/goal.md` |
| [`r8-jar`](r8-jar/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#16)` | Prereqs: r8-keep-rules | Shrink APKs with R8 release build — Use the R8 shrinker already fetched by `py2apk setup` in the APK build. Replace ... | `/goal goals/r8-jar/goal.md` |
| [`re-alias`](re-alias/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#21)` | Prereqs: function-defaults | Map Python re onto java.util.regex — Ship a conservative Python `re` implementation over `java.util.regex` with the d... | `/goal goals/re-alias/goal.md` |
| [`async-await-advanced`](async-await-advanced/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#14)` | Prereqs: promise-runtime, async-await-trivial | Lower async generators and async for — Extend `async-await-trivial` with async generators, `async for`, and `anext()`. ... | `/goal goals/async-await-advanced/goal.md` |

---
