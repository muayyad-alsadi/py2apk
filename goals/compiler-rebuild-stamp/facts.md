# Facts: Compile again when the compiler changes, and after a failed stdlib build

## Measured

2026-12-25, found in the review of `async-pool` and `sequence-ordering`:
- A `.j` file that is newer than its source and older than the compiler is
  not compiled again: the list of sources to rebuild was empty.
- After a compile error in `Py2APK/stdlib/py2apk.py`, `_stale()` returned
  `False`, and the next runs used the old code with no message.

## Current state

- `_modified_sources` in `Py2APK/cli_compile.py` compares the times of the
  source, `apktool.yml`, and the cached stdlib Jasmin. It does not look at
  the compiler.
- `_stale` in `Py2APK/stdlib_cache.py` compares the time of the cache
  directory with the times of the stdlib sources only.
- A stdlib build deletes and writes `jars.db` in the cache directory before
  it compiles. That changes the time of the directory, also when the
  compile fails later.

## Constraints

- Do not compare "newer than" for the compiler. `pip install` can give files
  an old time, and a downgrade is also a change. Write a stamp in the output
  directory, and rebuild when the stamp is missing or different.
- The stamp is a hash of the `.py` files of `Py2APK/compiler_j` and of
  `Py2APK/stdlib_cache.py`. Make it one time for each process.
- Write the stamp last, and only after all files compiled.
- A project with no change must not become slower in a way that a user sees.
  Measure the second compile of `templates/kitchensink` before and after.
- Two processes can build the stdlib cache at the same time (worktrees and
  parallel tests share `~/.cache/py2apk/stdlib_j`). Build in a temporary
  directory next to the cache, and then rename it, so no reader sees half a
  cache.
- `touch Py2APK/stdlib` must still work.
- No new dependency.

## Git Pin Points
- goal created: `7931c01`
