# Plan: Non-blocking network with one `select` thread

Read [facts.md](facts.md) first. Start when `async-suspend` and
`aiohttp-client` are done.

## Phase 1 — Decide

- [ ] Run `sila prime` and record the time. Run `sila recall` for
      `Selector`, `SSLEngine`, and `HttpEngine`. Record each query and its
      match count.
- [ ] Measure 1, 20, 100, and 500 requests with the I/O pool of
      `async-suspend`, on the emulator. For each: connections open at one
      time (counted by the server), threads by name, memory, and the time
      from the first to the last reply. Use the method in "How to measure
      it" in `docs/asyncio-threads.md`. The JVM numbers are there. Write
      the numbers in `evidence.md`. They are the base for Phase 4.
- [ ] Try `HttpEngine` in one small app. Write down what it saves, and
      what old devices need.

## Phase 2 — Streams

- [ ] One `select` thread for the app. It starts with the first
      connection. A result goes to the queue of the pool.
- [ ] `open_connection`, `read`, `readline`, `write`, `drain`, and `close`
      on it, with TLS, DNS on the pool, and time limits. The public names
      and types stay.
- [ ] `templates/weather_builtin` works with no change.

## Phase 3 — HTTP for `aiohttp`

- [ ] Replace `_exchange` in `aiohttp.py`. All tests of `aiohttp-client`
      still pass.
- [ ] Add what facts lists: chunked, no length, a cut reply, connections
      that are used again, and a limit of connections with
      `TCPConnector(limit=100)`.
- [ ] `resp.content` reads from the network in pieces, so a large download
      does not fill the memory. `release()` and the end of `async with`
      close an unread body. `sock_read` is the limit for each piece.
- [ ] `session.ws_connect(url)`: `send_str`, `send_bytes`, `receive`,
      `async for`, ping and pong, and `close`. A server with text, bytes, a
      message in several frames, and a close from each side.

## Phase 4 — Verification

- [ ] **The main check: threads against connections.** Send 1, 20, 100, and
      500 HTTPS requests with `TCPConnector(limit=0)`, to a server that
      answers only when all are open. Count the threads by name while all
      are open. Pass: all N are open at one time, there is one `select`
      thread, our threads are not more than 22, and 500 connections use no
      more threads than 20. Use a host name, so that DNS is in the test.
      Run it on the JVM and on an emulator. If no device can start, write
      `Android: not run`.
- [ ] Keep the check for 20 and 100 as a test in `tests/test_aiohttp.py`, so
      that a later change cannot bring back one thread for each connection.
- [ ] The list screen: 20 items with 5 images each, from 3 hosts. One host is
      slow. The images of the other hosts do not wait for it.
- [ ] Put the new numbers beside the old ones in "Where we are now" in
      `docs/asyncio-threads.md`. The time of one `await` is not a pass
      condition.
- [ ] Tests for a server that sends one byte at a time, stops in the
      middle, sends nothing, or has a wrong certificate.
- [ ] Update `docs/asyncio-threads.md`, `docs/covered.md`,
      `docs/not-covered.md`, and `ROADMAP.md`. Run
      `ripwire . --doc-drift --legend=compact` until `drift="0"`.
- [ ] Run `just check`, `just lint`, `just test` with
      `tests/test_pythonic_types.py` and each test file of this goal, and
      `ripwire . --quality-delta --format=lines`. Do not run the full
      suite. Fix all failures.
- [ ] Record at least one `sila memo`, `lesson`, or `case` for a file of
      this goal. Run `sila facts verify`, and record the exit code and the
      violation delta. Write `goals/async-nio/evidence.md` with
      `Verdict: PASS` on its own line and a `sila/memory-writes/v1` block.
- [ ] Clean up what this goal made. `sila clean --repo --dry-run` reports
      nothing from this goal. Run `sila handoff "<summary>" --open="..."`
      and record the ID.

## Phase 5 — Closure

- [ ] Check all completed tasks in `goals/async-nio/plan.md`.
- [ ] Run `sila gate` before the commit.
- [ ] Commit with `(goals/async-nio/goal.md)` under `feat:`.
- [ ] Certify: `sila goals certify async-nio --evidence=goals/async-nio/evidence.md`,
      or `sila goals audit async-nio`.
- [ ] Run `sila goals`, commit the receipts, and check that
      `sila goals --json` reports `status: "implemented"`,
      `verification_status: "verified"`, `unverified_count: 0`, and that
      `git status` is clean.
