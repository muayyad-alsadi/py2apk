# py2apk-compiler — Codebase Architecture & Diagnostic Diagram

- **Project**: `py2apk-compiler` (`py2apk` v0.5.1) — CLI tool for building Android APKs from Python source trees
- **Archetype**: CLI compiler and Android APK build pipeline
- **Mode**: `full` (As-Is Architecture + Diagnostic and Refactoring)
- **Tech stack**: Python >=3.10, PyYAML, defusedxml, tqdm, SQLite (`jars.db`), Java toolchain (Jasmin, R8/D8, apktool, uber-apk-signer)
- **Git stamp**: `ee0452b7634e8a85d9262d8af5cf717522c4a260+dirty`
- **Generated**: `2026-12-27`

---

## Part 1 — As-Is Architecture

### 1. Module Dependency Graph

```mermaid
flowchart LR
  classDef hotspot fill:#fef3c7,stroke:#d97706,stroke-width:2px,color:#0f172a
  classDef cycle fill:#fee2e2,stroke:#dc2626,stroke-width:2px,color:#0f172a
  classDef seam fill:#ecfdf5,stroke:#059669,stroke-width:2px,color:#0f172a

  subgraph sg0 ["Py2APK"]
    n1["Py2APK/compiler_j<br/>1953"]:::hotspot
    n3["Py2APK/stdlib<br/>1156"]:::hotspot
    n2["Py2APK/compiler_j/passes<br/>471"]:::cycle
    n0["Py2APK<br/>399"]:::seam
    n5["Py2APK/stdlib/urllib<br/>57"]
    n4["Py2APK/stdlib/requests<br/>33"]
  end
  subgraph sg1 ["ty-stubs"]
    n8["ty-stubs/java<br/>119"]:::seam
    n13["ty-stubs/requests<br/>109"]
    n9["ty-stubs/java/lang<br/>98"]:::seam
    n7["ty-stubs<br/>93"]
    n10["ty-stubs/java/util<br/>76"]:::seam
    n11["ty-stubs/java/util/concurrent<br/>27"]:::seam
    n12["ty-stubs/javax/net<br/>12"]
  end
  n6["(root)<br/>5"]
  n0 -->|9| n1
  n0 -->|14| n3
  n0 -->|11| n11
  n1 -->|28| n0
  n1 -->|21| n2
  n1 -->|15| n3
  n2 -->|59| n1
  n3 -->|30| n4
  n3 -->|17| n5
  n3 -->|138| n8
  n3 -->|320| n9
  n3 -->|166| n10
  n3 -->|92| n11
  n3 -->|6| n12
  n5 -->|23| n8
  n5 -->|7| n9
  n5 -->|3| n10
```

**Takeaway**: `Py2APK/compiler_j` (1,953 symbols) and `Py2APK/stdlib` (1,156 symbols) dominate the production graph. `Py2APK/stdlib` and `Py2APK/stdlib/urllib` bridge heavily into `ty-stubs/java/*` (755 inter-module calls across `java`, `java/lang`, `java/util`, `java/util/concurrent`, and `javax/net`), while `Py2APK/compiler_j` and `Py2APK/compiler_j/passes` exchange 80 calls across a bidirectional boundary.

### 2. Nested Community Hierarchy

```mermaid
flowchart TB
  subgraph sgL4_15 ["Py2APK/compiler_j<br/>2946"]
    nL3_50["Py2APK/compiler_j<br/>1734"]
    nL3_15["Py2APK/stdlib<br/>1162"]
    nL3_478["Py2APK/compiler_j/passes<br/>50"]
  end
  subgraph sgL4_1042 ["Py2APK/stdlib<br/>5"]
    nL3_1044["Py2APK/stdlib<br/>5"]
  end
  subgraph sgL4_1139 ["Py2APK/stdlib/requests<br/>16"]
    nL3_1141["Py2APK/stdlib/requests<br/>16"]
  end
  subgraph sgL4_743 ["Py2APK/stdlib<br/>18"]
    nL3_745["Py2APK/stdlib<br/>18"]
  end
  subgraph sgL4_32 ["Py2APK<br/>4"]
    nL3_32["Py2APK<br/>4"]
  end
  subgraph sgL4_1195 ["Py2APK<br/>6"]
    nL3_1197["Py2APK<br/>6"]
  end
  subgraph sgL4_33 ["Py2APK<br/>6"]
    nL3_33["Py2APK<br/>6"]
  end
  subgraph sgL4_531 ["Py2APK/compiler_j/passes<br/>3"]
    nL3_533["Py2APK/compiler_j/passes<br/>3"]
  end
  subgraph sgL4_508 ["Py2APK/compiler_j/passes<br/>3"]
    nL3_510["Py2APK/compiler_j/passes<br/>3"]
  end
  subgraph sgL4_400 ["Py2APK/compiler_j/passes<br/>3"]
    nL3_401["Py2APK/compiler_j/passes<br/>3"]
  end
```

**Takeaway**: Multi-level Louvain clustering merges the compiler backend (`1,734`), stdlib runtime (`1,162`), and core pass helpers (`50`) into one 2,946-symbol production community. Smaller satellite clusters isolate self-contained subpackages such as `Py2APK/stdlib/requests`, CLI utilities, and standalone AST pass helpers.

### 3. Primary Execution and Data Flow

```mermaid
flowchart LR
  flow_cli["Py2APK/cli.py:main<br/>argparse router"]
  flow_build["Py2APK/cli_build.py<br/>build_project"]
  flow_fetch["Py2APK/cli_fetch_jars.py<br/>fetch_jars"]
  flow_compile["Py2APK/cli_compile.py<br/>compile_project"]
  flow_cache["Py2APK/stdlib_cache.py<br/>ensure_stdlib_jasmin"]
  flow_jars["Py2APK/jar_index.py<br/>JarCatalog (jars.db)"]
  flow_index["Py2APK/compiler_j/indexer.py<br/>index_project_types"]
  flow_py2j["Py2APK/compiler_j/compiler.py<br/>compile_py2j"]
  flow_lower["Py2APK/compiler_j/passes<br/>lower (normalize, infer, pass2)"]
  flow_emit["Py2APK/compiler_j/module.py<br/>_Compiler.emit -> .j"]
  flow_pkg["Py2APK/cli_build.py:_package_apk<br/>jasmin -> R8/D8 -> apktool -> signer"]

  flow_cli --> flow_build
  flow_build --> flow_fetch
  flow_build --> flow_compile
  flow_compile --> flow_cache
  flow_compile --> flow_jars
  flow_compile --> flow_index
  flow_compile --> flow_py2j
  flow_py2j --> flow_lower
  flow_py2j --> flow_emit
  flow_build --> flow_pkg
```

The CLI entry point `Py2APK/cli.py:main` builds an argument parser and routes each subcommand (`setup`, `init`, `fetch-jars`, `fetch-platform`, `compile`, `stubs`, `check`, `build`) to its `cli_<command>.py` handler. When a user runs `py2apk build`, `build_project` fetches missing JARs (`fetch_jars`), compiles Python sources (`compile_project`), runs `jasmin.jar` on `.py2apk/j/**/*.j` to emit `.class` files, and calls `_package_apk` to run R8/D8, apktool, and uber-apk-signer.

Inside `compile_project`, the pipeline prepares the compiler-stamped stdlib cache (`ensure_stdlib_jasmin`), opens the project SQLite catalog (`JarCatalog.of_project`), and indexes project types (`index_project_types`). For each modified `.py` source, `compile_py2j` parses the Python AST, runs `passes.lower` (`normalize_signatures` -> `infer_types` -> `run_pass2`), and invokes `_Compiler.emit()` to write primary and extra Jasmin `.j` files.

### 4. Module Index

| Module | Symbols | Role | Hotspots / Seams |
| :--- | ---: | :--- | :--- |
| `Py2APK` | 399 | CLI router, build pipeline, JAR indexer (`jars.db`), stdlib cache, Maven resolver | Seam target from `compiler_j` (17 untested edges); `cli_compile.py` (20 dependents) |
| `Py2APK/compiler_j` | 1,953 | Mixin-based Jasmin bytecode emitter, type inference, project type indexer | Top hotspots: `calls.py` (43,830), `module.py` (32,550), `infer.py` (16,710), `types.py` (15,920) |
| `Py2APK/compiler_j/passes` | 471 | Multi-pass AST lowering (`closures`, `facts`, `await_suspend`, `calls`, `text_formats`) | 8-file dependency cycle (cost 64); 53 untested seam edges to `compiler_j` |
| `Py2APK/stdlib` | 1,156 | Pure-Python runtime fallbacks compiled to JVM (`py2apk.py`, `asyncio.py`, `requests.py`, `re.py`) | Hotspot #3 `py2apk.py` (24,925, 2,927 fn LOC); 722 calls into `ty-stubs/java*` |
| `Py2APK/stdlib/urllib` | 57 | Pure-Python URL parsing and HTTP request fallback (`parse.py`, `request.py`) | 18 untested seam edges into `ty-stubs/java` |
| `Py2APK/stdlib/requests` | 33 | HTTP client exception hierarchy (`exceptions.py`) | 18 dependents across `stdlib` and tests |
| `ty-stubs` | 534 | Static `.pyi` Java/Android/HTTP type stubs (`java`, `javax/net`, `requests`, `aiohttp`) | Major seam target from `Py2APK/stdlib` (384+ untested stub edges) |

### 5. Annotated Code Patterns

#### CLI Command Router — `Py2APK/cli.py:201-208`

```python
def main(argv: Sequence[str] | None = None) -> int:
    parser = create_parser()
    args = parser.parse_args(argv)
    handler = getattr(args, "handler", None)
    if handler is None:
        parser.print_help()
        return 0
    return handler(args)
```

- Keeps `cli.py` shallow as a pure dispatch interface; each subcommand implementation lives in its own `cli_<command>.py` module.
- Guard-return handles missing subcommands without nesting the success path.

#### End-to-End APK Pipeline — `Py2APK/cli_build.py:144-198`

```python
def build_project(
    project_root: Path | None = None,
    debug: bool = False,
    *,
    checked_int: bool = False,
) -> int:
    root = (Path.cwd() if project_root is None else project_root).resolve()

    if _needs_fetch(root) and fetch_jars(root) != 0:
        return 1

    if compile_project(root, checked_int=checked_int) != 0:
        return 1
    # ... resolve apk output, locate toolchain JARs, collect .py2apk/j/**/*.j ...
    jasmin_command = [
        "java", "-jar", str(toolchain.jasmin), "-d", str(classes_root),
        *(str(path) for path in jasmin_files),
    ]
    if _run_command(jasmin_command, root) != 0:
        return 1
    # ... collect .class files ...
    return _package_apk(root, toolchain, apk, class_files, debug)
```

- Preserves a staged, inspectable pipeline (`.j` -> `.class` -> `.dex` -> `.apk`) under `.py2apk/`.
- Fails fast with flat early returns before invoking external Java tools.

#### Composed Mixin Compiler Entry — `Py2APK/compiler_j/compiler.py:57-87`

```python
def compile_py2j(
    source: Path,
    output: Path,
    catalog: JarCatalog,
    project: dict[str, LocalType],
    target: Target | None = None,
) -> list[Path]:
    """Compile one typed Python-like source file into a Jasmin ``.j`` file."""
    source = Path(source)
    output = Path(output)
    try:
        tree = ast.parse(source.read_text(encoding="utf-8"), filename=str(source))
    except SyntaxError as exc:
        location = f"{source}:{exc.lineno or '?'}"
        raise JasminCompilerError(f"{location}: invalid syntax: {exc.msg}") from exc

    tree = lower(tree, source=source)
    compiler = _Compiler(source, output, tree, catalog, project, target)
    compiler.project_root = _project_root(source)
    try:
        jasmin = compiler.emit()
    except _NodeError as exc:
        raise exc.located(source) from exc
    # ... write primary .j and compiler.extra_classes ...
    return written
```

- Single entry seam separating AST lowering (`passes.lower`) from bytecode emission (`_Compiler.emit()`).
- Translates internal `_NodeError` exceptions into user-facing `JasminCompilerError` diagnostics with source locations.

#### Multi-Pass AST Lowering — `Py2APK/compiler_j/passes/__init__.py:352-361`

```python
def lower(
    tree: ast.Module,
    *,
    source: Path | None = None,
    disabled: Collection[str] = (),
) -> ast.Module:
    """Run pass 1 (``infer_types``) and pass 2 (registered processors)."""
    normalized = normalize_signatures(tree)
    typed = infer_types(normalized)
    return run_pass2(typed, source=source, disabled=disabled)
```

- Enforces a deterministic 3-stage AST transformation order: signature normalization, type inference, then registered lowering processors.
- Lets new Python forms lower to simpler AST forms instead of adding special cases to the Jasmin writer.

#### Compiler-Stamped Incremental Stdlib Cache — `Py2APK/stdlib_cache.py:59-91`

```python
def ensure_stdlib_jasmin(
    cache: Path | None = None,
    source_root: Path | None = None,
) -> Path:
    """Rebuild the Jasmin cache when the fallback tree or the compiler changes."""
    sources = stdlib_root() if source_root is None else source_root
    destination = cache_directory() if cache is None else cache
    if not _stale(sources, destination):
        return destination
    destination.mkdir(parents=True, exist_ok=True)
    # A build that fails leaves no stamp, so the next call builds again.
    (destination / _STAMP_NAME).unlink(missing_ok=True)
    # ... build runtime jars.db, index_project_types, compile_py2j each stdlib .py ...
    write_stamp(destination)
    os.utime(destination, None)
    return destination
```

- Unlinks `.compiler_stamp` before rebuilding so an interrupted or failed build always triggers a clean retry.
- Touches the cache directory after writing the stamp to keep mtime freshness checks reliable on Linux.

---

## Part 2 — Diagnostic and Refactoring

### Structural Signals Summary

- **Dependency health (`--deps --ignore-tests`)**: `234` dependency files, `ccd=2535`, `acd=10.8`, `nccd=1.57` (`shape=vertical`), `10` cyclic files across `2` cycles (`8`-file production cycle in `Py2APK/compiler_j/passes/` with cost `64`, plus a `2`-file test cycle with cost `4`), and `13` stability-rule (`stabledeps`) violations.
- **Production complexity & blast radius (`--ignore-tests`)**: `159` production functions have cognitive complexity (`ccx`) >= 15, with `436` production functions in their 3-hop caller closure.
- **Untested seams (`--seams`)**: `513` untested cross-module edges across `19` seam pairs (`1,491` bridges). Most are `Py2APK/stdlib` calls into `.pyi` Java stubs, followed by `53` untested edges from `Py2APK/compiler_j/passes` into `Py2APK/compiler_j`, `18` from `Py2APK/stdlib/urllib` into `ty-stubs/java`, and `17` from `Py2APK/compiler_j` into `Py2APK`.
- **Top production churn x complexity hotspots (`--hotspots --ignore-tests`)**: `Py2APK/compiler_j/calls.py` (score `43,830`), `Py2APK/compiler_j/module.py` (`32,550`), `Py2APK/stdlib/py2apk.py` (`24,925`), `Py2APK/compiler_j/infer.py` (`16,710`, highest total `ccx=1114` and `21` functions >= 15).
- **Layout & interfaces**: `field-affinity` reports `0` C-family aggregates and `kind(all,iface)` reports `0` explicit interfaces (pure Python codebase using mixins and duck-typing).

---

### Card 1 — Break the 8-File Cycle in `Py2APK/compiler_j/passes/`

- **Strength**: `Strong` · **Rollout**: `quick win`
- **Files**: `Py2APK/compiler_j/passes/__init__.py`, `await_suspend.py`, `calls.py`, `closures.py`, `facts.py`, `statements.py`, `sugar.py`, `text_formats.py`

**Before**

```mermaid
flowchart LR
  classDef bad fill:#fee2e2,stroke:#dc2626,stroke-width:2px,color:#0f172a
  c1b_init["passes/__init__.py<br/>Ctx + register + lower"]:::bad
  c1b_await["passes/await_suspend.py"]:::bad
  c1b_calls["passes/calls.py"]:::bad
  c1b_clos["passes/closures.py"]:::bad
  c1b_facts["passes/facts.py"]:::bad
  c1b_stmt["passes/statements.py"]:::bad
  c1b_sugar["passes/sugar.py"]:::bad
  c1b_txt["passes/text_formats.py"]:::bad

  c1b_init --> c1b_await
  c1b_init --> c1b_calls
  c1b_init --> c1b_clos
  c1b_init --> c1b_stmt
  c1b_init --> c1b_sugar
  c1b_init --> c1b_txt
  c1b_await --> c1b_init
  c1b_calls --> c1b_init
  c1b_clos --> c1b_init
  c1b_facts --> c1b_init
  c1b_stmt --> c1b_init
  c1b_sugar --> c1b_init
  c1b_txt --> c1b_init
```

**After**

```mermaid
flowchart LR
  classDef good fill:#ecfdf5,stroke:#059669,stroke-width:2px,color:#0f172a
  classDef leaf fill:#f1f5f9,stroke:#334155,stroke-width:2px,color:#0f172a
  c1a_init["passes/__init__.py<br/>lower + run_pass2"]:::good
  c1a_reg["passes/registry.py<br/>Ctx + Processor + register"]:::leaf
  c1a_passes["7 pass modules<br/>(await_suspend, calls, closures,<br/>facts, statements, sugar, text_formats)"]:::good

  c1a_init --> c1a_passes
  c1a_init --> c1a_reg
  c1a_passes --> c1a_reg
```

- **Problem**: `passes/__init__.py` defines `Ctx` and `register_processor` while also importing every pass module at import time, creating an 8-file production dependency cycle (cost `64`) and 6 stability-rule violations.
- **Solution**: Extract `Ctx`, `Processor`, and `register_processor` into a leaf `Py2APK/compiler_j/passes/registry.py` module so passes depend only downward on `registry.py` and `__init__.py` stays a clean entry seam.
- **Status**: **Done** (`goals/refactor-zero-cycles/goal.md`). Extracted `Py2APK/compiler_j/passes/registry.py`, moved `Py2APK/compiler_j/call_forms.py`, consolidated `_find_jvm_tools` into `tests/_compile_helpers.py`, and added `tests/test_import_cycles.py` (`0` dependency cycles in `ripwire . --report`).
- **Wins**:
  - Eliminates 100% of production dependency cycles (64 of 68 total repo cycle cost) in one mechanical change.
  - Improves module locality and removes import-order fragility when adding new AST passes.
  - Preserves the public `passes.lower` interface with zero caller changes outside `passes/`.

---

### Card 2 — Deepen Hotspot Emitters in `calls.py` and `module.py`

- **Strength**: `Strong` · **Rollout**: `quick win`
- **Files**: `Py2APK/compiler_j/calls.py` (`_emit_print_call`, ccx `55`), `Py2APK/compiler_j/module.py` (`_compile_class`, ccx `44`)

**Before**

```mermaid
flowchart LR
  classDef warn fill:#fef3c7,stroke:#d97706,stroke-width:2px,color:#0f172a
  classDef bad fill:#fee2e2,stroke:#dc2626,stroke-width:2px,color:#0f172a
  c2b_bi["_emit_builtin_op"]:::warn --> c2b_print["_emit_print_call<br/>ccx=55, 87 LOC"]:::bad
  c2b_emit["_ModuleCoreMixin.emit"]:::warn --> c2b_cls["_compile_class<br/>ccx=44, 87 LOC"]:::bad
  c2b_extra["_emit_extra_classes"]:::warn --> c2b_cls
```

**After**

```mermaid
flowchart LR
  classDef good fill:#ecfdf5,stroke:#059669,stroke-width:2px,color:#0f172a
  classDef leaf fill:#f1f5f9,stroke:#334155,stroke-width:2px,color:#0f172a
  c2a_bi["_emit_builtin_op"]:::good --> c2a_print["_emit_print_call<br/>orchestrator"]:::good
  c2a_print --> c2a_plan["print arg/kwarg planner"]:::leaf
  c2a_print --> c2a_stream["stream emit helper"]:::leaf
  c2a_emit["_ModuleCoreMixin.emit"]:::good --> c2a_cls["_compile_class<br/>orchestrator"]:::good
  c2a_cls --> c2a_hdr["class header & fields"]:::leaf
  c2a_cls --> c2a_meth["method & init emitter"]:::leaf
```

- **Problem**: `calls.py` (score `43,830`, churn `45`) and `module.py` (score `32,550`, churn `50`) are the two hottest production files, and their peak functions mix argument validation, AST inspection, and Jasmin emission.
- **Solution**: Split `_emit_print_call` (1 caller) and `_compile_class` (2 callers) into small pure planning helpers plus thin bytecode emitters while keeping their mixin interfaces unchanged.
- **Status**: **Done** (`goals/refactor-compiler-hotspots/goal.md`). Split `_emit_print_call` (`ccx` `55` -> `3`), `_hold_source_arguments` (`ccx` `30` -> `13`), `_compile_class` (`ccx` `44` -> `5`), and `_build_callable_signature` (`ccx` `27` -> `3`) with `0` Jasmin diffs.
- **Wins**:
  - Small caller closure (1–2 internal callers) makes this a safe, low-risk quick win.
  - Increases module depth by separating decision logic from raw Jasmin instruction emission.
  - Lowers cognitive load on the two files touched most often in git history.

---

### Card 3 — Extract Fixed-Point List Promotion from `compiler_j/infer.py`

- **Strength**: `Strong` · **Rollout**: `staged`
- **Files**: `Py2APK/compiler_j/infer.py` (`_scan_grown_scope`, ccx `53`; `compute_promoted_list_params`, ccx `46`), `Py2APK/compiler_j/indexer.py`, `Py2APK/compiler_j/module.py`

**Before**

```mermaid
flowchart LR
  classDef bad fill:#fee2e2,stroke:#dc2626,stroke-width:2px,color:#0f172a
  classDef warn fill:#fef3c7,stroke:#d97706,stroke-width:2px,color:#0f172a
  c3b_idx["indexer.py:<br/>index_project_types"]:::warn --> c3b_inf["infer.py (2,224 fn LOC, ccx=1114)<br/>infer_types + _scan_grown_scope<br/>+ compute_promoted_list_params"]:::bad
  c3b_mod["module.py:<br/>emit"]:::warn --> c3b_inf
  c3b_pass["passes/__init__.py:<br/>lower"]:::warn --> c3b_inf
```

**After**

```mermaid
flowchart LR
  classDef good fill:#ecfdf5,stroke:#059669,stroke-width:2px,color:#0f172a
  classDef leaf fill:#f1f5f9,stroke:#334155,stroke-width:2px,color:#0f172a
  c3a_idx["indexer.py"]:::good --> c3a_promo["list_promotion.py<br/>compute_promoted_list_params"]:::leaf
  c3a_mod["module.py"]:::good --> c3a_promo
  c3a_pass["passes/__init__.py"]:::good --> c3a_inf["infer.py<br/>type inference only"]:::good
  c3a_inf --> c3a_promo
```

- **Problem**: `infer.py` carries the highest total cognitive complexity in the repository (`ccx=1114`, `21` functions >= 15), combining expression type inference with whole-project list-promotion fixed-point analysis.
- **Solution**: Move `compute_promoted_list_params`, `_scan_grown_scope`, and their private helpers into a dedicated `Py2APK/compiler_j/list_promotion.py` module behind a single pure-function interface.
- **Status**: **Done** (`goals/refactor-compiler-hotspots/goal.md`). Extracted `Py2APK/compiler_j/ast_util.py` and `Py2APK/compiler_j/list_promotion.py` (zero imports from `infer.py`), and split `_scan_grown_scope` (`ccx` `53` -> `2`), `compute_promoted_list_params` (`ccx` `46` -> `5`), `_scan_list_item` (`ccx` `43` -> `13`), and `_resolve_call_targets` (`ccx` `36` -> `2`) with `0` Jasmin diffs and `0` dependency cycles.
- **Wins**:
  - High leverage: isolates 11+ coupled promotion helpers from core expression type inference.
  - Clean seam for `indexer.py`, `infer.py`, and `module.py` (3 direct callers, staged verification across project indexing and emission).
  - Reduces `infer.py` size and cognitive density where most type bugs concentrate.

---

### Card 4 — Deepen Float & Number Formatting in `Py2APK/stdlib/py2apk.py`

- **Strength**: `Worth exploring` · **Rollout**: `quick win`
- **Files**: `Py2APK/stdlib/py2apk.py` (`_fmt_float_core`, ccx `53`; `parse_float`, ccx `31`; `2,927` fn LOC, `13` functions >= 15)

**Before**

```mermaid
flowchart LR
  classDef warn fill:#fef3c7,stroke:#d97706,stroke-width:2px,color:#0f172a
  classDef bad fill:#fee2e2,stroke:#dc2626,stroke-width:2px,color:#0f172a
  c4b_fmt["fmt_float / _format_float_spec"]:::warn --> c4b_core["_fmt_float_core<br/>ccx=53, 66 LOC"]:::bad
  c4b_py2["stdlib/py2apk.py (2,927 fn LOC)<br/>ccx=997, 13 fns >= 15"]:::warn --> c4b_parse["parse_float<br/>ccx=31"]:::bad
```

**After**

```mermaid
flowchart LR
  classDef good fill:#ecfdf5,stroke:#059669,stroke-width:2px,color:#0f172a
  classDef leaf fill:#f1f5f9,stroke:#334155,stroke-width:2px,color:#0f172a
  c4a_fmt["fmt_float / _format_float_spec"]:::good --> c4a_core["_fmt_float_core<br/>dispatcher"]:::good
  c4a_core --> c4a_sign["sign & special-float helper"]:::leaf
  c4a_core --> c4a_exp["exponent & rounding helper"]:::leaf
  c4a_parse["parse_float"]:::good --> c4a_lex["numeric token normalizer"]:::leaf
```

- **Problem**: `Py2APK/stdlib/py2apk.py` is the largest function file in the repository (`2,927` fn LOC, `ccx=997`, hotspot #3 with score `24,925`), with `_fmt_float_core` (`ccx=53`, 2 callers) and `parse_float` (`ccx=31`) packing sign handling, exponent formatting, and rounding into single functions.
- **Solution**: Split `_fmt_float_core` and `parse_float` into small, focused private helpers while keeping every public runtime helper signature compiled by `stdlib_cache.py` unchanged.
- **Status**: **Done** (`goals/refactor-compiler-hotspots/goal.md`). Added shared sign and alignment helpers in `Py2APK/stdlib/py2apk.py` and split `_fmt_float_core` (`ccx` `53` -> `7`), `parse_float` (`ccx` `31` -> `10`), `fmt_int` (`ccx` `18` -> `11`), and `_fmt_long` (`ccx` `17` -> `10`) with JVM-vs-CPython parity tests.
- **Wins**:
  - Small internal caller closure (2 callers for `_fmt_float_core`) keeps refactor risk low.
  - Improves readability and locality in the most heavily reused runtime module.

---

### Top Recommendation

**Tackle Card 1 first (`Py2APK/compiler_j/passes/registry.py`)**. It has the highest leverage-to-effort ratio: one mechanical extraction eliminates the only production dependency cycle (8 files, cost `64`) and 6 of the 13 `stabledeps` violations, with zero changes to external callers outside `Py2APK/compiler_j/passes/`.

---

## Footer & Graph Provenance

- **Ripwire report counts**: `234` files · `6,443` symbols · `9,672` edges · `780` modules (`2,139` call-graph isolated: `1,289` declaration, `0` header, `850` source, `0` document).
- **Indexed languages**: Python (`230` files, `6,442` symbols), Shell (`1` file, `1` symbol).
- **Skipped disclosure (`--skipped`)**: `0` oversize, `213` excluded files, `0` unsupported extensions, `7` excluded dirs, `9` pruned dirs (`.claude`, `.git`, `build`, `__pycache__`), `1` git-ignored file (`codebase-artifact.html`), `10` git-ignored dirs (`.agents`, `.cursor`, `.impeccable`, `.py2apk`, `.ruff_cache`, `.sila`, `apktool-examples`, `examples`, `jars`, `py2apk_compiler.egg-info`).
- **Exclusions & flags used**:
  - `--ignore-tests` passed on all production graph commands (`--mermaid`, `--zoom --mermaid`, `--deps`, `--hotspots`, `--metrics`, `--graph-query`, `--field-affinity`); tests kept on `--report` and `--seams`.
  - Repeatable `--exclude` flags: `.md`, `.rst`, `.txt`, `.json`, `.yaml`, `.yml`, `.toml`, `vendor/`, `third_party/`, `node_modules/`, `target/`, `build/`, `dist/`, `templates/`, `examples/`, `fixtures/`, `docs/`.
