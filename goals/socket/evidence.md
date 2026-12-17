# Evidence: Hook import _socket onto java.net

Verdict: PASS

## Implementation Summary

- Phase 1: added `Py2APK/stdlib/_socket.py` implementing
  `inet_aton(ip: str) -> bytes` and `inet_ntoa(packed: bytes) -> str`
  via `java.net.InetAddress`, `class gaierror(UnknownHostException)`
  with a `str` message constructor and `getMessage()` override, and
  `class socket` holding a `java.net.Socket` with
  `connect(host, port)` (using `InetSocketAddress`), `send(data)`,
  `recv(size)` (blocking for the first byte then draining
  `InputStream.available()`), `close()`, and `settimeout(seconds)`
  (calling `setSoTimeout(seconds * 1000)`).
- Phase 2: added `Py2APK/stdlib/socket.py` importing `_socket`,
  defining `AF_INET: int = 2`, `AF_INET6: int = 10`,
  `SOCK_STREAM: int = 1`, and `SOCK_DGRAM: int = 2`, and re-exporting
  `inet_aton`, `inet_ntoa`, `gaierror`, and `socket`. Updated
  `Py2APK/stdlib_cache.py` (`_RUNTIME_CLASSES`, `_RUNTIME_SOCKET_METHODS`)
  and `ty-stubs/java/net.pyi` / `ty-stubs/java/io.pyi` with the required
  `java.net` and `java.io` signatures, and touched `Py2APK/stdlib`.
- Compiler fixes discovered while wiring `_socket` and `socket`:
  added `LocalType.reexports` in `Py2APK/compiler_j/types.py` and
  `Py2APK/compiler_j/indexer.py` so `socket.py` re-exports
  `_socket.gaierror` and `_socket.socket` directly (same JVM class),
  precomputed `colliding_class_names` (including root-level classes) in
  `Py2APK/compiler_j/base.py` for O(1) `_class_output_filename` in
  `Py2APK/compiler_j/module.py`, and resolved module-qualified class
  constructors (`socket.socket()`, `socket.gaierror(...)`) via
  `_resolve_type_name` in `Py2APK/compiler_j/calls.py`.
- PR #9 review fixes:
  added strict single-pass IPv4 validation (`0..255` four decimal
  octets) in `inet_aton` before `InetAddress.getByName`, 4-byte length
  validation in `inet_ntoa`, positive `int` range checks (`1..2147483`)
  in `settimeout`, negative-size rejection in `recv`, and `__enter__` /
  `__exit__` context-manager cleanup on `_socket.socket`. Updated the
  JVM loopback test to reuse `_compile_and_assemble`, use
  `with socket.socket() as s:`, propagate server-thread errors via
  `AtomicReference<Throwable>`, and assert all validation and
  `gaierror` identity cases.
- Documented intentional slice departures: `settimeout(seconds: int)`
  and `recv(size: int)` omit `float | None`, non-blocking `0`, and
  optional `flags` because union types and default parameter values
  belong to later goals (`function-defaults`); `goals/README.md` marks
  `async-await-advanced` stale because the shared `compiler_j` files
  changed on this branch.
- Phase 3: extended `tests/test_cli_compile_stdlib.py` with
  `SocketLoweringTests` covering packaged resolution, `stdlib_cache`
  Jasmin assertions (`java/net/InetAddress`, `getstatic socket/AF_INET I`),
  table-driven rejection of unsupported APIs (`bind`, `listen`,
  `makefile`, `from socket import bind`), and a `java -Xverify:all`
  JVM loopback `ServerSocket` round trip. Updated `docs/covered.md`,
  `docs/not-covered.md`, and `ROADMAP.md`.

## Verification Results

- `just check`: exit 0, `ty check --error-on-warning Py2APK tests`
  passed.
- `just lint`: exit 0, `ruff check .` passed.
- `python3 -m unittest discover -s tests -p test_cli_compile_stdlib.py -v`:
  32 tests, OK.
- `python3 -m unittest discover -s tests -v`: 221 tests, OK.
- `ripwire . --quality-delta --legend=compact`: `gating="0"`.
- `ripwire . --doc-drift --legend=compact`: exit 0, `drift="0"`,
  `dated="0"`, `clean="56"`.
- `sila facts verify`: exit 0, 54 / 54 blocks verified (100% integrity).

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "socket",
  "prime": {
    "ran": true
  },
  "recall": [
    {"query": "stdlib java.net InetAddress Socket", "matches": 5},
    {"query": "exception subclass constructor UnknownHostException", "matches": 5}
  ],
  "memos": [],
  "lessons": [],
  "cases": [{"id": "fact_d365fd40"}],
  "facts_verify": {
    "exit_code": 0
  },
  "handoff": {
    "id": "hoff_08674ef8649e"
  }
}
```
