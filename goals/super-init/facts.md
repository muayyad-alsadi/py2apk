# Facts: Support super().__init__ on Java base classes

## Priority
Top-5 #1. This is a direct blocker for the pending `socket` goal:
`class gaierror(UnknownHostException)` needs a message constructor via
`super().__init__(message)`. It also unlocks `URLError` and `HTTPError`
for `urllib.request` and any class extending a Java throwable or library
base with a non-default constructor.

## Current state (verified)

- `Py2APK/compiler_j/module.py` `_compile_method` emits
  `aload_0; invokespecial {self.super_internal}/<init>()V` before every
  class constructor body. `_emit_default_constructor` emits the same
  no-arg super call. This is unconditional even when the user wrote an
  explicit `super().__init__(...)`.
- `Py2APK/compiler_j/calls.py` handles `super().method(...)` through
  `_is_super_call`. It resolves `node.func.attr` by name with
  `_find_method(self.super_internal, ...)`. Java constructors are stored
  in the catalog as `<init>`, so `super().__init__(message)` searches for a
  method literally named `__init__` and fails with an unknown super call.
- Project base class constructor metadata lives in
  `LocalType.constructor` and `LocalType.constructor_names`, not in
  `LocalType.methods`; a super constructor call to a project base needs
  that metadata path too. `_find_method` already walks catalog bases and
  interfaces; project base walking must be checked for `__init__`/`<init>`.
- `docs/covered.md` shows `super().onCreate(state)` works. `docs/not-covered.md`
  and `goals/urlopen/facts.md` record `super().__init__(msg)` as the
  blocker for `URLError`/`HTTPError`; the inbound handoff records the same
  blocker for `goals/socket/goal.md` `gaierror`.
- `Py2APK/stdlib_cache.py` `_runtime_catalog` includes
  `java/io/IOException` with `<init>(String)V` but does not include
  `java/net/UnknownHostException`. Stdlib files such as
  `Py2APK/stdlib/_socket.py` are compiled against this runtime catalog, so
  `gaierror` cannot bind `UnknownHostException` until that class and its
  message constructor are added (this goal adds that proof row and stub).
- JVM verifier rules: calling `<init>` twice on `this` is invalid. The
  implicit no-arg super call must be omitted when an explicit super
  constructor call is emitted, not emitted in addition to it.

## Design constraints and invariants

- Recognize `super().__init__(...)` as a constructor super call only when it
  is an expression statement that is the first statement of a class
  `__init__`. Reject it elsewhere (normal method, later statement, lambda,
  module function) with a clear source-location error.
- Map Python attribute `__init__` on a `super()` receiver to JVM name
  `<init>`. Resolve arguments against the base constructor signature:
  - Java base constructor: search the catalog `<init>` signatures of
    `self.super_internal` including inherited constructors and report the
    existing unknown/arity/type error style when no match exists.
  - Project base constructor: use its indexed `LocalType.constructor`,
    `constructor_names`, and constructor defaults rules where applicable;
    allow keyword arguments when parameter names exist.
- Emit exactly one super `<init>` invocation at the start of a constructor:
  - if the body starts with an explicit `super().__init__(...)`, emit the
    explicit call and skip the automatic no-arg call;
  - otherwise keep the existing automatic `invokespecial
    {super_internal}/<init>()V` behavior for source compatibility.
- Preserve `super().other_method(...)` behavior and argument ordering. Keep
  `> V` constructor return requirement and existing `self` rules.
- If a subclass has no explicit `__init__` and its base requires constructor
  arguments (no no-arg constructor exists), reject the generated default
  constructor with a clear error rather than emitting a verifier failure.
  Do not break existing classes whose bases have no-arg constructors.
- Apply `_reject_newer_api` to Java base constructor calls just like other
  constructor invokes; do not reject project base constructors.
- Add `java/net/UnknownHostException` with `<init>(Ljava/lang/String;)V`
  to `_runtime_catalog` and `ty-stubs/java/net.pyi` so stdlib exception
  subclassing compiles; add the class super row to the runtime catalog.
- Keep the compiler mixin/handler structure unchanged; edits stay in
  existing modules or a small helper, with no new dependencies.
- Tests need table-driven compile cases and JVM round-trip verification
  with `java -Xverify:all` when JDK/Jasmin are present; reject duplicate
  super calls, wrong arg types/counts, super init not first, and super init
  in non-constructor methods.

## Proof and rejection paths

- Compile tests using a synthetic alias-catalog base with only
  `<init>(String)V` verify exactly one `invokespecial .../<init>(String)V`
  and no extra no-arg `<init>()V`; verify `super().__init__()` emits one
  no-arg call.
- Project base class constructor tests verify positional and keyword args
  and cross-file base metadata; JVM test verifies `java.lang.Exception`
  subclass message via `super().__init__(message)` and rethrow/catch; test
  `Error(Exception)` with message remains intact.
- Rejection table covers explicit super call not first, super init in
  non-`__init__`, unknown base constructor, duplicate super call, missing
  args, wrong type, and implicit constructor whose base has no no-arg
  constructor.
- Update `docs/covered.md` (constructor chaining), `docs/not-covered.md`
  (remove outdated exception/subclass caveat if resolved), and `ROADMAP.md`.
