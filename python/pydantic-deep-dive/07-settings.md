# 07 — Settings

**The 60-second version:** `pydantic-settings` is the sister package to Pydantic for configuration management. Subclass `BaseSettings` and Pydantic loads from environment variables, dotenv files, secrets directories, AWS Secrets Manager, etc. — with the same validation as a normal `BaseModel`. It's the standard way to manage app config in Python in 2026.

---

## Setup

```bash
pip install pydantic-settings
```

Note: this is a separate package from `pydantic`. Was bundled in v1; split out in v2.

---

## The basics

```python
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_file=".env", extra="ignore")

    database_url: str
    api_key: str
    debug: bool = False
    max_connections: int = 100

settings = Settings()    # reads from env vars (and .env if present)
```

By default, Pydantic Settings looks for env vars matching the field names (case-insensitive on most platforms):

```bash
export DATABASE_URL="postgres://localhost/mydb"
export API_KEY="sk-1234"
export DEBUG="true"
```

Then `Settings()` loads them. Fields without defaults are *required* — missing env vars become `ValidationError`.

---

## Where settings come from

`BaseSettings` looks in this order (highest priority first):

1. **Arguments to `Settings(...)`** — explicit override.
2. **Environment variables** — `os.environ`.
3. **Dotenv files** — `.env` (or whatever you configure).
4. **Secrets directory** — for Docker/Kubernetes secrets mounted as files.
5. **`Field(default=...)` defaults** — fallback.

You can also customize the order or add custom sources.

---

## Dotenv files

```python
class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=".env",
        env_file_encoding="utf-8",
        extra="ignore",         # don't fail on unrelated env vars
    )

    database_url: str
    api_key: str
```

`.env` file:

```bash
DATABASE_URL=postgres://localhost/mydb
API_KEY=sk-1234
DEBUG=true
```

The dotenv file is read at `Settings()` instantiation time. Real env vars take precedence over the file, so you can override locally:

```bash
DATABASE_URL=postgres://other/db python app.py     # uses the override, not the .env value
```

Multiple env files (later wins):

```python
model_config = SettingsConfigDict(env_file=(".env", ".env.local"))
```

`.env.local` overrides `.env`. Useful for "shared defaults" plus "developer overrides."

---

## Prefix everything with an app name

To avoid env-var collisions in shared environments:

```python
class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MEDIBOOK_", env_file=".env")

    api_key: str             # reads MEDIBOOK_API_KEY
    database_url: str        # reads MEDIBOOK_DATABASE_URL
```

Standard practice for any app that runs alongside other apps.

---

## Nested settings (sub-models)

Real config has structure — not all flat:

```python
from pydantic import BaseModel
from pydantic_settings import BaseSettings, SettingsConfigDict

class DatabaseConfig(BaseModel):
    url: str
    pool_size: int = 10
    timeout_seconds: float = 5.0

class LLMConfig(BaseModel):
    api_key: str
    model: str = "claude-haiku-4-5"
    max_tokens: int = 500

class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_nested_delimiter="__",
        env_file=".env",
    )

    debug: bool = False
    database: DatabaseConfig
    llm: LLMConfig
```

Env vars:

```bash
DEBUG=true
DATABASE__URL=postgres://localhost/mydb
DATABASE__POOL_SIZE=20
LLM__API_KEY=sk-1234
LLM__MODEL=claude-opus-4-7
```

The `env_nested_delimiter="__"` separates the parent and child names. So `DATABASE__URL` becomes `settings.database.url`.

This is far cleaner than 30 flat env vars when your config has structure.

---

## Secret types

For sensitive values:

```python
from pydantic import SecretStr
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    api_key: SecretStr
    db_password: SecretStr

settings = Settings()
print(settings)
# api_key=SecretStr('**********') db_password=SecretStr('**********')

settings.api_key.get_secret_value()
# 'actual-secret-value'
```

`SecretStr` (and `SecretBytes`) hide the value from `repr` and `str`. They're not encrypted at rest — just a "don't accidentally print this" guard. The value still lives in memory.

---

## Secrets from files (Docker / Kubernetes secrets)

Common in containerized deploys: secrets are mounted as files:

```
/run/secrets/database_url
/run/secrets/api_key
```

```python
class Settings(BaseSettings):
    model_config = SettingsConfigDict(secrets_dir="/run/secrets")

    database_url: str
    api_key: str
```

Pydantic reads `/run/secrets/database_url` for `database_url`. Useful for K8s where secrets are mounted as files, not env vars.

---

## Required vs optional settings

```python
class Settings(BaseSettings):
    api_key: str                          # required — fails if missing
    log_level: str = "INFO"               # optional with default
    redis_url: str | None = None          # optional, may be None
    feature_flags: list[str] = []         # default empty list
```

The fail-on-missing behavior is critical: it forces you to either provide the value or explicitly default it. No silent "well, it's None" surprises.

---

## Computed and post-init

Sometimes a setting depends on others:

```python
from pydantic import Field, model_validator
from typing import Self

class Settings(BaseSettings):
    environment: str = "development"
    sentry_dsn: str | None = None

    @model_validator(mode="after")
    def require_sentry_in_prod(self) -> Self:
        if self.environment == "production" and not self.sentry_dsn:
            raise ValueError("SENTRY_DSN required in production")
        return self
```

This runs after env loading, so it can enforce conditional rules.

---

## Multiple environments

A common pattern: shared defaults, overridden per environment:

```python
class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_file=(".env", ".env.local"),
        extra="ignore",
    )

    environment: Literal["development", "staging", "production"] = "development"
    database_url: str
    api_key: str
    debug: bool = False
```

`.env`:
```bash
ENVIRONMENT=development
DATABASE_URL=postgres://localhost/dev
DEBUG=true
```

`.env.local` (gitignored, per-developer):
```bash
DATABASE_URL=postgres://localhost/my_dev
API_KEY=sk-developer-key
```

Production: env vars set by orchestrator (no .env files needed).

---

## Field-level customization

```python
from pydantic import Field

class Settings(BaseSettings):
    api_key: str = Field(alias="LLM_API_KEY")    # different env var name
```

Env: `LLM_API_KEY=sk-1234` — settings field is `api_key`.

This is useful for migrations (an env var was renamed; map old to new) or for clarity (`LLM_API_KEY` is more descriptive than `API_KEY`).

---

## Loading from JSON / YAML

Out of the box, Pydantic Settings supports env vars and dotenv. For JSON/YAML, use the `SettingsSourceCallable` mechanism:

```python
import json
from pydantic_settings import BaseSettings, PydanticBaseSettingsSource, SettingsConfigDict
from typing import Any

class JsonConfigSource(PydanticBaseSettingsSource):
    def __init__(self, settings_cls, json_file: str):
        super().__init__(settings_cls)
        with open(json_file) as f:
            self._data = json.load(f)

    def get_field_value(self, field, field_name: str) -> tuple[Any, str, bool]:
        value = self._data.get(field_name)
        return value, field_name, False

    def __call__(self) -> dict[str, Any]:
        return {k: self.get_field_value(None, k)[0] for k in self._data}

class Settings(BaseSettings):
    model_config = SettingsConfigDict(json_file="config.json")

    @classmethod
    def settings_customise_sources(
        cls, settings_cls, init_settings, env_settings, dotenv_settings, file_secret_settings,
    ):
        return (init_settings, env_settings, JsonConfigSource(settings_cls, "config.json"))

    api_key: str
    database_url: str
```

This is more involved than simple env-var loading. Most teams don't need it; standard env / dotenv covers 90% of cases.

For YAML or TOML configs, similar shape — write a custom source and add it to the chain.

---

## Singleton pattern

Most apps want one settings instance loaded at startup:

```python
# config.py
from functools import lru_cache
from .settings_class import Settings

@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()

# Usage:
settings = get_settings()
```

`lru_cache(maxsize=1)` makes this effectively a singleton. The first call loads from env; subsequent calls return the cached instance.

For FastAPI:

```python
from fastapi import Depends

@app.get("/health")
def health(settings: Annotated[Settings, Depends(get_settings)]) -> dict:
    return {"env": settings.environment}
```

`Depends(get_settings)` plays nicely with FastAPI's dependency injection — and if you swap the implementation in tests (via `app.dependency_overrides`), settings get swapped too.

---

## Testing with overrides

For tests, you don't want to set real env vars:

```python
import pytest
from pydantic_settings import BaseSettings

class Settings(BaseSettings):
    api_key: str
    debug: bool = False

@pytest.fixture
def test_settings(monkeypatch):
    monkeypatch.setenv("API_KEY", "test-key")
    monkeypatch.setenv("DEBUG", "true")
    return Settings()
```

Or pass kwargs directly:

```python
def test_settings_loaded():
    s = Settings(api_key="test-key", debug=True)
    assert s.api_key == "test-key"
    assert s.debug is True
```

The kwargs override any env-var values. Useful for unit tests that need *specific* values.

For integration tests, use a separate `.env.test` and load it explicitly.

---

## A worked example: a typical service config

```python
from typing import Literal
from pydantic import BaseModel, SecretStr
from pydantic_settings import BaseSettings, SettingsConfigDict

class DatabaseConfig(BaseModel):
    url: str
    pool_size: int = 10
    timeout_seconds: float = 5.0

class RedisConfig(BaseModel):
    url: str
    max_connections: int = 50
    socket_timeout: float = 1.0

class LLMConfig(BaseModel):
    provider: Literal["anthropic", "openai"] = "anthropic"
    api_key: SecretStr
    model: str = "claude-haiku-4-5"
    timeout_seconds: float = 8.0
    max_retries: int = 3

class ObservabilityConfig(BaseModel):
    sentry_dsn: SecretStr | None = None
    log_level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] = "INFO"
    metrics_enabled: bool = True

class AppSettings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="MEDIBOOK_",
        env_nested_delimiter="__",
        env_file=(".env", ".env.local"),
        extra="ignore",
    )

    environment: Literal["development", "staging", "production"] = "development"

    database: DatabaseConfig
    redis: RedisConfig
    llm: LLMConfig
    observability: ObservabilityConfig = ObservabilityConfig()

    @model_validator(mode="after")
    def require_sentry_in_prod(self) -> Self:
        if self.environment == "production" and not self.observability.sentry_dsn:
            raise ValueError("Sentry DSN required in production")
        return self
```

Env vars expected:

```bash
MEDIBOOK_ENVIRONMENT=production
MEDIBOOK_DATABASE__URL=postgres://...
MEDIBOOK_DATABASE__POOL_SIZE=20
MEDIBOOK_REDIS__URL=redis://...
MEDIBOOK_LLM__API_KEY=sk-...
MEDIBOOK_LLM__MODEL=claude-opus-4-7
MEDIBOOK_OBSERVABILITY__SENTRY_DSN=https://...
MEDIBOOK_OBSERVABILITY__LOG_LEVEL=INFO
```

What this provides:
- Hierarchical config — clear grouping.
- Cross-section validation — Sentry required in prod.
- Secrets hidden from logs.
- All sensible defaults documented in code.
- Type-safe access throughout the app: `settings.llm.model`, `settings.database.pool_size`.

This is the production-grade settings pattern. Worth setting up once at the start of any non-trivial Python service.

---

## Common pitfalls

### Setting case-sensitivity assumptions

Env var names are *case-sensitive* on Unix but Pydantic Settings is case-insensitive by default. To force case-sensitive:

```python
model_config = SettingsConfigDict(case_sensitive=True)
```

Useful for catching `Api_Key` vs `API_KEY` confusion. Most teams don't bother.

### Reading secrets at import time

```python
# config.py — runs at import
settings = Settings()    # fails immediately if env vars are missing
```

This is fine for production (you want to fail fast on missing config) but breaks tests that don't set env vars. Use `get_settings()` lazily instead:

```python
@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()
```

Now nothing reads env until it's needed.

### Forgetting `extra="ignore"`

```python
class Settings(BaseSettings):
    api_key: str
    # nothing else
```

If your environment has 50 unrelated env vars (`PATH`, `HOME`, `LANG`, etc.), strict mode would fail on each. `extra="ignore"` is the right default for `BaseSettings`. It's the *opposite* of regular `BaseModel` where `extra="forbid"` is best for untrusted JSON.

### Putting `.env` in version control

`.env` files often contain secrets. Add them to `.gitignore`:

```
.env
.env.local
.env.*.local
```

Commit a `.env.example` with the *names* of required vars (no values) so new developers know what to set.

### Using `BaseSettings` for runtime data

`BaseSettings` is for *configuration* — values that exist before the app starts and don't change. For runtime data (a user's session, a feature flag fetched from a server), use a regular `BaseModel`.

---

## Interview-ready checklist

- [ ] You know `pydantic-settings` is a separate install from `pydantic`.
- [ ] You can write a `BaseSettings` class with env-var loading and dotenv support.
- [ ] You can use `env_nested_delimiter` for hierarchical config.
- [ ] You use `SecretStr` for sensitive values.
- [ ] You know the priority order of sources (init > env > dotenv > secrets dir > defaults).
- [ ] You use `@lru_cache(maxsize=1)` on a `get_settings()` factory for the singleton pattern.
- [ ] You override settings cleanly in tests (via kwargs or `monkeypatch`).
- [ ] You know to add `.env*` to `.gitignore`.

---

**Next up:** [`08-application-patterns.md`](08-application-patterns.md) — FastAPI request/response, LLM tool calling, structured outputs.
