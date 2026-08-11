# 05 — Middleware and Security

**The 60-second version:** Middleware wraps every request — used for CORS, GZip, request IDs, logging, auth pre-checks. FastAPI inherits Starlette's middleware system. Authentication is usually done as a dependency (file 03), not middleware. CORS, security headers, and rate limiting are typical middleware concerns. The middleware chain runs in declaration order (first added = outermost).

---

## When to use middleware vs dependencies

| Concern | Where it goes | Why |
|---------|---------------|-----|
| Authentication (read user from token) | Dependency (`get_current_user`) | Per-route opt-in; can vary by endpoint |
| CORS | Middleware | Cross-cutting; runs before routing |
| GZip compression | Middleware | Wraps the response |
| Request ID generation | Middleware | Available before routing decisions |
| Structured logging context | Middleware | Need to set up before any handler runs |
| Rate limiting (global) | Middleware | Reject before consuming resources |
| Rate limiting (per-user) | Dependency | Needs auth context first |
| Security headers (CSP, X-Frame-Options) | Middleware | Apply to all responses |
| Per-request DB transaction | Dependency (`yield`-style) | Tied to handler success/failure |
| API key check (global) | Middleware | Applies before routing; cheap reject |
| Request body logging | Middleware (with caveats) | Needs raw body access |

The rule of thumb: **middleware for cross-cutting infra, dependencies for per-route concerns**. When in doubt, prefer dependencies — they're more granular and testable.

---

## Built-in middleware

FastAPI inherits Starlette's middleware. The most-used:

### CORS

```python
from fastapi.middleware.cors import CORSMiddleware

app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://app.medibook.fr", "https://app.medibook.de"],
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type"],
    max_age=600,
)
```

Things to know:
- **`allow_origins=["*"]` is permissive** — fine for fully public APIs, but blocks cookies (`allow_credentials=True` requires explicit origins, not `*`).
- **List the methods explicitly.** Don't `["*"]` unless you really mean it.
- **`max_age` caches the preflight** — saves an extra request.
- **For different origins per environment**, build the list from settings:
  ```python
  app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, ...)
  ```

### GZip

```python
from fastapi.middleware.gzip import GZipMiddleware

app.add_middleware(GZipMiddleware, minimum_size=1000)
```

Compresses responses larger than `minimum_size` bytes. Most reverse proxies (Nginx, Cloudflare) handle this for you — only add this middleware if you're serving directly without a reverse proxy.

### Trusted host

```python
from fastapi.middleware.trustedhost import TrustedHostMiddleware

app.add_middleware(
    TrustedHostMiddleware,
    allowed_hosts=["api.medibook.fr", "*.medibook.fr"],
)
```

Rejects requests with `Host` headers not in the list. Defense-in-depth against DNS rebinding and Host header injection. Wildcards work.

### HTTPS redirect

```python
from fastapi.middleware.httpsredirect import HTTPSRedirectMiddleware

app.add_middleware(HTTPSRedirectMiddleware)
```

Redirects HTTP to HTTPS. In production behind a load balancer that handles TLS termination, this is usually done at the load balancer instead.

---

## Middleware order

Middleware applied with `add_middleware` runs **outermost first** on incoming requests. The mental model:

```
Request enters → CORS → GZip → Auth check → ... → Route handler → ...
                                                         ↓
Response leaves ← CORS ← GZip ← Auth check ← ... ← Route handler ←
```

If you add CORS first, GZip second, then on a request CORS runs first (outermost), GZip second. On the response, GZip runs first (compresses), CORS runs second (adds headers).

The order matters for some combinations:
- **CORS should be outermost** (so 4xx responses still get CORS headers).
- **GZip should be inner** (so it compresses the final response, not the CORS preflight).

The convention: add CORS last (so it ends up outermost in the middleware chain).

---

## Custom middleware

The most common pattern — request ID + timing:

```python
import time
import uuid
from fastapi import FastAPI, Request

app = FastAPI()

@app.middleware("http")
async def add_request_id_and_timing(request: Request, call_next):
    request_id = request.headers.get("X-Request-Id") or str(uuid.uuid4())
    request.state.request_id = request_id

    start = time.perf_counter()
    response = await call_next(request)
    elapsed_ms = (time.perf_counter() - start) * 1000

    response.headers["X-Request-Id"] = request_id
    response.headers["X-Response-Time-Ms"] = f"{elapsed_ms:.1f}"
    return response
```

Things to notice:
- **`@app.middleware("http")`** is the decorator form. Equivalent to subclassing `BaseHTTPMiddleware`.
- **`request.state`** is a per-request namespace where you can attach arbitrary data — accessible later in dependencies and endpoints via `request.state.X`.
- **`call_next(request)`** runs the rest of the chain, including the endpoint, and returns the response.
- **Headers can be added/modified** before returning.

### Class-based middleware (for more complex cases)

```python
from starlette.middleware.base import BaseHTTPMiddleware

class StructuredLoggingMiddleware(BaseHTTPMiddleware):
    def __init__(self, app, logger):
        super().__init__(app)
        self.logger = logger

    async def dispatch(self, request: Request, call_next):
        start = time.perf_counter()
        request_id = str(uuid.uuid4())
        request.state.request_id = request_id

        try:
            response = await call_next(request)
            elapsed = (time.perf_counter() - start) * 1000
            self.logger.info(
                "request",
                extra={
                    "request_id": request_id,
                    "path": request.url.path,
                    "method": request.method,
                    "status": response.status_code,
                    "duration_ms": elapsed,
                },
            )
            return response
        except Exception as e:
            self.logger.exception("unhandled", extra={"request_id": request_id})
            raise

app.add_middleware(StructuredLoggingMiddleware, logger=app_logger)
```

Use a class when the middleware has configuration (logger, settings) or non-trivial setup.

### Middleware caveats

- **Don't read the request body in middleware** unless you handle the "body has been consumed" issue. Once read, the body needs to be re-injected for the endpoint to see it. This is a real source of bugs. If you need the body in middleware (e.g., for HMAC signature checks), use a dependency on the endpoint instead.
- **Async only.** All FastAPI middleware is async.
- **Errors short-circuit the chain.** If middleware raises, later middleware and the endpoint don't run; the exception propagates back through outer middleware.

---

## Authentication patterns

Auth almost always belongs in a dependency, not middleware. The reasons:

- Different routes need different auth (some open, some user, some admin).
- The user object should be injected into the endpoint, not just attached.
- Easier to test (override the dependency).

The standard shape:

```python
from fastapi import Depends, HTTPException
from fastapi.security import HTTPBearer, HTTPAuthorizationCredentials

bearer = HTTPBearer()

async def get_current_user(
    credentials: Annotated[HTTPAuthorizationCredentials, Depends(bearer)],
) -> User:
    user = await verify_jwt(credentials.credentials)
    if user is None:
        raise HTTPException(401, "Invalid token")
    return user
```

`HTTPBearer` is a built-in FastAPI security helper. It expects `Authorization: Bearer <token>` and gives you the token via the credentials object. The OpenAPI doc gets a "lock" icon for endpoints that depend on it, with a "try with token" UI.

Other built-ins:

```python
from fastapi.security import (
    OAuth2PasswordBearer,           # OAuth2 with password flow
    OAuth2AuthorizationCodeBearer,  # OAuth2 authorization code
    APIKeyHeader,                   # Custom header (e.g., X-API-Key)
    APIKeyQuery,                    # Query string (?api_key=...)
    APIKeyCookie,                   # Cookie
    HTTPBasic,                      # username + password
)
```

Pick whichever matches your auth scheme. For modern APIs:
- **JWT in `Authorization: Bearer`** → `HTTPBearer`.
- **API keys for service-to-service** → `APIKeyHeader`.
- **Cookie-based session** → custom dependency reading the cookie.

### JWT validation skeleton

```python
import jwt    # PyJWT
from datetime import datetime, UTC

async def verify_jwt(token: str, settings: Annotated[Settings, Depends(get_settings)]) -> User | None:
    try:
        payload = jwt.decode(
            token,
            settings.jwt_public_key.get_secret_value(),
            algorithms=["RS256"],
            audience="medibook-api",
            issuer="https://auth.medibook.com",
        )
    except jwt.PyJWTError:
        return None

    if payload["exp"] < datetime.now(UTC).timestamp():
        return None

    return User(
        id=payload["sub"],
        email=payload["email"],
        roles=payload["roles"],
    )
```

Use a real signing key (RS256, EdDSA) — not HS256 with a shared secret unless you have a small trusted set of services. For deeper auth patterns, a library like Authlib or FastAPI Users handles the bulk of OAuth2 / OpenID Connect.

### OAuth2 password flow (built-in helper)

For "users log in with email + password and get a token" (typical SaaS):

```python
from fastapi.security import OAuth2PasswordBearer, OAuth2PasswordRequestForm
from fastapi import HTTPException

oauth2_scheme = OAuth2PasswordBearer(tokenUrl="auth/token")

@app.post("/auth/token")
async def login(form: Annotated[OAuth2PasswordRequestForm, Depends()]):
    user = await authenticate_user(form.username, form.password)
    if not user:
        raise HTTPException(401, "Invalid credentials")
    token = create_access_token(user.id)
    return {"access_token": token, "token_type": "bearer"}

async def get_current_user(
    token: Annotated[str, Depends(oauth2_scheme)],
) -> User:
    payload = decode_jwt(token)
    if payload is None:
        raise HTTPException(401)
    return await load_user(payload["sub"])
```

The OpenAPI doc gets a "Authorize" button that lets users log in via the UI for testing.

---

## Authorization patterns

Authentication says "who is this?"; authorization says "can they do this?" Authorization is per-resource and lives in dependencies or endpoint logic.

### Role-based

```python
def require_role(role: str):
    async def _check(user: Annotated[User, Depends(get_current_user)]) -> None:
        if role not in user.roles:
            raise HTTPException(403, f"Requires role: {role}")
    return _check

@app.delete("/users/{u}", dependencies=[Depends(require_role("admin"))])
async def delete_user(u: str): ...
```

### Resource-based

```python
async def can_view_patient(
    patient_id: Annotated[str, Path(...)],
    user: Annotated[User, Depends(get_current_user)],
    db: Annotated[Database, Depends(get_db)],
) -> Patient:
    patient = await db.get_patient(patient_id)
    if patient is None:
        raise HTTPException(404)
    if not user.can_view(patient):
        raise HTTPException(403)
    return patient

@app.get("/patients/{patient_id}", response_model=PatientResponse)
async def get_patient(
    patient: Annotated[Patient, Depends(can_view_patient)],
):
    return patient
```

The dependency does load + authorize + return. The endpoint just receives the patient. Centralizes the "is this user allowed to see this resource?" logic.

---

## Security headers

Common headers for production:

```python
@app.middleware("http")
async def security_headers(request: Request, call_next):
    response = await call_next(request)
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    response.headers["Strict-Transport-Security"] = "max-age=63072000; includeSubDomains"
    response.headers["Content-Security-Policy"] = "default-src 'self'"
    return response
```

For an API (no HTML rendering), most of these don't matter — the consumer is JS code, not a browser visiting directly. For endpoints that *do* render HTML (rare in FastAPI), they matter. Either way, adding them is cheap defense in depth.

---

## Rate limiting

FastAPI doesn't ship rate limiting. Three common approaches:

### 1. Reverse proxy (recommended for production)

Nginx, Cloudflare, AWS API Gateway can rate-limit before the request reaches your app. Cheaper than per-request Python overhead.

### 2. Library: `slowapi`

```python
from slowapi import Limiter, _rate_limit_exceeded_handler
from slowapi.util import get_remote_address
from slowapi.errors import RateLimitExceeded

limiter = Limiter(key_func=get_remote_address)
app.state.limiter = limiter
app.add_exception_handler(RateLimitExceeded, _rate_limit_exceeded_handler)

@app.get("/expensive")
@limiter.limit("5/minute")
async def expensive(request: Request):    # request param required by slowapi
    ...
```

`slowapi` is a port of Flask-Limiter for FastAPI. Works for many cases.

### 3. Custom dependency with Redis

For per-user rate limiting tied to auth:

```python
async def rate_limit(
    user: Annotated[User, Depends(get_current_user)],
    redis: Annotated[Redis, Depends(get_redis)],
):
    key = f"rate:{user.id}:{int(time.time() // 60)}"
    count = await redis.incr(key)
    await redis.expire(key, 60)
    if count > 60:
        raise HTTPException(429, "Rate limit exceeded")

@app.post("/heavy", dependencies=[Depends(rate_limit)])
async def heavy(): ...
```

Use Redis or any shared store; in-process counters don't work across multiple workers.

---

## CSRF

CSRF (Cross-Site Request Forgery) only matters for **cookie-based auth**. For Bearer-token auth (the common API case), CSRF is not a threat — the attacker can't read the cookie or set the Authorization header.

If you do have cookie-based auth, use:
- `SameSite=Strict` or `Lax` on session cookies.
- A CSRF token mechanism (a token in a header that must match a cookie).
- The library `fastapi-csrf-protect` if you don't want to roll your own.

Most modern API services skip CSRF concerns by using Bearer tokens.

---

## Request size limits

By default, no body size limit. For most APIs, this is OK if your reverse proxy enforces a limit (Nginx `client_max_body_size`, Cloudflare's 100MB cap, etc.). To enforce in FastAPI:

```python
from fastapi import Request, HTTPException

@app.middleware("http")
async def limit_body_size(request: Request, call_next):
    content_length = request.headers.get("Content-Length")
    if content_length and int(content_length) > 1_000_000:    # 1 MB
        raise HTTPException(413, "Request too large")
    return await call_next(request)
```

For file uploads, configure per-endpoint via `UploadFile` size validation.

---

## A worked example: production middleware setup

A typical production app's middleware stack:

```python
from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from .middleware import RequestIdMiddleware, StructuredLoggingMiddleware

app = FastAPI()

# Innermost first; outermost last (added last = runs first on requests)
app.add_middleware(StructuredLoggingMiddleware, logger=app_logger)
app.add_middleware(RequestIdMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_credentials=True,
    allow_methods=["GET", "POST", "PUT", "PATCH", "DELETE"],
    allow_headers=["Authorization", "Content-Type", "X-Request-Id"],
)

# Order on incoming request:
# CORS → RequestId → Logging → Routing → Endpoint
# Order on response:
# Endpoint → Logging → RequestId → CORS
```

Any auth, rate limiting, or per-route concerns are dependencies, not middleware.

---

## Common pitfalls

### CORS preflight failing on auth

```python
app.add_middleware(CORSMiddleware, allow_origins=["..."], allow_credentials=True)

@app.get("/me", dependencies=[Depends(get_current_user)])
async def me(): ...
```

The `OPTIONS` preflight request to `/me` doesn't have the auth header, but FastAPI's auth dependency will still try to run and 401. Solution: ensure CORS middleware is *outermost* so it short-circuits OPTIONS before routing.

`CORSMiddleware` already handles OPTIONS, so as long as it's added correctly, this works. If you have a custom auth middleware (rare), place it *after* CORS in the add order.

### Reading request body in middleware

```python
@app.middleware("http")
async def log_body(request: Request, call_next):
    body = await request.body()    # consumes the body
    print(body)
    response = await call_next(request)    # endpoint sees empty body!
    return response
```

The body stream is consumed. To re-inject it, you have to construct a new request with the body, or use Starlette's `Request._body` directly (private API, fragile).

If you need body access for logging or signature verification, do it in a dependency on the endpoint instead — by that point, the framework has already buffered the body.

### Using middleware for auth

The standard pattern is dependency-based. Middleware-based auth is harder to test, harder to make per-route, and harder to inject the user.

Stick with `Depends(get_current_user)`.

### Forgetting to handle middleware exceptions

```python
@app.middleware("http")
async def my_middleware(request, call_next):
    response = await call_next(request)
    response.headers["X-Custom"] = compute_something()    # if this raises...
    return response
```

If the post-`call_next` code raises, it doesn't propagate cleanly — the response may already be partially sent. Wrap the post-response logic carefully.

### CORS with `allow_origins=["*"]` and `allow_credentials=True`

This is a security misconfiguration that browsers reject. With credentials, you must list explicit origins. Pydantic Settings is great for this:

```python
class Settings(BaseSettings):
    cors_origins: list[str] = []

settings = Settings()
app.add_middleware(CORSMiddleware, allow_origins=settings.cors_origins, allow_credentials=True)
```

Set `MYAPP_CORS_ORIGINS=["https://app1.com","https://app2.com"]` in env.

### Trusting `X-Forwarded-For` directly

When behind a reverse proxy, the client IP is in `X-Forwarded-For`. But trusting it from arbitrary clients is dangerous (anyone can fake it). Configure uvicorn to only trust headers from known proxies:

```bash
uvicorn main:app --proxy-headers --forwarded-allow-ips="10.0.0.0/8,172.16.0.0/12"
```

Then `request.client.host` gives the real client IP.

---

## Interview-ready checklist

- [ ] You can articulate why auth is usually a dependency, not middleware.
- [ ] You configure CORS with explicit origins (not `*` if `allow_credentials=True`).
- [ ] You add a request ID middleware for tracing.
- [ ] You use `HTTPBearer` or `OAuth2PasswordBearer` for typed auth dependencies.
- [ ] You compose authorization dependencies (role-based, resource-based).
- [ ] You know not to read the request body in middleware (use a dep instead).
- [ ] You understand the middleware ordering (last added = outermost).
- [ ] You know the standard production set: CORS, request ID, structured logging.

---

**Next up:** [`06-errors-and-exceptions.md`](06-errors-and-exceptions.md) — `HTTPException`, custom error handlers, and structured error responses.
