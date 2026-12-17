# Facts: Add non-blocking Java NIO transport for asyncio

## Architectural Invariants & Constraints
- Use Android API-1 Java NIO types only: SocketChannel, ServerSocketChannel, Selector, SelectionKey, ByteBuffer. Do not use AsynchronousSocketChannel or AsynchronousChannelGroup (API 26) for minSdk 23 projects.
- Keep this an internal runtime helper in Py2APK/stdlib (for example _asyncio_nio.py), compiled by ensure_stdlib_jasmin; add exact runtime catalog rows and ty-stubs.
- ByteBuffer/bytes conversions must preserve exact byte values and handle partial reads/writes, flip/compact, position/limit, and growable output buffers without assuming a single read fills the destination.
- Never block the selector thread; register OP_CONNECT/OP_READ/OP_WRITE on non-blocking channels and always cancel/close SelectionKey and channel resources deterministically.
- Provide thread-safe selector wakeup and completion handoff; propagate Java IOException/Throwable without swallowing it and keep all resources scoped to the caller.
- Touch Py2APK/stdlib after edits and verify stdlib cache compilation, ty-stubs, table-driven rejection paths, and optional JVM round-trip tests.

## File & Interface Contracts
- Relevant files:
  - `Py2APK/stdlib/_asyncio_nio.py`
  - `Py2APK/stdlib_cache.py`
  - `ty-stubs/java/nio.pyi`
  - `ty-stubs/java/nio/channels.pyi`
  - `tests/test_asyncio_nio.py`
  - `docs/covered.md`
  - `docs/not-covered.md`
  - `ROADMAP.md`

## Git Pin Points
- goal created: `b482a6e`
