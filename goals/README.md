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
- **Total Goals**: 23
- 🟡 **Ready to Execute (Pending)**: 10 (8 independent ⚡, 2 unblocked 🔗)
- ⛔ **Blocked on Prerequisites**: 10
- 🟢 **Implemented**: 3 (1 verified 📜, 2 stale ⚠️, 0 unverified)
- 🎯 **By Tier**: 0 immediate (Tier 1), 23 roadmap (Tier 2), 0 nice-to-have (Tier 3), 0 wont-fix (Tier 4)
- 📋 **Execution Tasks Progress**: 56/233 completed (24%)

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
| [`nio-transport`](nio-transport/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#22)` | - | Add non-blocking Java NIO transport for asyncio — Add the internal NIO transport layer needed by a selector-backed asyncio runtime... | `/goal goals/nio-transport/goal.md` |
| [`tuple-results`](tuple-results/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#23)` | - | Support tuple results and unpack assignment from expressions — Extend the typed subset so same-type tuples and heterogeneous tuple values can b... | `/goal goals/tuple-results/goal.md` |
| [`urllib-urlparse`](urllib-urlparse/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⚡ Independent (#25)` | - | Ship urllib.parse.urlparse result fields — Expand packaged Py2APK/stdlib/urllib/parse.py with urlparse/urlsplit returning a... | `/goal goals/urllib-urlparse/goal.md` |
| [`async-with`](async-with/goal.md) | `🗺️ Roadmap` | `🚢 SHIP 🔗 Ready (#32)` | Deps met: async-await-trivial | Support async with and async context managers — Implement Python async with lowering for async definitions: evaluate the manager... | `/goal goals/async-with/goal.md` |
| [`r8-jar`](r8-jar/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#16)` | Prereqs: r8-keep-rules | Shrink APKs with R8 release build — Use the R8 shrinker already fetched by `py2apk setup` in the APK build. Replace ... | `/goal goals/r8-jar/goal.md` |
| [`re-alias`](re-alias/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#21)` | Prereqs: function-defaults | Map Python re onto java.util.regex — Ship a conservative Python `re` implementation over `java.util.regex` with the d... | `/goal goals/re-alias/goal.md` |
| [`bytes-http-helpers`](bytes-http-helpers/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#24)` | Prereqs: tuple-results | Add UTF-8 str.encode and bytes search/partition helpers — Add missing text/bytes operations used by raw HTTP request/response code: str.en... | `/goal goals/bytes-http-helpers/goal.md` |
| [`ssl-sockets`](ssl-sockets/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#26)` | Prereqs: socket, super-init | Ship ssl context and blocking TLS sockets — Add packaged _ssl and ssl modules over javax.net.ssl for HTTPS: ssl.create_defau... | `/goal goals/ssl-sockets/goal.md` |
| [`optional-defaults`](optional-defaults/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#28)` | Prereqs: function-defaults | Support None and object defaults for parameters — Extend function-defaults metadata and call lowering to support omitted parameter... | `/goal goals/optional-defaults/goal.md` |
| [`ssl-engine`](ssl-engine/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#27)` | Prereqs: nio-transport, ssl-sockets | Add non-blocking TLS with javax.net.ssl.SSLEngine — Add a non-blocking TLS engine helper over SSLEngine and ByteBuffer for selector-... | `/goal goals/ssl-engine/goal.md` |
| [`asyncio-core`](asyncio-core/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#29)` | Prereqs: nio-transport | Add callback-friendly asyncio runtime and background event loop — Ship Py2APK/stdlib/asyncio.py core for callback-driven apps: lazily start a daem... | `/goal goals/asyncio-core/goal.md` |
| [`asynccontextmanager`](asynccontextmanager/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#33)` | Prereqs: async-with | Add contextlib.asynccontextmanager and aclosing — Extend packaged Py2APK/stdlib/contextlib.py with @asynccontextmanager and aclosi... | `/goal goals/asynccontextmanager/goal.md` |
| [`asyncio-streams`](asyncio-streams/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#30)` | Prereqs: asyncio-core, ssl-sockets, ssl-engine, tuple-results, optional-defaults, nio-transport | Implement asyncio streams and open_connection — Add asyncio.open_connection(host, port, ssl=None) and StreamReader/StreamWriter ... | `/goal goals/asyncio-streams/goal.md` |
| [`asyncio-http-request`](asyncio-http-request/goal.md) | `🗺️ Roadmap` | `🚢 SHIP ⛔ Blocked (#31)` | Prereqs: asyncio-streams, bytes-http-helpers, urllib-urlparse, ssl-sockets, optional-defaults | Prove callback-driven weather-like asyncio HTTP request — Add end-to-end proof for a weather-like HTTPS request without an async main: a s... | `/goal goals/asyncio-http-request/goal.md` |

---

## 🟢 Implemented

| Goal Package | Mode | Shape | Verification | Task / Ref | Commit |
| :--- | :---: | :--- | :---: | :--- | :--- |
| [`promise-runtime`](promise-runtime/goal.md) | `⚡ Indep` | 🚢 SHIP | stale ⚠️ | Git Commit | `4a45a5c` |
| [`async-await-trivial`](async-await-trivial/goal.md) | `🔗 Dep` | 🚢 SHIP | stale ⚠️ | Git Commit | `4b1d03f` |
| [`async-await-advanced`](async-await-advanced/goal.md) | `🔗 Dep` | 🚢 SHIP | verified 📜 | Git Commit | `1cb48f2` |
