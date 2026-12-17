# Plan: Hook import _socket onto java.net

Blocked on `byte-arrays` and `module-constants`. Design is fixed in
[`facts.md`](facts.md). The subset can already call Java methods.
This goal adds the two modules, not a new alias table.

## Phase 1 — `_socket`

- [x] Add `Py2APK/stdlib/_socket.py`. `inet_aton(ip: str) -> bytes`
      and `inet_ntoa(packed: bytes) -> str` call `InetAddress`.
- [x] `class gaierror(UnknownHostException)` with a `str` message
      constructor.
- [x] `class socket` with a `java.net.Socket` field. Methods:
      `connect(host: str, port: int)`, `send(data: bytes) -> int`,
      `recv(size: int) -> bytes`, `close()`, `settimeout(seconds: int)`.
      `connect` uses `InetSocketAddress`. `settimeout` calls
      `setSoTimeout` with milliseconds.

## Phase 2 — `socket`

- [x] Add `Py2APK/stdlib/socket.py`. It imports `_socket` and
      defines `AF_INET: int = 2`, `AF_INET6: int = 10`,
      `SOCK_STREAM: int = 1`, and `SOCK_DGRAM: int = 2`.
      Re-export `inet_aton`, `inet_ntoa`, `gaierror`, and `socket`
      as the names on this module.
- [x] Register `java.net` and `java.io` classes/methods in
      `Py2APK/stdlib_cache.py` and `ty-stubs/java/{net,io}.pyi`, and
      add compiler support for module class re-exports, module-qualified
      class constructors, and collision-safe extra-class `.j` filenames.
- [x] `touch Py2APK/stdlib`.

## Phase 3 — Proof

- [x] Extend `tests/test_cli_compile_stdlib.py` so `import socket`
      resolves to the packaged file, `socket.inet_aton` emits
      `java/net/InetAddress`, and `socket.AF_INET` emits `getstatic`.
- [x] Run `python3 -m unittest tests.test_cli_compile_stdlib -v`,
      then `just check` and `just lint`.
- [x] Move the shipped names into `docs/covered.md`. Leave `ssl`,
      UDP, and `http.client` in `docs/not-covered.md`. Point
      `ROADMAP.md` `java.net` at this slice.
- [x] Write `goals/socket/evidence.md` with a standalone
      `Verdict: PASS` line.
