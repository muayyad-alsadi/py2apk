# Facts: Shrink APKs with R8 release build

## Priority
This is the requested `r8_jar` goal: use R8 to shrink the produced APK
(tree shaking and release optimization). It depends on `r8-keep-rules`.

## Current state (verified)

- `py2apk setup` already retrieves R8/D8 9.4.24 from Google Maven as
  `com/android/tools/r8/9.4.24/r8-9.4.24.jar` (`Py2APK/cli_setup.py`
  `MAVEN_JARS`). `_find_toolchain` recognizes `r8-*.jar` as
  `_Toolchain.r8`. The jar is present in `jars/` and the cache.
