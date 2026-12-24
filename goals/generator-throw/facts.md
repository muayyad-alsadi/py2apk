# Facts: Support `gen.throw(exc)` on generators

## Measured

2026-12-24, deferred from the `generator-close` multi-model critique:
- `gen.throw(exc)` does not compile today.
- `generator-close` introduces an exception injection slot on generator
  classes that resumes at the suspended `yield` label and throws into active
  `try`/`except`/`finally` handlers.

## Constraints

- Depends on `generator-close`; reuse its injection slot for `gen.throw(exc)`.
- If the generator catches `exc` and yields a value, `gen.throw(exc)` returns
  that yielded value; if it returns or exits, `StopIteration` is raised; if
  uncaught, `exc` propagates to the caller.
- Calling `throw()` on a fresh (state 0) or closed generator raises `exc`
  immediately without entering the body.
- No new dependency.

## Git Pin Points
- goal created: `870133d`
