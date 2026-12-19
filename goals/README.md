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
- 🔵 **In Progress (Claimed)**: 1
- 🟢 **Implemented**: 9 (0 verified 📜, 9 stale ⚠️, 0 unverified)
- 🎯 **By Tier**: 0 immediate (Tier 1), 11 roadmap (Tier 2), 0 nice-to-have (Tier 3), 0 wont-fix (Tier 4)
- 📋 **Execution Tasks Progress**: 152/198 completed (76%)

---

## 🔵 In Progress (Claimed Goals)

| Goal Package | Tier | Mode | Agent | Status & Note | Started |
| :--- | :---: | :---: | :--- | :--- | :--- |
| [`r8-jar`](r8-jar/goal.md) | `🗺️ Roadmap` | `🔗 Dep` | `@agent` | in progress | 0s ago |

---

## 🟡 Ready to Execute (Pending Goals)

| Goal Package | Tier | Mode & Sequence | Dependencies | Focus & Description | Launch Command |
| :--- | :---: | :---: | :--- | :--- | :--- |
| [`re-alias`](re-alias/goal.md) | `🗺️ Roadmap` | `🚢 SHIP 🔗 Ready (#21)` | Deps met: function-defaults | Map Python re onto java.util.regex — Ship a conservative Python `re` implementation over `java.util.regex` with docum... | `/goal goals/re-alias/goal.md` |

---

## 🟢 Implemented

| Goal Package | Mode | Shape | Verification | Task / Ref | Commit |
| :--- | :---: | :--- | :---: | :--- | :--- |
| [`socket`](socket/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `3b0d076` |
| [`promise-runtime`](promise-runtime/goal.md) | `⚡ Indep` | 🚢 SHIP | stale ⚠️ | Git Commit | `4a45a5c` |
| [`r8-keep-rules`](r8-keep-rules/goal.md) | `⚡ Indep` | 🚢 SHIP | stale ⚠️ | Git Commit | `5d99f82` |
| [`super-init`](super-init/goal.md) | `⚡ Indep` | 🚢 SHIP | stale ⚠️ | Git Commit | `e81f29d` |
| [`function-defaults`](function-defaults/goal.md) | `⚡ Indep` | 🚢 SHIP | stale ⚠️ | Git Commit | `4927e6c` |
| [`api-level-fields`](api-level-fields/goal.md) | `⚡ Indep` | 🚢 SHIP | stale ⚠️ | Git Commit | `8342656` |
| [`format-specs`](format-specs/goal.md) | `⚡ Indep` | 🚢 SHIP | stale ⚠️ | Git Commit | `c5421f2` |
| [`async-await-trivial`](async-await-trivial/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `4b1d03f` |
| [`async-await-advanced`](async-await-advanced/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `9e3166c` |
