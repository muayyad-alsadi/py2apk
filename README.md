# Py2APK - A cli tool to create Android Apps APK from python source tree

I hate heavy bloated IDEs, I hate Android Studio even more.

This is a cli tool that let you write your app in python-like syntax
Then build your apk directly from that code.

```sh
pip install py2apk-compiler
py2apk setup
py2apk init --template weather_okhttp_gson --pkg com.example.myweather --name "My First Weather App" myweather
cd myweather
py2apk build
```

* `py2apk setup` - set up the stable toolchain JAR files.
* `py2apk init` - create a new project by copying a packaged template.
  `--icon` is optional. `__PACKAGE__` and `__NAME__` in a template are replaced
  with `--pkg` and `--name`.
* `py2apk build` - from the project directory, fetch jars when `jars.db` is
  missing, compile changed sources, shrink them with R8, assemble the APK,
  and sign it. `--debug` keeps every class and every name. `--checked-int`
  raises `OverflowError` for an `int` or `long` result that does not fit.

The templates show the Python that compiles:

| Template | What it shows |
| --- | --- |
| `blank` | The smallest app: one class and one view |
| `helloworld` | Functions, defaults, a generator, `lambda` listeners |
| `chart` | Functions as values, `math`, a library from JitPack |
| `weather_okhttp_gson` | Common Java libraries, a dataclass, `async` and `await` |
| `weather_aiohttp` | `aiohttp`, `asyncio.gather`, GPS + permissions via `Promise` |
| `github_top` | Top GitHub repos cards with remote avatars via `aiohttp` |
| `kitchensink` | Many screens: dataclasses, JSON, context managers, callbacks |

`fetch_jars`, `fetch_platform`, and `compile` are the same stages `build`
runs. Use them when you want that stage by itself.

* `py2apk fetch_jars` - read `-r` (default `deps.txt`) and download those Maven
  jars plus their runtime transitives. Google Maven and Central are always
  searched. A `deps.txt` line `--extra-index-url URL` adds another repository
  before those two, the same way `requirements.txt` adds an index. `-R URL`
  does that from the command line. The `chart` template uses JitPack that way
  for MPAndroidChart. An `.aar` dependency contributes its `classes.jar`. The
  command also downloads the SDK platform stub for `targetSdkVersion`.
* `py2apk fetch_platform` - download only that platform stub.
* `py2apk compile` - find missing or stale Jasmin outputs for Python-like sources.
  It also has `--checked-int`.
* `py2apk check` - typecheck with ty after refreshing the stubs for the Java
  packages. ty is optional. See [docs/checking.md](docs/checking.md).

A new project has a `justfile`. `just check` finds type errors, `just lint`
runs ruff, and `just build` and `just install` put the app on a device. Run
`just` for the list. `just`, ty, and ruff are optional.

`fetch_jars` caches Maven files under `~/.cache/py2apk/maven/` and the platform
jar under `~/.cache/py2apk/platforms/<api>/`. Each cached jar gets a sibling
SQLite file of its public and protected members, in the same directory as the
Maven `.pom` when the artifact has one. That scan is reused until the jar
changes. An `.aar` with no `classes.jar` is skipped. The project `jars/`
directory receives symlinks to the dependency jars. `fetch_jars` does not dex
them. The platform stub stays in the cache. A small `jars.db` at the
project root lists the jars. The compiler reads the cached member files, so
projects do not copy them. `jars.kind` is `direct`, `transitive`, or `platform`. Compile
reads every kind. A later build passes the dependency jars and the app classes
to R8. The platform stub is passed to R8 with `--lib` so type lookup succeeds,
and it is not written into the dex. The toolchain jars from `setup` are not
dexed. Downloads use `aiohttp` with five concurrent
transfers when that package is already installed, and `urllib.request`
otherwise. `aiohttp` is not a required dependency.

`py2apk setup` caches Jasmin and R8 through the Maven cache at
`~/.cache/py2apk/maven/`. Apktool 3.0.3 and uber-apk-signer 1.3.0 are not
published to Maven Central, so those two are cached from their GitHub releases
under `~/.cache/py2apk/toolchain/`. The command symlinks all four into the
toolchain `jars/` directory. It also creates
`~/.local/share/py2apk/default.keystore` (alias `py2apk`, RSA 2048, PKCS12,
10000 days) and writes the password to `default.keystore.pass` beside it.
`XDG_DATA_HOME` overrides the directory. An existing keystore is left in place.

The command interface is available after installation as `py2apk`, or directly
from the repository root as `python3 -m Py2APK.cli`. `setup` retrieves
apktool, Jasmin, R8/D8, and uber-apk-signer. Without `--dst`, it finds a writable
Py2APK asset directory containing `templates/` and creates the sibling `jars/`
directory. Pass `-d JARS_DIR` or `--dst JARS_DIR` to choose it explicitly.
`compile` performs incremental source discovery and emits Jasmin for the
currently supported typed Python-like subset. `build [DIRECTORY]` does the
full project build: `fetch_jars` when `jars.db` is missing, or when the
platform jar or a dependency symlink is not a real file. `fetch_jars` fetches
the platform stub first and skips that download when it is already cached.
Then compile, Jasmin, R8, and apktool, then signs that APK with
`~/.local/share/py2apk/default.keystore`. The installable file is
`dist/<name>.signed.apk`, for example
`weather_okhttp_gson.signed.apk`. `init`
requires a destination that does not exist and recursively copies the
selected template into it. Templates are package data, so
this also works after `pip install --user py2apk-compiler`. The manifest,
`apktool.yml`, `res/`, and `assets/` stay at the project root, which is
the directory apktool builds. `.py2apk/` holds reproducible intermediates
and may be deleted.

## How does it work

`Py2APK/cli.py` owns argument parsing and dispatch. Each non-trivial command is
implemented in `Py2APK/cli_<COMMAND>.py`, such as `cli_setup.py`,
`cli_init.py`, `cli_fetch_jars.py`, `cli_compile.py`, and `cli_build.py`.

The command `py2apk compile` scans `src/` for missing or stale Jasmin targets and
uses Python's built-in AST to emit `.j` files under `.py2apk/j/`. Method and
field signatures come from the project's `jars.db`. The compiler supports the
small, fully typed language subset used by the bundled templates.

A few Python spellings are aliases onto `java.lang`. The Java call and the
Python alias emit the same Jasmin. `str(n)` and `String.valueOf(n)` are one
lowering. An f-string with no format spec becomes one `StringBuilder` (with Python text
`True`, `False`, and `None` for `bool` and `None`). F-string format specs
(fill, alignment, sign, `#`, `0`, literal or nested `int` width and precision,
`,`/`_` grouping, types `s`, `d`, `b`, `o`, `x`, `X`, `e`, `E`, `f`, `F`, `g`,
`G`, `%`, `c`, and `!s`/`!r`/`!a` conversions), literal-template `str.format`,
`str.format_map`, `format()` with a literal spec, and literal `%` formatting
(including `%(name)...` mappings and `*` width/precision) lower to
`String.format(Locale.ROOT, ...)` and `py2apk` helpers. `int`, `float`,
`double`, `len`, `abs`, `min`, and `max` resolve through `jars.db`, as do
`upper`, `lower`, `strip`, `startswith`, `endswith`, `find`, and `replace`
on `str`. A literal `split` and `join` lower too: the separator is a
constant, and `join` is not the full Python signature. When `==` or
`!=` compares a variable with a constant, Jasmin pushes
the constant first. An expression `lambda` implements an interface that
has one method, such as `Runnable`. A Java block lambda is a named
listener class. [docs/covered.md](docs/covered.md) shows one for
`okhttp3.Callback`.
Names that are not aliased, the `re` versus `java.util.regex`
differences, `java.net`, and those listener snippets are listed in
[ROADMAP.md](ROADMAP.md).

`py2apk build [DIRECTORY]` fetches jars when `jars.db` is missing, runs that
compiler, assembles the Jasmin into JVM classes, shrinks those classes and the
dependency jars into `classes.dex` with R8, asks apktool for the unsigned APK,
and signs it with uber-apk-signer. The file to install is
`dist/<name>.signed.apk`.
It selects the first existing JAR
directory from `$PY2APK_JARS`, the project's `jars/`, and the `jars/` sibling of
source or installed `templates/` assets. A selected directory is expected to
contain the complete toolchain, including `uber-apk-signer-*.jar`. If it does
not, the error prints the exact `py2apk setup -d JARS_DIR` recovery command. Set
`PY2APK_JARS=/path/to/jars` when the JARs live elsewhere.

See [docs/README.md](docs/README.md) for the language subset and the
generated directory layout.

## Shrinking with R8

`py2apk build` runs R8 in release mode. R8 removes the classes and methods
that the app does not use, and gives short names to the rest. The build keeps:

* each class that `AndroidManifest.xml` names
* each `android.view.View` subclass with the `(Context, AttributeSet)`
  constructor, because a layout file can name it

R8 cannot see a class that you load by name, for example with
`Class.forName`. Add a rule for it in `proguard-rules.pro` at the project root.
The build adds that file to the generated rules.

```text
-keep class com.example.LoadedByName { *; }
-dontwarn com.example.optional.**
```

R8 also reads the rules that a library ships in `META-INF/proguard/*.pro`
inside its jar. OkHttp and Gson ship such rules. A library without them can
refer to an optional class that is not in your project. Then R8 stops with
`Missing class`. If the app does not need that class, add a `-dontwarn` rule as
above.

`.py2apk/r8-mapping.txt` maps the short names to the original names. Keep it
to read a stack trace from that build.

`py2apk build --debug` does not remove or rename classes. It ignores
`.py2apk/r8.pro` and `proguard-rules.pro`, and writes no mapping file. A
missing class is only a warning. If an
app fails only in the default build, a keep rule is probably missing.

## Signing development APKs

Apktool assembles an APK but does not sign it, and Android will not install an
unsigned APK. `py2apk build` runs [`uber-apk-signer`](https://github.com/patrickfav/uber-apk-signer)
on that APK with `~/.local/share/py2apk/default.keystore` and writes
`dist/<name>.signed.apk`. Install that file:

```sh
adb install -r dist/weather_okhttp_gson.signed.apk
```

The same signer invocation, if you need to run it by hand, is:

```sh
java -jar /path/to/uber-apk-signer-1.3.0.jar \
  -a dist/helloworld.apk \
  --ks ~/.local/share/py2apk/default.keystore \
  --ksAlias py2apk \
  --ksPass "$(cat ~/.local/share/py2apk/default.keystore.pass)" \
  --ksKeyPass "$(cat ~/.local/share/py2apk/default.keystore.pass)"
```

This keystore is a local release-style key, not a store you should publish
with. Do not commit the keystore or its password file.

Android Studio is not required for either building or signing Py2APK projects.
If a release process uses Google's official tools, install only the Android SDK
command-line tools and Build Tools. `zipalign` is a platform-specific native
executable, not a JAR; `apksigner` is Java-based but is normally distributed as
part of the SDK Build Tools. For lightweight development without an SDK install,
`uber-apk-signer` bundles the alignment and signing workflow behind one command.
