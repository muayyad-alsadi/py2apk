# Facts: Non-blocking network with one `select` thread

Read [docs/asyncio-threads.md](../../docs/asyncio-threads.md) first. It
has the study of all ways.

## Measured

2026-12-20, emulator with Android 35, and a local HTTPS server that
answered only when 100 connections were open:

- 100 tasks sent two HTTPS requests each. 200 of 200 were correct.
- 100 connections were open at one time, with one pool thread and one
  `select` thread.
- The time was the same as with 100 blocking threads: 8 to 9 s for both.
  The test setup was the slow part. Measure again with a faster server.

The test client was about 40 lines of Java. It had TLS with `SSLEngine`
and a check of the host name. It did **not** have what is below.

2026-12-27, commit `5574306`, OpenJDK 25, the I/O pool of `async-suspend`:
100 and 500 requests open only 64 connections, with 81 threads of ours. The
full table and the method are in
[docs/asyncio-threads.md](../../docs/asyncio-threads.md), "Where we are now".

## What is missing for real use

- **DNS.** `InetAddress.getByName` blocks. Run it on the I/O pool.
  `android.net.DnsResolver` is there since API 29 only. 100 images from one
  host must share one lookup. If not, 100 lookups start 64 I/O threads, and
  the threads grow with the connections again.
- **Time limits,** for the connection and for each read.
- **HTTP/1.1:** chunked replies, replies with no length, and connections
  that are used again. Gzip, redirects, and cookies are in `aiohttp.py`,
  above `_exchange`, and stay.
- **Writes** that wait when the socket is full.
- **TLS on old Android.** The check of the host name with
  `setEndpointIdentificationAlgorithm` needs API 24. Our `ssl` has the same
  limit now.
- **A cut reply** must be an error.
- **A limit of connections.** CPython `aiohttp` has 100. A test with more
  connections must use `TCPConnector(limit=0)`. If not, it measures the
  limit, and not the threads.

## Constraints

- All Java calls of the base path exist since API 21. `Selector` and
  `SSLEngine` are there since API 1.
- No new dependency.
- Our code never runs on the `select` thread, so one slow task cannot stop
  the network.

## Another way to check first

`android.net.http.HttpEngine` is an HTTP client of the platform that calls
back. It is there since API 34, and on Android 12 and 13 with S extension
7. It can save us all HTTP and TLS code on new devices, but old devices
need the other way too. It was not tested.

## Non-Goals

- Files and SQLite. They always block.
- HTTP/2 and a server.

## Git Pin Points
- goal created: `a84d388`
