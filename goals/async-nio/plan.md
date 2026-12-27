# Plan: Non-blocking network with one `select` thread

Read [facts.md](facts.md) first. Start when `async-suspend` and
`aiohttp-client` are done. Commit after each phase with its tests green.

## Phase 1 — Baseline and TLS test harness

- [ ] Claim the goal lock (`sila goals claim async-nio`), run `sila prime`
      and record the time. Run `sila recall` for `Selector`, `SSLEngine`,
      and `nio`. Record each query and its match count.
- [ ] Build the TLS test harness: generate a temporary `localhost` cert in a
      temp dir (no key in git), add trust-store support to `_run_jvm_case` in
      `tests/_compile_helpers.py`, and configure `network_security_config`
      for the Android test app.
- [ ] Measure 1, 20, 100, and 500 requests with the I/O pool of
      `async-suspend` on the emulator (open connections, threads by name,
      memory, total time) using `docs/asyncio-threads.md` and record the base
      numbers in `evidence.md`.
- [ ] Run a small NIO+TLS proof on the JVM, API 35, and API 23 (connect, TLS,
      wrong hostname rejection, close while `select` waits). If API 23 cannot
      start, record the exact error text.

## Phase 2 — Streams and `Selector`

- [ ] Add JVM descriptors in `Py2APK/stdlib_cache.py` (declaring `flip`,
      `clear`, `position`, `limit` on `java/nio/Buffer`) and type stubs in
      `ty-stubs/java/nio/` and `ty-stubs/javax/net/ssl.pyi`.
- [ ] Implement the daemon `select` thread following every rule in "Design
      rules" in `facts.md` (single-owner key queue + `wakeup()`, one interest
      at a time, `NEED_TASK` on the 16-thread compute pool, API 21–23
      hostname verification fallback, single-flight DNS with <= 4 concurrent
      lookups, TTL cache, IP-literal bypass, multi-address fallback, cancel
      hooks on every NIO `Promise`).
- [ ] Implement full `StreamReader` / `StreamWriter` parity on `Selector`:
      `open_connection` (`ssl`, server_hostname, `limit`), start_tls,
      `read`, `readline`, `readexactly`, `readuntil`, `at_eof`,
      `async for line`, `write` (immediate send), `drain` (high-water
      backpressure), `writelines`, `write_eof`, `can_write_eof`,
      `is_closing`, `close`, `wait_closed`, get_extra_info.
- [ ] Delete the old write pool and close pool (and their plumbing) in
      `Py2APK/compiler_j/module.py` and `runtime.py`. Run `touch Py2APK/stdlib`.
- [ ] Verify `templates/weather_builtin` works unchanged and
      `just test tests/test_asyncio_streams.py` passes; commit Phase 2.

## Phase 3 — Streaming HTTP/1.1 and WebSockets for `aiohttp`

- [ ] Replace `_exchange` in `Py2APK/stdlib/aiohttp.py`, preserving cookies
      (`_cookie_header_for`, `_store_cookies`), `proxy=` (HTTP absolute-URI
      and HTTPS/WSS `CONNECT` via `start_tls`), `trust_env`, Android
      `NetworkSecurityPolicy` cleartext checks, `Accept-Encoding`, empty
      `POST`, error classes, and timeouts (`connect`, `sock_connect`,
      `sock_read`, `total`). Delete dead `aiohttp`-only helpers in
      `Py2APK/stdlib/requests.py` (`_ConnectionCancel`, deadline,
      `skip_ip_cookies`).
- [ ] Harden HTTP/1.1 parsing: `1xx` replies, bodiless `HEAD`/`204`/`304`,
      chunk extensions and trailers, header size limit, reject
      `Content-Length` + `chunked` or conflicting lengths, reject CRLF in
      outgoing headers, raise `ClientPayloadError` on cut replies.
- [ ] Implement streaming `resp.content` (`read`, `readline`, `readexactly`,
      `readuntil`, `readany`, `iter_chunked`, `iter_any`, iter_lines,
      `at_eof`, `async for`), streaming `Inflater` for `gzip`/`deflate`,
      `data=` async generator chunked uploads, and lazy-cached
      `read()`/`text()`/`json()`. Ensure `total` runs until body ends,
      redirects / `raise_for_status` / cancel / `aiohttp.request` free their
      connection, and unread body after release raises `ClientConnectionError`.
- [ ] Implement `TCPConnector(limit=100, limit_per_host=0, ttl_dns_cache=10,
      keepalive_timeout=15, force_close=False, ssl=None)` and
      `ClientSession(connector=...)`: idle-socket EOF eviction on `Selector`,
      pool shutdown on `ClientSession.close()`, and 1 retry on stale idle
      socket ONLY for idempotent methods (`GET`, `HEAD`, `OPTIONS`, `TRACE`,
      `PUT`, `DELETE`).
- [ ] Implement complete `session.ws_connect(url)` (`ws://` and `wss://`):
      `WSMsgType`, `WSMessage`, `WSServerHandshakeError`, `Sec-WebSocket-Accept`,
      random client mask per frame, bad UTF-8 error, fragmented frames,
      `send_str`/`send_bytes`/`send_json`, `receive`/`receive_str`/
      `receive_bytes`/`receive_json`, `async for`, ping/pong, `heartbeat`,
      `protocols`, `close_code`, `max_msg_size`, and a hand-written WS test
      server (no host `aiohttp`).
- [ ] Update `ty-stubs/aiohttp.pyi` and `ty-stubs/requests/__init__.pyi`, run
      `touch Py2APK/stdlib`, verify `just test tests/test_aiohttp.py`, and
      commit Phase 3.

## Phase 4 — Verification

- [ ] **Main check (threads vs connections):** 1, 20, 100, and 500 HTTPS
      requests with `TCPConnector(limit=0)` (`sock_connect` and `total` =
      300 s) using a hostname: all N open at once, 1 `select` thread, total
      threads <= 22, 500 uses no more threads than 20, idle CPU while
      waiting, record memory per connection. Run on JVM and emulator (or
      write `Android: not run`). Keep 20 & 100 in `tests/test_aiohttp.py`.
- [ ] **Stress, cancellation, and security tests:**
      - 100 distinct hostnames: <= 4 DNS threads.
      - 500 requests with 50% seeded random cancels: 0 leaked sockets/tasks.
      - List screen (20 items x 5 images across 3 hosts, 1 slow host).
      - Slow/1-byte server, cut reply, conflicting `Content-Length`/`chunked`,
        wrong TLS cert/hostname, stale idle keep-alive socket, streaming
        large body + gzip, `HEAD`/`204`, proxy `CONNECT`, `wss://` concurrent
        send/receive + `heartbeat`.
      - UI thread start + cancel under `StrictMode`; `requests`, `urlopen`,
        and `to_thread` regression checks.
- [ ] Update `docs/asyncio-threads.md`, `docs/covered.md`,
      `docs/not-covered.md`, and `ROADMAP.md`; run
      `ripwire . --doc-drift --legend=dict` (zero new drift).
- [ ] Run `just check`, `just lint`,
      `just test tests/test_pythonic_types.py tests/test_asyncio_streams.py tests/test_aiohttp.py tests/test_requests.py tests/test_urlopen.py`,
      and `ripwire . --quality-delta=BASE.. --format=lines`. Do not run
      `just full-test`.
- [ ] Record a grounded `sila case` or `lesson`, run `sila facts verify`,
      write `goals/async-nio/evidence.md` with `Verdict: PASS` and
      `sila/memory-writes/v1`, run `sila clean --repo --dry-run`, and run
      `sila handoff`.

## Phase 5 — Closure

- [ ] Check all completed tasks in `goals/async-nio/plan.md`.
- [ ] Run `sila gate`, commit final verification/docs under `feat:` with
      `(goals/async-nio/goal.md)`, certify via `sila goals certify`, run
      `sila goals`, commit receipts, and verify `sila goals --json` reports
      `implemented`, `verified`, `unverified_count: 0`, and clean `git status`.
