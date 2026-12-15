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
- 🟡 **Ready to Execute (Pending)**: 2 (0 independent ⚡, 2 unblocked 🔗)
- 🟢 **Implemented**: 9 (5 verified 📜, 4 stale ⚠️, 0 unverified)
- 🎯 **By Tier**: 0 immediate (Tier 1), 11 roadmap (Tier 2), 0 nice-to-have (Tier 3), 0 wont-fix (Tier 4)
- 📋 **Execution Tasks Progress**: 101/118 completed (85%)

---

## 🟡 Ready to Execute (Pending Goals)

| Goal Package | Tier | Mode & Sequence | Dependencies | Focus & Description | Launch Command |
| :--- | :---: | :---: | :--- | :--- | :--- |
| [`socket`](socket/goal.md) | `🗺️ Roadmap` | `🚢 SHIP 🔗 Ready (#3)` | Deps met: byte-arrays, module-constants | Hook import _socket onto java.net — `Py2APK/stdlib/_socket.py` is the `import _socket` hook. It calls `java.net.Inet... | `/goal goals/socket/goal.md` |
| [`urlopen`](urlopen/goal.md) | `🗺️ Roadmap` | `🚢 SHIP 🔗 Ready (#11)` | Deps met: byte-arrays, byte-slice, bytes-text, print-call, gzip-decompress, function-import | Basic urllib.request.urlopen — urlopen via HttpURLConnection with read, headers.get, and with | `/goal goals/urlopen/goal.md` |

---

## 🟢 Implemented

| Goal Package | Mode | Shape | Verification | Task / Ref | Commit |
| :--- | :---: | :--- | :---: | :--- | :--- |
| [`byte-arrays`](byte-arrays/goal.md) | `⚡ Indep` | 🚢 SHIP | stale ⚠️ | Git Commit | `2d759cd` |
| [`module-constants`](module-constants/goal.md) | `⚡ Indep` | 🚢 SHIP | stale ⚠️ | Git Commit | `c286215` |
| [`dataclass-basic`](dataclass-basic/goal.md) | `⚡ Indep` | 🚢 SHIP | stale ⚠️ | Git Commit | `4797226` |
| [`print-call`](print-call/goal.md) | `⚡ Indep` | 🚢 SHIP | verified 📜 | Git Commit | `250133f` |
| [`function-import`](function-import/goal.md) | `⚡ Indep` | 🚢 SHIP | verified 📜 | Git Commit | `bc34c80` |
| [`json-values`](json-values/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `6728b57` |
| [`byte-slice`](byte-slice/goal.md) | `🔗 Dep` | 🚢 SHIP | verified 📜 | Git Commit | `afbd13c` |
| [`bytes-text`](bytes-text/goal.md) | `🔗 Dep` | 🚢 SHIP | verified 📜 | Git Commit | `8b0994f` |
| [`gzip-decompress`](gzip-decompress/goal.md) | `🔗 Dep` | 🚢 SHIP | verified 📜 | Git Commit | `e218e9b` |
