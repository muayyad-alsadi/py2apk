# Facts: Decode bytes as text

`bytes` is a Java array, so it has no methods. `data.decode` is a
compiler rewrite, like `str` methods. The sample calls
`decode('utf-8', errors='replace')`.

## Invariants

- Only the encoding `utf-8`.
- `errors` is `strict` or `replace`. Default is `strict`.
- `replace` uses `java.nio.charset.CodingErrorAction.REPLACE`.
- The result is `str` (`Ljava/lang/String;`).
- The helper lives in `Py2APK/stdlib/py2apk.py` if the call needs
  more than one invoke. A one-shot `String` constructor is enough
  for `replace`, because UTF-8 replacement is that charset's
  default on Android. `strict` must still fail on a bad sequence.
- Depends on `byte-arrays`.

## Git Pin Points
- goal claimed: `ddfdb29`
- goal first verification passed: `b8b5487`
- goal last verification passed: `b8b5487`
