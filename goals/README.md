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
- 🟡 **Ready to Execute (Pending)**: 0 (0 independent ⚡, 0 unblocked 🔗)
- 🔵 **In Progress (Claimed)**: 4
- ⛔ **Blocked on Prerequisites**: 2
- 🟢 **Implemented**: 4 (1 verified 📜, 3 stale ⚠️, 0 unverified)
- 🎯 **By Tier**: 0 immediate (Tier 1), 11 roadmap (Tier 2), 0 nice-to-have (Tier 3), 0 wont-fix (Tier 4)
- 📋 **Execution Tasks Progress**: 66/177 completed (37%)

---

## 🔵 In Progress (Claimed Goals)

| Goal Package | Tier | Mode | Agent | Status & Note | Started |
| :--- | :---: | :---: | :--- | :--- | :--- |
| [`r8-keep-rules`](r8-keep-rules/goal.md) | `🗺️ Roadmap` | `⚡ Indep` | `@neon-r8-keep-rules` | in progress | 0s ago |
| [`super-init`](super-init/goal.md) | `🗺️ Roadmap` | `⚡ Indep` | `@neon-super-init` | in progress | 0s ago |
| [`function-defaults`](function-defaults/goal.md) | `🗺️ Roadmap` | `⚡ Indep` | `@neon-function-defaults` | in progress | 0s ago |
| [`format-specs`](format-specs/goal.md) | `🗺️ Roadmap` | `⚡ Indep` | `@neon-format-specs` | in progress | 0s ago |

---

## 🟡 Ready to Execute (Pending Goals)

| Goal Package | Tier | Mode & Sequence | Dependencies | Focus & Description | Launch Command |
| :--- | :---: | :---: | :--- | :--- | :--- |
| [`api-level-fields`](api-level-fields/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#19)` | - | Check minSdkVersion on field reads and class references — Extend the existing `minSdkVersion` check beyond method, constructor, static, an... | `/goal goals/api-level-fields/goal.md` |
| [`r8-jar`](r8-jar/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#16)` | Prereqs: r8-keep-rules | Shrink APKs with R8 release build — Use the R8 shrinker already fetched by `py2apk setup` in the APK build. Replace ... | `/goal goals/r8-jar/goal.md` |
| [`re-alias`](re-alias/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#21)` | Prereqs: function-defaults | Map Python re onto java.util.regex — Ship a conservative Python `re` implementation over `java.util.regex` with the d... | `/goal goals/re-alias/goal.md` |

---

## 🟢 Implemented

| Goal Package | Mode | Shape | Verification | Task / Ref | Commit |
| :--- | :---: | :--- | :---: | :--- | :--- |
| [`socket`](socket/goal.md) | `🔗 Dep` | 🚢 SHIP | verified 📜 | Git Commit | `3b0d076` |
| [`promise-runtime`](promise-runtime/goal.md) | `⚡ Indep` | 🚢 SHIP | stale ⚠️ | Git Commit | `4a45a5c` |
| [`async-await-trivial`](async-await-trivial/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `4b1d03f` |
| [`async-await-advanced`](async-await-advanced/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `9e3166c` |
