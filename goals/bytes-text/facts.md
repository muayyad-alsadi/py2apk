# Facts: Decode bytes as text

`bytes` compiles to a Java `byte[]` (`[B`), so it has no Java methods.
`data.decode(...)` is a compiler rewrite in `Py2APK/compiler_j/calls.py`,
like `str` methods. The `urlopen` goal calls
`decode("utf-8", errors="replace")`.

## Implementation Shape

- `_CallsMixin._call` and `_CallsMixin._type_of_call` in
  `Py2APK/compiler_j/calls.py` dispatch receiver type `[B` to
  `_lower_bytes_call` and `_type_bytes_call`.
- `_bytes_decode_mode` validates the call and returns `"REPORT"` or
  `"REPLACE"`.
- `_emit_bytes_decode` emits inline JVM instructions with no helper in
  `Py2APK/stdlib/py2apk.py`:
  1. `invokestatic java/nio/ByteBuffer/wrap([B)Ljava/nio/ByteBuffer;`
  2. `ldc "UTF-8"` and `invokestatic java/nio/charset/Charset/forName(Ljava/lang/String;)Ljava/nio/charset/Charset;`
  3. `invokevirtual java/nio/charset/Charset/newDecoder()Ljava/nio/charset/CharsetDecoder;`
  4. `onMalformedInput` and `onUnmappableCharacter` with
     `java/nio/charset/CodingErrorAction/REPORT` or `REPLACE`
  5. `swap`, `decode(Ljava/nio/ByteBuffer;)Ljava/nio/CharBuffer;`, and
     `CharBuffer/toString()Ljava/lang/String;`
- `Charset.forName("UTF-8")` is used instead of `StandardCharsets.UTF_8`
  so the bytecode works on Android API 1+ (not API 19+).

## Invariants

- Result type is `str` (`Ljava/lang/String;`).
- Accepted call forms: `data.decode()`, `data.decode("utf-8")`,
  `data.decode("utf-8", "replace")`, `data.decode("utf-8", errors="replace")`,
  `data.decode(encoding="utf-8", errors="strict")`, and `b"...".decode(...)`.
- Encoding must be a compile-time string literal for UTF-8. Current code
  checks exact `"utf-8"`; Phase 3 normalizes case and common Python
  aliases (`"UTF-8"`, `"utf8"`, `"utf_8"`) to `"UTF-8"`.
- `errors` must be a compile-time string literal `"strict"` (default) or
  `"replace"`. `strict` throws `CharacterCodingException` on malformed
  UTF-8. `replace` inserts `U+FFFD`.
- Compile-time rejections: non-UTF-8 encodings, dynamic encoding or
  `errors` expressions, other `errors` modes (such as `"ignore"`),
  more than 2 arguments, overlapping positional and keyword arguments,
  unknown or duplicate keywords, `**kwargs`, and any other `bytes` method.
- Out of scope: `str.encode`, `bytes(...)` constructor, `errors="ignore"`,
  and non-UTF-8 charsets.
- Depends on `byte-arrays`. Downstream consumer: `urlopen`. Sibling goals
  `byte-slice`, `gzip-decompress`, `print-call`, and `function-import`
  are independent of `bytes-text`.

## Git Pin Points
- goal claimed: `ddfdb29`
- goal first verification passed: `b8b5487`
- goal last verification passed: `cdb3dcd`
