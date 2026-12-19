# AGENTS.md

Operational guidance for humans and coding agents working in this repo: file
structure, commands, artifact policy, boundaries, current state.

## Language And Toolchain

This project is written in python-like syntax that compiles directly into Jasmin assembly then into Android APK using the command:

```sh
py2apk build
```

Run `just` for the list of tasks. After each change, run `just check` and
`just lint`, and leave both green. They need ty and ruff:
`python3 -m pip install ty ruff`. Do not edit or commit `typings/`.

This language calls Java and Android APIs. f-strings, `str`, `int`,
`float`, `double`, `len`, `abs`, `min`, and `max` are aliases onto
`java.lang`. A `lambda` with one expression can be a listener. For more
than one statement, call a method from the `lambda`.

An activity file must hold only its class. A file that has a function or
a constant is a module, and its classes move below the name of that
module. Then `.MainActivity` in `AndroidManifest.xml` does not find the
class. Put functions and constants in a file of their own, and import
them: `from .curves import points, wave`.

An `int` fits a `float` parameter without a cast. A `double` does not:
use `float(x)`. `Entry` in MPAndroidChart takes `float` values.
Dependencies are tracked in `deps.txt` which by default have access to google and maven central repos. You can add dependencies one dependency per line like this

```
com.squareup.okhttp3:okhttp:4.12.0
com.google.code.gson:gson:2.11.0
```

You can add 3rd party repos like this

```
--extra-index-url https://jitpack.io
com.github.PhilJay:MPAndroidChart:v3.1.0
```
