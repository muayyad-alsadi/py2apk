# Type checking

`ty` is a soft dependency. `py2apk setup`, `init`, `fetch_jars`,
`compile`, and `build` run with no type checker. Install `ty` only when
you want `py2apk check` or editor diagnostics:

```sh
python3 -m pip install ty
```

Each project that `py2apk init` creates is ready for both tools:

```sh
python3 -m pip install ty ruff
just check   # find type errors
just lint    # find other mistakes, with ruff
just fix     # correct what ruff can correct
```

`just` lists the other recipes. `just check` first downloads the jars when
`jars.db` is missing or older than `deps.txt` or `apktool.yml`. Without
`just`, run the commands in the `justfile`.

Other installers are listed at
https://docs.astral.sh/ty/installation/. This package does not depend on it.

## What `py2apk check` does

From the project directory, after `py2apk fetch_jars`:

```sh
py2apk check
```

`check` does not compile, dex, or write an APK. It writes `.pyi` stubs
for every Java package in `jars.db`, about 8 MB, then runs:

```sh
ty check -q --extra-search-path typings --project . src
```

The stubs change only when `jars.db` changes. A clean project exits 0 and
prints nothing. Type errors still print. `-qq` is not used, because that
would hide them.

If `ty` is not on `PATH`, `check` exits non-zero and prints the pip
command above. `py2apk stubs` is the writer `check` calls. You do not
need to run it yourself.

## Settings and editors

`pyproject.toml` in the project has the settings. `py2apk` does not read
it. `ty`, `ruff`, and the editor do:

* `extra-paths = ["typings"]` is where `ty` finds the types of Android.
* `unused-awaitable = "ignore"`, because a call to an `async def` starts it.
  The app does not have to await it.
* `extend-exclude = ["typings"]`, because `ruff` lints `.pyi` files too and
  would rewrite the files that `check` wrote.

For a project from an older template, copy `justfile` and `pyproject.toml`
from a new project.

Run `just check` once so `typings/` exists. The editor does not
generate those files. Do not commit `typings/`.

### VS Code and Cursor

Install two extensions. `astral-sh.ty` typechecks `.py` files when you
open them. It bundles `ty` 0.0.104 and sets `python.languageServer` to
`None`, so Pylance is not a second server. `charliermarsh.ruff` lints
and can format on save. It bundles `ruff` and picks up `extend-exclude`
from `pyproject.toml`. Install the `ruff` command only if you want it
in a terminal: `python3 -m pip install ruff`.

To keep Pylance for hover and use `ty` only as a checker:

```json
{
  "python.languageServer": "Pylance",
  "ty.disableLanguageServices": true
}
```

### Zed

Zed ships both tools. The default Python server is basedpyright, and
ruff is already on for lint and format. Enable `ty` and leave ruff on
by keeping `"..."` in `settings.json`:

```json
{
  "languages": {
    "Python": {
      "language_servers": ["ty", "!basedpyright", "..."]
    }
  }
}
```

A list that is only `["ty"]` turns ruff off. `lsp.ty.binary.path`
overrides the `ty` binary. Zed reads `extra-paths` and
`extend-exclude` from the project file.

Any other editor starts the servers with `ty server` and `ruff server`.
Editor guides: https://docs.astral.sh/ty/editors/ and
https://docs.astral.sh/ruff/editors/setup/.

## What the checker will tell you

Hover and errors for `setText` come from `ty`. A Java `String` is
`str`, and a Java `String[]` result is `list[str]`. A `lambda` fits an
interface when its number of arguments fits. `None` fits each parameter of
a class type.

Some mistakes pass `ty`, and `py2apk compile` finds them:

* `float` and `double` are both `float` in the stubs. The compiler rejects
  a `double` for a `float` parameter.
* An `Object` from Java, such as `getSystemService(...)`, is `Any`. Give it a
  type: `manager: LocationManager = self.getSystemService(...)`.
* `ty` knows all of Python. The compiler knows a part of it.

One mistake passes both. `ty` does not check the parameters when you
override a callback that has overloads, such as `onCreate`.
