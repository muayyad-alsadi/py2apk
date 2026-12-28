# Product

<!-- impeccable:product-schema 1 -->

## Platform

web

## Users

- **Primary:** Developers and AI coding agents building native Android APKs in Python without Android Studio, Gradle, or `javac`.
- **Secondary:** Python engineers evaluating lightweight Android compilation alternatives to Kivy, BeeWare, Flutter, or React Native.

## Product Purpose

Py2APK Website (`https://muayyad-alsadi.github.io/py2apk/`) is the official marketing, technical proof, and quick-start site for **Py2APK** (`py2apk-compiler`), a direct Python-to-Android compiler. Success means a visitor grasps in seconds why coding agents and developers can iterate fast in typed Python and ship native APKs as small as `3.2 KB` (`1.3 KB classes.dex`), then runs `pip install py2apk-compiler` or visits the GitHub repo.

## Positioning

- **Coding-agent first:** Agents are already deeply post-trained on Python — no custom DSL or invented syntax. Combined with Rust-based `ty` (type checking), `ruff` (linting), and fast incremental builds with zero Android Studio, Gradle, or `javac`.
- **Direct compilation, zero bundled runtime:** Compiles Python AST → Jasmin JVM assembly (`.j`) → `.class` → R8 Dalvik bytecode (`classes.dex`) → signed `.apk`.
- **True single-thread `java.nio` AsyncIO:** Compiler-generated suspend state machines over `java.nio` — not `async`/`await` syntax hiding a thread pool.

## Operating Context

- Static Hugo site (`themes/hugoplate` + Tailwind CSS v4) built with `just build` / `just check` and served locally with `just dev` (`--renderToMemory`).
- Deployed on the `gh-pages` branch of `https://github.com/muayyad-alsadi/py2apk`.
- Zero cookies, zero analytics, zero trackers (`just check` enforces this on `public/`).

## Capabilities and Constraints

- **Supported Python:** Typed Python subset (`@dataclass`, `match`/`case`, f-strings, generators, comprehensions, `@contextmanager`/`with`, lambdas, `async`/`await`, `json`, `aiohttp`) + pure-Python packages within the covered subset + direct `android.*` SDK and Maven/JitPack `.jar`/`.aar` interop via `jars.db`.
- **Not supported:** C-extension PyPI packages (e.g., NumPy, Pandas) because no CPython runtime is bundled.
- **Accuracy constraint:** Never fabricate benchmarks, fake APIs, or claim a thread pool backs `asyncio`. Always use real measured numbers (`3.2 KB` blank APK, `1.3 KB classes.dex`, `125 KB` Files-GT APK) and real compiling snippets.
- **Privacy constraint:** No cookies, no third-party trackers, system-default light/dark theme switcher with no persistent tracking.

## Brand Commitments

- **Name:** Py2APK (`py2apk-compiler` on PyPI).
- **Aesthetic identity:** Toyota Yaris GRMN motorsport telemetry (crisp carbon-obsidian dark & clean white light modes, GRMN crimson red accents, racing helmet + Android antenna emblem).
- **Assets:** [assets/images/logo.png](assets/images/logo.png), [assets/images/logo-dark.png](assets/images/logo-dark.png), [assets/images/favicon.png](assets/images/favicon.png), [assets/images/quickstart-emblem.png](assets/images/quickstart-emblem.png).
- **Trademarks:** Independent open-source project; footer carries Android (Google LLC) and Python (PSF) trademark notices.

## Evidence on Hand

- Live Android emulator screenshots in [assets/images/showcase/](assets/images/showcase/): `files-gt.png` (external 125 KB offline file manager, portrait + landscape), `kitchensink.png`, `weather_aiohttp.png` (multi-city forecast + GPS permission dialog), `github_top.png`, and `chart.png`.
- Real Python, Jasmin `.j`, and R8 Smali output from Py2APK templates in [layouts/home.html](layouts/home.html).
- Upstream reference docs linked in FAQ: `docs/snippets.md`, `docs/covered.md`, `docs/not-covered.md`.

## Product Principles

1. **Lead with coding-agent velocity, prove with bytecode:** Show the Python-native workflow first, immediately backed by real `main_activity.py → MainActivity.j` compilation.
2. **Real artifacts only:** Every screenshot, APK size, and snippet comes from actual compiled templates or real apps.
3. **Zero bloat on the site too:** Fast static HTML/WebP, zero trackers, zero cookies, full light and dark mode parity.

## Accessibility & Inclusion

- Semantic landmarks, `aria-controls` / `aria-selected` tablists, keyboard navigation (`ArrowLeft`/`ArrowRight`) on the showcase slider, visible `:focus-visible` outlines, and `prefers-reduced-motion` support.
