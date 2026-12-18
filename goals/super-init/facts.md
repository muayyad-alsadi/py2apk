# Facts: Support super().__init__ on Java base classes

## Priority
Top-5 #1. This is a direct blocker for the pending `socket` goal:
`goals/socket/plan.md` needs `class gaierror(UnknownHostException)` with a
`str` message constructor that calls `super().__init__(message)`. This goal
also removes the constructor blocker for `URLError` and `HTTPError` in a
later `urllib-errors` goal. It does not ship `URLError` or `HTTPError`.
`docs/not-covered.md` still lists those names as out of scope.

## Current state (verified)

- `Py2APK/compiler_j/module.py` `_compile_method` emits
  `aload_0; invokespecial {self.super_internal}/<init>()V` before every
  class constructor body. `_emit_default_constructor` emits the same
  no-arg super call. This is unconditional even when the user wrote an
  explicit `super().__init__(...)`.
- `Py2APK/compiler_j/calls.py` handles `super().method(...)` through
  `_lower_super_call`. It resolves `node.func.attr` by name with
  `_find_method(self.super_internal, ...)`. Java constructors are stored
  in the catalog as `<init>`, so `super().__init__(message)` searches for a
  method literally named `__init__` and fails with an unknown super call.
- `_find_method` and `_search_method` walk catalog bases and interfaces.
  `_bound_constructor` also uses `_find_method` for Java classes. Java
  constructors are not inherited. Constructor lookup must inspect only the
  direct class's `catalog.methods(owner, "<init>")` rows.
- Project base class constructor metadata lives in
  `LocalType.constructor`, `constructor_names`, and `constructor_defaults`,
  not in `LocalType.methods`. Dataclass bases store their generated
  constructor parameters, names, and defaults there. A project base with no
  matching constructor must reject; do not fall back to its parent.
- `_lower_super_call` has a lambda and synthetic-body branch that uses
  `_super_bridge`. A bridge cannot call `<init>`, because `<init>` requires
  an uninitialized `this`. Reject `super().__init__` in lambdas, nested
  functions, generator or async synthetic bodies, and non-`__init__`
  methods before that branch.
- `_compile_method` emits the implicit super call before the body. The
  compiler needs a field such as `_pending_super_init: ast.Call | None`. Set
  it only around the first statement of the current `__init__`, and clear it
  in a `finally` block. Then `calls.py` accepts exactly that node and rejects
  duplicate, later, nested, and misplaced calls.
- `Py2APK/stdlib_cache.py` `_runtime_catalog` includes
  `java/io/IOException` with `<init>(String)V` only. It has no no-arg
  constructors for `Throwable`, `Exception`, `RuntimeException`, or
  `IOException`, and it has no `java/net/UnknownHostException`.
  `class Error(Exception)` in `Py2APK/stdlib/py2apk.py` has no explicit
  `__init__`, so validation of implicit no-arg calls needs an `Exception`
  no-arg row.
- `docs/covered.md` shows `super().onCreate(state)` works. `docs/not-covered.md`
  lists `URLError` and `HTTPError` as out of scope; it does not claim that
  `super().__init__` is unsupported.
- JVM verifier rules: calling `<init>` twice on `this` is invalid. The
  implicit no-arg super call must be omitted when an explicit super
  constructor call is emitted, not emitted in addition to it.

## Design constraints and invariants

- Accept only a zero-arg `super()` receiver. `super(Cls, self)` stays
  rejected. Recognize `super().__init__(...)` only as a bare expression
  statement that is the first statement of a class `__init__`. Reject it
  elsewhere with a clear source-location error: assignment, return, later
  statement, duplicate call, non-`__init__` method, lambda, and nested
  function. Reject before any bridge path is taken.
- Resolve constructors by direct class only:
  - Java base: select `<init>` signatures from `self.super_internal` only.
    Use the existing overload, keyword, arity, and type rules. Apply
    `_reject_newer_api` to the selected Java base constructor. Do not search
    inherited catalog constructors.
  - Project base: build the signature from the direct base's
    `LocalType.constructor`, `constructor_names`, and
    `constructor_defaults`. Support positional and keyword arguments, and
    defaults for dataclass constructors. Reject if the direct base has no
    matching constructor, even when an ancestor does. Do not apply
    `_reject_newer_api` to project base constructors.
- Emit exactly one super `<init>` invocation at the start of a constructor:
  - if the body starts with an explicit `super().__init__(...)`, emit the
    explicit call and skip the automatic no-arg call;
  - otherwise keep the existing automatic `invokespecial
    {super_internal}/<init>()V` behavior after validating that zero-arg call.
- Preserve `super().other_method(...)` behavior and argument ordering. Keep
  the `> V` constructor return requirement and existing `self` rules.
- Validate an implicit no-arg super call for both `_emit_default_constructor`
  and an explicit `__init__` that has no first-statement `super().__init__`.
  - Project base: reject when the direct base constructor has parameters or
    requires arguments. Tell the user to call `super().__init__(...)`.
  - Java base: inspect direct `<init>` rows. If rows exist and none takes zero
    arguments, reject with a clear error. If the catalog has no `<init>` rows
    for that class at all, keep the current implicit emission for
    compatibility with synthetic catalogs that omit constructor rows.
  - Explicit `super().__init__()` still rejects when no zero-arg direct
    constructor exists, even for a catalog with no rows.
  - Do not break existing classes whose bases have no-arg constructors.
- Add `java/net/UnknownHostException` to `_RUNTIME_CLASSES` with super
  `java/io/IOException`. Add the missing constructor rows for
  `Throwable`, `Exception`, `RuntimeException`, `IOException`, and
  `UnknownHostException`: both no-arg and `String` forms where Java has them.
  Keep the existing `java/io/IOException` String row; add only missing rows.
- Update `ty-stubs/java/net.pyi` to import `IOException` and define
  `UnknownHostException(IOException)` with overloaded no-arg and `str`
  constructors. Add the no-arg `IOException` overload to
  `ty-stubs/java/io.pyi` to match the runtime catalog.
- Keep the compiler mixin and handler structure unchanged. Put shared
  constructor lookup logic in one small helper used by explicit super calls,
  implicit no-arg validation, and Java `new` constructor lookup. Add no new
  dependencies.
- Tests need table-driven compile cases and JVM round-trip verification with
  `java -Xverify:all` when JDK and Jasmin are present.

## Proof and rejection paths

- Compile tests with a synthetic alias-catalog base that has only
  `<init>(String)V` verify exactly one
  `invokespecial .../<init>(Ljava/lang/String;)V` and no extra no-arg
  `<init>()V`. Verify `super().__init__()` emits one no-arg call. Verify a
  class with no base and a class whose base is an interface call
  `java/lang/Object/<init>()V`.
- Project base compile tests verify positional and keyword arguments,
  cross-file base metadata, dataclass base keyword and default arguments, and
  a multi-level project chain with one super call in each constructor. Test
  that a direct base without a matching constructor rejects even when its
  ancestor has one.
- JVM round-trip test verifies a `java.lang.Exception` subclass using
  `super().__init__(message)` passes `-Xverify:all`, can be thrown and
  caught, exposes the message through `getMessage()` from a Java driver, and
  leaves `Error(Exception)` working. Skip when JDK or Jasmin is absent.
- Rejection table covers: super init not first; duplicate super init; super
  init in a non-constructor method; super init in a lambda or nested
  function; super init in assignment or return; wrong argument count or type;
  unknown base constructor; keyword argument with no parameter names;
  explicit super init on a Java base with no matching constructor; missing
  no-arg base constructor for a generated default constructor and for an
  explicit `__init__` without super; and a Java base constructor newer than
  `minSdkVersion`.
- Runtime catalog proof compiles `class gaierror(UnknownHostException)` with
  `super().__init__(message)` against the cached stdlib catalog, checks the
  `UnknownHostException` superclass row, and checks the ty-stubs.
- Update `docs/covered.md` with constructor chaining and the direct base rules.
  Update `ROADMAP.md` where it lists this blocker. Leave `URLError` and
  `HTTPError` out of scope in `docs/not-covered.md`; this goal only removes
  their constructor blocker. Run `ripwire . --doc-drift --legend=compact`.

## Git Pin Points
- goal claimed: `35e776e`
- goal first verification passed: `88a1f03`
- goal last verification passed: `6121669`
