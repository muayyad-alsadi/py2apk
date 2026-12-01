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
- 🟡 **Ready to Execute (Pending)**: 5 (5 independent ⚡, 0 unblocked 🔗)
- ⛔ **Blocked on Prerequisites**: 6
- 🟢 **Implemented**: 0 (0 verified 📜, 0 unverified)
- 🎯 **By Tier**: 0 immediate (Tier 1), 11 roadmap (Tier 2), 0 nice-to-have (Tier 3), 0 wont-fix (Tier 4)
- 📋 **Execution Tasks Progress**: 0/80 completed (0%)

---

## 🟡 Ready to Execute (Pending Goals)

| Goal Package | Tier | Mode & Sequence | Dependencies | Focus & Description | Launch Command |
| :--- | :---: | :---: | :--- | :--- | :--- |
| [`byte-arrays`](byte-arrays/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#1)` | - | Lower bytes to byte[] — `bytes` and a `b"..."` literal compile to a Java `byte[]` (`[B`). `baload` is ma... | `/goal goals/byte-arrays/goal.md` |
| [`module-constants`](module-constants/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#2)` | - | Lower module-level constants — `NAME: int = 2` at module scope becomes a public static field and `<clinit>`. `m... | `/goal goals/module-constants/goal.md` |
| [`dataclass-basic`](dataclass-basic/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#4)` | - | Lower a basic dataclass — Compile @dataclass with annotated fields, one literal default, and user methods | `/goal goals/dataclass-basic/goal.md` |
| [`print-call`](print-call/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#8)` | - | Lower print of one string — print of one str calls System.out.println | `/goal goals/print-call/goal.md` |
| [`function-import`](function-import/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#10)` | - | Allow an import inside a function — A function-body import resolves like a module import | `/goal goals/function-import/goal.md` |
| [`socket`](socket/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#3)` | Prereqs: byte-arrays, module-constants | Hook import _socket onto java.net — `Py2APK/stdlib/_socket.py` is the `import _socket` hook. It calls `java.net.Inet... | `/goal goals/socket/goal.md` |
| [`json-values`](json-values/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#5)` | Prereqs: dataclass-basic | Dump and load a dataclass as JSON — json.dumps and from_json for a basic dataclass via org.json | `/goal goals/json-values/goal.md` |
| [`byte-slice`](byte-slice/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#6)` | Prereqs: byte-arrays | Slice a byte array — Copy a bytes prefix or range into a new byte array | `/goal goals/byte-slice/goal.md` |
| [`bytes-text`](bytes-text/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#7)` | Prereqs: byte-arrays | Decode bytes as text — bytes.decode utf-8 with errors replace | `/goal goals/bytes-text/goal.md` |
| [`gzip-decompress`](gzip-decompress/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#9)` | Prereqs: byte-arrays | Decompress gzip bytes — gzip.decompress via java.util.zip.GZIPInputStream | `/goal goals/gzip-decompress/goal.md` |
| [`urlopen`](urlopen/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#11)` | Prereqs: byte-arrays, byte-slice, bytes-text, print-call, gzip-decompress, function-import | Basic urllib.request.urlopen — urlopen via HttpURLConnection with read, headers.get, and with | `/goal goals/urlopen/goal.md` |

---
