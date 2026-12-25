# Internal build layout

A generated project separates authored input from disposable build output:

- `AndroidManifest.xml` is the authored manifest and source of truth.
- `src/` contains authored Python-like source and is the source of truth.
- `apktool.yml` contains the authored apktool configuration.
- `res/`, `assets/`, `AndroidManifest.xml`, and `apktool.yml` are authored.
  Apktool reads them from the project root. It ignores `src/`, `jars/`, and
  `.py2apk/`.
- `.py2apk/` holds Jasmin, class files, and the dex scratch. It may be
  deleted. `classes.dex` is written at the project root because apktool only
  packs root files whose names end in `.dex`. Apktool writes `build/` and
  `dist/` beside it.

`py2apk init` copies the selected template recursively.

The `py2apk compile` discovery pass validates `AndroidManifest.xml` and
`src/`; creates `.py2apk/j/`; recursively scans `src/**/*.py`; and selects a
source when its corresponding `.j` file is missing or older. `cli_compile.py`
shows each current source through a `tqdm` progress description and calls
`compiler_j.compile_py2j(source, output)`. The backend uses Python's built-in
`ast` module and assumes fully typed input. It implements the language subset
used by the bundled templates. Android and library signatures come from
the jars, not from tables in the compiler.

`index_jar` writes the classes of one jar to `<jar>.sqlite` beside the jar in
`~/.cache/py2apk/`, one time for all projects. `jars.db` in a project only
lists the jars, in class path order. `JarCatalog.of_project` opens the index of each
listed jar and asks them in that order. It does not use SQLite `ATTACH`,
because that stops at 10 databases. `INDEX_VERSION` is in `PRAGMA
user_version`: increase it when the schema or the content changes, and each
index is written again at its next use. A `jars.db` from an older version
has a copy of all classes. The compiler still reads it, and the next
`py2apk fetch_jars` makes it small.

API levels live in `android.api.sqlite` beside the cached `android.jar`,
built by `fetch_platform` from `data/api-versions.xml` in the platform zip.
Class introduction levels use the reserved member key `API_CLASS_MEMBER`
(`<class>`), and `write_api_table` stamps SQLite `PRAGMA user_version` with
`API_TABLE_VERSION` so `fetch_platform` rebuilds stale cached API tables
from the cached platform zip without network access. `JarCatalog.of_project`
opens that file for a platform jar only.
`compile_project` reads `minSdkVersion` once from `apktool.yml` and passes
it to `compile_py2j`, where `_find_method`, `_attribute`, `_type_of_attribute`,
and `_resolve_type_name` reject catalog invokes, static field reads, and
platform class references whose `since` exceeds it. `ensure_stdlib_jasmin`
compiles the shared stdlib with the check off. Staleness includes
`apktool.yml`'s mtime, so lowering `minSdkVersion` rebuilds the `.j` outputs.

`--checked-int` of `compile` and `build` goes to `compile_py2j` in the frozen
dataclass `Target`, beside the minimum API. `.compiler_stamp` holds the option,
so a change of the option compiles all sources again.

Command implementations follow `Py2APK/cli_<COMMAND>.py`; `Py2APK/cli.py`
contains only argument parsing and dispatch. The current modules are
`cli_setup.py`, `cli_init.py`, `cli_fetch_jars.py`, `cli_fetch_platform.py`,
`cli_compile.py`, `cli_build.py`, `cli_stubs.py`, and `cli_check.py`.
Compiler backends follow
`compiler_<target>.py`; the Jasmin backend is `Py2APK/compiler_j`, while a future
direct Smali backend would be `compiler_smali.py`.

`py2apk build [DIRECTORY]` is the full pipeline. It calls `fetch_jars` when
`jars.db` is missing, and also when a recorded platform jar or dependency
symlink is missing or broken. `fetch_jars` fetches the platform stub first,
and skips that download when `android.jar` is already cached. `build` calls
`fetch_platform` again before R8 if that file is still absent. It then
invokes `compile_project()` before running external tools, and performs
these stages in order:

1. Jasmin assembles all `.py2apk/j/**/*.j` files into
   `.py2apk/classes/**/*.class`.
2. R8 shrinks those classes and the direct and transitive dependency jars into
   `.py2apk/dex/classes.dex`. A large app also gets `classes2.dex` and so on.
   R8 reads the jars, not dex files, and `fetch_jars` does not dex them.
   `--min-api` is `minSdkVersion`. A missing or invalid value stops the build.
   Platform rows in `jars.db` are `--lib` inputs. A missing dependency jar
   stops the build and tells you to run `py2apk fetch_jars`.
   `--no-data-resources` keeps the output to dex files only.
3. The build removes the old `classes.dex` and `classesN.dex` files from the
   project root, then copies all new ones there, where apktool expects them.
   A root `classes*.dex` that is a symlink or a directory stops the build
   before it removes a file.
4. Apktool builds the project directory and writes the unsigned APK named
   by `apktool.yml`'s `apkFileName` under `dist/`.
5. uber-apk-signer signs that APK with `~/.local/share/py2apk/default.keystore`
   and the build moves the result to `dist/<name>.signed.apk`.

`apkFileName` is still the apktool output. The installable file is the
`.signed.apk` beside it. Do not discover the result with `dist/*.apk`:
both the unsigned and signed files remain there.

The build recreates `.py2apk/classes/` and `.py2apk/dex/` each time so stale
JVM or DEX artifacts cannot leak into an APK. It leaves `.j`, `.class`,
`.dex`, and APK stages available for inspection when diagnosing a failure.
Commands stop at the first non-zero subprocess status.

`py2apk setup` retrieves apktool, Jasmin, R8/D8, and uber-apk-signer into
`~/.cache/py2apk` and symlinks them into the toolchain directory. Jasmin and
R8 use the Maven cache. Apktool 3.0.3 and uber-apk-signer 1.3.0 are not on
Maven Central, so those two are cached from their GitHub release URLs. The
default destination is `jars/` beside the first writable asset `templates/`
directory; `--dst` overrides that path. Setup also creates
`~/.local/share/py2apk/default.keystore` when that file is absent.

Build selects the first existing JAR directory from `PY2APK_JARS`, the project,
and source/installed asset locations. That directory is treated as one complete
unit rather than combining partial toolchains from several locations. If the
three build JARs or uber-apk-signer are unavailable, the error names the
selected directory and prints the matching `py2apk setup -d ...` command.
`build` then signs with the setup keystore.

The incremental compile pass compares source and Jasmin modification times.
A source is compiled when `.py2apk/j/.../Name.j` is missing or older than
`src/.../Name.py`. `py2apk compile` scans the whole tree; it does not take
a single input and output path.

Timestamp checks are only a rebuild optimization. Missing `.py2apk` files
must always be regenerated. Authored files stay at the project root.

## R8 keep rules

`Py2APK/r8_rules.py` parses `AndroidManifest.xml` with `defusedxml` and writes
sorted `-keep class <name> { *; }` rules to `.py2apk/r8.pro`.
`manifest_component_classes` collects `<application>` reflection attributes,
direct component `android:name` values, and `<activity-alias>`
`android:targetActivity` values. `write_r8_config` writes the generated rules
and appends an optional root `proguard-rules.pro` file verbatim.
The manifest and `proguard-rules.pro` must be regular files, not symlinks,
of at most `MAX_INPUT_BYTES` (1 MiB). `.py2apk` and `.py2apk/r8.pro` must not
be symlinks. An unsupported XML encoding is a `ValueError`. An existing `r8.pro`
that differs, even a larger one, is replaced.

After the manifest rules comes one default rule, also when the manifest has no
component. It keeps each `android.view.View` subclass that has the
`(Context, AttributeSet)` constructor, because R8 does not read layout files.

`py2apk build` calls `write_r8_config` before R8 and passes `.py2apk/r8.pro`
with `--pg-conf`. A bad manifest or override stops the build before R8. R8
writes `.py2apk/r8-mapping.txt`. The build removes the old mapping file first,
and removes a partial one when R8 fails. That path must not be a symlink or a
directory.

`py2apk build --debug` passes `--debug --no-tree-shaking --no-minification`.
It does not write or read `r8.pro`, ignores `proguard-rules.pro`, and writes
no mapping file. So a broken keep rule cannot stop a debug build.
Debug keeps all library code, also code that names a class that is not in the
project. `--map-diagnostics:MissingDefinitionsDiagnostic error warning` makes
that a warning. Without it, the `weather_okhttp_gson` template does not build in debug.

In release, a missing class that the app can reach is an error. R8 9.4.24 reads
`META-INF/proguard/*.pro` from each dependency jar, also with
`--no-data-resources`. A library that ships no such rules can need `-dontwarn`
rules in `proguard-rules.pro`.

## Typecheck stubs

`py2apk check` calls `cli_stubs.write_stubs`, then `ty check` when `ty`
is on `PATH`. The writer emits one `<package>/__init__.pyi` per Java
package. A folder and not a
`<package>.pyi` file, because `android.content` has classes and also the
package `android.content.pm`. A nested class such as `AlertDialog.Builder`
is inside its outer class.

Projects share the stubs. `jar_stubs` writes the stubs of one jar in
`<jar>.stubs-<version>/` beside the real jar in `~/.cache/py2apk/`, one
time. It writes a temporary folder and renames it, so two processes cannot
see half of it. `_link_stubs` puts a link for each package in `typings/`.
When two jars have the same package, it makes a real folder with the two
stubs joined. `typings/.py2apk` lists the stub folders that the links use. The
links change when that list changes. The writer deletes only links and
the files that start with its own mark, so a stub that a person adds
stays. Increase `STUBS_VERSION` in `cli_stubs.py` when the text of the stubs
changes. A missing index exits with a `fetch_jars` hint.

A shared stub knows its own jar only. It cannot see if a class of another
jar is an interface. So the stub of each class `Name` has a second name
`_Name`, which is what a parameter of that type accepts: the class and, for
an interface, a matching function. A folder with no class of its own gets no
`__init__.pyi`, because `com` is also in `src`.

`ty` is not a project dependency. `shutil.which` finds the binary.
Without it, `check` still writes the stubs, then prints
`python3 -m pip install ty`.

Descriptors in the stub: `java.lang.String` is `str`, `Z` is `bool`,
`B`/`S`/`I`/`J` are `int`, `F`/`D` are `float`, `C` is `str`, `byte[]` is
`bytes`, other arrays are `list[...]`. `<init>` is `__init__`. Overloads
are separate `def` lines with `@overload`. `Throwable` is also a Python
`Exception`, so `raise` and `except` accept it. The stubs follow what the
compiler accepts:

| Java | Stub |
| --- | --- |
| A parameter of a class type | Accepts `None` too, but not with `@NonNull` |
| A `@Nullable` result | `T \| None` |
| `Integer`, `Long`, `Float`, `Double`, `Boolean` | `int \| None` and so on |
| A parameter of an interface type | Accepts a matching `lambda` too |
| A `CharSequence` parameter | Accepts `str` too |
| A `List` or `Map` parameter | Accepts a `list` or `dict` too |
| An `Object` parameter | `object`, so any value fits |
| An `Object` result, `findViewById` | `Any`, so a typed name can hold it |

`classfile.py` reads the null annotations by their last name, so
`android.annotation`, `androidx`, JetBrains, and JSpecify all work. The index
of a jar keeps one mark for each parameter and one for the result:
`!` is not null, `?` can be null, `.` is unknown. `@NullMarked` on a
class, an outer class, or `package-info` changes each `.` to `!`.

An app overrides a callback with its own parameter names. So the
parameters of an interface method, and of a method whose name starts with
`on`, `do`, `handle`, `dispatch`, or `should`, have no names in the stub.
Java overrides one overload, but Python asks for all of them. So a callback
with overloads, such as `onCreate`, accepts any override, and ty does not
check its parameters.

mypy was not picked. A plugin cannot create `android.widget` before a
file is found. A launcher can patch `FindModuleCache` and
`FileSystemCache.read`, serve class shells from sqlite, and fill
signatures with `get_attribute_hook`. That patch is private, it has to
invent constructors and base classes, and the incremental cache has to
stay off. The same `TextView.setText` answers come from the stub.
`android.widget` at 3,068 methods is about 134 KB and checked in 0.09 s.
The whole platform in one imported module was 2.4 MB and 0.75 s.
