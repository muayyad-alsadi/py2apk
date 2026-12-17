# Facts: Hook import _socket onto java.net

`import _socket` is the hook, the same split CPython uses. The C
extension is replaced by a packaged module that calls `java.net`.
`javax.net.ssl` is a later `_ssl` goal, not this one.

## Current state (verified)

- `resolve_module` (`Py2APK/module_resolve.py`) searches project
  `src`, then `Py2APK/stdlib`, then the host stdlib. A C extension
  with no `.py` is a miss.
- Host `/usr/lib64/python3.12/socket.py` begins with `import _socket`
  and `from _socket import *`. `_socket` has no `.py`. Wildcard
  import is rejected in `_record_from_import`. That host file also
  imports `os`, `enum`, and uses `getattr`.
- A file at `Py2APK/stdlib/socket.py` is chosen before the host
  file. `Py2APK/stdlib/_socket.py` is the only `_socket` candidate.
- Module functions compile to `invokestatic` on the module class.
  `import math` is a compiler alias because those names are
  `java.lang.Math` methods. `_socket` names are ours, so this goal
  ships a real module. Do not add a `math`-style alias table.
- `raise` already accepts a throwable (`_raise_statement`). One base
  class is allowed. `class gaierror(UnknownHostException)` fits.
- `ROADMAP.md` `java.net` requires `Socket`, `InetAddress`, `URL`,
  and `HttpURLConnection`. Python spelling and Java spelling emit
  the same Jasmin. OkHttp stays a project dependency.

## Invariants

- Do not compile the host `socket.py`. The packaged file is the
  override.
- `inet_aton` / `inet_ntoa` call
  `java.net.InetAddress.getByName` and `getByAddress`. The packed
  form is `bytes` (`[B`), which `byte-arrays` provides.
- `AF_INET` and `SOCK_STREAM` are module constants from
  `module-constants`.
- `gaierror` extends `java.net.UnknownHostException`.
- The socket object holds a `java.net.Socket`. This slice is
  `connect`, `send`, `recv`, `close`, and `settimeout`. `bind`,
  `listen`, `accept`, UDP, and `makefile` stay out.
- After adding files, `touch Py2APK/stdlib`.
- `ssl`, `http.client`, and `requests` are later goals. `_ssl` will
  hook `javax.net.ssl` the same way.

## Git Pin Points
- goal claimed: `26ffa54`
- goal first verification passed: `df9f8ca`
- goal last verification passed: `666c36b`
