# 11 — Tooling

**The 60-second version:** The two mature type checkers in 2026 are **pyright** (Microsoft, fast, 98% spec conformance, recommended default) and **mypy** (the original, mature, dominant in legacy codebases). The Rust newcomer **ty** (Astral) is super fast but still maturing. Pick one per project, configure strict mode incrementally, and run it in CI. Type checking is opt-in advisory — you decide how strict.

---

## The 2026 type checker landscape

| Checker | Backend | Speed | Conformance | Best for |
|---------|---------|-------|-------------|----------|
| **pyright** | TypeScript | Fast (2-5× mypy) | 98% | New projects; VS Code users (via Pylance) |
| **mypy** | Python (mypyc-compiled) | Moderate | 90%+ | Existing mypy projects; mature toolchain |
| **ty** (beta) | Rust | Very fast (10-60× mypy) | ~15% (rising) | Bleeding-edge; speed-sensitive projects |
| **pyrefly** (beta) | Rust | Very fast | ~58% | Meta-style projects; alternative to ty |
| **basedpyright** | Pyright fork | Fast | 98%+ | When you want pyright with stricter defaults |

For most projects in 2026: **pyright is the right default**. It's fast, accurate, and the IDE story (VS Code's Pylance) is excellent.

For existing projects on mypy: keep mypy. The migration cost rarely pays back; mypy is also actively developed.

For projects where checker speed matters (huge codebases, frequent CI runs): try ty. As of mid-2026, it's beta-quality but improving fast.

---

## pyright

### Install and run

```bash
pip install pyright
pyright src/    # check the src/ directory
```

Or via npm (older method, still works):

```bash
npm install -g pyright
pyright src/
```

### Configuration

`pyrightconfig.json` at project root:

```json
{
  "include": ["src", "tests"],
  "exclude": ["**/__pycache__", "**/migrations"],
  "pythonVersion": "3.13",
  "pythonPlatform": "Linux",
  "venv": ".venv",
  "venvPath": ".",
  "typeCheckingMode": "strict",

  "reportMissingTypeStubs": "warning",
  "reportUnusedImport": "error",
  "reportUnusedVariable": "warning",
  "reportImplicitOverride": "error"
}
```

Or in `pyproject.toml`:

```toml
[tool.pyright]
include = ["src", "tests"]
exclude = ["**/__pycache__"]
pythonVersion = "3.13"
typeCheckingMode = "strict"
```

### Three modes: `off`, `basic`, `standard`, `strict`

- **`off`**: only language-server features, no diagnostics.
- **`basic`** (default): conservative checks; reasonable for adding to existing code.
- **`standard`**: ~80% of what strict gives.
- **`strict`**: opinionated, catches everything; what new projects should aim for.

Strict mode flags:
- Missing parameter types.
- Missing return types.
- Implicit `Any` types.
- Unreachable code.
- Some pattern-matching exhaustiveness.

For a fresh project, start with strict mode. For an existing project, start with `basic` and incrementally enable rules.

### Per-file overrides

```python
# At the top of a file:
# pyright: strict

# Or:
# pyright: basic
```

Useful for transitioning a codebase: enable strict per-file as you migrate.

### Suppressing errors

```python
result = some_dynamic_call()    # type: ignore[reportGeneralTypeIssues]
```

`# type: ignore` (with optional rule code) silences a specific error. Use sparingly; each one is a TODO.

---

## mypy

### Install and run

```bash
pip install mypy
mypy src/
```

mypy is mypyc-compiled by default since 1.x — significantly faster than the pure-Python versions of yore.

### Configuration

`pyproject.toml`:

```toml
[tool.mypy]
python_version = "3.13"
strict = true

# Per-module overrides:
[[tool.mypy.overrides]]
module = "third_party_lib.*"
ignore_missing_imports = true

[[tool.mypy.overrides]]
module = "src.legacy.*"
strict = false
```

Or `mypy.ini`:

```ini
[mypy]
python_version = 3.13
strict = True

[mypy-third_party_lib.*]
ignore_missing_imports = True
```

### Strict mode flags

`strict = True` enables a bundle of strictness flags. Equivalent to:

```toml
disallow_untyped_defs = true
disallow_any_unimported = true
disallow_untyped_calls = true
disallow_incomplete_defs = true
warn_return_any = true
warn_unused_ignores = true
warn_redundant_casts = true
no_implicit_optional = true
strict_equality = true
check_untyped_defs = true
```

You can enable individual flags too:

```toml
[tool.mypy]
disallow_untyped_defs = true    # require annotations on all defs
strict_optional = true           # tight None handling
```

### Per-file pragmas

```python
# mypy: strict
# mypy: ignore-errors
```

### Suppressing errors

```python
x = some_call()  # type: ignore[arg-type]
```

Same `# type: ignore` mechanism. mypy uses different error codes than pyright; both work via the same comment syntax.

---

## ty (Astral)

The Rust-based newcomer from the team behind ruff and uv. As of May 2026, beta-quality:

```bash
pip install ty
ty src/
```

Or via uv:

```bash
uv add --dev ty
uv run ty src/
```

Configuration in `pyproject.toml`:

```toml
[tool.ty]
src.include = ["src", "tests"]
python = "3.13"
```

ty is fast — often 10-60× mypy. The trade-off is that some typing-spec features aren't implemented yet (the team is working through them). For typical application code (no exotic generics, simple Pydantic / FastAPI), ty handles most things. For library code with advanced generics, `pyright` is more reliable.

Watch this space — ty is improving rapidly.

---

## Picking a checker for a new project

Decision tree:

```
Are you using VS Code as your primary editor?
├── Yes → pyright (Pylance is the de facto VS Code Python extension)
└── No → consider mypy or pyright equally

Is your project huge (500k+ lines, slow CI)?
├── Yes → try ty for speed; fall back to pyright on issues
└── No → pyright

Are you maintaining a library others will import?
├── Yes → pyright (best spec conformance)
└── No → either is fine

Is there an existing checker config?
└── Stick with what's there. Migrations are rarely worth it.
```

For 2026: **pyright as default; mypy if you have history with it; ty for the speed-conscious projects**.

---

## CI integration

A typical workflow runs the type checker in CI on every PR:

### GitHub Actions example (pyright)

```yaml
name: CI
on: [push, pull_request]

jobs:
  type-check:
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
      - uses: actions/setup-python@v5
        with:
          python-version: '3.13'
      - run: pip install -r requirements.txt
      - run: pip install pyright
      - run: pyright src/
```

### Pre-commit hook

```yaml
# .pre-commit-config.yaml
repos:
  - repo: https://github.com/RobertCraigie/pyright-python
    rev: v1.1.350
    hooks:
      - id: pyright
        args: [src/]
```

Pre-commit runs the checker before every commit. Slower commits, but errors are caught locally before pushing.

---

## Strict mode adoption strategy

For a new project: **start strict, stay strict**. The cost of fixing type issues is low when there are few of them.

For an existing project: **incremental migration**. Trying to enable strict mode all at once on a large untyped codebase is overwhelming. Better:

1. **Enable basic mode** across the codebase. Fix critical issues only.
2. **Annotate boundary code** (HTTP handlers, library APIs). These are highest-leverage.
3. **Per-file strict mode** for newly-typed files (`# pyright: strict`).
4. **Per-module strict** in config:
   ```toml
   [[tool.mypy.overrides]]
   module = "src.api.*"
   strict = true
   ```
5. **Eventually flip the default**: switch to `strict = true` globally with explicit non-strict overrides for legacy modules.

This path takes weeks-to-months for a real codebase. The benefit compounds — every new feature is type-safe, and the legacy chunk shrinks over time.

---

## Useful flags by category

### Strictness

```toml
disallow_untyped_defs = true                 # require annotations on every def
disallow_incomplete_defs = true              # require *all* params typed
disallow_any_explicit = false                # prevent `x: Any` (sometimes too aggressive)
disallow_subclassing_any = true              # don't allow subclassing Any-typed types
strict_optional = true                       # tight None handling
strict_equality = true                       # warn on comparisons that are always False
```

### Warnings

```toml
warn_unreachable = true                      # warn on dead code
warn_return_any = true                       # warn when returning Any
warn_unused_ignores = true                   # warn when # type: ignore is unnecessary
warn_redundant_casts = true                  # warn on cast(int, x) when x is already int
```

### Quality of life

```toml
show_error_codes = true                      # show [code] suffixes for # type: ignore
show_column_numbers = true                   # for IDE integration
pretty = true                                # readable output
```

For pyright, the equivalent settings are mostly under `reportXXX = "error" | "warning" | "none"`:

```json
{
  "reportMissingTypeStubs": "warning",
  "reportUnknownVariableType": "error",
  "reportImplicitOverride": "error",
  "reportImplicitStringConcatenation": "error",
  "reportUnnecessaryComparison": "warning",
  "reportUnusedImport": "error",
  "reportUnusedVariable": "warning"
}
```

The full list is in the [pyright docs](https://microsoft.github.io/pyright/#/configuration).

---

## Type stubs and `typeshed`

Many third-party packages don't ship types. The `typeshed` repository is the community-maintained collection of stubs. It's bundled with mypy and pyright.

For libraries that aren't in typeshed, you have options:

### 1. Use the library's own stubs (if available)

```bash
pip install boto3-stubs requests
```

Many libraries ship stubs as a separate package (`X-stubs`).

### 2. Add stubs locally

Create a `stubs/` directory:

```
stubs/
└── my_lib/
    └── __init__.pyi
```

Configure the checker to find them:

```toml
[tool.mypy]
mypy_path = "stubs"
```

### 3. Suppress missing stubs

```toml
[[tool.mypy.overrides]]
module = "untyped_lib.*"
ignore_missing_imports = true
```

Trades type safety for getting the project to type-check. Use only as a temporary measure.

---

## `typing_extensions` — backports

For features that are in newer Python versions but you want to use on older ones:

```bash
pip install typing_extensions
```

```python
from typing_extensions import TypeIs, ReadOnly, override
```

Backport patterns:
- `TypeIs` (3.13+) backported to 3.10+.
- `ReadOnly` (3.13+) backported to 3.10+.
- `override` (3.12+) backported to 3.8+.
- `Self` (3.11+) backported to 3.7+.

For libraries supporting older Python versions: import from `typing_extensions` if the type is recent. For application code on 3.13+: import from `typing` directly.

---

## Common configuration patterns

### Tight config for a new project

```toml
# pyproject.toml
[tool.pyright]
include = ["src", "tests"]
pythonVersion = "3.13"
typeCheckingMode = "strict"
reportImplicitOverride = "error"
reportUnusedImport = "error"
reportUnusedVariable = "warning"
```

```toml
[tool.mypy]
python_version = "3.13"
strict = true
warn_unused_ignores = true
warn_redundant_casts = true
show_error_codes = true
```

### Loose config for an existing project mid-migration

```toml
[tool.pyright]
include = ["src"]
pythonVersion = "3.13"
typeCheckingMode = "basic"
reportMissingTypeStubs = "none"
```

```toml
[tool.mypy]
python_version = "3.13"
disallow_untyped_defs = true   # require new code to be typed
ignore_missing_imports = true   # don't fail on third-party
warn_unused_ignores = true
```

The loose config requires new code to be typed but doesn't fail on legacy code. As you migrate, tighten.

---

## VS Code setup

For the typical pyright + Pylance flow:

```json
// .vscode/settings.json
{
    "python.languageServer": "Pylance",
    "python.analysis.typeCheckingMode": "strict",
    "python.analysis.diagnosticMode": "workspace",
    "python.analysis.autoImportCompletions": true,
    "python.analysis.indexing": true,
    "[python]": {
        "editor.formatOnSave": true,
        "editor.defaultFormatter": "charliermarsh.ruff"
    }
}
```

Pylance reads `pyrightconfig.json` (or `pyproject.toml [tool.pyright]`) automatically.

For mypy in VS Code: install the `ms-python.mypy-type-checker` extension. It runs mypy on save.

---

## Common pitfalls

### Disabling errors instead of fixing them

```python
result = some_call()    # type: ignore  ← lazy
```

Each `# type: ignore` is a TODO. Track them; reduce them over time. `warn_unused_ignores = true` keeps them honest by warning when they're no longer needed.

### Not using strict mode on new code

If your project starts in basic mode, every new file inherits the laxness. Use per-file `# pyright: strict` or per-module config to ensure new code is held to a higher standard.

### `ignore_missing_imports` everywhere

This silences import errors *and* assumes all imports from the unknown lib are `Any`. Calls into them aren't checked. Treat as last resort.

### Mixing checkers

Running both mypy and pyright in CI is fine, but they disagree sometimes. Pick one as authoritative; consider the other a sanity check. Don't try to satisfy both perfectly — it's wasted effort.

### Suppressing `Any` everywhere

```toml
disallow_any_explicit = true    # forbids x: Any anywhere
```

Often too aggressive for real codebases — there are legitimate uses of `Any` (truly dynamic data, escape hatches). Don't enable unless your code can really avoid it.

### Not running the checker in CI

If types only check locally, they degrade. Engineers forget to run the checker; new errors creep in. **CI is the enforcement boundary** — failing builds is the only way to keep types accurate.

### Trying to get to 100% strict

Realistic goal: most of the codebase is strictly typed; a few legacy modules tolerated. Going to true 100% takes disproportionate effort vs. the marginal benefit. Spend the time on better tests instead.

---

## Practical strict-mode threshold

A typical "strict enough" config for a real codebase:

```toml
[tool.mypy]
python_version = "3.13"
disallow_untyped_defs = true
disallow_incomplete_defs = true
warn_return_any = true
warn_redundant_casts = true
warn_unused_ignores = true
strict_optional = true
strict_equality = true
ignore_missing_imports = true   # for third-party libs without types
show_error_codes = true
```

For pyright:

```toml
[tool.pyright]
typeCheckingMode = "strict"
reportMissingTypeStubs = "none"
reportImplicitOverride = "error"
```

This is "strict but pragmatic." Most projects converge here.

---

## A workflow that works

1. **At project start**: enable strict mode. No exceptions.
2. **Per-PR**: type checker runs in CI. Failing checks block merge.
3. **Pre-commit**: type checker runs locally on changed files (faster than full CI run).
4. **In editor**: type checker runs continuously via Pylance / mypy daemon.
5. **Periodic**: review `# type: ignore` count; reduce over time.

This becomes invisible after a few weeks — the team writes typed code by reflex.

---

## Interview-ready checklist

- [ ] You can name the major Python type checkers and their tradeoffs.
- [ ] You know pyright's strict mode is the typical 2026 default for new projects.
- [ ] You can configure mypy or pyright via `pyproject.toml`.
- [ ] You use `# type: ignore[code]` (with the code) rather than bare `# type: ignore`.
- [ ] You know `typing_extensions` backports new typing features.
- [ ] You run the type checker in CI.
- [ ] You can articulate the strict-adoption migration strategy for legacy code.
- [ ] You know `ignore_missing_imports` is a temporary measure, not a default.

---

**Next up:** [`12-pitfalls-and-pep-timeline.md`](12-pitfalls-and-pep-timeline.md) — common mistakes + version-by-version PEP timeline.
