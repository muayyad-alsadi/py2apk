# Evidence: Implement simple requests HTTP client over HttpURLConnection

Verdict: PASS

Every task in `plan.md` is checked. The checks below ran on the commit
that carries this file, plus the change in that commit.

## Android Check

- Device: `emulator-5554`, Android API 35 (`ro.build.version.sdk` 35).
  The emulator was started by the user.
- App: a scratch app from the `blank` template, with `INTERNET` and
  `usesCleartextTraffic="true"` in the manifest. It was built with
  `py2apk build` and installed with `adb install`. The host ran a test
  server on `127.0.0.1:8765`, reached with `adb reverse tcp:8765 tcp:8765`.
- The app ran `get`, `patch`, a `PUT` answered with 302, and a `POST`
  answered with 307. The server log has the requests the app sent:

  ```text
  GET  /echo?from=android            (get)
  PATCH /echo  body "p"              (patch: accepted on Android)
  PUT  /go/302/echo  body "u"        (302 answer)
  GET  /echo  no body                (PUT becomes GET after 302)
  POST /go/307/echo  body "v"        (307 answer)
  POST /echo  body "v"               (POST keeps method and body)
  GET  /done?ok=1
  ```

- The screen showed `done 200`. The test app was uninstalled afterwards,
  and the `adb reverse` rule was removed.

## Verification Results

- `python3 -m unittest discover -s tests`: `Ran 361 tests`, `OK`.
- `just check`: exit 0. `just lint`: exit 0.
- `sila gate`: 24 checks, all `PASS`. The `tests` check passed in 6m41s.
- `tests/test_requests.py`: one program, run on the JVM and on CPython
  3.15.2 with `requests` 2.34.2. Both outputs match fixed text.
  Covers the module functions, the `Session` methods, `params`, `headers`,
  the body types, the redirects 301 to 308, `Authorization` across ports,
  gzip, HEAD with gzip, 204, latin-1, a repeated header, 404 and 500, and
  `raise_for_status()`.
- `tests/test_requests_errors.py`: each error row with its own name, with
  `RequestException` as parent, and with the SSL and connect timeout
  cases. It also runs the `Session` verbs, `request()`, the URL rules
  (a space in the path, a list in `params`), the bad gzip body, and a wheel
  check. Each case runs on the JVM and on CPython where the host
  `requests` is installed.
- Wheel: `python3 -m pip wheel --no-deps --no-build-isolation` built
  `py2apk_compiler-0.5.1-py3-none-any.whl`. It contains
  `Py2APK/stdlib/requests.py` and `Py2APK/stdlib/requests/exceptions.py`.
- `ripwire . --quality-delta`: `gating="0"`.
- `ripwire . --doc-drift`: `drift="0"`. The aiohttp plan table now uses
  `aiohttp.` names, because those classes are not in this repo yet.
- `sila facts verify`: exit 0. Active references: 65 of 70 grounded.
  The 13 missing references are the same as before this phase. The
  delta in missing references is 0.

## Deviations From The Plan

- Redirects: the plan says to drop the body only when the method becomes
  `GET`. The code drops the body on 301, 302, and 303 for any method, and
  keeps it on 307 and 308. CPython does the same. A test covers `PUT`
  after 301.
- The module exports `MissingSchema`, `InvalidSchema`, and `InvalidURL` at
  the top level. CPython `requests` exports them only from
  `requests.exceptions`. Programs that run on both must use
  `requests.exceptions`.
- `py2apk check` is not claimed here. The docs do not describe it.

## Not Covered

- Android: one scratch app, one device, one API level. No other device.
- Real TLS: the SSL test uses `https://` against a plain HTTP server. It
  does not test a valid TLS server or certificate checks.
- The connect-timeout test uses `10.255.255.1`. It depends on the network
  that the test machine has.

## Memory Writes

```text
sila/memory-writes/v1
lesson: requests test expects requests.MissingSchema at top level
  files: tests/test_requests.py
  result: recorded (grounded)
memo: the requests test runs one program on the JVM and on CPython
  files: tests/test_requests.py
  result: recorded (fact_4736b6fa)
lesson: Android app: socket failed with EPERM on the emulator
  files: docs/covered.md
  result: recorded (grounded)
lesson: R8 produced no classes.dex for a module with a module-level constant
  files: templates/blank/src/__PACKAGE__/main_activity.py
  result: recorded (grounded)
facts: sila facts verify, exit 0
  active refs: 65 of 70 grounded, 13 missing
  violation delta: 13 missing before and after, so 0
handoff: hoff_10b5e6e9126d
```
