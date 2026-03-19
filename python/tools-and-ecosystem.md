# Python Tools & Ecosystem Guide

A complete guide to the tools every Python developer needs to know -- package managers, linters, formatters, type checkers, test runners, and more.

---

# TABLE OF CONTENTS

1. [Package & Environment Management](#1-package--environment-management)
2. [Linting & Formatting](#2-linting--formatting)
3. [Type Checking](#3-type-checking)
4. [Testing](#4-testing)
5. [Debugging & Profiling](#5-debugging--profiling)
6. [Build & Packaging](#6-build--packaging)
7. [Documentation](#7-documentation)
8. [Task Runners & Automation](#8-task-runners--automation)
9. [Recommended Toolchain](#9-recommended-toolchain)

---

# 1. PACKAGE & ENVIRONMENT MANAGEMENT

---

## 1.1 uv -- The Modern Python Tool (Replaces pip, venv, pipx, poetry, pyenv)

`uv` is a single tool written in Rust by Astral (the same team behind ruff). It replaces almost every Python package/environment tool. It is **10-100x faster** than pip and is the emerging standard for Python development.

### What uv Replaces

| Old Tool | What It Did | uv Equivalent |
|----------|------------|---------------|
| pip | Install packages | `uv add`, `uv pip install` |
| pip-tools | Lock dependencies | `uv lock` |
| venv / virtualenv | Create virtual environments | `uv venv`, automatic with `uv sync` |
| pyenv | Manage Python versions | `uv python install` |
| pipx | Run CLI tools in isolation | `uvx`, `uv tool install` |
| poetry | Project + dependency management | `uv init`, `uv add`, `uv lock` |
| pip-compile | Pin exact versions | `uv lock` (generates uv.lock) |

### Installation

```bash
# macOS / Linux (recommended)
curl -LsSf https://astral.sh/uv/install.sh | sh

# Homebrew
brew install uv

# Windows
powershell -ExecutionPolicy ByPass -c "irm https://astral.sh/uv/install.ps1 | iex"

# pip (works but not recommended -- you want uv to manage itself)
pip install uv

# Verify installation
uv --version

# Self-update
uv self update
```

### Managing Python Versions (replaces pyenv)

uv downloads and manages Python installations directly -- no need for pyenv.

```bash
# See what's available
uv python list

# Install specific versions
uv python install 3.12
uv python install 3.11 3.10    # install multiple at once
uv python install 3.13         # latest

# See what's installed
uv python list --only-installed

# Pin Python version for a project (creates .python-version file)
uv python pin 3.12

# Uninstall a version
uv python uninstall 3.10

# Where are the Pythons stored?
# macOS/Linux: ~/.local/share/uv/python/
# Windows: %APPDATA%\uv\python\
```

How version pinning works:

```
my-project/
  .python-version     <-- contains "3.12"
  pyproject.toml      <-- contains requires-python = ">=3.10"
```

- `.python-version` -- the exact version used for development
- `requires-python` in pyproject.toml -- the minimum version your project supports
- uv respects both: uses the pinned version locally, validates against requires-python

### Creating Projects

```bash
# Create a new project (application)
uv init my-app
cd my-app

# Create a library (for publishing to PyPI)
uv init --lib my-library

# Create in current directory
mkdir my-project && cd my-project
uv init

# Create with a specific Python version
uv init --python 3.12 my-project
```

Project structure created by `uv init`:

```
my-app/
  pyproject.toml        # project metadata, dependencies, tool config
  .python-version       # pinned Python version (e.g., "3.12")
  .venv/                # virtual environment (created on first uv sync)
  README.md
  src/
    my_app/
      __init__.py       # package init
      main.py           # entry point (if --app flag used)
```

Library structure created by `uv init --lib`:

```
my-library/
  pyproject.toml
  .python-version
  src/
    my_library/
      __init__.py
      py.typed           # marker for PEP 561 typed package
  tests/
    __init__.py
```

### Managing Dependencies

```bash
# --- Adding dependencies ---

uv add requests                     # latest version
uv add "requests>=2.28"             # version constraint
uv add "requests>=2.28,<3.0"        # version range
uv add requests==2.31.0             # exact version
uv add pandas numpy matplotlib      # multiple at once

# Add from a git repo
uv add "package @ git+https://github.com/user/repo.git"
uv add "package @ git+https://github.com/user/repo.git@v1.0"  # specific tag
uv add "package @ git+https://github.com/user/repo.git@main"  # branch

# Add from a local path
uv add "../my-local-package"
uv add --editable "../my-local-package"   # editable install (for development)

# --- Dependency groups ---

# Dev dependencies (not installed in production)
uv add --dev pytest ruff mypy
uv add --dev pytest-cov ipdb

# Custom dependency groups
uv add --group docs mkdocs mkdocs-material
uv add --group test pytest hypothesis

# --- Removing dependencies ---

uv remove requests
uv remove --dev pytest

# --- Viewing dependencies ---

uv pip list                         # all installed packages
uv pip show requests                # details about one package
uv tree                             # dependency tree (like pipdeptree)
```

### The Lock File (uv.lock)

The lock file pins every dependency (including transitive ones) to exact versions. This ensures reproducible builds.

```bash
# Generate / update the lock file
uv lock

# Update a specific package in the lock file
uv lock --upgrade-package requests

# Update all packages to latest compatible versions
uv lock --upgrade

# Install exactly what the lock file says
uv sync

# Sync including dev dependencies (default)
uv sync

# Sync without dev dependencies (e.g., in production)
uv sync --no-dev

# Sync only a specific group
uv sync --group docs
```

How the lock file works:

```
pyproject.toml          -- what you WANT (version ranges)
  "requests>=2.28"
  "pydantic>=2.0"

uv.lock                 -- what you GET (exact versions + hashes)
  requests==2.31.0 (sha256:abc123...)
  pydantic==2.6.1 (sha256:def456...)
  urllib3==2.1.0 (sha256:...)        <-- transitive dependency
  certifi==2024.2.2 (sha256:...)     <-- transitive dependency
```

- **Commit uv.lock to git** -- everyone on the team gets the same versions
- Run `uv sync` on a fresh clone to install everything
- Run `uv lock --upgrade` periodically to get security updates

### Running Code

```bash
# Run a Python script
uv run python app.py

# Run a module
uv run python -m pytest
uv run python -m http.server 8000

# Run any command in the project's virtual environment
uv run flask run
uv run uvicorn main:app --reload
uv run jupyter notebook

# Pass arguments through
uv run python app.py --verbose --output results.json

# Run with a specific Python version (ignoring .python-version)
uv run --python 3.11 python app.py
```

### Inline Script Dependencies (PEP 723)

Run a standalone script with dependencies declared in the file itself -- no project setup needed:

```python
# /// script
# requires-python = ">=3.12"
# dependencies = [
#     "requests",
#     "rich",
# ]
# ///

import requests
from rich import print

response = requests.get("https://api.github.com")
print(response.json())
```

```bash
# uv reads the dependencies from the script header and installs them
uv run script.py

# Add a dependency to an existing script
uv add --script script.py pandas
```

This is powerful for quick scripts, notebooks, and sharing single-file programs.

### Tool Management (replaces pipx)

Install and run Python CLI tools in isolated environments:

```bash
# Run a tool without installing (like npx in JavaScript)
uvx ruff check .
uvx black --check .
uvx httpie GET https://api.example.com
uvx cowsay "hello"
uvx cookiecutter gh:user/template

# Install a tool globally (persists between runs)
uv tool install ruff
uv tool install httpie
uv tool install jupyterlab
uv tool install pre-commit

# List installed tools
uv tool list

# Upgrade a tool
uv tool upgrade ruff
uv tool upgrade --all

# Uninstall
uv tool uninstall httpie

# Where tools are stored
# macOS/Linux: ~/.local/bin/ (binaries), ~/.local/share/uv/tools/ (envs)
```

Difference between `uvx` and `uv tool install`:
- `uvx ruff check .` -- downloads ruff into a temp cache, runs it, caches for reuse
- `uv tool install ruff` -- permanently installs ruff, adds `ruff` to your PATH

### Virtual Environments

uv creates and manages virtual environments automatically, but you can also do it manually:

```bash
# Automatic (recommended) -- created on first uv sync or uv run
uv sync    # creates .venv/ if it doesn't exist, installs everything

# Manual creation
uv venv                     # creates .venv/ in current directory
uv venv --python 3.11       # with specific Python version
uv venv my-env              # custom name

# Activate (only needed for shell integration -- uv run doesn't need it)
source .venv/bin/activate       # macOS/Linux (bash/zsh)
source .venv/bin/activate.fish  # fish
.venv\Scripts\activate          # Windows cmd
.venv\Scripts\Activate.ps1      # Windows PowerShell

# Deactivate
deactivate
```

When do you need to activate?
- `uv run python app.py` -- does NOT need activation (uv handles it)
- Running `python app.py` directly in shell -- NEEDS activation
- IDE integration (VS Code, PyCharm) -- point to `.venv/bin/python`

### Backward Compatibility (pip interface)

uv has a `uv pip` subcommand that works like pip but faster:

```bash
# Drop-in replacement for pip commands
uv pip install requests
uv pip install -r requirements.txt
uv pip install -e ".[dev]"
uv pip uninstall requests
uv pip list
uv pip freeze > requirements.txt
uv pip show requests
uv pip check                    # verify no dependency conflicts

# Compile requirements (like pip-compile from pip-tools)
uv pip compile requirements.in -o requirements.txt
```

Use `uv pip` when working with legacy projects that use requirements.txt instead of pyproject.toml.

### Workspaces (Monorepo Support)

For projects with multiple packages in one repo:

```
my-monorepo/
  pyproject.toml          # root workspace config
  packages/
    core/
      pyproject.toml      # package 1
      src/core/
    api/
      pyproject.toml      # package 2 (depends on core)
      src/api/
    cli/
      pyproject.toml      # package 3 (depends on core)
      src/cli/
```

Root `pyproject.toml`:

```toml
[tool.uv.workspace]
members = ["packages/*"]
```

```bash
# Sync the entire workspace
uv sync

# Run a command in a specific package
uv run --package api uvicorn main:app

# Add a dependency to a specific package
uv add --package api fastapi
```

### Configuration (uv.toml and pyproject.toml)

uv reads configuration from both `pyproject.toml` and `uv.toml`:

```toml
# In pyproject.toml
[tool.uv]
dev-dependencies = [
    "pytest>=7.0",
    "ruff>=0.4.0",
]

[tool.uv.pip]
index-url = "https://pypi.org/simple"
extra-index-url = ["https://download.pytorch.org/whl/cpu"]

[tool.uv.sources]
my-private-package = { index = "company-pypi" }

[[tool.uv.index]]
name = "company-pypi"
url = "https://pypi.company.com/simple"
```

```toml
# Or in uv.toml (standalone, takes precedence)
[pip]
index-url = "https://pypi.org/simple"

[python]
# Prefer system Python
preference = "system"
```

### Environment Variables

```bash
# Use a specific Python
UV_PYTHON=3.11 uv run python app.py

# Use a custom index
UV_INDEX_URL=https://pypi.company.com/simple uv add private-package

# Disable progress bars (for CI)
UV_NO_PROGRESS=1 uv sync

# Cache directory
UV_CACHE_DIR=/tmp/uv-cache uv sync

# Verbose logging
UV_VERBOSE=1 uv sync
```

### Common Workflows

```bash
# --- Starting a new project ---
uv init my-project && cd my-project
uv add fastapi uvicorn sqlalchemy
uv add --dev pytest ruff mypy
uv run uvicorn main:app --reload

# --- Cloning an existing project ---
git clone https://github.com/user/project.git
cd project
uv sync                  # reads pyproject.toml + uv.lock, installs everything

# --- Adding a feature ---
uv add new-library
# write code...
uv run pytest
uv lock                  # update lock file
git add pyproject.toml uv.lock
git commit -m "Add new-library integration"

# --- CI/CD pipeline ---
uv sync --frozen --no-dev   # --frozen = fail if lock file is out of date
uv run pytest
uv build

# --- Updating dependencies ---
uv lock --upgrade                         # upgrade everything
uv lock --upgrade-package requests        # upgrade one package
uv sync                                   # apply the upgrades

# --- Migrating from pip + requirements.txt ---
uv init
uv add $(cat requirements.txt | grep -v "^#" | tr '\n' ' ')
rm requirements.txt
```

### uv vs pip vs poetry -- Comparison

| Feature | pip | poetry | uv |
|---------|-----|--------|-----|
| Speed | Slow | Slow | 10-100x faster |
| Dependency resolution | Basic | Good | Excellent (PubGrub) |
| Lock files | No | poetry.lock | uv.lock |
| Python version management | No | No | Yes |
| Virtual environment creation | Separate (venv) | Built-in | Built-in + automatic |
| Tool runner (like npx) | No | No | Yes (uvx) |
| Inline script deps (PEP 723) | No | No | Yes |
| Workspace / monorepo | No | No | Yes |
| Single binary, no bootstrap | No | No | Yes |
| pip compatibility layer | It IS pip | No | Yes (uv pip) |
| Build & publish | No | Yes | Yes |
| Private registries | .pip.conf | Yes | Yes |

**Takeaway:** uv is the one tool that replaces pip, venv, pyenv, pipx, pip-tools, and poetry. If you're starting fresh, just learn uv.

---

## 1.2 pip -- The Classic Package Installer

Still the default that ships with Python. You'll encounter it everywhere.

```bash
# Install a package
pip install requests

# Install specific version
pip install requests==2.31.0
pip install "requests>=2.28,<3.0"

# Install from requirements file
pip install -r requirements.txt

# Upgrade a package
pip install --upgrade requests

# Uninstall
pip uninstall requests

# Show installed packages
pip list
pip show requests     # details about one package

# Freeze current environment
pip freeze > requirements.txt

# Install in editable/development mode
pip install -e .                    # install current project
pip install -e ".[dev]"             # with optional dev dependencies
```

### pip Limitations
- No dependency locking (no lock file)
- No virtual environment management
- Slow resolver
- No Python version management
- Doesn't handle conflicts well

**Takeaway:** Know pip because it's everywhere, but prefer uv for new projects.

---

## 1.3 venv -- Built-in Virtual Environments

Virtual environments isolate project dependencies so different projects don't conflict.

```bash
# Create a virtual environment
python -m venv .venv

# Activate
source .venv/bin/activate       # macOS/Linux (bash/zsh)
.venv\Scripts\activate          # Windows

# Your prompt changes to show the active env
(.venv) $ python --version
(.venv) $ pip install requests   # installs ONLY in this env

# Deactivate
deactivate

# Delete (just remove the folder)
rm -rf .venv
```

### Why Virtual Environments Matter

```bash
# Without venv:
# Project A needs requests==2.28
# Project B needs requests==2.31
# They conflict -- one breaks!

# With venv:
# Project A has its own .venv with requests==2.28
# Project B has its own .venv with requests==2.31
# No conflict!
```

**Takeaway:** Always use a virtual environment. Never install packages globally with `pip install` (except tools). uv handles this automatically.

---

## 1.4 pyenv -- Python Version Manager

Manage multiple Python versions on one machine. (uv now does this too.)

```bash
# Install pyenv (macOS)
brew install pyenv

# Add to shell config (~/.zshrc)
echo 'eval "$(pyenv init -)"' >> ~/.zshrc

# List available versions
pyenv install --list

# Install Python versions
pyenv install 3.12.2
pyenv install 3.11.7

# Set global default
pyenv global 3.12.2

# Set per-project version
cd my-project
pyenv local 3.11.7    # creates .python-version file

# List installed versions
pyenv versions
```

**Takeaway:** pyenv is mature and widely used. If you're using uv, you don't need pyenv -- uv handles Python versions natively.

---

## 1.5 poetry -- Dependency Management & Packaging

Poetry was the best option before uv. Still widely used in existing projects.

```bash
# Install poetry
curl -sSL https://install.python-poetry.org | python3 -

# Create new project
poetry new my-project
cd my-project

# Add dependencies
poetry add requests
poetry add --group dev pytest ruff

# Install all dependencies
poetry install

# Run commands in the virtual environment
poetry run python app.py
poetry run pytest

# Update dependencies
poetry update

# Build and publish
poetry build
poetry publish
```

### poetry's pyproject.toml

```toml
[tool.poetry]
name = "my-project"
version = "0.1.0"
description = "A sample project"

[tool.poetry.dependencies]
python = "^3.10"
requests = "^2.28"

[tool.poetry.group.dev.dependencies]
pytest = "^7.0"
ruff = "^0.3.0"
```

**Takeaway:** Poetry is still used in many existing projects. Understand it for maintenance, but prefer uv for new work.

---

## 1.6 pipx -- Run Python CLI Tools in Isolation

Install command-line tools without polluting your global Python. (uv tool replaces this.)

```bash
# Install pipx
brew install pipx
pipx ensurepath

# Install tools
pipx install ruff
pipx install httpie
pipx install black

# Run a tool without installing
pipx run cowsay "hello"

# List installed tools
pipx list

# Upgrade
pipx upgrade ruff
```

**Takeaway:** pipx isolates CLI tools. Use `uv tool install` or `uvx` instead if you have uv.

---

## 1.7 conda -- For Data Science

Manages both Python packages AND non-Python dependencies (C libraries, CUDA, etc.).

```bash
# Install via Miniconda (lightweight) or Anaconda (full)
# https://docs.conda.io/en/latest/miniconda.html

# Create environment
conda create -n myenv python=3.11
conda activate myenv

# Install packages (from conda's own repository)
conda install numpy pandas scikit-learn

# Install from pip when not available in conda
pip install some-package

# Export environment
conda env export > environment.yml

# Recreate from file
conda env create -f environment.yml
```

**Takeaway:** Use conda when you need scientific libraries with complex C/Fortran dependencies (CUDA, MKL, etc.). For pure Python projects, uv is simpler and faster.

---

# 2. LINTING & FORMATTING

---

## 2.1 ruff -- The All-in-One Linter & Formatter

Written in Rust. Replaces flake8, isort, black, pyflakes, pycodestyle, pydocstyle, and dozens more. **100x faster** than the tools it replaces.

### Setup

```bash
uv add --dev ruff
# or: pip install ruff
```

### Linting

```bash
# Check for issues
ruff check .

# Auto-fix safe issues
ruff check --fix .

# Show what rules are violated
ruff check --select ALL .

# Check a specific file
ruff check app.py
```

### Formatting

```bash
# Format all files (like black)
ruff format .

# Check formatting without changing files
ruff format --check .

# Format a specific file
ruff format app.py
```

### Configuration in pyproject.toml

```toml
[tool.ruff]
line-length = 88              # same as black default
target-version = "py310"

[tool.ruff.lint]
select = [
    "E",      # pycodestyle errors
    "W",      # pycodestyle warnings
    "F",      # pyflakes
    "I",      # isort (import sorting)
    "N",      # pep8-naming
    "UP",     # pyupgrade
    "B",      # flake8-bugbear
    "SIM",    # flake8-simplify
    "RUF",    # ruff-specific rules
]
ignore = ["E501"]   # ignore line-too-long (formatter handles it)

[tool.ruff.lint.isort]
known-first-party = ["my_package"]

[tool.ruff.format]
quote-style = "double"
indent-style = "space"
```

### What Ruff Catches

```python
# F841: local variable 'x' is assigned but never used
x = 42

# E711: comparison to None (use 'is' not '==')
if value == None:
    pass

# B006: mutable default argument
def f(items=[]):
    pass

# UP035: deprecated import
from typing import List    # use list[...] in 3.9+

# SIM102: collapsible if statements
if a:
    if b:
        pass
# Ruff suggests: if a and b:

# I001: unsorted imports
import os
import abc    # should come before os
```

**Takeaway:** ruff replaces 5+ tools with one. It's the standard linter/formatter for modern Python. Configure it in pyproject.toml and never think about flake8/black/isort separately again.

---

## 2.2 black -- The Opinionated Formatter (Legacy)

Black formats your code with zero configuration. Ruff's formatter is a drop-in replacement.

```bash
pip install black

# Format files
black .
black app.py

# Check without modifying
black --check .

# Show diff
black --diff app.py
```

```toml
# pyproject.toml
[tool.black]
line-length = 88
target-version = ['py310']
```

**Takeaway:** Black popularized opinionated formatting. Ruff's formatter does the same thing 30x faster. Use ruff format instead.

---

## 2.3 isort -- Import Sorting (Legacy)

Sorts imports into sections: stdlib, third-party, local.

```bash
pip install isort

isort .
isort --check .
```

```python
# Before isort:
import os
from my_package import utils
import requests
import sys

# After isort:
import os
import sys

import requests

from my_package import utils
```

**Takeaway:** ruff includes isort functionality (`select = ["I"]`). No need for standalone isort anymore.

---

## 2.4 flake8 -- Classic Linter (Legacy)

```bash
pip install flake8
flake8 .
flake8 --max-line-length 88 app.py
```

**Takeaway:** flake8 was the standard for years. ruff reimplements all its rules and runs 100x faster. Migrate to ruff.

---

## 2.5 pylint -- Deep Static Analysis

More thorough than flake8/ruff but slower and noisier. Catches design issues, not just style.

```bash
pip install pylint
pylint my_package/

# Generate a config file
pylint --generate-rcfile > .pylintrc
```

What pylint catches that ruff doesn't:
- Unused arguments in functions
- Too many branches/returns/arguments (complexity)
- Missing docstrings
- Duplicate code detection
- Class design issues

**Takeaway:** Use pylint as a secondary check for complex projects. Ruff is your primary linter.

---

# 3. TYPE CHECKING

---

## 3.1 mypy -- Static Type Checker

Catches type errors before your code runs.

### Setup

```bash
uv add --dev mypy
# or: pip install mypy
```

### Usage

```bash
mypy app.py
mypy src/
mypy .     # check everything
```

### Configuration

```toml
# pyproject.toml
[tool.mypy]
python_version = "3.12"
strict = true                     # enable all strict checks
warn_return_any = true
warn_unused_configs = true
disallow_untyped_defs = true      # all functions need type hints

[[tool.mypy.overrides]]
module = "tests.*"
disallow_untyped_defs = false     # relax for tests
```

### What It Catches

```python
def greet(name: str) -> str:
    return f"Hello, {name}"

greet(42)    # mypy error: Argument 1 has type "int"; expected "str"

def process(items: list[int]) -> int:
    return sum(items)

process(["a", "b"])   # mypy error: List item has type "str"; expected "int"

# Optional handling
def find(key: str) -> str | None:
    return None

result = find("x")
result.upper()    # mypy error: Item "None" has no attribute "upper"

# Fix:
if result is not None:
    result.upper()    # OK
```

### Gradual Adoption

```python
# Start with no types, add gradually

# type: ignore -- suppress one line
x = some_untyped_function()  # type: ignore

# Per-module overrides in config let you exclude modules not yet typed
```

**Takeaway:** mypy catches real bugs before runtime. Start with `mypy --strict` on new projects. Add gradually to existing code.

---

## 3.2 pyright -- Faster Type Checker (from Microsoft)

Written in TypeScript, used by VS Code's Pylance extension. Faster than mypy, stricter by default.

```bash
pip install pyright
pyright .
```

```toml
# pyproject.toml
[tool.pyright]
pythonVersion = "3.12"
typeCheckingMode = "strict"
```

### mypy vs pyright

| Feature | mypy | pyright |
|---------|------|---------|
| Speed | Moderate | Fast |
| Plugin system | Yes | No |
| IDE integration | Good | Excellent (VS Code) |
| Strictness | Configurable | Stricter by default |
| Community | Larger | Growing |

**Takeaway:** Use pyright if you use VS Code (it's built into Pylance). Use mypy if you need plugins or CI consistency. Both are excellent.

---

## 3.3 beartype -- Runtime Type Checking

Validates types at runtime, not just statically.

```python
from beartype import beartype

@beartype
def add(a: int, b: int) -> int:
    return a + b

add(1, 2)       # OK
add("1", "2")   # Raises BeartypeCallHintParamViolation at RUNTIME
```

**Takeaway:** Use beartype at system boundaries (API inputs, CLI args) where you want runtime guarantees, not just static analysis.

---

# 4. TESTING

---

## 4.1 pytest -- The Standard Test Framework

The de facto standard. More powerful and concise than unittest.

### Setup

```bash
uv add --dev pytest
```

### Writing Tests

```python
# test_math.py

def add(a, b):
    return a + b

# Simple test -- just use assert
def test_add():
    assert add(1, 2) == 3

def test_add_negative():
    assert add(-1, -1) == -2

def test_add_strings():
    assert add("hello ", "world") == "hello world"
```

### Running Tests

```bash
pytest                        # run all tests
pytest test_math.py           # run one file
pytest test_math.py::test_add # run one test
pytest -v                     # verbose output
pytest -x                     # stop on first failure
pytest -k "add"               # run tests matching name pattern
pytest --tb=short             # shorter tracebacks
```

### Fixtures -- Setup and Teardown

```python
import pytest

@pytest.fixture
def database():
    """Create a test database, yield it, then clean up."""
    db = create_test_database()
    yield db                     # test runs here
    db.drop()                    # cleanup after test

@pytest.fixture
def sample_user(database):
    """Fixtures can depend on other fixtures."""
    return database.create_user(name="Alice", age=30)

def test_user_name(sample_user):
    assert sample_user.name == "Alice"

def test_user_age(sample_user):
    assert sample_user.age == 30
```

### Parametrize -- Many Inputs, One Test

```python
@pytest.mark.parametrize("a, b, expected", [
    (1, 2, 3),
    (-1, 1, 0),
    (0, 0, 0),
    (100, 200, 300),
])
def test_add_cases(a, b, expected):
    assert add(a, b) == expected
```

### Testing Exceptions

```python
def test_division_by_zero():
    with pytest.raises(ZeroDivisionError):
        1 / 0

def test_value_error_message():
    with pytest.raises(ValueError, match="invalid literal"):
        int("abc")
```

### Markers -- Skip, xfail, Custom

```python
@pytest.mark.skip(reason="not implemented yet")
def test_future_feature():
    pass

@pytest.mark.skipif(sys.platform == "win32", reason="Unix only")
def test_unix_permissions():
    pass

@pytest.mark.xfail(reason="known bug #123")
def test_known_bug():
    assert broken_function() == expected

# Custom markers
@pytest.mark.slow
def test_heavy_computation():
    pass

# Run only slow tests: pytest -m slow
# Skip slow tests: pytest -m "not slow"
```

### Configuration

```toml
# pyproject.toml
[tool.pytest.ini_options]
testpaths = ["tests"]
python_files = ["test_*.py"]
python_functions = ["test_*"]
addopts = "-v --tb=short"
markers = [
    "slow: marks tests as slow",
    "integration: marks integration tests",
]
```

**Takeaway:** pytest is the only test framework you need. Use fixtures for setup/teardown, parametrize for multiple inputs, and markers for categorization.

---

## 4.2 pytest-cov -- Code Coverage

Shows which lines of your code are actually tested.

```bash
uv add --dev pytest-cov

# Run with coverage
pytest --cov=src
pytest --cov=src --cov-report=html    # generates htmlcov/ directory
pytest --cov=src --cov-report=term-missing   # show missing lines
```

Output:

```
---------- coverage: platform darwin, python 3.12 ----------
Name                    Stmts   Miss  Cover   Missing
-----------------------------------------------------
src/calculator.py          20      2    90%   15, 22
src/utils.py               45      0   100%
-----------------------------------------------------
TOTAL                      65      2    97%
```

```toml
# pyproject.toml
[tool.coverage.run]
source = ["src"]
omit = ["tests/*"]

[tool.coverage.report]
fail_under = 80    # CI fails if coverage drops below 80%
```

**Takeaway:** Aim for 80%+ coverage. 100% is diminishing returns. Focus coverage on business logic, not boilerplate.

---

## 4.3 unittest.mock -- Mocking & Patching

Replace real objects with fake ones during tests.

```python
from unittest.mock import Mock, patch, MagicMock

# Mock an object
api_client = Mock()
api_client.get_user.return_value = {"name": "Alice", "age": 30}
result = api_client.get_user(123)    # returns the fake data

# Patch -- temporarily replace something in a module
# my_app.py calls requests.get internally
with patch("my_app.requests.get") as mock_get:
    mock_get.return_value.status_code = 200
    mock_get.return_value.json.return_value = {"data": "test"}

    result = my_app.fetch_data()    # uses the mock, not real HTTP

# Assert the mock was called correctly
mock_get.assert_called_once_with("https://api.example.com/data")

# As a decorator
@patch("my_app.requests.get")
def test_fetch(mock_get):
    mock_get.return_value.json.return_value = {"key": "value"}
    result = my_app.fetch_data()
    assert result == {"key": "value"}
```

**Takeaway:** Mock external dependencies (APIs, databases, file system) in unit tests. Don't mock the code you're testing.

---

## 4.4 tox / nox -- Test Across Multiple Environments

Run tests against multiple Python versions and configurations.

```bash
pip install nox
```

```python
# noxfile.py
import nox

@nox.session(python=["3.10", "3.11", "3.12"])
def tests(session):
    session.install(".", "pytest")
    session.run("pytest")

@nox.session
def lint(session):
    session.install("ruff")
    session.run("ruff", "check", ".")
```

```bash
nox            # run all sessions
nox -s tests   # run only tests session
```

**Takeaway:** Use nox or tox when you need to test against multiple Python versions, especially for libraries.

---

# 5. DEBUGGING & PROFILING

---

## 5.1 pdb / breakpoint() -- Built-in Debugger

```python
def buggy_function(data):
    result = []
    for item in data:
        breakpoint()           # drops into interactive debugger here
        processed = item * 2
        result.append(processed)
    return result
```

### pdb Commands

| Command | What It Does |
|---------|-------------|
| `n` (next) | Execute next line |
| `s` (step) | Step into function call |
| `c` (continue) | Continue until next breakpoint |
| `p expr` | Print expression |
| `pp expr` | Pretty-print expression |
| `l` (list) | Show source code around current line |
| `w` (where) | Show call stack |
| `q` (quit) | Quit debugger |
| `b 42` | Set breakpoint at line 42 |
| `h` (help) | Show all commands |

### ipdb -- Better pdb

```bash
pip install ipdb
```

```python
import ipdb; ipdb.set_trace()   # colored, tab-completion, better experience
```

**Takeaway:** Use `breakpoint()` (Python 3.7+) to drop into the debugger. Install ipdb for a better experience.

---

## 5.2 timeit -- Micro-benchmarking

```python
import timeit

# Time a simple expression
timeit.timeit("sum(range(1000))", number=10_000)

# Compare approaches
t1 = timeit.timeit("[x**2 for x in range(100)]", number=100_000)
t2 = timeit.timeit("list(map(lambda x: x**2, range(100)))", number=100_000)

print(f"Comprehension: {t1:.3f}s")
print(f"map+lambda:    {t2:.3f}s")
```

```bash
# From command line
python -m timeit "sum(range(1000))"
python -m timeit -s "import math" "math.sqrt(42)"
```

**Takeaway:** Use timeit for comparing small code snippets. Don't use `time.time()` for benchmarks -- timeit handles warmup and repetition properly.

---

## 5.3 cProfile -- Find Slow Functions

```bash
# Profile a script
python -m cProfile -s cumtime app.py

# Sort by different columns
python -m cProfile -s tottime app.py    # total time in function
python -m cProfile -s calls app.py      # number of calls
```

```python
# Profile from code
import cProfile

def slow_function():
    total = 0
    for i in range(1_000_000):
        total += i ** 2
    return total

cProfile.run("slow_function()")
```

Output:

```
   ncalls  tottime  percall  cumtime  percall filename:lineno(function)
        1    0.542    0.542    0.542    0.542 app.py:3(slow_function)
```

### snakeviz -- Visualize Profiles

```bash
pip install snakeviz
python -m cProfile -o profile.prof app.py
snakeviz profile.prof     # opens interactive visualization in browser
```

**Takeaway:** Use cProfile to find which functions are slowest. Use snakeviz to visualize. Profile before optimizing -- don't guess.

---

## 5.4 line_profiler -- Line-by-Line Profiling

```bash
pip install line_profiler
```

```python
# Add @profile decorator (provided by line_profiler, not imported)
@profile
def slow_function():
    result = []
    for i in range(10000):           # Line 4
        result.append(i ** 2)        # Line 5
    filtered = [x for x in result if x % 2 == 0]  # Line 6
    return sum(filtered)             # Line 7
```

```bash
kernprof -l -v app.py
```

Output:

```
Line #  Hits     Time  Per Hit  % Time  Line Contents
     4  10000   5000.0     0.5    25.0  for i in range(10000):
     5  10000  10000.0     1.0    50.0  result.append(i ** 2)
     6      1   3000.0  3000.0    15.0  filtered = [...]
     7      1   2000.0  2000.0    10.0  return sum(filtered)
```

**Takeaway:** When cProfile tells you WHICH function is slow, line_profiler tells you WHICH LINE in that function.

---

## 5.5 memory_profiler -- Track Memory Usage

```bash
pip install memory_profiler
```

```python
from memory_profiler import profile

@profile
def memory_hungry():
    a = [1] * 1_000_000        # ~8 MB
    b = [2] * 2_000_000        # ~16 MB
    del a                       # free ~8 MB
    return b
```

```bash
python -m memory_profiler app.py
```

Output:

```
Line #  Mem usage    Increment  Line Contents
     3   38.0 MiB    0.0 MiB   @profile
     4   45.7 MiB    7.7 MiB   a = [1] * 1_000_000
     5   61.0 MiB   15.3 MiB   b = [2] * 2_000_000
     6   53.3 MiB   -7.7 MiB   del a
     7   53.3 MiB    0.0 MiB   return b
```

**Takeaway:** Use memory_profiler when your program uses too much RAM. It shows exactly which line allocates how much.

---

## 5.6 Rich -- Beautiful Terminal Output & Debugging

```bash
pip install rich
```

```python
from rich import print            # drop-in replacement
from rich.console import Console
from rich.table import Table
from rich.traceback import install

# Pretty-print any object with colors
print({"name": "Alice", "scores": [90, 85, 95]})

# Beautiful tracebacks
install()    # replaces default traceback handler

# Tables
table = Table(title="Users")
table.add_column("Name", style="cyan")
table.add_column("Age", style="green")
table.add_row("Alice", "30")
table.add_row("Bob", "25")
Console().print(table)

# Progress bars
from rich.progress import track
for item in track(range(100), description="Processing..."):
    do_work(item)

# Inspect any object
from rich import inspect
inspect(str, methods=True)
```

**Takeaway:** Rich makes terminal output beautiful. Use `from rich import print` as a drop-in replacement. Install its traceback handler in every project.

---

# 6. BUILD & PACKAGING

---

## 6.1 TOML -- The Language Behind pyproject.toml

Before diving into pyproject.toml, you need to understand TOML (Tom's Obvious Minimal Language). It's the format Python chose as its standard configuration language (PEP 518, PEP 621).

### TOML Basics -- Data Types

```toml
# Strings
name = "Alice"
path = 'C:\Users\Alice'             # literal string (no escape processing)
bio = """
Multi-line
string here
"""

# Integers
port = 8080
large = 1_000_000                    # underscores for readability
hex = 0xDEADBEEF
octal = 0o755
binary = 0b11010110

# Floats
pi = 3.14159
scientific = 5e10
infinity = inf
not_a_number = nan

# Booleans
debug = true
verbose = false

# Date and Time
created = 2026-03-19
updated = 2026-03-19T14:30:00
with_tz = 2026-03-19T14:30:00+05:30
just_time = 14:30:00
```

### TOML Basics -- Collections

```toml
# Arrays (can be multi-line)
colors = ["red", "green", "blue"]

dependencies = [
    "requests>=2.28",
    "pydantic>=2.0",
    "sqlalchemy>=2.0",
]

# Mixed types are allowed
mixed = [1, "hello", true, 3.14]

# Nested arrays
matrix = [[1, 2], [3, 4], [5, 6]]
```

### TOML Basics -- Tables (Dictionaries)

Tables are TOML's name for dictionaries / key-value sections.

```toml
# A table
[database]
host = "localhost"
port = 5432
name = "mydb"

# This is equivalent to the Python dict:
# {"database": {"host": "localhost", "port": 5432, "name": "mydb"}}

# Nested tables
[database.connection]
timeout = 30
retries = 3

# Equivalent to:
# {"database": {"connection": {"timeout": 30, "retries": 3}}}

# Inline tables (for short dictionaries)
author = { name = "Alice", email = "alice@example.com" }

# Array of inline tables
authors = [
    { name = "Alice", email = "alice@example.com" },
    { name = "Bob", email = "bob@example.com" },
]
```

### TOML Basics -- Array of Tables

Double brackets `[[]]` create an array of tables (list of dicts):

```toml
# Each [[item]] adds a new dict to the "item" list
[[item]]
name = "Apple"
price = 1.50

[[item]]
name = "Banana"
price = 0.75

[[item]]
name = "Cherry"
price = 3.00

# Equivalent Python:
# {"item": [
#     {"name": "Apple", "price": 1.50},
#     {"name": "Banana", "price": 0.75},
#     {"name": "Cherry", "price": 3.00},
# ]}
```

### Reading TOML in Python

```python
# Python 3.11+ has tomllib built-in
import tomllib

with open("pyproject.toml", "rb") as f:    # note: "rb" (binary mode)
    config = tomllib.load(f)

# Access values
print(config["project"]["name"])
print(config["project"]["dependencies"])

# Parse a TOML string
data = tomllib.loads("""
[server]
host = "localhost"
port = 8080
""")

# For writing TOML (tomllib is read-only):
# pip install tomli-w
import tomli_w
with open("config.toml", "wb") as f:
    tomli_w.dump(data, f)
```

---

## 6.2 pyproject.toml -- The Standard Config File

The single configuration file for modern Python projects. Replaces setup.py, setup.cfg, MANIFEST.in, and per-tool config files (.flake8, .isort.cfg, mypy.ini, etc.).

### File Structure Overview

pyproject.toml has three main areas:

```toml
# AREA 1: Build System -- how to build this project
[build-system]
# ...

# AREA 2: Project Metadata -- what this project IS
[project]
# ...

# AREA 3: Tool Configuration -- settings for dev tools
[tool.ruff]
# ...
[tool.pytest]
# ...
[tool.mypy]
# ...
```

### [build-system] -- How to Build the Project

This tells Python HOW to build your package into a distributable format.

```toml
[build-system]
requires = ["hatchling"]           # build dependencies
build-backend = "hatchling.build"  # which backend to use
```

Common build backends:

```toml
# Hatchling (recommended for new projects)
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

# Setuptools (legacy, most compatible)
[build-system]
requires = ["setuptools>=68.0", "wheel"]
build-backend = "setuptools.build_meta"

# Flit (minimal, pure Python only)
[build-system]
requires = ["flit_core>=3.4"]
build-backend = "flit_core.buildapi"

# PDM
[build-system]
requires = ["pdm-backend"]
build-backend = "pdm.backend"

# Maturin (for Rust + Python)
[build-system]
requires = ["maturin>=1.0"]
build-backend = "maturin"
```

If you're writing a script/application (not a library), you can omit `[build-system]` entirely.

### [project] -- Project Metadata (PEP 621)

This is the core section. All fields follow PEP 621.

```toml
[project]
# --- Required fields ---
name = "my-awesome-package"        # package name on PyPI
version = "1.2.3"                  # semantic versioning

# --- Recommended fields ---
description = "A short one-line description of the package"
readme = "README.md"               # or readme = {file = "README.md", content-type = "text/markdown"}
license = "MIT"                    # SPDX identifier
requires-python = ">=3.10"        # minimum Python version

authors = [
    { name = "Alice Smith", email = "alice@example.com" },
    { name = "Bob Jones", email = "bob@example.com" },
]
maintainers = [
    { name = "Alice Smith", email = "alice@example.com" },
]

# --- Optional fields ---
keywords = ["web", "api", "framework"]

# Classifiers from https://pypi.org/classifiers/
classifiers = [
    "Development Status :: 4 - Beta",
    "Intended Audience :: Developers",
    "License :: OSI Approved :: MIT License",
    "Programming Language :: Python :: 3",
    "Programming Language :: Python :: 3.10",
    "Programming Language :: Python :: 3.11",
    "Programming Language :: Python :: 3.12",
    "Topic :: Software Development :: Libraries",
]

# Project URLs (shown on PyPI sidebar)
[project.urls]
Homepage = "https://github.com/user/project"
Documentation = "https://project.readthedocs.io"
Repository = "https://github.com/user/project"
Changelog = "https://github.com/user/project/blob/main/CHANGELOG.md"
"Bug Tracker" = "https://github.com/user/project/issues"
```

### [project] -- Dependencies

```toml
[project]
# Runtime dependencies -- installed when users pip install your package
dependencies = [
    "requests>=2.28",              # minimum version
    "pydantic>=2.0,<3.0",          # version range
    "sqlalchemy~=2.0",             # compatible release (~=2.0 means >=2.0, <3.0)
    "click==8.1.7",                # exact version (avoid unless necessary)
    "numpy",                       # any version
    "pywin32; sys_platform == 'win32'",   # platform-specific
    "tomli; python_version < '3.11'",     # Python version-specific
]

# Optional dependency groups -- users install with: pip install my-package[dev]
[project.optional-dependencies]
dev = [
    "pytest>=7.0",
    "pytest-cov>=4.0",
    "ruff>=0.4.0",
    "mypy>=1.8",
    "ipdb",
]
docs = [
    "mkdocs>=1.5",
    "mkdocs-material>=9.0",
    "mkdocstrings[python]",
]
test = [
    "pytest>=7.0",
    "pytest-cov",
    "hypothesis",
]
```

### Version Specifiers Explained

```toml
# These are PEP 440 version specifiers

dependencies = [
    "pkg>=2.0",          # 2.0 or higher
    "pkg>=2.0,<3.0",     # 2.x only
    "pkg~=2.0",          # same as >=2.0, <3.0 (compatible release)
    "pkg~=2.1.3",        # same as >=2.1.3, <2.2.0
    "pkg==2.1.*",        # any 2.1.x version
    "pkg!=1.5.0",        # anything except 1.5.0
    "pkg>=1.0,!=1.3.0",  # 1.0+ but not 1.3.0

    # Environment markers
    "pkg; python_version >= '3.12'",
    "pkg; sys_platform == 'linux'",
    "pkg; implementation_name == 'cpython'",
    "pkg; extra == 'dev'",
]
```

### [project.scripts] -- CLI Entry Points

Create command-line tools that users can run after installation:

```toml
[project.scripts]
# Creates a "my-cli" command that calls main() in my_package.cli
my-cli = "my_package.cli:main"

# Multiple commands
my-serve = "my_package.server:start"
my-migrate = "my_package.db:run_migrations"
```

```python
# src/my_package/cli.py
def main():
    print("Hello from my-cli!")

# After: pip install my-package (or uv sync)
# User can run: my-cli
```

### [project.gui-scripts] -- GUI Entry Points

```toml
[project.gui-scripts]
my-gui = "my_package.gui:main"     # won't show a console window on Windows
```

### [project.entry-points] -- Plugin System

```toml
# Register plugins that other packages can discover
[project.entry-points."my_framework.plugins"]
database = "my_plugin.db:DatabasePlugin"
cache = "my_plugin.cache:CachePlugin"
```

```python
# Other packages discover these via:
from importlib.metadata import entry_points

plugins = entry_points(group="my_framework.plugins")
for plugin in plugins:
    cls = plugin.load()
    instance = cls()
```

### Dynamic Versioning

Instead of hardcoding the version, read it from the code:

```toml
[project]
dynamic = ["version"]         # tells PEP 621 that version is set elsewhere

# With hatchling:
[tool.hatch.version]
path = "src/my_package/__init__.py"    # reads __version__ from this file
```

```python
# src/my_package/__init__.py
__version__ = "1.2.3"
```

### [tool.*] -- Tool Configurations

Every Python tool can store its config in pyproject.toml under `[tool.TOOLNAME]`:

```toml
# --- Ruff (linter + formatter) ---
[tool.ruff]
line-length = 88
target-version = "py310"

[tool.ruff.lint]
select = ["E", "F", "I", "N", "UP", "B", "SIM", "RUF"]
ignore = ["E501"]

[tool.ruff.lint.isort]
known-first-party = ["my_package"]

[tool.ruff.format]
quote-style = "double"
indent-style = "space"

# --- pytest ---
[tool.pytest.ini_options]
testpaths = ["tests"]
python_files = ["test_*.py"]
python_functions = ["test_*"]
addopts = "-v --tb=short --strict-markers"
markers = [
    "slow: marks tests as slow (deselect with '-m \"not slow\"')",
    "integration: marks integration tests",
]
filterwarnings = [
    "error",                          # treat warnings as errors
    "ignore::DeprecationWarning",     # except deprecations
]

# --- Coverage ---
[tool.coverage.run]
source = ["src"]
branch = true                         # measure branch coverage too
omit = ["tests/*", "**/__main__.py"]

[tool.coverage.report]
fail_under = 80                       # CI fails below 80%
show_missing = true
exclude_lines = [
    "pragma: no cover",
    "if TYPE_CHECKING:",
    "if __name__ == .__main__.",
]

# --- mypy ---
[tool.mypy]
python_version = "3.12"
strict = true
warn_return_any = true
warn_unused_configs = true
disallow_untyped_defs = true
check_untyped_defs = true
no_implicit_reexport = true

[[tool.mypy.overrides]]
module = "tests.*"
disallow_untyped_defs = false

[[tool.mypy.overrides]]
module = "third_party_lib.*"
ignore_missing_imports = true

# --- pyright ---
[tool.pyright]
pythonVersion = "3.12"
typeCheckingMode = "strict"
reportMissingTypeStubs = false

# --- uv ---
[tool.uv]
dev-dependencies = [
    "pytest>=7.0",
    "ruff>=0.4",
    "mypy>=1.8",
]

# --- hatch (build backend config) ---
[tool.hatch.build.targets.wheel]
packages = ["src/my_package"]
```

### Complete Real-World Example

Here's a production-ready pyproject.toml:

```toml
[build-system]
requires = ["hatchling"]
build-backend = "hatchling.build"

[project]
name = "taskflow"
version = "2.1.0"
description = "A lightweight task orchestration library"
readme = "README.md"
license = "MIT"
requires-python = ">=3.10"
authors = [
    { name = "Your Name", email = "you@example.com" },
]
keywords = ["tasks", "workflow", "orchestration"]
classifiers = [
    "Development Status :: 4 - Beta",
    "Intended Audience :: Developers",
    "License :: OSI Approved :: MIT License",
    "Programming Language :: Python :: 3.10",
    "Programming Language :: Python :: 3.11",
    "Programming Language :: Python :: 3.12",
    "Typing :: Typed",
]
dependencies = [
    "pydantic>=2.0",
    "httpx>=0.25",
    "structlog>=23.0",
    "tenacity>=8.0",
]

[project.optional-dependencies]
redis = ["redis>=5.0"]
postgres = ["asyncpg>=0.29", "sqlalchemy[asyncio]>=2.0"]
all = ["taskflow[redis,postgres]"]
dev = [
    "pytest>=7.0",
    "pytest-cov>=4.0",
    "pytest-asyncio>=0.23",
    "ruff>=0.4",
    "mypy>=1.8",
    "pre-commit>=3.6",
]
docs = [
    "mkdocs-material>=9.0",
    "mkdocstrings[python]>=0.24",
]

[project.scripts]
taskflow = "taskflow.cli:main"

[project.urls]
Homepage = "https://github.com/user/taskflow"
Documentation = "https://taskflow.readthedocs.io"
Repository = "https://github.com/user/taskflow"
Changelog = "https://github.com/user/taskflow/blob/main/CHANGELOG.md"

[tool.hatch.build.targets.wheel]
packages = ["src/taskflow"]

[tool.ruff]
line-length = 88
target-version = "py310"

[tool.ruff.lint]
select = ["E", "F", "I", "N", "UP", "B", "SIM", "RUF"]

[tool.pytest.ini_options]
testpaths = ["tests"]
asyncio_mode = "auto"
addopts = "-v --tb=short --cov=src/taskflow --cov-report=term-missing"

[tool.mypy]
python_version = "3.10"
strict = true

[[tool.mypy.overrides]]
module = "tests.*"
disallow_untyped_defs = false

[tool.coverage.report]
fail_under = 85
```

### pyproject.toml vs Other Config Files

| Config | Status | Replacement |
|--------|--------|-------------|
| setup.py | Deprecated | `[build-system]` + `[project]` |
| setup.cfg | Deprecated | `[project]` |
| MANIFEST.in | Deprecated | Build backend config |
| requirements.txt | Still used for deployment | `[project.dependencies]` + uv.lock |
| .flake8 | Legacy | `[tool.ruff]` |
| .isort.cfg | Legacy | `[tool.ruff.lint.isort]` |
| mypy.ini | Optional | `[tool.mypy]` |
| pytest.ini | Optional | `[tool.pytest.ini_options]` |
| .coveragerc | Optional | `[tool.coverage]` |

**Takeaway:** pyproject.toml is the ONE file for project metadata, dependencies, build config, and tool settings. It replaces 10+ legacy config files. Every new Python project should use it.

---

## 6.2 Build Backends

Build backends turn your source code into distributable packages (.whl, .tar.gz).

| Backend | Speed | Features |
|---------|-------|----------|
| **hatchling** | Fast | Modern, minimal config |
| **setuptools** | Moderate | Legacy, most compatible |
| **flit-core** | Fast | Minimal, for pure Python |
| **maturin** | Fast | For Rust + Python packages |
| **pdm-backend** | Fast | PEP 517 compliant |

```bash
# Build your package
python -m build            # creates dist/*.whl and dist/*.tar.gz

# Or with uv
uv build
```

**Takeaway:** Use hatchling for new projects. It's fast, modern, and requires minimal config.

---

## 6.3 Publishing to PyPI

```bash
# Build
uv build
# or: python -m build

# Upload to Test PyPI first
uv publish --index testpypi
# or: twine upload --repository testpypi dist/*

# Upload to real PyPI
uv publish
# or: twine upload dist/*

# Install from Test PyPI to verify
pip install --index-url https://test.pypi.org/simple/ my-package
```

**Takeaway:** Always test on Test PyPI before publishing to the real PyPI. Use `uv publish` or `twine`.

---

# 7. DOCUMENTATION

---

## 7.1 Docstrings -- Inline Documentation

```python
def calculate_bmi(weight_kg: float, height_m: float) -> float:
    """Calculate Body Mass Index.

    Args:
        weight_kg: Weight in kilograms.
        height_m: Height in meters.

    Returns:
        The BMI value as a float.

    Raises:
        ValueError: If height is zero or negative.

    Examples:
        >>> calculate_bmi(70, 1.75)
        22.86
    """
    if height_m <= 0:
        raise ValueError("Height must be positive")
    return round(weight_kg / height_m ** 2, 2)
```

### Docstring Styles

```python
# Google style (recommended -- used above)
def func(arg1: int, arg2: str) -> bool:
    """Summary line.

    Args:
        arg1: Description of arg1.
        arg2: Description of arg2.

    Returns:
        Description of return value.
    """

# NumPy style (common in scientific Python)
def func(arg1, arg2):
    """Summary line.

    Parameters
    ----------
    arg1 : int
        Description of arg1.
    arg2 : str
        Description of arg2.

    Returns
    -------
    bool
        Description of return value.
    """
```

**Takeaway:** Use Google-style docstrings. Write them for public functions and classes. Skip them for obvious private helpers.

---

## 7.2 mkdocs / Sphinx -- Documentation Sites

```bash
# mkdocs (simpler, modern, Markdown-based)
pip install mkdocs mkdocs-material mkdocstrings[python]
mkdocs new my-docs
mkdocs serve        # live preview at localhost:8000
mkdocs build        # generate static site

# Sphinx (traditional, reStructuredText, more powerful)
pip install sphinx
sphinx-quickstart docs
```

**Takeaway:** Use mkdocs + Material theme for new projects (Markdown, looks great). Sphinx is still standard for large libraries.

---

# 8. TASK RUNNERS & AUTOMATION

---

## 8.1 Makefile -- Simple Task Runner

```makefile
# Makefile
.PHONY: test lint format typecheck all

test:
	uv run pytest

lint:
	uv run ruff check .

format:
	uv run ruff format .

typecheck:
	uv run mypy src/

all: format lint typecheck test

clean:
	rm -rf __pycache__ .pytest_cache .mypy_cache dist/
```

```bash
make test
make lint
make all     # runs everything
```

**Takeaway:** A Makefile gives your team simple, memorable commands. Works everywhere without extra dependencies.

---

## 8.2 pre-commit -- Git Hook Automation

Runs checks automatically before every commit.

```bash
pip install pre-commit
```

```yaml
# .pre-commit-config.yaml
repos:
  - repo: https://github.com/astral-sh/ruff-pre-commit
    rev: v0.4.0
    hooks:
      - id: ruff
        args: [--fix]
      - id: ruff-format

  - repo: https://github.com/pre-commit/mirrors-mypy
    rev: v1.9.0
    hooks:
      - id: mypy
        additional_dependencies: [types-requests]

  - repo: https://github.com/pre-commit/pre-commit-hooks
    rev: v4.5.0
    hooks:
      - id: trailing-whitespace
      - id: end-of-file-fixer
      - id: check-yaml
      - id: check-added-large-files
```

```bash
pre-commit install                # set up the git hook
pre-commit run --all-files        # run manually
# Now every git commit automatically runs these checks
```

**Takeaway:** pre-commit prevents bad code from ever being committed. Set it up once, never think about it again.

---

## 8.3 GitHub Actions -- CI/CD

```yaml
# .github/workflows/ci.yml
name: CI

on:
  push:
    branches: [main]
  pull_request:
    branches: [main]

jobs:
  test:
    runs-on: ubuntu-latest
    strategy:
      matrix:
        python-version: ["3.10", "3.11", "3.12"]

    steps:
      - uses: actions/checkout@v4

      - name: Install uv
        uses: astral-sh/setup-uv@v3

      - name: Set up Python
        run: uv python install ${{ matrix.python-version }}

      - name: Install dependencies
        run: uv sync

      - name: Lint
        run: uv run ruff check .

      - name: Type check
        run: uv run mypy src/

      - name: Test
        run: uv run pytest --cov=src
```

**Takeaway:** GitHub Actions runs your tests on every push/PR. Use the matrix strategy to test multiple Python versions.

---

# 9. RECOMMENDED TOOLCHAIN

---

## For a New Project in 2026

```
+------------------+-------------------------+
| Need             | Tool                    |
+------------------+-------------------------+
| Python versions  | uv python install       |
| Package manager  | uv                      |
| Virtual envs     | uv (automatic)          |
| Linting          | ruff                    |
| Formatting       | ruff format             |
| Type checking    | mypy or pyright         |
| Testing          | pytest + pytest-cov     |
| Debugging        | breakpoint() + ipdb     |
| Profiling        | cProfile + snakeviz     |
| Build backend    | hatchling               |
| Config file      | pyproject.toml          |
| Pre-commit hooks | pre-commit              |
| CI/CD            | GitHub Actions          |
| Documentation    | mkdocs-material         |
| Terminal output  | rich                    |
+------------------+-------------------------+
```

## Minimal Setup Commands

```bash
# Start a new project from scratch
uv init my-project
cd my-project

# Add your dependencies
uv add fastapi uvicorn

# Add dev tools
uv add --dev pytest pytest-cov ruff mypy ipdb

# Set up pre-commit
uv tool install pre-commit
pre-commit install

# You're ready to code
uv run python -c "print('Ready!')"
```

## Quick Reference Commands

```bash
# Daily workflow
uv run python app.py         # run your code
uv run pytest                # run tests
uv run ruff check --fix .    # lint + autofix
uv run ruff format .         # format
uv run mypy src/             # type check

# Dependency management
uv add package-name          # add dependency
uv remove package-name       # remove dependency
uv sync                      # install everything from lock file
uv lock                      # update lock file

# One-off tool usage
uvx ruff check .             # run tool without installing
uvx black .
uvx httpie GET example.com
```

---

*The Python ecosystem moves fast. As of 2026, uv + ruff + pytest + mypy is the standard modern stack. Master these four and you'll be productive in any Python project.*
