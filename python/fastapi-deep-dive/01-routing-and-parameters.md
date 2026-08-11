# 01 — Routing and Parameters

**The 60-second version:** A FastAPI endpoint is a function with type hints. Path parameters come from `{name}` in the URL. Query parameters are function parameters with simple types. Body parameters are Pydantic models. `response_model` controls the response shape and OpenAPI doc. Status codes default sensibly but should be set explicitly for non-200 responses.

---

## The `FastAPI` app

```python
from fastapi import FastAPI

app = FastAPI(
    title="MediBook Patient Service",
    version="1.0.0",
    description="API for managing patient data and appointments.",
)
```

The `app` object is the central handle. The constructor accepts a lot of configuration:

- `title`, `version`, `description`, `summary` — show up in OpenAPI / `/docs`.
- `openapi_url`, `docs_url`, `redoc_url`, `openapi_tags` — customize the auto-generated doc paths.
- `debug` — affects exception display.
- `lifespan` — startup/shutdown context manager (see file 07).
- `dependencies` — global dependencies applied to every route (see file 03).
- `default_response_class` — change the default JSON encoder (e.g., to `ORJSONResponse`).
- `strict_content_type` — **[v0.130+]** whether to require `Content-Type: application/json` for JSON bodies. Default `True`.

For production, consider `default_response_class=ORJSONResponse` for faster JSON output:

```python
from fastapi.responses import ORJSONResponse
app = FastAPI(default_response_class=ORJSONResponse)
```

---

## Path operations

The decorator family:

```python
@app.get("/path")        # → GET /path
@app.post("/path")       # → POST /path
@app.put("/path")
@app.patch("/path")
@app.delete("/path")
@app.head("/path")
@app.options("/path")
@app.trace("/path")
```

Each decorator takes the same set of arguments — the path being the only required one. Common arguments:

```python
@app.post(
    "/patients",
    response_model=PatientResponse,         # response shape
    status_code=201,                        # success status code
    tags=["patients"],                      # for OpenAPI grouping
    summary="Create a new patient",         # short OpenAPI summary
    description="Creates a patient...",     # long OpenAPI description
    response_description="The patient...",  # 200/2xx response description in OpenAPI
    responses={                             # per-status response models
        409: {"model": ErrorResponse, "description": "Conflict"},
        404: {"model": ErrorResponse},
    },
    deprecated=False,
    include_in_schema=True,
)
async def create_patient(body: CreatePatientRequest) -> PatientResponse:
    ...
```

Use these consistently — they shape the OpenAPI doc that downstream clients (frontend devs, SDK generators, LLMs reading the API) rely on.

---

## Path parameters

Anything in `{braces}` in the path string becomes a function parameter:

```python
@app.get("/patients/{patient_id}")
def get_patient(patient_id: str):
    ...
```

The type hint drives parsing:
- `int` — must be a valid integer; reject otherwise (404? actually 422).
- `str` — accepts anything that's a valid path segment.
- `float`, `bool`, `UUID` — coerced/validated.
- A Pydantic-validated string with `Annotated`:

```python
from typing import Annotated
from pydantic import Field

@app.get("/patients/{patient_id}")
def get_patient(
    patient_id: Annotated[str, Field(pattern=r"^P-\d+$")],
):
    ...
```

Now `/patients/abc` returns 422 because `abc` doesn't match the pattern. The OpenAPI doc reflects the constraint.

### Path parameter types

For `int`, `float`, `bool`, `str`, the parsing is straightforward. For more complex types, FastAPI provides:

```python
from fastapi import Path

@app.get("/items/{item_id}")
def get_item(
    item_id: Annotated[int, Path(gt=0, le=1_000_000, description="Item ID")],
):
    ...
```

The `Path()` function (analogous to Pydantic's `Field()`) lets you add constraints, descriptions, examples, and aliases.

### Order matters for overlapping paths

```python
@app.get("/users/me")
def me(): ...

@app.get("/users/{user_id}")
def by_id(user_id: int): ...
```

Define `/users/me` *before* `/users/{user_id}`. Routes are matched in declaration order; the literal path takes priority but only because it was defined first. Reverse the order and `/users/me` becomes a 422 (`me` isn't a valid `int`).

---

## Query parameters

Function parameters that aren't in the path become query parameters:

```python
@app.get("/patients")
def list_patients(
    limit: int = 20,
    offset: int = 0,
    search: str | None = None,
):
    ...
```

- Required vs optional: same as Python defaults — no default = required.
- Optional: `str | None = None`.
- Lists: `q: list[str] | None = None` accepts `?q=foo&q=bar`.

### `Query()` for richer config

```python
from fastapi import Query

@app.get("/patients")
def list_patients(
    limit: Annotated[int, Query(gt=0, le=100, description="Page size")] = 20,
    specialty: Annotated[str | None, Query(min_length=2, max_length=50)] = None,
    tags: Annotated[list[str] | None, Query()] = None,
):
    ...
```

Same pattern as `Path()` and `Field()` — use `Annotated` to compose.

### Pydantic models as query parameters

**[v0.115+]** You can use a Pydantic model for query parameters:

```python
from pydantic import BaseModel
from fastapi import Query

class ListFilters(BaseModel):
    model_config = {"extra": "forbid"}
    specialty: str | None = None
    city: str | None = None
    limit: int = 20

@app.get("/doctors")
def list_doctors(filters: Annotated[ListFilters, Query()]):
    ...
```

Now `?specialty=cardiology&city=Paris&limit=10` populates the model. Useful when you have many query parameters with shared validation rules. Use `Query()` (not just bare `Annotated[ListFilters]`) to mark it as query-bound.

### `regex=` is removed; use `pattern=`

**[v0.110+]** The old `Query(regex=...)` is gone — use `pattern=`:

```python
# OLD (removed)
Query(regex=r"^\d+$")

# NEW
Query(pattern=r"^\d+$")
```

Same for `Path(...)`. If you see `regex=` in old code, fix it.

---

## Body parameters

A Pydantic model in the function signature becomes the request body:

```python
from pydantic import BaseModel

class CreatePatientRequest(BaseModel):
    name: str
    email: str

@app.post("/patients")
def create_patient(body: CreatePatientRequest):
    ...
```

FastAPI:
1. Reads the request body (must be JSON by default).
2. Validates against `CreatePatientRequest`.
3. If valid, your function gets `body` typed.
4. If invalid, returns 422 with structured error details.

### Multiple body parameters

If you have multiple Pydantic-typed parameters, FastAPI assumes each is a top-level key in the body:

```python
@app.post("/appointments")
def create_appt(
    appointment: CreateAppointmentRequest,
    notification: NotificationConfig,
):
    ...
```

The expected body is:

```json
{
  "appointment": {...},
  "notification": {...}
}
```

This is rarely what you want — usually you'd combine them into one model. But it's there if you need it.

### `Body()` for primitive bodies

If you want a single primitive value as the body (rare):

```python
from fastapi import Body

@app.post("/patient/{patient_id}/note")
def add_note(patient_id: str, note: Annotated[str, Body()]):
    # body shape: just a string in JSON
    ...
```

Without `Body()`, a bare `str` would be interpreted as a query parameter.

### Form data and file uploads

```python
from fastapi import Form, File, UploadFile

@app.post("/upload")
def upload(
    title: Annotated[str, Form()],
    file: Annotated[UploadFile, File()],
):
    contents = await file.read()
    ...
```

`Form` for `application/x-www-form-urlencoded`. `File` for `multipart/form-data`. `UploadFile` is a wrapper around the uploaded file with `.read()`, `.write()`, `.seek()`, plus `.filename`, `.content_type`, `.size`.

You'll rarely need form/file in API services. Common in web upload UIs.

### Strict Content-Type checking

**[v0.130+]** By default, FastAPI rejects requests where the body is JSON-typed but `Content-Type` isn't `application/json`. To opt out:

```python
# app-wide
app = FastAPI(strict_content_type=False)

# per-route
@app.post("/legacy", strict_content_type=False)
def legacy_endpoint(body: dict):
    ...
```

Most clients send the right header; the strict check catches misbehaving clients. Disable only for specific legacy endpoints, not globally — global strictness is good hygiene.

---

## Headers, cookies

```python
from fastapi import Header, Cookie

@app.get("/me")
def me(
    authorization: Annotated[str, Header()] = "",
    user_agent: Annotated[str, Header()] = "",
    session_id: Annotated[str | None, Cookie()] = None,
):
    ...
```

By default, FastAPI converts header names: `user_agent` (Python) → `User-Agent` (HTTP header). To use exact names:

```python
authorization: Annotated[str, Header(alias="x-custom-token")]
```

For headers with hyphens, use `convert_underscores=False` or `alias=...`.

---

## Response models

`response_model` declares the response shape. FastAPI validates that what you return matches:

```python
class PatientResponse(BaseModel):
    id: str
    name: str
    email: EmailStr

@app.get("/patients/{patient_id}", response_model=PatientResponse)
def get_patient(patient_id: str):
    record = db.fetch(patient_id)        # might be a dict, an ORM object, or a different model
    return record                         # FastAPI validates against PatientResponse
```

Why this matters:
- The OpenAPI doc shows the response shape.
- Sensitive fields not in `PatientResponse` are stripped (e.g., a full ORM record has `password_hash`; the response model doesn't).
- Wrong types/shapes become 500 errors, surfacing bugs.

### `response_model` vs return type annotation

**[v0.95+]** You can annotate the return type instead:

```python
@app.get("/patients/{patient_id}")
def get_patient(patient_id: str) -> PatientResponse:
    record = db.fetch(patient_id)
    return PatientResponse.model_validate(record, from_attributes=True)
```

Both work. Many teams use the return-type form because it composes better with type checkers (mypy / pyright see the return type, not just `response_model=`).

When they conflict, `response_model=...` (the decorator argument) wins. So you can do tricks like:

```python
@app.get("/patients", response_model=list[PatientResponse])
def list_patients() -> Any:
    return [...]
```

Useful when the actual return type is more permissive than the documented response shape.

### Response model options

```python
@app.get(
    "/patients",
    response_model=list[PatientResponse],
    response_model_exclude_unset=True,        # don't include fields not set (PATCH-style)
    response_model_exclude_defaults=True,     # don't include fields equal to default
    response_model_exclude_none=True,         # don't include None fields
    response_model_include={"id", "name"},    # only these
    response_model_exclude={"email"},         # not these
    response_model_by_alias=True,             # use Pydantic aliases on output
)
```

These map directly to Pydantic's `model_dump` options (see [`../pydantic-deep-dive/04-serialization.md`](../pydantic-deep-dive/04-serialization.md)).

### Returning a different model than declared

Common pattern: load an internal model from DB, return a public shape.

```python
class PatientDB(BaseModel):
    """Internal — has everything."""
    id: str
    name: str
    email: str
    api_key: str
    created_at: datetime

class PatientPublic(BaseModel):
    """Public — only safe fields."""
    id: str
    name: str
    email: str

@app.get("/patients/{patient_id}", response_model=PatientPublic)
def get(patient_id: str) -> PatientDB:    # return the internal model
    record = db.fetch(patient_id)
    return record    # FastAPI shapes it down to PatientPublic
```

The return-type annotation says "I'm returning the rich model"; the `response_model` says "but the response is filtered to the public shape." Mypy is happy; the API is safe.

---

## Status codes

```python
from fastapi import status

@app.post("/patients", status_code=status.HTTP_201_CREATED)
def create(body: CreatePatientRequest):
    ...

@app.delete("/patients/{patient_id}", status_code=status.HTTP_204_NO_CONTENT)
def delete(patient_id: str):
    ...
    return None    # 204 means no body
```

The `status` module gives named constants. Or use raw integers — `status_code=201`. The constants are clearer in code review.

For non-success responses, use `HTTPException`:

```python
from fastapi import HTTPException

@app.get("/patients/{patient_id}")
def get(patient_id: str):
    record = db.fetch(patient_id)
    if record is None:
        raise HTTPException(status_code=404, detail="Patient not found")
    return record
```

More on `HTTPException` in [`06-errors-and-exceptions.md`](06-errors-and-exceptions.md).

---

## `APIRouter` for organizing endpoints

In a real app, you don't put all endpoints in `main.py`. Use `APIRouter`:

```python
# patients/routes.py
from fastapi import APIRouter

router = APIRouter(prefix="/patients", tags=["patients"])

@router.get("/{patient_id}")
def get(patient_id: str): ...

@router.post("")
def create(body: CreatePatientRequest): ...

# main.py
from fastapi import FastAPI
from patients.routes import router as patients_router
from doctors.routes import router as doctors_router

app = FastAPI()
app.include_router(patients_router)
app.include_router(doctors_router)
```

Each router can have its own `prefix`, `tags`, `dependencies`, `responses`, etc. — applied to all its routes. This is how a 50-endpoint app stays organized.

For deeper nesting:

```python
v1_router = APIRouter(prefix="/v1")
v1_router.include_router(patients_router)
v1_router.include_router(doctors_router)
app.include_router(v1_router)
# All patient routes now at /v1/patients/*
```

---

## A worked example

A real-feeling endpoint pulling everything together:

```python
from datetime import datetime, UTC
from typing import Annotated
from fastapi import APIRouter, HTTPException, status, Query, Path, Depends
from pydantic import BaseModel, ConfigDict, Field, EmailStr, AwareDatetime

router = APIRouter(prefix="/v1/patients", tags=["patients"])

# Request model
class CreatePatientRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    name: Annotated[str, Field(min_length=1, max_length=200)]
    email: EmailStr
    date_of_birth: AwareDatetime

# Response model
class PatientResponse(BaseModel):
    id: str
    name: str
    email: EmailStr
    created_at: AwareDatetime

# List filters as a query model
class ListFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    search: str | None = Field(default=None, min_length=2, max_length=50)
    limit: int = Field(default=20, gt=0, le=100)
    offset: int = Field(default=0, ge=0)

# Endpoints
@router.post(
    "",
    response_model=PatientResponse,
    status_code=status.HTTP_201_CREATED,
    summary="Create a new patient",
)
async def create_patient(body: CreatePatientRequest) -> PatientResponse:
    new_id = await db.create_patient(body.model_dump())
    return PatientResponse(
        id=new_id,
        name=body.name,
        email=body.email,
        created_at=datetime.now(UTC),
    )

@router.get(
    "/{patient_id}",
    response_model=PatientResponse,
    responses={404: {"description": "Patient not found"}},
)
async def get_patient(
    patient_id: Annotated[str, Path(pattern=r"^P-\d+$")],
) -> PatientResponse:
    record = await db.get_patient(patient_id)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Patient not found")
    return PatientResponse.model_validate(record, from_attributes=True)

@router.get("", response_model=list[PatientResponse])
async def list_patients(
    filters: Annotated[ListFilters, Query()],
) -> list[PatientResponse]:
    records = await db.list_patients(
        search=filters.search,
        limit=filters.limit,
        offset=filters.offset,
    )
    return [PatientResponse.model_validate(r, from_attributes=True) for r in records]
```

What's idiomatic here:
- Pydantic for both request and response.
- Pattern constraint on path parameter via `Path(...)`.
- List endpoint uses a Pydantic model as a `Query()` group (cleaner than 5 separate query params).
- Each endpoint has a clear `response_model`, status code, and OpenAPI metadata.
- 404s raised with `HTTPException`, documented in `responses=`.

---

## Common pitfalls

### Bare `dict` body parameters

```python
@app.post("/query")
def query(body: dict):    # "what shape is this?" the answer is "anything"
    ...
```

Lazy. The OpenAPI doc shows "object" — useless. Use a Pydantic model.

### Forgetting `Annotated[..., Path()]` for path constraints

```python
@app.get("/patients/{patient_id}")
def get(patient_id: str = Path(pattern=r"...")):     # OLD style, still works
def get(patient_id: Annotated[str, Path(pattern=r"...")]): # NEW preferred
```

Both work; `Annotated` is the modern style and composes better.

### Using `regex=` instead of `pattern=`

**[v0.110+]** `regex=` is gone. Search-and-replace any old code.

### Order-dependent route matching

```python
@app.get("/users/{user_id}")  # defined first
@app.get("/users/me")         # never matched — /me is parsed as user_id
```

Define more-specific routes first.

### Response model that lies

```python
@app.get("/me", response_model=User)
def me() -> dict:
    return {"id": 1, "name": "Alice"}    # missing 'email' if User requires it → 500
```

If your code returns a shape that doesn't match `response_model`, you get a 500 at runtime. Either ensure the return matches, or relax the response model to make the missing field optional.

### Unused tags

```python
@app.get("/x", tags=["x", "important"])
@app.get("/y", tags=["y"])
```

Tags only show up in OpenAPI grouping. Pick a small, consistent set (e.g., `["patients"]`, `["doctors"]`, `["admin"]`) and stick to it.

### Forgetting `status_code` on POST/DELETE

POSTs that create a resource should return 201; DELETEs should return 204. The default is 200, which is technically wrong for these.

---

## Interview-ready checklist

- [ ] You can write GET/POST/PUT/PATCH/DELETE endpoints with proper `status_code`.
- [ ] You use `Annotated[T, Path(...)]` / `Annotated[T, Query(...)]` for parameter constraints.
- [ ] You always specify `response_model` on endpoints that return data.
- [ ] You know `pattern=` replaces `regex=`.
- [ ] You can structure a multi-endpoint app with `APIRouter`.
- [ ] You know the request/response models should be different (input vs output).
- [ ] You know `strict_content_type=False` is the opt-out for the new default check.

---

**Next up:** [`02-pydantic-integration.md`](02-pydantic-integration.md) — how FastAPI uses Pydantic for validation, errors, and OpenAPI.
