# 06 — Errors and Exceptions

**The 60-second version:** `HTTPException` is the standard way to return non-200 responses. FastAPI catches it, maps it to a JSON response with the right status code. For richer error shapes (RFC 7807, custom domains), register exception handlers. Validation errors (422) come from Pydantic and have a structured `detail` array — you can customize the shape with a `RequestValidationError` handler.

---

## `HTTPException` — the workhorse

```python
from fastapi import HTTPException, status

@app.get("/patients/{patient_id}")
async def get(patient_id: str):
    record = await db.get_patient(patient_id)
    if record is None:
        raise HTTPException(
            status_code=status.HTTP_404_NOT_FOUND,
            detail="Patient not found",
        )
    return record
```

What `raise HTTPException(...)` does:
1. FastAPI catches it.
2. Returns a JSON response: `{"detail": "Patient not found"}` with status 404.
3. The response also has `Content-Type: application/json`.

You can pass any JSON-serializable value as `detail`:

```python
raise HTTPException(
    status_code=400,
    detail={"error": "invalid_doctor", "message": "Doctor must be active", "doctor_id": d_id},
)
```

The response body becomes that dict. Useful for structured error info.

You can also add custom headers:

```python
raise HTTPException(
    status_code=401,
    detail="Token expired",
    headers={"WWW-Authenticate": "Bearer"},
)
```

The `WWW-Authenticate` header is standard for 401 responses.

---

## Status codes you'll actually use

| Code | Name | When |
|------|------|------|
| 200 | OK | Default success |
| 201 | Created | After successful POST that creates a resource |
| 202 | Accepted | Request accepted, will be processed async |
| 204 | No Content | Success, no body (typically DELETE) |
| 301 / 302 | Redirect | Use `RedirectResponse` |
| 400 | Bad Request | Malformed request (not JSON, etc.) |
| 401 | Unauthorized | Missing/invalid auth |
| 403 | Forbidden | Authenticated but not allowed |
| 404 | Not Found | Resource doesn't exist |
| 409 | Conflict | Duplicate resource, version conflict |
| 410 | Gone | Resource permanently removed |
| 422 | Unprocessable Entity | Validation failed (Pydantic raises this automatically) |
| 429 | Too Many Requests | Rate limit |
| 500 | Internal Server Error | Unhandled exception |
| 502 | Bad Gateway | Upstream service error |
| 503 | Service Unavailable | Service overload, maintenance |
| 504 | Gateway Timeout | Upstream timeout |

Use the `status` constants for clarity:

```python
from fastapi import status

raise HTTPException(status.HTTP_409_CONFLICT, "...")
```

Don't conflate 401 and 403:
- **401**: "I don't know who you are." (Missing/invalid token.)
- **403**: "I know who you are, you can't do this." (Authenticated but not authorized.)

Don't conflate 404 and 403:
- **404**: "This resource doesn't exist."
- **403**: "This resource exists but you can't see it."
- Some apps return 404 for "exists but you can't see it" to avoid leaking existence — that's a valid security choice. Be deliberate.

---

## Validation errors (422)

When Pydantic validation fails, FastAPI returns 422 with structured detail:

```json
{
  "detail": [
    {
      "type": "string_too_short",
      "loc": ["body", "name"],
      "msg": "String should have at least 1 character",
      "input": "",
      "ctx": {"min_length": 1},
      "url": "..."
    }
  ]
}
```

You can intercept this to reshape:

```python
from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={
            "error_code": "validation_error",
            "errors": [
                {
                    "field": ".".join(str(p) for p in err["loc"][1:]),
                    "message": err["msg"],
                    "type": err["type"],
                }
                for err in exc.errors()
            ],
        },
    )
```

Now bad input gives:

```json
{
  "error_code": "validation_error",
  "errors": [
    {"field": "name", "message": "...", "type": "string_too_short"}
  ]
}
```

Whatever shape your frontend / clients expect.

### Response validation errors (500)

When *your* code returns the wrong shape (mismatching `response_model`), FastAPI raises `ResponseValidationError`. You can handle this too:

```python
from fastapi.exceptions import ResponseValidationError

@app.exception_handler(ResponseValidationError)
async def response_validation_handler(request: Request, exc: ResponseValidationError):
    # In production, log this loudly — it's a bug in our code, not bad input
    logger.error(
        "response validation failed",
        extra={"path": request.url.path, "errors": exc.errors()},
    )
    return JSONResponse(
        status_code=500,
        content={"error_code": "internal_error", "message": "Something went wrong"},
    )
```

In dev/staging, you might prefer the default behavior (showing the shape problem). In production, hide details.

---

## Custom exception handlers

Register handlers for your own domain exceptions:

```python
class PatientNotFoundError(Exception):
    def __init__(self, patient_id: str):
        self.patient_id = patient_id
        super().__init__(f"Patient {patient_id} not found")

class SlotUnavailableError(Exception):
    def __init__(self, slot_id: str):
        self.slot_id = slot_id

@app.exception_handler(PatientNotFoundError)
async def patient_not_found_handler(request: Request, exc: PatientNotFoundError):
    return JSONResponse(
        status_code=404,
        content={"error_code": "patient_not_found", "patient_id": exc.patient_id},
    )

@app.exception_handler(SlotUnavailableError)
async def slot_unavailable_handler(request: Request, exc: SlotUnavailableError):
    return JSONResponse(
        status_code=409,
        content={"error_code": "slot_unavailable", "slot_id": exc.slot_id},
    )
```

Now your endpoints can raise domain exceptions:

```python
@app.post("/appointments")
async def create_appt(req: CreateAppointmentRequest):
    patient = await db.get_patient(req.patient_id)
    if patient is None:
        raise PatientNotFoundError(req.patient_id)    # → 404 via handler
    try:
        return await book_slot(req.slot_id, patient)
    except SlotConflict:
        raise SlotUnavailableError(req.slot_id)       # → 409 via handler
```

This is cleaner than scattering `HTTPException` raises throughout business logic. The endpoint code reads as "domain logic"; the handlers translate to HTTP.

### A common pattern: a base error class

```python
class APIError(Exception):
    """Base class for all API-translatable errors."""
    status_code: int = 500
    error_code: str = "internal_error"

    def __init__(self, message: str = "", **extra):
        super().__init__(message)
        self.message = message
        self.extra = extra

class NotFoundError(APIError):
    status_code = 404
    error_code = "not_found"

class ConflictError(APIError):
    status_code = 409
    error_code = "conflict"

class ForbiddenError(APIError):
    status_code = 403
    error_code = "forbidden"

# One handler for all of them:
@app.exception_handler(APIError)
async def api_error_handler(request: Request, exc: APIError):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error_code": exc.error_code,
            "message": exc.message,
            **exc.extra,
        },
    )
```

Now any business code can:

```python
raise NotFoundError("Patient not found", patient_id="P-123")
```

And gets the right HTTP shape. Consistent error format across the entire API.

---

## RFC 7807 problem details

For more standardized errors, RFC 7807 defines a JSON shape:

```json
{
  "type": "https://api.medibook.com/errors/patient-not-found",
  "title": "Patient not found",
  "status": 404,
  "detail": "No patient exists with ID P-12345",
  "instance": "/patients/P-12345"
}
```

It's gaining adoption. If your team adopts it, the handler shape:

```python
@app.exception_handler(APIError)
async def problem_details_handler(request: Request, exc: APIError):
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "type": f"https://api.medibook.com/errors/{exc.error_code}",
            "title": exc.message or exc.error_code.replace("_", " ").title(),
            "status": exc.status_code,
            "detail": exc.message,
            "instance": str(request.url.path),
            **exc.extra,
        },
        media_type="application/problem+json",
    )
```

Note `media_type="application/problem+json"` — the official RFC 7807 content type. Many client libraries detect this and parse it automatically.

---

## Catching unhandled exceptions

For anything that escapes your endpoints, the default is a 500 with no detail (which is correct — you don't want to leak stack traces). Customize:

```python
@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    request_id = request.state.request_id   # set by middleware
    logger.exception(
        "unhandled exception",
        extra={"request_id": request_id, "path": request.url.path},
    )
    return JSONResponse(
        status_code=500,
        content={
            "error_code": "internal_error",
            "message": "An unexpected error occurred",
            "request_id": request_id,
        },
    )
```

Now every 500 has:
- A logged exception with traceback (for debugging).
- A response with a `request_id` (for users to give support).
- No leaked internal information.

---

## Documenting errors in OpenAPI

The `responses=` argument on each route tells OpenAPI which non-2xx responses are expected:

```python
class ErrorResponse(BaseModel):
    error_code: str
    message: str

@app.post(
    "/appointments",
    response_model=AppointmentResponse,
    responses={
        404: {"model": ErrorResponse, "description": "Patient or doctor not found"},
        409: {"model": ErrorResponse, "description": "Slot unavailable"},
        422: {"model": ErrorResponse, "description": "Validation failed"},
    },
)
async def create_appt(req: CreateAppointmentRequest) -> AppointmentResponse:
    ...
```

Now `/docs` shows all expected status codes with their shapes — much better for API consumers.

For consistency, register the model globally:

```python
common_responses = {
    401: {"model": ErrorResponse, "description": "Unauthorized"},
    403: {"model": ErrorResponse, "description": "Forbidden"},
    500: {"model": ErrorResponse, "description": "Internal error"},
}

@app.post("/x", responses={**common_responses, 409: {...}})
async def x(): ...
```

Or apply to the whole router:

```python
router = APIRouter(responses=common_responses)
```

Now every route in this router documents the common errors, plus any route-specific ones added.

---

## Logging exceptions correctly

For production, you want exceptions logged with enough context to debug them. The pattern:

```python
import logging

logger = logging.getLogger(__name__)

@app.exception_handler(Exception)
async def unhandled(request: Request, exc: Exception):
    logger.exception(
        "unhandled exception",
        extra={
            "request_id": getattr(request.state, "request_id", "unknown"),
            "method": request.method,
            "path": request.url.path,
            "client_ip": request.client.host if request.client else None,
        },
    )
    return JSONResponse(...)
```

`logger.exception(...)` includes the traceback in the log. The `extra=` fields are picked up by structured logging formatters (see [`10-production.md`](10-production.md)).

For more verbose tracing (errors going to Sentry, Datadog, etc.), wire up the SDK separately — they often have FastAPI integrations that auto-instrument.

---

## A worked example: a complete error setup

```python
import logging
from typing import Annotated
from fastapi import FastAPI, Request, HTTPException
from fastapi.exceptions import RequestValidationError, ResponseValidationError
from fastapi.responses import JSONResponse
from pydantic import BaseModel

logger = logging.getLogger(__name__)

# Domain errors
class APIError(Exception):
    status_code: int = 500
    error_code: str = "internal_error"
    def __init__(self, message: str = "", **extra):
        super().__init__(message)
        self.message = message
        self.extra = extra

class NotFoundError(APIError):
    status_code = 404
    error_code = "not_found"

class ConflictError(APIError):
    status_code = 409
    error_code = "conflict"

class ForbiddenError(APIError):
    status_code = 403
    error_code = "forbidden"

# Standard response shape
class ErrorResponse(BaseModel):
    error_code: str
    message: str
    request_id: str | None = None

# Setup
app = FastAPI(
    responses={
        401: {"model": ErrorResponse},
        403: {"model": ErrorResponse},
        404: {"model": ErrorResponse},
        409: {"model": ErrorResponse},
        422: {"model": ErrorResponse},
        500: {"model": ErrorResponse},
    }
)

# Handlers
@app.exception_handler(APIError)
async def api_error_handler(request: Request, exc: APIError):
    rid = getattr(request.state, "request_id", None)
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error_code": exc.error_code,
            "message": exc.message,
            "request_id": rid,
            **exc.extra,
        },
    )

@app.exception_handler(HTTPException)
async def http_exception_handler(request: Request, exc: HTTPException):
    rid = getattr(request.state, "request_id", None)
    return JSONResponse(
        status_code=exc.status_code,
        content={
            "error_code": "http_error",
            "message": exc.detail if isinstance(exc.detail, str) else "Error",
            "request_id": rid,
            **(exc.detail if isinstance(exc.detail, dict) else {}),
        },
        headers=exc.headers,
    )

@app.exception_handler(RequestValidationError)
async def validation_handler(request: Request, exc: RequestValidationError):
    rid = getattr(request.state, "request_id", None)
    return JSONResponse(
        status_code=422,
        content={
            "error_code": "validation_error",
            "message": "Request validation failed",
            "errors": [
                {
                    "field": ".".join(str(p) for p in err["loc"][1:]),
                    "message": err["msg"],
                    "type": err["type"],
                }
                for err in exc.errors()
            ],
            "request_id": rid,
        },
    )

@app.exception_handler(ResponseValidationError)
async def response_validation_handler(request: Request, exc: ResponseValidationError):
    rid = getattr(request.state, "request_id", None)
    logger.error(
        "response validation failed (likely a bug)",
        extra={"request_id": rid, "path": request.url.path, "errors": exc.errors()},
    )
    return JSONResponse(
        status_code=500,
        content={
            "error_code": "internal_error",
            "message": "An internal error occurred",
            "request_id": rid,
        },
    )

@app.exception_handler(Exception)
async def unhandled_handler(request: Request, exc: Exception):
    rid = getattr(request.state, "request_id", None)
    logger.exception(
        "unhandled exception",
        extra={"request_id": rid, "path": request.url.path},
    )
    return JSONResponse(
        status_code=500,
        content={
            "error_code": "internal_error",
            "message": "An unexpected error occurred",
            "request_id": rid,
        },
    )
```

Now your endpoints can:

```python
@app.get("/patients/{p_id}")
async def get(p_id: str) -> Patient:
    p = await db.get_patient(p_id)
    if p is None:
        raise NotFoundError("Patient not found", patient_id=p_id)
    return p
```

And every error — domain, validation, unhandled — comes out with a consistent shape including the request ID. Good production hygiene.

---

## Common pitfalls

### Catching `Exception` too broadly in business code

```python
@app.get("/x")
async def x():
    try:
        return await do_thing()
    except Exception:
        raise HTTPException(500, "Something went wrong")
```

This catches your own programming errors and returns 500 with no logging. The unhandled-exception handler does this correctly already; don't add another layer. Let exceptions propagate to the handler.

### Returning errors instead of raising

```python
@app.post("/x")
async def x(body):
    if not valid:
        return JSONResponse(status_code=400, content={"error": "..."})    # works but uses different shape
```

Better: raise. The handler standardizes the shape:

```python
raise BadRequestError("...")
```

### Mixing `HTTPException` and custom errors inconsistently

Pick one — either always `HTTPException`, or always custom domain exceptions translated by handlers — and stick to it. The `APIError` base class pattern lets you do the latter consistently.

### Leaking sensitive info in error details

```python
raise HTTPException(500, detail=f"Database failed: {db_error_with_query_params}")
```

Don't put internal details in user-facing messages. Log them; return a generic message to the user.

### Not handling `ValidationError` from your own code

If you call `Pydantic.model_validate()` manually and don't catch:

```python
@app.post("/x")
async def x(body: dict):
    data = SomeModel.model_validate(body)    # may raise ValidationError, not RequestValidationError
```

That's an *unhandled* `ValidationError` (not `RequestValidationError`). It hits the generic `Exception` handler as a 500. If you really want to validate manually, register a handler for `pydantic.ValidationError` too — or better, use a Pydantic model in the endpoint signature so FastAPI handles it.

### Mixing 422 and 400

422 is for "the body parsed but the values don't satisfy constraints." 400 is for "the body itself is malformed (not even valid JSON)." FastAPI uses 422 for Pydantic errors; you might use 400 for your own custom checks. Be consistent — most APIs treat them as the same in practice, but if your client distinguishes them, be precise.

---

## Interview-ready checklist

- [ ] You can articulate when to use 400, 401, 403, 404, 409, 422 — and the differences.
- [ ] You use `HTTPException` for simple errors and custom exception classes for domain errors.
- [ ] You register a `RequestValidationError` handler to control the 422 shape.
- [ ] You log unhandled exceptions with request context.
- [ ] You document non-2xx responses in `responses=` for OpenAPI.
- [ ] You include a `request_id` in error responses for traceability.
- [ ] You don't leak internal details in user-facing error messages.
- [ ] You raise domain exceptions; handlers translate them to HTTP.

---

**Next up:** [`07-lifespan-and-resources.md`](07-lifespan-and-resources.md) — startup/shutdown, DB pools, LLM clients, and graceful shutdown.
