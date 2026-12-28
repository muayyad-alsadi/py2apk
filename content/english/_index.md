---
hero:
  badge: "Direct Python → Jasmin → R8 DEX"
  title: "Python to <span class=\"text-primary dark:text-darkmode-primary\">3.2 KB</span> Android APKs."
  subtitle: "Py2APK compiles Python directly into Jasmin assembly and R8-optimized Dalvik bytecode (1.3 KB classes.dex). Fast, compact, true AsyncIO — with zero bundled runtime."
  primary_button:
    label: "Quick Start"
    link: "#quick-start"
  secondary_button:
    label: "Explore Code Snippets"
    link: "#snippets"
  note: "Python AST → Jasmin (.j) → R8 (.dex 1.3 KB) → (.apk 3.2 KB). No CPython, no Flutter engine, no Android Studio."

telemetry:
  - value: "3.2"
    unit: " KB"
    label: "Minimal APK Size"
    detail: "The blank Android template compiles down to a 3.2 KB APK — smaller than a single icon."
  - value: "1.3"
    unit: " KB"
    label: "classes.dex Size"
    detail: "R8 strips every unused helper, leaving one clean MainActivity class in Dalvik bytecode."
  - value: "0"
    unit: " MB"
    label: "Bundled Runtime"
    detail: "Compiles directly to Jasmin assembly and DEX instead of shipping a megabyte runtime."
  - value: "True"
    unit: " async"
    label: "Native AsyncIO"
    detail: "Real async/await, asyncio.gather, wait_for, and aiohttp off the Android UI thread."

benefits:
  title: "Built Like a Track-Tuned Hot Hatch"
  subtitle: "Strip every gram of runtime dead weight. Keep only the metal that makes your Android app fast."
  items:
    - tag: "Direct Compilation"
      title: "Python to Jasmin Assembly"
      description: "Py2APK parses your Python AST and emits Jasmin (`.j`) assembly directly. Every stage is inspectable under `.py2apk/`."
    - tag: "Featherweight Output"
      title: "3.2 KB APK · 1.3 KB DEX"
      description: "Nothing extra rides along: the blank template compiles to a 1.3 KB `classes.dex` and a 3.2 KB APK for instant cold starts."
    - tag: "Zero Bloat"
      title: "No Embedded Runtime"
      description: "Unlike Flutter, React Native, or Kivy, Py2APK does not bundle a CPython interpreter, Skia engine, or JS VM."
    - tag: "Concurrency"
      title: "True Python AsyncIO"
      description: "Write `async def`, `await`, `asyncio.gather`, and `async with aiohttp.ClientSession()` while keeping the UI thread responsive."
    - tag: "Native Ecosystem"
      title: "Direct Android & Maven APIs"
      description: "Import `android.app.Activity`, `android.widget.*`, or Maven `.jar`/`.aar` libraries with full signature lookup via `jars.db`."
    - tag: "Lean Toolchain"
      title: "No Android Studio Needed"
      description: "Pure Python + Java + cached Jasmin, R8, apktool, and uber-apk-signer. Build signed APKs straight from your terminal."

snippets:
  title: "Real Python. Native Android Bytecode."
  subtitle: "Every snippet below comes from Py2APK's own working templates — compiled straight to Jasmin and DEX."

asyncio:
  badge: "Zero-ANR Concurrency"
  title: "True AsyncIO on Android"
  summary: "Android freezes with an Application Not Responding (ANR) dialog whenever slow work blocks the UI thread. Py2APK compiles Python `async def` and `await` into non-blocking continuations backed by a bounded thread pool."
  detail: "Use `asyncio.gather` for parallel network calls, `asyncio.wait_for` for timeouts, `aiohttp.ClientSession` for HTTP/JSON, and `py2apk.Promise` to bridge Android callback listeners straight into `await`."
  highlights:
    - code: "await asyncio.gather(...)"
      title: "Parallel fan-out"
      desc: "Run multiple HTTP or I/O coroutines concurrently without blocking the main Looper."
    - code: "asyncio.wait_for(fix, timeout=5.0)"
      title: "Built-in timeouts"
      desc: "Cancel or recover cleanly from slow GPS fixes or flaky mobile networks."
    - code: "async with aiohttp.ClientSession()"
      title: "Familiar HTTP client"
      desc: "Fetch and decode JSON with standard Python async context managers."
    - code: "Promise[Location]"
      title: "Bridge Android listeners"
      desc: "Turn callback-heavy Android APIs into clean awaitable coroutines."

comparison:
  title: "Weight & Runtime Comparison"
  subtitle: "See what happens when you compile Python directly to Dalvik bytecode instead of shipping a runtime."
  rows:
    - name: "Py2APK"
      apk_size: "3.2 KB (1.3 KB .dex)"
      runtime: "0 MB (none)"
      target: "Jasmin → JVM → R8 DEX (native ART)"
      async: "True AsyncIO (non-blocking)"
      highlight: true
    - name: "Flutter"
      apk_size: "~15–20 MB"
      runtime: "Dart VM + Impeller/Skia engine"
      target: "AOT ARM + custom canvas"
      async: "Dart Futures / Isolates"
      highlight: false
    - name: "React Native"
      apk_size: "~20–30 MB"
      runtime: "Hermes JS engine + native bridge"
      target: "JS bytecode + JNI bridge"
      async: "JS Promises"
      highlight: false
    - name: "Kivy / BeeWare"
      apk_size: "~18–35 MB"
      runtime: "Full CPython + SDL2 / Chaquopy"
      target: "Interpreted CPython on device"
      async: "CPython interpreter loop"
      highlight: false

pipeline:
  title: "Staged, Inspectable Pipeline"
  subtitle: "Every build step leaves clean intermediate output under `.py2apk/` so you can inspect generated assembly and diagnose issues fast."
  stages:
    - name: "Python AST"
      ext: ".py"
      desc: "Typed Python modules with dataclasses, f-strings, generators, and async/await."
    - name: "Jasmin Assembly"
      ext: ".j"
      desc: "Py2APK lowers AST passes directly into clean Jasmin JVM assembly."
    - name: "Class Bytecode"
      ext: ".class"
      desc: "Jasmin assembles `.j` files into standard JVM `.class` bytecode."
    - name: "R8 Optimize"
      ext: "1.3 KB .dex"
      desc: "R8 tree-shakes unused classes and emits tight Dalvik bytecode (1.3 KB classes.dex)."
    - name: "Package APK"
      ext: "3.2 KB .apk"
      desc: "apktool packages resources into a 3.2 KB APK ready for signing and installation."

quickstart:
  title: "Zero to Signed APK in Four Commands"
  subtitle: "Requires Python 3.10+ and Java. No Android Studio, no Gradle bloat."
  steps:
    - title: "Install Py2APK"
      description: "Install the compiler package with pip."
      command: "pip install py2apk-compiler"
    - title: "Cache Build Toolchain"
      description: "Downloads and caches Jasmin, R8, apktool, uber-apk-signer, and a dev keystore."
      command: "py2apk setup"
    - title: "Initialize a Template"
      description: "Create a new app from `helloworld`, `weather_aiohttp`, `chart`, or `blank`."
      command: "py2apk init helloworld my_app"
    - title: "Build Signed APK"
      description: "Compiles Python → Jasmin → DEX and outputs `dist/my_app.signed.apk`."
      command: "py2apk build my_app"

faq:
  title: "Frequently Asked Questions"
  items:
    - question: "How can an APK really be 3.2 KB?"
      answer: "Py2APK compiles your Python code straight into Jasmin assembly and R8-optimized Dalvik bytecode (`1.3 KB classes.dex`). It does not bundle CPython, a rendering engine, or a JavaScript VM. The blank template APK contains only its manifest and one clean `MainActivity` class — 3.2 KB total."
      answer_plain: "Py2APK compiles your Python code straight into Jasmin assembly and R8-optimized Dalvik bytecode (1.3 KB classes.dex). It does not bundle CPython, a rendering engine, or a JavaScript VM. The blank template APK contains only its manifest and one clean MainActivity class — 3.2 KB total."
    - question: "Does Py2APK support real Python AsyncIO?"
      answer: "Yes. Py2APK compiles `async def`, `await`, `asyncio.gather`, `asyncio.wait_for`, and `async with aiohttp.ClientSession()` into non-blocking state-machine continuations running on a bounded thread pool, keeping Android's UI thread responsive."
      answer_plain: "Yes. Py2APK compiles async def, await, asyncio.gather, asyncio.wait_for, and async with aiohttp.ClientSession() into non-blocking state-machine continuations running on a bounded thread pool, keeping Android's UI thread responsive."
    - question: "Do I need Android Studio or Gradle?"
      answer: "No. `py2apk setup` caches the lightweight CLI toolchain (Jasmin, R8, apktool, and uber-apk-signer) under `~/.cache/py2apk` and creates a development keystore automatically. All you need is Python 3.10+ and Java."
      answer_plain: "No. py2apk setup caches the lightweight CLI toolchain (Jasmin, R8, apktool, and uber-apk-signer) under ~/.cache/py2apk and creates a development keystore automatically. All you need is Python 3.10+ and Java."
    - question: "Can I use Android SDK APIs and Maven libraries?"
      answer: "Yes. You can import `android.*` classes directly and declare Maven or JitPack `.jar`/`.aar` dependencies. `py2apk fetch_jars` caches them and indexes their method signatures into `jars.db` for type-safe compilation."
      answer_plain: "Yes. You can import android.* classes directly and declare Maven or JitPack .jar/.aar dependencies. py2apk fetch_jars caches them and indexes their method signatures into jars.db for type-safe compilation."
---
