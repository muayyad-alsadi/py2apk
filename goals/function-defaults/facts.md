# Facts: Support default parameter values on functions and methods

## Priority
Top-5 #2. `ROADMAP.md` explicitly names `function-defaults` as the next
`urllib.request.urlopen` follow-up slice for `timeout=`. Default values
also unlock many stdlib and library APIs in the typed subset.

## Current state (verified)

- `Py2APK/compiler_j/module.py` `_function_signature` and
  `_method_signature` validate parameter shapes and annotations but do not
  inspect `node.args.defaults`. Default expressions are currently ignored:
  the function/method signature still requires all parameters, and calls
  with omitted arguments fail arity/keyword checks.
- `Py2APK/compiler_j/indexer.py` `_index_functions` and `_index_class`
  use `_annotated_parameters(item.args.args, ...)` and do not record
  defaults. `LocalType` already has `constructor_defaults` for dataclass
  constructors; `_MethodSignature` carries `parameter_names` but no default
  map.
- `Py2APK/compiler_j/calls.py` has `_ordered_named(..., defaults)` and
  `_resolve_ordered_slots` used for dataclass constructor default filling
  and named Java/dataclass call arguments. Project call resolution does not
  supply recorded defaults today. `_best_signature` requires equal
  parameter and argument lengths for positional calls, `_select_keywords`
  orders keywords without defaults, `_ordered_exprs` orders call arguments
  without defaults, and `_emit_constructor` reads
  `local.constructor_defaults` for dataclasses.
- Several helpers rebuild `_MethodSignature`: `module.py`
  `_class_member_signature`, `_promise_signature`, and
  `_bind_async_generators`; `indexer.py` builds async, generator, and
  context-manager signatures. A new defaults field is lost at any copy site
  that is not updated.
- Signature builders align `node.args.defaults` with the last N entries of
  `node.args.args`. Methods remove `self` before parameter collection, so a
  default on `self` must be rejected.
- Dataclass default rules live in `Py2APK/compiler_j/types.py`
  (`_dataclass_default_constant`, `_match_numeric_literal`) and support
  trailing literal defaults of supported scalar field types, including
  unary minus on numbers. Module constants use a similar literal model.
- `Py2APK/stdlib/urllib/request.py` currently defines
  `urlopen(url: str) -> HTTPResponse` with no `timeout` parameter.
  `goals/urlopen/facts.md` lists `timeout=` out of scope because general
  function defaults are not supported.
- `Py2APK/stdlib_cache.py` `_runtime_catalog` does not yet list
  `java/net/HttpURLConnection.setConnectTimeout(I)V` or
  `setReadTimeout(I)V`; `ty-stubs/java/net.pyi` lacks them too.
  Android `HttpURLConnection` provides both methods.

## Design constraints and invariants

- Only trailing positional defaults are supported. Defaults count aligns
  with the last N entries of `node.args.args`; a required parameter before a
  defaulted one is normal Python; a required after a default is a Python
  syntax error. Keyword-only parameters, `posonlyargs`, `*args`, and
  `**kwargs` stay unsupported.
- Default expressions must be literal constants matching the annotated
  parameter type. Use one shared helper based on the existing dataclass
  literal rule: int, float, bool, and str only, with unary minus for
  numeric literals. Reject bool used as int, int used as bool, non-literal
  expressions, names, calls, containers, bytes, `None`, mutable defaults,
  type mismatches, and unsupported descriptors (`double`, `long`, class,
  array, generic) with source-located errors. Do not evaluate default
  expressions in method bodies or emit definition-time side effects.
- Record defaults once in `_MethodSignature.parameter_defaults` as a map
  from parameter name to normalized `ast.Constant`. Keep the field at the
  end of the frozen dataclass. Preserve it through every signature copy,
  including async, generator, context-manager, and method wrappers. Keep
  `LocalType.constructor_defaults` for compatibility; populate it for
  explicit `__init__` and dataclasses, and copy it into the bound
  constructor signature so one map drives emission. Constructor defaults
  must work for cross-file constructors and project base calls.
- Support defaults through all project callable forms the compiler indexes:
  sync and async functions, methods, explicit constructors, generators, and
  context-manager functions. This is metadata propagation through shared
  signature helpers; it adds no new parameter syntax. Method default on
  `self` is rejected. Indexer alignment uses the full `args.args` list
  before annotation filtering.
- At project call sites (module function, static function, instance method,
  constructor, cross-file import), fill omitted trailing positional
  arguments and missing named keyword arguments from recorded defaults, in
  parameter order. Positional selection must allow fewer arguments than
  parameters when required parameters are satisfied; exact-arity matches
  stay first. Keyword selection must pass candidate defaults into
  `_order_arguments`. Fill an earlier default when a later keyword is
  supplied. Keep arity errors for too many args, unknown keywords,
  duplicated/overlapping keywords, and missing required args, preserving
  existing error text/style where tests assert it. Never apply defaults to
  Java catalog signatures or lambdas.
- Java method calls, lambdas, and expression lambdas keep their existing
  rules. A project function with defaults still uses `parameter_names` for
  keyword selection and overload-free resolution. Dataclass default
  behavior stays unchanged.
- `urlopen` first consumer:
  - add `timeout: int = 0` (milliseconds, not CPython seconds; 0 means no
    timeout; document the difference) and call `setConnectTimeout(timeout)`
    and `setReadTimeout(timeout)` on the `HttpURLConnection` before
    connecting or calling `getResponseCode()`;
  - add descriptors for `java/net/URLConnection.setConnectTimeout(I)V` and
    `setReadTimeout(I)V` to `_RUNTIME_METHODS` and `ty-stubs/java/net.pyi`
    under `URLConnection`; `HttpURLConnection` inherits both through
    `_RUNTIME_CLASSES`; negative values keep Java behavior;
  - keep scheme check, Accept-Encoding identity, status >= 400 IOException,
    and header/read/close behavior unchanged.
- `Py2APK/stdlib/urllib/request.py` is compiled via stdlib cache against
  `_runtime_catalog`; touch `Py2APK/stdlib` after editing it.
- Tests use table-driven compile cases and JVM round-trip with
  `java -Xverify:all` when JDK/Jasmin are available. Include rejection paths
  for non-literal/mismatched defaults, omitted required args, extra/keyword
  duplicates, unsupported parameter forms, and bad `timeout` types.
- Update docs/covered.md, docs/not-covered.md, and ROADMAP.md: mark
  `function-defaults` shipped, remove `timeout=` from the out-of-scope list,
  document 0-means-no-timeout and any remaining keyword/default gaps.

## Git Pin Points
- goal claimed: `35e776e`
- goal first verification passed: `347c01c`
- goal last verification passed: `b024dc1`
