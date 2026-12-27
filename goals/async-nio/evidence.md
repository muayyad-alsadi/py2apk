# Evidence: Non-blocking network with one `select` thread (`async-nio`)

Verdict: PASS

## Implementation Summary

- **Phase 1 (Baseline & TLS harness)**: Added `_TlsCert` and `_temp_tls_cert`
  (ephemeral `openssl` + `keytool` PKCS12 truststore, no key in git) and
  `jvm_args` pass-through in `tests/_compile_helpers.py`. Verified NIO+TLS
  proof (connect, TLS GET, wrong hostname rejection, close while `select`
  waits) on OpenJDK 25 and Android API 35 (`emulator-5554`). Discovered that
  Android Conscrypt consumes non-empty `SSLEngine.wrap()` source buffers
  during handshake `NEED_WRAP` (fixed by passing `ByteBuffer.allocate(0)`).
  User instructed to use only `Medium_Phone_API_35` (`emulator-5554`) and not
  `Android6-Pixel-API-23`.
- **Phase 2 (`ed1ed2f`, Streams & `Selector`)**:
  - Added NIO/TLS/Zip/Security descriptors in `Py2APK/stdlib_cache.py`
    declaring `flip`, `clear`, `position`, and `limit` on `java/nio/Buffer`
    (not `ByteBuffer`) for Android API 21–28 ABI compatibility, plus type
    stubs in `ty-stubs/java/nio/`, `ty-stubs/javax/net/ssl.pyi`,
    `ty-stubs/java/security.pyi`, `ty-stubs/java/net.pyi`,
    `ty-stubs/java/util/`, and `ty-stubs/java/lang/__init__.pyi`.
  - Added `py2apk$Slots` (`slot_get`, `slot_set`, `slot_lock`) in
    `Py2APK/compiler_j/module.py`, `Py2APK/compiler_j/runtime.py`, and
    `Py2APK/stdlib/py2apk.py`; deleted the old `IoWrite` and `IoClose` pools
    and `submit_io_write` / `submit_io_close`.
  - Implemented the daemon `asyncio-select` thread (`_NioSelector`),
    single-flight DNS resolver (`_DnsResolver`, capped at 4 concurrent I/O
    lookups reusing the same I/O worker thread for queued hosts, TTL cache,
    IP-literal bypass, multi-address fallback, isolated waiter cancel),
    non-blocking `SSLEngine` TLS (shared lazy `SSLContext`, `NEED_TASK` on
    the 16-thread compute pool, API 21–23 `HostnameVerifier` fallback, zero
    idle ~16 KB TLS buffers), and full `StreamReader` / `StreamWriter` parity
    (`open_connection`, `start_tls`, `read`, `readline`, `readexactly`,
    `readuntil`, `at_eof`, `async for`, immediate `write`, high-water
    `drain`, `writelines`, `write_eof`, `can_write_eof`, `is_closing`,
    `close`, `wait_closed`, `get_extra_info`).
  - Verified `templates/weather_builtin/src/__PACKAGE__/http_client.py`
    compiles and passes unchanged.
- **Phase 3 (`02633c4`, Streaming HTTP/1.1 & WebSockets)**:
  - Replaced `_exchange` in `Py2APK/stdlib/aiohttp.py` with streaming NIO
    HTTP/1.1 over `asyncio` streams, deleting dead `aiohttp`-only helpers
    (`_ConnectionCancel`, `_Disconnect`, deadline plumbing, `skip_ip_cookies`)
    from `Py2APK/stdlib/requests.py` and `ty-stubs/requests/__init__.pyi`.
  - Hardened HTTP/1.1 parsing (`1xx` replies, bodiless `HEAD`/`204`/`304`,
    chunk extensions and trailers, 64 KB / 100-header limits, rejecting
    `Content-Length` + `chunked`, conflicting `Content-Length`, outgoing CRLF,
    and cut replies with `ClientPayloadError`).
  - Implemented streaming `resp.content` (`read`, `readany`, `readline`,
    `readexactly`, `readuntil`, `iter_chunked`, `iter_any`, `iter_lines`,
    `at_eof`, `async for`), streaming `Inflater` for `gzip` (with `CRC32` +
    length verification) and `deflate` (zlib + raw fallback), `data=` async
    generator chunked uploads, lazy-cached `read()`/`text()`/`json()`,
    `ClientConnectionError` on unread body after release, `trust_env`,
    Android `NetworkSecurityPolicy` cleartext check, and HTTP + HTTPS/WSS
    `CONNECT` proxy (via `start_tls`).
  - Implemented `TCPConnector` (global and per-host limits, keep-alive pool
    with `Selector` EOF eviction, 1 stale-socket retry for idempotent methods
    only, pool shutdown on `ClientSession.close()`).
  - Implemented complete RFC 6455 `ws_connect` (`ws://` and `wss://`) with
    `WSMsgType`, `WSMessage`, `WSServerHandshakeError`, `Sec-WebSocket-Accept`
    verification, per-frame `SecureRandom` masking, fragmented frames, strict
    UTF-8 validation, `max_msg_size`, `protocols`, `close_code`, `autoping`,
    and `heartbeat`.

## Measured Before vs After (`async-suspend` vs `async-nio`)

### OpenJDK 25 (HTTPS `https://localhost:<port>/`, `TCPConnector(limit=0)`)

| Requests | Before threads | Before peak open | After threads | After peak open | After mem (KB) | After time (ms) |
|---|---|---|---|---|---|---|
| 1 | 9 (`4 io, 1 timer, 4 pool`) | 1 | **10** (`4 io, 1 sel, 1 timer, 4 pool`) | **1** | 24,576 | 1,223 |
| 20 | 37 (`20 io, 1 timer, 16 pool`) | 16 | **22** (`4 io, 1 sel, 1 timer, 16 pool`) | **20** | 46,055 | 1,863 |
| 100 | 81 (`64 io, 1 timer, 16 pool`) | 27 | **22** (`4 io, 1 sel, 1 timer, 16 pool`) | **100** | 65,842 | 3,211 |
| 500 | 81 (`64 io, 1 timer, 16 pool`) | 44 | **22** (`4 io, 1 sel, 1 timer, 16 pool`) | **500** | 196,449 | 9,067 |

### Android API 35 (`emulator-5554`, HTTPS, `TCPConnector(limit=0)`)

| Requests | Before threads | Before mem (KB) | Before time (ms) | After threads | After mem (KB) | After time (ms) |
|---|---|---|---|---|---|---|
| 1 | 9 | 3,812 | 125 | **6** (`1 sel, 1 timer, 4 pool`; 10 w/ DNS) | 3,904 | 127 |
| 20 | 37 | 18,182 | 2,366 | **18** (`1 sel, 1 timer, 16 pool`; 22 w/ DNS) | 13,760 | 501 |
| 100 | 81 | 31,899 | 11,693 | **18** (`1 sel, 1 timer, 16 pool`; 22 w/ DNS) | 34,714 | 1,636 |
| 500 | 81 | 68,303 | 4,770 | **18** (`1 sel, 1 timer, 16 pool`; 22 w/ DNS) | 108,403 | 7,890 |

### Stress & Security Checks

- **100 distinct hostnames (`h0.invalid`..`h99.invalid`)**: `DNS100 done 100`,
  `max_ours=21` (`asyncio-io-*=4, asyncio-timer=1, py2apk-*=16`), `425 ms`.
- **500 requests with 50% seeded random cancels + 20x5 list screen**:
  `CANCEL500 ok=250 ce=250 total=500 list_imgs=100`, `max_ours=18`
  (`asyncio-select=1, asyncio-timer=1, py2apk-*=16`), `1,090 ms`, 0 leaked
  tasks or sockets.
- **Validation suite**: `just check` (PASS), `just lint` (PASS),
  `just test tests/test_pythonic_types.py tests/test_asyncio_streams.py tests/test_aiohttp.py tests/test_requests.py tests/test_urlopen.py` (PASS),
  `ripwire . --doc-drift --legend=dict` (0 drift in edited docs),
  `sila clean --repo --dry-run` (0 goal artifacts).

## Memory Writes

```json
{
  "schema": "sila/memory-writes/v1",
  "goal_slug": "async-nio",
  "prime": {
    "ran": true,
    "timestamp": "2026-12-27T10:18:36Z"
  },
  "recall": [
    {"query": "Selector", "matches": 5},
    {"query": "SSLEngine", "matches": 5},
    {"query": "nio", "matches": 5}
  ],
  "memos": [],
  "lessons": [
    {"id": "fact_aee90056"}
  ],
  "cases": [
    {"id": "fact_c5851806"}
  ],
  "facts_verify": {
    "exit_code": 0
  },
  "handoff": {
    "id": "hoff_b4291a39dece"
  }
}
```
