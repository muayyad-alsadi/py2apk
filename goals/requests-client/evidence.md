# Evidence: Implement simple requests HTTP client over HttpURLConnection

Verdict: PENDING. Phase 4 is not finished. This file does not claim PASS.

## Done In Phase 4

- `tests/test_requests.py` has 9 tests. One program runs on the JVM, and
  the same program runs in CPython 3.15.2 with `requests` 2.34.2. Both
  outputs must match fixed text. The program covers `get`, `post`, `put`,
  `delete`, `options`, `head`, `Session`, `params`, `headers`, the body
  types, the 302, 307, and 308 redirects, gzip, HEAD with gzip, 204,
  a latin-1 charset, a repeated header, 404 and 500 with
  `raise_for_status()`, and `with`.
- Other tests: 301 and 303 methods, the 30-redirect limit, `Authorization`
  dropped for another port only, a POST that the server closes (one request
  on the server, `ConnectionError`), a read timeout, `patch` on the JVM, and
  the names of the error classes.
- `python3 -m unittest discover -s tests`: `Ran 353 tests`, `OK`.
- `just check`: exit 0. `just lint`: exit 0.
- `ripwire . --quality-delta`: `gating="0"`. The 13 rows are new test code
  (verbosity, duplication, one dead-code row). None of them gate.
- Docs: `docs/covered.md` has a `requests` section. `docs/not-covered.md`
  has the non-goals, with cookies and streaming first. `ROADMAP.md` has a
  `requests` paragraph. None of these three pages is in the drift report.

## Not Done

- Error rows with no test by their own name: `SSLError`, `ConnectTimeout`
  from a real connect, and `InvalidURL` by its own name (it is tested only
  through `RequestException`).
- `Session` methods other than `get`, and the wheel check for
  `Py2APK/stdlib/requests/exceptions.py`.
- The host comparison runs one shared program. It does not run every check
  in the plan.
- `ripwire . --doc-drift`: `drift="5"`, and all 5 are in
  `goals/aiohttp-client/plan.md`. That file was not changed here. The
  anchors name aiohttp classes that this repo does not define.

## Android

- Android: not run. No device or emulator was running for this work.
  The emulator was started and then stopped, at the user's request, before
  it booted. No app was built. Nothing here tests `patch` on Android.

## Deviations From The Plan

- Redirects: the plan says to drop the body only when the method becomes
  `GET`. The code drops the body on 301, 302, and 303 for any method, and
  keeps it on 307 and 308. CPython does the same, and a test covers `PUT`
  after 301.
- The module exports `MissingSchema`, `InvalidSchema`, and `InvalidURL` at
  the top level. CPython `requests` exports them only from
  `requests.exceptions`. The extra names are kept. Programs that run on
  both platforms must use `requests.exceptions`.

## Memory Writes

```text
sila/memory-writes/v1
lesson: requests test expects requests.MissingSchema at top level
  files: tests/test_requests.py
  result: recorded (grounded)
memo: the requests test runs one program on the JVM and on CPython
  files: tests/test_requests.py
  result: recorded (fact_4736b6fa)
facts: sila facts verify, exit 0
  active refs: 63 of 68 grounded, 13 missing
  violation delta: no baseline was taken, so no delta is reported
handoff: hoff_10b5e6e9126d
```
