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
- `Py2APK/compiler_j/calls.py` has `_ordered_named(...,
  defaults)` and `_resolve_ordered_slots` used for dataclass constructor
  default filling and named Java/dataclass call arguments. Project function
  and method call resolution in `_select_signature`/`_ordered_exprs` does
  not supply recorded defaults today. `_emit_constructor` uses
  `local.constructor_defaults` for dataclasses.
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
  parameter type, using the existing dataclass/module-constant literal
  rules (int, float, bool, str; unary minus for numeric literals). Reject
  non-literal defaults, mutable defaults, type mismatches, and unsupported
  annotations with source-located errors. Do not evaluate default
  expressions in method bodies or emit definition-time side effects.
- Record defaults on `LocalType` methods/functions and constructors, or on
  `_MethodSignature` if chosen consistently; index both same-file and
  cross-file project sources so callers can fill omitted arguments. Keep
  `constructor_defaults` compatible for dataclasses.
- At project call sites (module function, static function, instance method,
  constructor, cross-file import), fill omitted trailing positional
  arguments and missing named keyword arguments from recorded defaults, in
  parameter order. Keep arity errors for too many args, unknown keywords,
  duplicated keywords, and missing required args, preserving existing error
  text/style where tests assert it.
- Java method calls, lambdas, and expression lambdas keep their existing
  rules. A project function with defaults still uses `parameter_names` for
  keyword selection and overload-free resolution.
- `urlopen` first consumer:
  - add `timeout: int = 0` (0 means no timeout; document difference from
    CPython's None/socket default) and call `setConnectTimeout(timeout)` and
    `setReadTimeout(timeout)` on the `HttpURLConnection` before connecting;
  - add the two catalog descriptors to `_RUNTIME_METHODS` and
    `ty-stubs/java/net.pyi`;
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
