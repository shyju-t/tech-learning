# 02 — Pydantic Integration

**The 60-second version:** FastAPI uses Pydantic for everything that touches request/response data: body validation, response shaping, OpenAPI schema generation, query/header parameters when given a model. The integration is so deep that "FastAPI patterns" and "Pydantic patterns" are mostly the same thing — most of what you'd write applies in both worlds.

This file assumes you've read [`../pydantic-deep-dive/`](../pydantic-deep-dive/) at least up through file `04`. We won't re-derive Pydantic; we'll show how it shows up in FastAPI.

---

## How FastAPI uses Pydantic

In a typical request lifecycle:

1. **Request body parsing**: bytes → `model_validate_json(bytes)` → typed Pydantic instance.
2. **Path/query parameter parsing**: type hints drive Pydantic-style validation per parameter.
3. **Response model serialization**: `model.model_dump(...)` → JSON.
4. **OpenAPI schema generation**: `Model.model_json_schema()` → schema in `/openapi.json`.
5. **Validation errors**: caught and returned as 422 responses with structured detail.

You almost never call Pydantic directly in FastAPI code — it happens behind the scenes. But knowing what Pydantic is doing makes debugging trivial.

---

## Request body validation

```python
from pydantic import BaseModel, EmailStr, Field
from typing import Annotated

class CreatePatientRequest(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=200)]
    email: EmailStr
    age: Annotated[int, Field(ge=0, le=150)]

@app.post("/patients")
async def create_patient(body: CreatePatientRequest):
    # `body` is a fully-validated CreatePatientRequest
    ...
```

What happens behind the scenes:
1. The request body bytes arrive.
2. FastAPI calls `CreatePatientRequest.model_validate_json(bytes)`.
3. If validation fails, FastAPI catches `ValidationError` and returns 422.
4. If valid, the Pydantic instance is bound to `body` and your function runs.

If you want to validate JSON yourself (rare), you can:

```python
from fastapi import Request

@app.post("/raw")
async def raw_endpoint(request: Request):
    body_bytes = await request.body()
    body = CreatePatientRequest.model_validate_json(body_bytes)
    ...
```

Useful when you need access to the raw bytes (e.g., for HMAC signature verification on webhooks before validation).

---

## The 422 validation error response

When validation fails, FastAPI returns:

```json
{
  "detail": [
    {
      "type": "string_too_short",
      "loc": ["body", "name"],
      "msg": "String should have at least 1 character",
      "input": "",
      "ctx": {"min_length": 1},
      "url": "https://errors.pydantic.dev/2/v/string_too_short"
    },
    {
      "type": "missing",
      "loc": ["body", "email"],
      "msg": "Field required",
      "input": {"name": ""},
      "url": "https://errors.pydantic.dev/2/v/missing"
    }
  ]
}
```

Every error has:
- `type` — stable identifier (matchable in error-handling code).
- `loc` — path inside the request: `["body", "name"]`, `["query", "limit"]`, `["path", "patient_id"]`, etc.
- `msg` — human-readable description.
- `input` — what the user sent.
- `ctx` — extra context (like `min_length`).
- `url` — link to docs explaining this error type.

422 ("Unprocessable Entity") is the canonical "your input doesn't satisfy the constraints" response. 400 is "the request was malformed" (e.g., not valid JSON at all). FastAPI uses 422 by default for validation errors, which is correct per HTTP spec.

### Customizing the 422 response shape

If your frontend expects a different shape:

```python
from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={
            "error": "validation_failed",
            "details": [
                {
                    "field": ".".join(str(p) for p in err["loc"][1:]),  # drop "body"/"query"/etc.
                    "message": err["msg"],
                    "type": err["type"],
                }
                for err in exc.errors()
            ],
        },
    )
```

Now bad input gets a consistent shape your frontend expects.

For more on error handling, see [`06-errors-and-exceptions.md`](06-errors-and-exceptions.md).

---

## Response models

```python
class PatientResponse(BaseModel):
    id: str
    name: str
    email: EmailStr
    created_at: datetime

@app.post("/patients", response_model=PatientResponse, status_code=201)
async def create_patient(body: CreatePatientRequest) -> PatientResponse:
    new_id = await db.create_patient(body.model_dump())
    return PatientResponse(
        id=new_id,
        name=body.name,
        email=body.email,
        created_at=datetime.now(UTC),
    )
```

What FastAPI does on the way out:
1. Your function returns something (could be a Pydantic instance, dict, dataclass, ORM object).
2. If `response_model` is set, FastAPI runs `PatientResponse.model_validate(result)`.
3. The validated instance is `model_dump`-ed to a dict.
4. The dict is JSON-encoded and sent.

Result: even if you `return` a richer object, the response only contains what's in `response_model`. Sensitive fields are stripped.

### `response_model_exclude_unset` and friends

```python
@app.patch(
    "/patients/{patient_id}",
    response_model=PatientResponse,
    response_model_exclude_unset=True,
)
async def patch_patient(
    patient_id: str,
    body: PatchPatientRequest,
) -> PatientResponse:
    ...
```

`exclude_unset=True` — only the fields set in the response (not defaults) appear in JSON. Useful for PATCH-style endpoints where the response should reflect what changed.

These options correspond directly to `model_dump()` options. See [`../pydantic-deep-dive/04-serialization.md`](../pydantic-deep-dive/04-serialization.md).

### Returning a dataclass / ORM object as a response

You can return non-Pydantic objects if `response_model` matches their shape:

```python
@dataclass
class Patient:
    id: str
    name: str
    email: str

class PatientResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
    email: str

@app.get("/patients/{patient_id}", response_model=PatientResponse)
async def get(patient_id: str) -> Patient:
    return Patient(id="P-1", name="Alice", email="a@b.com")
```

`from_attributes=True` lets Pydantic read attributes (not dict keys), so it accepts the dataclass.

---

## OpenAPI schema generation

Your Pydantic models become OpenAPI components automatically:

```python
class PatientResponse(BaseModel):
    """A patient record."""
    id: Annotated[str, Field(description="Unique patient identifier")]
    name: Annotated[str, Field(description="Full name")]
    email: EmailStr

@app.get("/patients/{patient_id}", response_model=PatientResponse)
def get(patient_id: str):
    ...
```

The `/openapi.json` will include:

```json
{
  "components": {
    "schemas": {
      "PatientResponse": {
        "type": "object",
        "title": "PatientResponse",
        "description": "A patient record.",
        "properties": {
          "id": {"type": "string", "description": "Unique patient identifier"},
          "name": {"type": "string", "description": "Full name"},
          "email": {"type": "string", "format": "email"}
        },
        "required": ["id", "name", "email"]
      }
    }
  },
  "paths": {
    "/patients/{patient_id}": {
      "get": {
        "responses": {"200": {"content": {"application/json": {"schema": {"$ref": "#/components/schemas/PatientResponse"}}}}}
      }
    }
  }
}
```

The Swagger UI (`/docs`) and ReDoc (`/redoc`) read this schema and render interactive docs.

For deeper Pydantic schema customization, see [`../pydantic-deep-dive/06-json-schema-and-openapi.md`](../pydantic-deep-dive/06-json-schema-and-openapi.md).

---

## Examples in OpenAPI

```python
class CreatePatientRequest(BaseModel):
    model_config = ConfigDict(
        json_schema_extra={
            "examples": [
                {
                    "name": "Alice Smith",
                    "email": "alice@example.com",
                    "age": 32,
                }
            ]
        }
    )
    name: str
    email: EmailStr
    age: int
```

The example shows up in `/docs`'s "Try it out" UI — clicking "Try it out" pre-fills the form. Useful for documenting the expected shape concretely.

Per-field examples:

```python
name: Annotated[str, Field(examples=["Alice", "Bob"])]
```

Both work; whole-model examples are the more common pattern.

---

## Discriminated unions in FastAPI

When a request body or response can be one of several types, use a discriminated union (see [`../pydantic-deep-dive/03-types-deep.md`](../pydantic-deep-dive/03-types-deep.md)):

```python
from typing import Annotated, Literal
from pydantic import BaseModel, Field

class TextMessage(BaseModel):
    type: Literal["text"]
    body: str

class ImageMessage(BaseModel):
    type: Literal["image"]
    url: str
    alt_text: str = ""

Message = Annotated[
    TextMessage | ImageMessage,
    Field(discriminator="type"),
]

@app.post("/messages")
async def send_message(message: Message):
    match message:
        case TextMessage(body=b):
            ...
        case ImageMessage(url=u):
            ...
```

The OpenAPI doc renders this cleanly with a `oneOf` and discriminator — Swagger UI shows a dropdown to pick the type.

---

## Generic models for paginated responses

```python
from typing import Generic, TypeVar
from pydantic import BaseModel

T = TypeVar("T")

class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    page: int
    per_page: int

class DoctorResponse(BaseModel):
    id: str
    name: str

@app.get("/doctors", response_model=Page[DoctorResponse])
async def list_doctors() -> Page[DoctorResponse]:
    items, total = await db.list_doctors()
    return Page(items=items, total=total, page=1, per_page=20)
```

The OpenAPI schema correctly references `DoctorResponse` inside `Page[DoctorResponse]`. Reusable across endpoints — `Page[Patient]`, `Page[Appointment]`, etc.

---

## When to use Pydantic models in FastAPI vs not

| Use case | Use Pydantic? | Why |
|----------|---------------|-----|
| Request body | Yes | Validation; OpenAPI doc |
| Response body | Yes (via `response_model`) | Stripping sensitive fields; OpenAPI doc |
| Path parameters | No (use `Annotated[str, Path(...)]`) | Already typed; the `Path()` carries constraints |
| Single query parameter | No (use `Annotated[..., Query(...)]`) | Same reason |
| Multiple related query parameters | Yes (with `Query()`) | Group cleanly; reuse |
| Headers | No (use `Annotated[..., Header(...)]`) | Same reason as query |
| Internal data structures | No (use `dataclass`) | Speed; not crossing a boundary |

The default: Pydantic for *bodies* (input + output), `Annotated[T, Path/Query/Header(...)]` for everything else.

---

## Validating that the response shape is correct

A common bug: your function returns the wrong shape, but you don't notice because tests don't check.

```python
class PatientResponse(BaseModel):
    id: str
    name: str
    email: EmailStr

@app.get("/patients/{p_id}", response_model=PatientResponse)
def get(p_id: str):
    return {"id": p_id, "name": "Alice"}    # missing email!
```

This will return a 500 (`fastapi.exceptions.ResponseValidationError`) at runtime — useful for catching bugs.

If the data legitimately may be missing fields, mark them optional in the response model:

```python
class PatientResponse(BaseModel):
    id: str
    name: str
    email: EmailStr | None = None
```

Don't disable the response validation. The runtime check is a feature, not a nuisance.

---

## Working with Pydantic settings

For app config, use `pydantic-settings` (see [`../pydantic-deep-dive/07-settings.md`](../pydantic-deep-dive/07-settings.md)):

```python
# config.py
from functools import lru_cache
from pydantic_settings import BaseSettings, SettingsConfigDict

class Settings(BaseSettings):
    model_config = SettingsConfigDict(env_prefix="MYAPP_", env_file=".env")
    database_url: str
    api_key: SecretStr

@lru_cache(maxsize=1)
def get_settings() -> Settings:
    return Settings()

# main.py
from fastapi import FastAPI, Depends
from typing import Annotated
from .config import Settings, get_settings

app = FastAPI()

@app.get("/health")
def health(settings: Annotated[Settings, Depends(get_settings)]):
    return {"db": bool(settings.database_url)}
```

`Depends(get_settings)` injects the settings into endpoints. The `lru_cache` makes it effectively a singleton.

---

## A worked example tying it all together

A small but complete CRUD slice with full Pydantic integration:

```python
from datetime import datetime, UTC
from typing import Annotated, Generic, TypeVar
from fastapi import APIRouter, HTTPException, Query, Path, status
from pydantic import BaseModel, ConfigDict, Field, EmailStr, AwareDatetime

router = APIRouter(prefix="/v1/doctors", tags=["doctors"])

# Request models
class CreateDoctorRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)
    full_name: Annotated[str, Field(min_length=1, max_length=200)]
    specialty: str
    email: EmailStr
    bio: Annotated[str, Field(default="", max_length=2000)]

class PatchDoctorRequest(BaseModel):
    """All fields optional for PATCH semantics."""
    model_config = ConfigDict(extra="forbid")
    full_name: str | None = None
    specialty: str | None = None
    email: EmailStr | None = None
    bio: str | None = None

# Response models
class DoctorResponse(BaseModel):
    id: str
    full_name: str
    specialty: str
    email: EmailStr
    bio: str
    created_at: AwareDatetime

# Generic page
T = TypeVar("T")
class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int
    limit: int
    offset: int

# List filters as query model
class DoctorFilters(BaseModel):
    model_config = ConfigDict(extra="forbid")
    specialty: str | None = None
    search: Annotated[str | None, Field(min_length=2, max_length=50)] = None
    limit: Annotated[int, Field(gt=0, le=100)] = 20
    offset: Annotated[int, Field(ge=0)] = 0

# Endpoints
@router.post(
    "",
    response_model=DoctorResponse,
    status_code=status.HTTP_201_CREATED,
)
async def create_doctor(body: CreateDoctorRequest) -> DoctorResponse:
    new_id = await db.create_doctor(body.model_dump())
    return DoctorResponse(
        id=new_id,
        full_name=body.full_name,
        specialty=body.specialty,
        email=body.email,
        bio=body.bio,
        created_at=datetime.now(UTC),
    )

@router.get("/{doctor_id}", response_model=DoctorResponse)
async def get_doctor(
    doctor_id: Annotated[str, Path(pattern=r"^D-\d+$")],
) -> DoctorResponse:
    record = await db.get_doctor(doctor_id)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Doctor not found")
    return DoctorResponse.model_validate(record, from_attributes=True)

@router.patch(
    "/{doctor_id}",
    response_model=DoctorResponse,
)
async def patch_doctor(
    doctor_id: Annotated[str, Path(pattern=r"^D-\d+$")],
    body: PatchDoctorRequest,
) -> DoctorResponse:
    # exclude_unset to only patch provided fields
    updates = body.model_dump(exclude_unset=True)
    if not updates:
        raise HTTPException(status.HTTP_400_BAD_REQUEST, "No fields to update")
    record = await db.patch_doctor(doctor_id, updates)
    if record is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "Doctor not found")
    return DoctorResponse.model_validate(record, from_attributes=True)

@router.get("", response_model=Page[DoctorResponse])
async def list_doctors(
    filters: Annotated[DoctorFilters, Query()],
) -> Page[DoctorResponse]:
    items, total = await db.list_doctors(**filters.model_dump(exclude_none=True))
    return Page(
        items=[DoctorResponse.model_validate(r, from_attributes=True) for r in items],
        total=total,
        limit=filters.limit,
        offset=filters.offset,
    )
```

Every input is validated. Every output is shaped. The OpenAPI doc generated from this is complete enough for a frontend developer to consume the API without reading the source.

---

## Common pitfalls

### Returning the request model as the response

```python
class PatientPayload(BaseModel):
    name: str
    email: str
    password: str

@app.post("/patients", response_model=PatientPayload)    # password leaks!
async def create(body: PatientPayload):
    ...
```

Different shapes for input and output. Always.

### Forgetting `from_attributes=True` for ORM objects

```python
class PatientResponse(BaseModel):
    id: str
    name: str

# orm_user has .id, .name attributes
PatientResponse.model_validate(orm_user)
# ValidationError: expected dict, got User
```

Add `from_attributes=True` to the response model's config:

```python
class PatientResponse(BaseModel):
    model_config = ConfigDict(from_attributes=True)
    id: str
    name: str
```

### `response_model` lies — return shape doesn't match

If your function returns extra fields, they're stripped (good). If it's missing required fields, you get a 500 at runtime. Match shapes.

### Mixing `response_model=` and a return type annotation that conflicts

```python
@app.get("/x", response_model=PatientPublic)
def x() -> Patient:    # Patient has fields PatientPublic doesn't
    return Patient(...)
```

This works — `response_model` wins, fields are stripped. Useful but be deliberate. Mismatched annotations confuse type checkers.

### `Field(regex=...)` instead of `Field(pattern=...)`

The Pydantic v2 way is `pattern=...`. `regex=...` is gone. Same for `Path(...)` and `Query(...)`.

### Forgetting that 422 errors come from Pydantic

When you see a 422, it's almost always Pydantic. Look at `e.errors()` to know which field failed.

---

## Interview-ready checklist

- [ ] You use Pydantic models for both request bodies and response bodies.
- [ ] You separate input and output models — never the same model for both.
- [ ] You add `from_attributes=True` when responding with ORM objects.
- [ ] You can articulate why 422 errors are from Pydantic, not FastAPI.
- [ ] You use `Annotated[T, Path/Query/Header(...)]` for non-body parameters.
- [ ] You can use a Pydantic model for grouped query parameters via `Query()`.
- [ ] You can customize the 422 error shape via `RequestValidationError` handler.
- [ ] You know `response_model_exclude_unset=True` for PATCH-style responses.

---

**Next up:** [`03-dependencies.md`](03-dependencies.md) — `Depends`, sub-dependencies, yield-style cleanup, and dependency overrides.
