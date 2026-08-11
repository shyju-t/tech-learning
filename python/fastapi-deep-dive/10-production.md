# 10 — Production

**The 60-second version:** A production FastAPI app needs: a real ASGI server (uvicorn or granian), a process manager (gunicorn or built-in), structured logging, observability (metrics, traces), health checks, container orchestration. The patterns are well-trodden — this file is the punch list.

---

## ASGI servers

FastAPI is just an ASGI app. To run it, you need an ASGI server.

### uvicorn (default)

```bash
uvicorn main:app --host 0.0.0.0 --port 8000
```

Production-ready, written in Python with Rust-accelerated parsing (via `httptools`). Single-process by default. For multi-process:

```bash
uvicorn main:app --workers 4 --host 0.0.0.0 --port 8000
```

Each worker has its own Python process and event loop. Multiple workers = multi-core utilization.

### granian (Rust-based, newer)

```bash
pip install granian
granian --interface asgi main:app --workers 4
```

Faster than uvicorn for raw HTTP throughput; written entirely in Rust. Same ASGI spec. As of May 2026, granian is mature enough for production use; many teams have switched.

### gunicorn + uvicorn workers (the older standard)

```bash
gunicorn main:app -w 4 -k uvicorn.workers.UvicornWorker --bind 0.0.0.0:8000
```

Gunicorn manages multiple uvicorn worker processes. Used to be standard; now uvicorn's `--workers` does the same thing more directly. Stick with `uvicorn --workers` unless you specifically want gunicorn's process management features (graceful restart on file changes, etc.).

### Worker count rule of thumb

- **CPU-bound + sync workloads**: `workers = 2 * CPU_cores + 1` (classic uvicorn / gunicorn formula).
- **I/O-bound + async**: fewer workers, more concurrent requests per worker. Often `workers = CPU_cores`.
- **Memory-heavy** (big models loaded): often 1 worker with the model loaded once.

Tune based on profiling. Default to `CPU_cores` and adjust.

---

## Production server config

Common uvicorn flags worth knowing:

```bash
uvicorn main:app \
    --host 0.0.0.0 \
    --port 8000 \
    --workers 4 \
    --loop uvloop \
    --http httptools \
    --proxy-headers \
    --forwarded-allow-ips="10.0.0.0/8" \
    --log-config logging.yaml \
    --access-log \
    --no-server-header \
    --timeout-keep-alive 5
```

- `--loop uvloop` — use uvloop (faster event loop, default already if installed).
- `--http httptools` — use httptools (faster HTTP parser, default if installed).
- `--proxy-headers --forwarded-allow-ips` — trust `X-Forwarded-For` only from your proxy IPs.
- `--log-config` — use a YAML config file for logging (stdout JSON in production).
- `--no-server-header` — don't reveal `Server: uvicorn` header.
- `--timeout-keep-alive 5` — close idle keep-alive after 5s.

Install fast extras:

```bash
pip install 'uvicorn[standard]'    # includes uvloop, httptools, watchfiles
```

---

## Containerizing

A typical Dockerfile for a FastAPI app:

```dockerfile
FROM python:3.13-slim

WORKDIR /app

# Install system deps (if needed for psycopg2, etc.)
RUN apt-get update && apt-get install -y --no-install-recommends \
    gcc libpq-dev && rm -rf /var/lib/apt/lists/*

# Install Python deps first for layer caching
COPY pyproject.toml requirements.txt ./
RUN pip install --no-cache-dir -r requirements.txt

# Copy source
COPY ./src ./src

# Run as non-root
RUN useradd -m -u 1000 appuser
USER appuser

# Healthcheck
HEALTHCHECK --interval=10s --timeout=2s --start-period=10s --retries=3 \
    CMD curl -f http://localhost:8000/health || exit 1

# Run
EXPOSE 8000
CMD ["uvicorn", "src.main:app", "--host", "0.0.0.0", "--port", "8000", "--workers", "4"]
```

Use `python:3.13-slim` (or `3.14-slim` once stable) — small image, official, security-patched.

For larger images with all the extras:

```dockerfile
FROM python:3.13
```

Trade ~600MB for skipping system-deps install. For most apps the slim variant is the right choice.

---

## Structured logging

Plain `print()` and `logger.info("text")` aren't great for production. You want structured JSON logs that can be filtered and queried in your log aggregator.

### Setup

```python
# logging_config.py
import logging
import json
import sys

class JsonFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        payload = {
            "timestamp": self.formatTime(record, "%Y-%m-%dT%H:%M:%S.%fZ"),
            "level": record.levelname,
            "logger": record.name,
            "message": record.getMessage(),
        }
        # Standard LogRecord fields to skip when emitting "extra"
        skip = {
            "name", "msg", "args", "levelname", "levelno", "pathname", "filename",
            "module", "exc_info", "exc_text", "stack_info", "lineno", "funcName",
            "created", "msecs", "relativeCreated", "thread", "threadName",
            "processName", "process", "message", "asctime", "taskName",
        }
        for key, val in record.__dict__.items():
            if key not in skip:
                payload[key] = val
        if record.exc_info:
            payload["exception"] = self.formatException(record.exc_info)
        return json.dumps(payload, default=str)

def setup_logging(level: str = "INFO") -> None:
    handler = logging.StreamHandler(sys.stdout)
    handler.setFormatter(JsonFormatter())
    root = logging.getLogger()
    root.handlers = [handler]
    root.setLevel(level)
    # Quiet some noisy loggers
    logging.getLogger("uvicorn.access").setLevel("WARNING")
```

In `main.py`:

```python
from .logging_config import setup_logging

setup_logging(level=settings.log_level)
logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app):
    logger.info("starting", extra={"env": settings.environment})
    yield
    logger.info("stopped")
```

Now every log line is JSON, includes `extra` fields, and is parseable by any log aggregator.

### structlog

For more sophisticated logging — context binding, ergonomic `logger.bind(...)` syntax, type-safe logging — use `structlog`:

```python
import structlog

structlog.configure(
    processors=[
        structlog.contextvars.merge_contextvars,
        structlog.processors.TimeStamper(fmt="iso"),
        structlog.processors.add_log_level,
        structlog.processors.JSONRenderer(),
    ],
)

logger = structlog.get_logger()

# Usage:
logger.info("created patient", patient_id="P-1", request_id=request.state.request_id)
```

structlog is the modern choice. Its `contextvars` integration lets you bind a `request_id` once per request and have it appear on every subsequent log line automatically.

---

## Request ID and tracing

Every request should have a `request_id` that flows through logs:

```python
from contextvars import ContextVar
import uuid

request_id_ctx: ContextVar[str] = ContextVar("request_id", default="")

@app.middleware("http")
async def request_id_middleware(request: Request, call_next):
    request_id = request.headers.get("X-Request-Id") or str(uuid.uuid4())
    request_id_ctx.set(request_id)
    request.state.request_id = request_id
    response = await call_next(request)
    response.headers["X-Request-Id"] = request_id
    return response
```

Then anywhere in your code:

```python
logger.info("doing thing", extra={"request_id": request_id_ctx.get()})
```

Or with structlog:

```python
import structlog
from structlog.contextvars import bind_contextvars

@app.middleware("http")
async def bind_request_id(request, call_next):
    bind_contextvars(request_id=request.headers.get("X-Request-Id") or str(uuid.uuid4()))
    return await call_next(request)

logger.info("doing thing")    # request_id automatically included
```

For full distributed tracing (cross-service), use OpenTelemetry:

```bash
pip install 'opentelemetry-distro[otlp]' 'opentelemetry-instrumentation-fastapi'
```

```python
from opentelemetry.instrumentation.fastapi import FastAPIInstrumentor
FastAPIInstrumentor.instrument_app(app)
```

Now every request creates a trace span; downstream HTTP calls (with `httpx` instrumented) become child spans. View in Jaeger, Tempo, Honeycomb, etc.

---

## Metrics

For Prometheus-style metrics:

```bash
pip install prometheus-fastapi-instrumentator
```

```python
from prometheus_fastapi_instrumentator import Instrumentator

@asynccontextmanager
async def lifespan(app):
    Instrumentator().instrument(app).expose(app, endpoint="/metrics")
    yield

app = FastAPI(lifespan=lifespan)
```

Now `/metrics` exposes Prometheus metrics: request count, latency histograms, in-flight requests. Scrape with Prometheus, view in Grafana.

For custom metrics:

```python
from prometheus_client import Counter, Histogram

bookings_total = Counter("bookings_total", "Bookings created", ["status"])
booking_duration = Histogram("booking_duration_seconds", "Booking creation duration")

@app.post("/bookings")
@booking_duration.time()
async def create_booking(...):
    try:
        ...
        bookings_total.labels(status="success").inc()
    except Exception:
        bookings_total.labels(status="error").inc()
        raise
```

A few well-chosen metrics beat a sprawl of unused ones:
- **Request latency** (per endpoint, p50 / p95 / p99).
- **Request count** (per endpoint, per status code).
- **Error rate** (4xx and 5xx).
- **Per-business-event counters** (bookings created, cancellations, urgent escalations).
- **Resource saturation** (DB pool active, queue depth).

---

## Health and readiness

```python
@app.get("/health", include_in_schema=False, tags=["meta"])
async def health():
    """Liveness — process is responsive."""
    return {"status": "ok"}

@app.get("/ready", include_in_schema=False, tags=["meta"])
async def ready(
    pool: Annotated[Pool, Depends(get_db_pool)],
    redis: Annotated[Redis, Depends(get_redis)],
):
    """Readiness — dependencies are reachable."""
    try:
        async with pool.acquire() as conn:
            await conn.fetchval("SELECT 1")
        await redis.ping()
    except Exception as e:
        logger.warning("readiness check failed", extra={"error": str(e)})
        raise HTTPException(503, "Not ready")
    return {"status": "ready"}
```

Differences:
- **Liveness** (`/health`) — "is the process alive?" Should *almost never* fail. If it fails, restart the pod.
- **Readiness** (`/ready`) — "can I serve traffic right now?" Can transiently fail (DB blip). Don't restart on failure; remove from load balancer.

For Kubernetes:

```yaml
livenessProbe:
  httpGet:
    path: /health
    port: 8000
  initialDelaySeconds: 10
  periodSeconds: 10
  failureThreshold: 3
readinessProbe:
  httpGet:
    path: /ready
    port: 8000
  initialDelaySeconds: 5
  periodSeconds: 5
  failureThreshold: 2
```

---

## Graceful shutdown

When the process gets SIGTERM (Kubernetes about to kill the pod), you want:
1. Stop accepting new requests.
2. Finish in-flight requests (with a timeout).
3. Run lifespan shutdown.
4. Exit cleanly.

uvicorn handles this by default. The relevant flag:

```bash
uvicorn main:app --timeout-graceful-shutdown 30
```

Gives 30 seconds for in-flight requests to finish. After that, they're cancelled.

For Kubernetes, set `terminationGracePeriodSeconds` higher than uvicorn's grace:

```yaml
spec:
  terminationGracePeriodSeconds: 60
```

Otherwise K8s SIGKILLs before uvicorn finishes.

---

## Production checklist

Before shipping:

- [ ] All env vars documented in `.env.example`.
- [ ] `pyproject.toml` pins major versions of dependencies.
- [ ] Docker image runs as non-root.
- [ ] Logs are JSON, go to stdout.
- [ ] `request_id` flows through logs.
- [ ] `/health` and `/ready` endpoints exist.
- [ ] Sentry / Datadog / similar configured for error tracking.
- [ ] Prometheus metrics exposed.
- [ ] OpenTelemetry tracing configured (if using).
- [ ] CORS origins are explicit (not `*`).
- [ ] Rate limiting at the edge (reverse proxy or per-route).
- [ ] Auth dependencies on all non-public endpoints.
- [ ] Response models on every endpoint.
- [ ] No secrets in source / logs.
- [ ] Lifespan correctly creates and tears down resources.
- [ ] Graceful shutdown configured (`--timeout-graceful-shutdown`).
- [ ] OpenAPI docs only exposed in dev/staging (not prod).
- [ ] All external calls have timeouts.
- [ ] Database connection pool sized appropriately.
- [ ] Resource limits set in container (CPU, memory).

---

## Hiding `/docs` and `/redoc` in production

```python
app = FastAPI(
    docs_url="/docs" if settings.environment != "production" else None,
    redoc_url="/redoc" if settings.environment != "production" else None,
    openapi_url="/openapi.json" if settings.environment != "production" else None,
)
```

In production, `/docs` is fingerprintable info for attackers (lists every endpoint, every model). Either disable or put behind auth.

---

## Performance tuning

Order to consider, in priority:

### 1. Use async for I/O-bound endpoints
The single biggest win. See [`04-async-and-concurrency.md`](04-async-and-concurrency.md).

### 2. Long-lived clients via lifespan
Don't open HTTP / DB connections per request. See [`07-lifespan-and-resources.md`](07-lifespan-and-resources.md).

### 3. Use `ORJSONResponse` for fast JSON output

```python
from fastapi.responses import ORJSONResponse
app = FastAPI(default_response_class=ORJSONResponse)
```

orjson is significantly faster than the stdlib JSON encoder for large responses.

### 4. Tune database connection pool

Pool too small: requests wait for connections. Pool too large: DB struggles. Default ~20 is fine for most apps. Watch `pool_used / pool_size` in metrics.

### 5. Use `model_construct()` for trusted DB rows

When loading from your DB (already validated), construct without re-validating:

```python
patient = Patient.model_construct(**dict(row))    # skip Pydantic validation
```

See [`../pydantic-deep-dive/09-performance-and-internals.md`](../pydantic-deep-dive/09-performance-and-internals.md).

### 6. Profile before optimizing

Most FastAPI apps in production are not CPU-bound on the framework. They're bound on:
- DB queries (use indexes, EXPLAIN, query plans).
- External API calls (timeouts, retries, circuit breakers).
- LLM calls (cache, smaller models, prompt caching).

Profile with `py-spy` or built-in `cProfile`. Don't optimize without measurement.

---

## Deployment shapes

The most common deployment shapes for FastAPI in 2026:

### Container (Kubernetes / ECS / Cloud Run)
The default. Build a Docker image, deploy to a container orchestrator. Horizontal scale with replicas. Health checks via `/ready`. The shape we've been describing.

### Serverless (Lambda, Cloud Functions, Vercel)
Less common but possible. Use Mangum (`pip install mangum`) to adapt FastAPI to AWS Lambda. Cold starts are real (especially with ML models loaded). For latency-sensitive APIs, container is usually better.

Vercel added FastAPI lifespan support in late 2025 — you can deploy FastAPI to Vercel with proper startup/shutdown semantics now.

### Bare metal / VM
Just run uvicorn on a VM behind Nginx. Older but still works. The downside is manual deploy / scaling.

For most modern apps: containerize, deploy to Kubernetes (or a managed equivalent), use horizontal pod autoscaling on CPU + custom metrics.

---

## A worked example: production-ready main.py

```python
import logging
from contextlib import asynccontextmanager, AsyncExitStack
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import ORJSONResponse
from prometheus_fastapi_instrumentator import Instrumentator

from .config import Settings
from .deps import get_db_pool
from .logging_config import setup_logging
from .middleware import RequestIdMiddleware, ErrorLoggingMiddleware
from .errors import register_exception_handlers
from .routers import patients, doctors, health

logger = logging.getLogger(__name__)

@asynccontextmanager
async def lifespan(app: FastAPI):
    settings = Settings()
    setup_logging(level=settings.log_level)
    logger.info("starting", extra={"env": settings.environment})

    async with AsyncExitStack() as stack:
        # Set up resources (DB pool, HTTP client, LLM client, etc.)
        app.state.db_pool = await create_db_pool(settings.database_url)
        stack.push_async_callback(app.state.db_pool.close)

        app.state.http = httpx.AsyncClient(timeout=httpx.Timeout(5.0))
        stack.push_async_callback(app.state.http.aclose)

        Instrumentator().instrument(app).expose(app, endpoint="/metrics")

        logger.info("ready")
        yield
        logger.info("shutting down")

settings = Settings()

app = FastAPI(
    title="MediBook Phone Assistant",
    version="1.0.0",
    lifespan=lifespan,
    default_response_class=ORJSONResponse,
    docs_url="/docs" if settings.environment != "production" else None,
    redoc_url="/redoc" if settings.environment != "production" else None,
    openapi_url="/openapi.json" if settings.environment != "production" else None,
)

# Middleware (order matters: last added = outermost)
app.add_middleware(ErrorLoggingMiddleware)
app.add_middleware(RequestIdMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-Request-Id"],
)

# Exception handlers
register_exception_handlers(app)

# Routes
app.include_router(health.router)
app.include_router(patients.router)
app.include_router(doctors.router)
```

Run:

```bash
uvicorn src.main:app --host 0.0.0.0 --port 8000 --workers 4 --timeout-graceful-shutdown 30
```

Deploy as a container, scale horizontally. This is the shape most production FastAPI apps converge to.

---

## Common pitfalls in production

### Logging Python exceptions without context

```python
except Exception as e:
    logger.error(f"failed: {e}")    # only the message, no traceback
```

Use `logger.exception(...)` to include the stack trace. Or `logger.error(..., exc_info=True)`.

### Using `print()` instead of `logger`

Easy in dev; in prod, your logging pipeline needs structured logs. `print()` doesn't go through formatters.

### Forgetting to set log level for noisy modules

`uvicorn.access` logs every request. Either disable or filter — otherwise log volume balloons.

### Running with too many workers

`workers = 16` on a 4-core machine just makes things worse — context-switching dominates. Default to `cpu_count` and tune from there.

### No graceful shutdown handling

Worker dies in the middle of processing → request is lost. Configure `--timeout-graceful-shutdown` and Kubernetes `terminationGracePeriodSeconds`.

### Exposing `/docs` in production

It's a beautiful API discovery tool — for attackers and competitors as much as developers. Disable it in prod, or put behind auth.

### No `/health` differentiation

If liveness fails on transient DB issues, K8s restarts the pod every 30s — making the problem worse. Keep liveness simple (process alive); put dependency checks in readiness.

### Hardcoding config

`if settings.environment == "production":` peppered through code. Better: configure via Pydantic Settings, branch on the setting at the top of the file (or in lifespan), and *behavior* doesn't check environment.

### Not testing in a production-like environment

Local Docker compose or staging should match prod (same image, same env vars, same Redis / DB). Bugs that only show up in prod are usually environment differences.

---

## Interview-ready checklist

- [ ] You can run a production FastAPI app with uvicorn and proper worker count.
- [ ] You know to set `--proxy-headers --forwarded-allow-ips` behind a load balancer.
- [ ] You configure structured JSON logging with request IDs.
- [ ] You expose `/health` (liveness) and `/ready` (readiness).
- [ ] You instrument with Prometheus metrics + OpenTelemetry traces.
- [ ] You disable `/docs` in production.
- [ ] You know graceful shutdown timing matters.
- [ ] You can write a Dockerfile that runs as non-root with a healthcheck.
- [ ] You profile before optimizing.
- [ ] You can articulate when to add `ORJSONResponse` and `model_construct`.

---

**Next up:** [`11-pitfalls-and-changes.md`](11-pitfalls-and-changes.md) — common mistakes + recent FastAPI version changes + Pydantic v1→v2 implications.
