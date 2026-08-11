# 06 — JSON Schema and OpenAPI

**The 60-second version:** Every Pydantic model can produce a JSON Schema describing its shape — types, constraints, descriptions, examples. FastAPI uses this to auto-generate OpenAPI docs. LLM SDKs (Anthropic, OpenAI) use it for tool calling. Knowing how to customize the schema is what makes your APIs and tools self-documenting.

---

## The basics

```python
from pydantic import BaseModel, Field
from typing import Annotated

class CreateUserRequest(BaseModel):
    name: Annotated[str, Field(min_length=1, max_length=100, description="Full name")]
    email: Annotated[str, Field(description="Valid email address")]
    age: Annotated[int, Field(ge=0, le=150)]

CreateUserRequest.model_json_schema()
```

Output (formatted):

```json
{
  "properties": {
    "name": {
      "description": "Full name",
      "maxLength": 100,
      "minLength": 1,
      "title": "Name",
      "type": "string"
    },
    "email": {
      "description": "Valid email address",
      "title": "Email",
      "type": "string"
    },
    "age": {
      "maximum": 150,
      "minimum": 0,
      "title": "Age",
      "type": "integer"
    }
  },
  "required": ["name", "email", "age"],
  "title": "CreateUserRequest",
  "type": "object"
}
```

Notice:
- **Constraints become schema fields** (`minLength`, `maxLength`, `minimum`, `maximum`).
- **Descriptions become `description` fields** in the schema.
- **Required fields are listed.**
- **Field titles are auto-titlecased** (`name` → `"Name"`).

This is JSON Schema Draft 2020-12 (the current version). FastAPI converts this to OpenAPI 3.1 (which uses Schema Draft 2020-12 internally) directly.

---

## Customizing the schema

### Field-level extras

```python
from pydantic import BaseModel, Field

class A(BaseModel):
    name: str = Field(
        title="User Name",                    # override auto title
        description="The user's full name",   # the human-readable description
        examples=["Alice Smith", "Bob Jones"],# example values
        json_schema_extra={                   # arbitrary extra schema fields
            "format": "human-name",
            "x-internal-tag": "pii",
        },
    )
```

`examples` shows up in OpenAPI for "Try it out" UIs. `json_schema_extra` lets you add anything — useful for custom tools that read your schema.

### Model-level extras

```python
class A(BaseModel):
    model_config = {
        "json_schema_extra": {
            "examples": [
                {"name": "Alice", "email": "a@example.com", "age": 30},
                {"name": "Bob", "email": "b@example.com", "age": 25},
            ]
        }
    }
```

Whole-model examples — different from per-field examples. The OpenAPI UI shows these in the request body.

### Custom title / description for the model

```python
class CreateAppointmentRequest(BaseModel):
    """The request body for creating a new appointment."""
    model_config = {"title": "CreateAppointment"}
    ...
```

The class docstring becomes the `description`. The `title` config overrides the default class-name-as-title.

---

## Refs and component schemas

When you nest models, the JSON Schema uses `$ref`:

```python
class Address(BaseModel):
    street: str
    city: str

class User(BaseModel):
    name: str
    address: Address

User.model_json_schema()
```

```json
{
  "$defs": {
    "Address": {
      "properties": {
        "street": {"type": "string", "title": "Street"},
        "city": {"type": "string", "title": "City"}
      },
      "required": ["street", "city"],
      "type": "object",
      "title": "Address"
    }
  },
  "properties": {
    "name": {"type": "string", "title": "Name"},
    "address": {"$ref": "#/$defs/Address"}
  },
  "required": ["name", "address"],
  "type": "object",
  "title": "User"
}
```

Nested models become reusable component schemas. This is exactly how OpenAPI's `components.schemas` works — each Pydantic model is a component, referenced where used.

For FastAPI, this means: define a `UserModel` once, use it as the request body of multiple endpoints, and the OpenAPI doc has one component `User` referenced from each endpoint.

---

## Discriminated unions in JSON Schema

Discriminated unions produce clean JSON Schemas:

```python
from typing import Annotated, Literal
from pydantic import BaseModel, Field

class TextMessage(BaseModel):
    type: Literal["text"] = "text"
    body: str

class ImageMessage(BaseModel):
    type: Literal["image"] = "image"
    url: str
    alt_text: str = ""

Message = Annotated[TextMessage | ImageMessage, Field(discriminator="type")]

class SendMessageRequest(BaseModel):
    message: Message
```

```json
{
  "properties": {
    "message": {
      "discriminator": {"propertyName": "type", "mapping": {...}},
      "oneOf": [
        {"$ref": "#/$defs/TextMessage"},
        {"$ref": "#/$defs/ImageMessage"}
      ]
    }
  },
  ...
}
```

OpenAPI / Swagger UIs render this as a clean dropdown — pick "text" or "image", get the appropriate fields. Plain unions don't get this treatment.

This is one of several reasons discriminated unions > plain unions in production APIs.

---

## Generic models in JSON Schema

```python
from typing import Generic, TypeVar
from pydantic import BaseModel

T = TypeVar("T")

class Page(BaseModel, Generic[T]):
    items: list[T]
    total: int

class Doctor(BaseModel):
    id: str
    name: str

DoctorPage = Page[Doctor]
DoctorPage.model_json_schema()
```

The schema correctly references the `Doctor` type:

```json
{
  "$defs": {
    "Doctor": {...}
  },
  "properties": {
    "items": {"type": "array", "items": {"$ref": "#/$defs/Doctor"}},
    "total": {"type": "integer"}
  },
  ...
  "title": "Page[Doctor]"
}
```

The title becomes `Page[Doctor]`, which renders nicely in tools.

---

## OpenAPI integration via FastAPI

FastAPI uses Pydantic models for request bodies, response bodies, and query/path parameters. Everything you set on the Pydantic side flows through to the auto-generated OpenAPI doc:

```python
from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI()

class CreateAppointmentRequest(BaseModel):
    patient_id: str
    doctor_id: str
    start_time: datetime

class AppointmentResponse(BaseModel):
    id: str
    patient_id: str
    doctor_id: str
    start_time: datetime
    confirmation_sent: bool

@app.post("/appointments", response_model=AppointmentResponse)
async def create_appointment(req: CreateAppointmentRequest) -> AppointmentResponse:
    ...
```

You get for free:
- Request body validation (`req` is a typed `CreateAppointmentRequest`).
- Response model validation (Python returns a dict, FastAPI validates it against `AppointmentResponse`).
- OpenAPI 3.1 docs at `/docs` (Swagger UI) and `/redoc`.
- Generated TypeScript / Go / Python clients via openapi-generator.

### Response model controls

```python
from typing import Annotated

@app.post("/users", response_model=UserResponse, response_model_exclude={"password_hash"})
async def create_user(req: CreateUserRequest) -> UserDB:
    ...
```

The `response_model_exclude` is shorthand for "after validating the response shape, drop these fields." Useful when the internal type has more than the public response.

### Per-status response models

```python
from fastapi import HTTPException

@app.get(
    "/users/{user_id}",
    response_model=UserResponse,
    responses={
        404: {"model": ErrorResponse, "description": "User not found"},
        403: {"model": ErrorResponse, "description": "Forbidden"},
    },
)
async def get_user(user_id: str) -> UserResponse:
    ...
```

This generates an OpenAPI doc showing the response shape for each possible status code.

---

## LLM tool calling — the other big use case

Anthropic and OpenAI SDKs accept tool definitions in JSON Schema format. Pydantic generates exactly that:

```python
from pydantic import BaseModel, Field
from typing import Annotated
from datetime import datetime

class BookAppointmentArgs(BaseModel):
    """Book an appointment for the patient on the chosen doctor's calendar."""
    doctor_id: Annotated[str, Field(description="ID of the doctor (use search_doctors to find).")]
    start_time: Annotated[datetime, Field(description="ISO 8601 start time, in UTC.")]
    duration_minutes: Annotated[int, Field(gt=0, le=240, description="Length in minutes.")]
    reason: Annotated[str, Field(description="Patient's stated reason for the visit.")]

# Anthropic tool format:
tool_def = {
    "name": "book_appointment",
    "description": BookAppointmentArgs.__doc__,
    "input_schema": BookAppointmentArgs.model_json_schema(),
}

# Use with the SDK:
import anthropic
client = anthropic.Anthropic()
response = client.messages.create(
    model="claude-opus-4-7",
    tools=[tool_def],
    messages=[{"role": "user", "content": "Book me with Dr. Martin tomorrow at 9am for a checkup"}],
)
```

The LLM reads the schema and emits a tool call with arguments matching it. You then validate those arguments back through the same Pydantic model:

```python
for content in response.content:
    if content.type == "tool_use":
        args = BookAppointmentArgs.model_validate(content.input)
        # args is now a real Python object, validated
        await book(args)
```

This round-trip — Pydantic → JSON Schema → LLM → JSON → Pydantic — is the core pattern for LLM tool calling. Knowing it well is **the most directly transferable skill** to anyone working with LLMs in 2026.

For deeper LLM patterns, see [`08-application-patterns.md`](08-application-patterns.md).

---

## What Pydantic puts in the schema (and what it doesn't)

In:
- Field types (with proper JSON Schema mapping for built-ins).
- Constraints (`minLength`, `maxLength`, `minimum`, `maximum`, `pattern`, etc.).
- Descriptions (from `Field(description=...)` or class docstrings).
- Defaults.
- Required vs optional.
- Examples.
- Discriminator info for tagged unions.
- `format` for known types (`date-time`, `email`, `uuid`, `uri`, etc.).

Not in:
- Custom validators (Pydantic can't introspect them).
- `model_validator` logic.
- Mutability (frozen).
- Field aliases (unless you use `by_alias=True`).

If your validation logic isn't expressible in JSON Schema (like "end > start"), document it in the `description` so consumers know.

---

## Generating schema with aliases

If your Python model uses different attribute names than the wire format:

```python
class User(BaseModel):
    user_id: Annotated[int, Field(alias="userId")]

User.model_json_schema()
# Uses "userId" as the property name (the alias)
```

By default, `model_json_schema()` uses validation aliases. Pass `by_alias=False` to force Python attribute names:

```python
User.model_json_schema(by_alias=False)
```

For FastAPI, `by_alias=True` is correct because the OpenAPI doc represents the wire format, not the Python code.

---

## Schema customization at the type level

For really custom types, override `__get_pydantic_json_schema__`:

```python
from typing import Any
from pydantic import GetJsonSchemaHandler
from pydantic.json_schema import JsonSchemaValue

class CustomType:
    def __init__(self, value: str):
        self.value = value

    @classmethod
    def __get_pydantic_core_schema__(cls, source_type, handler):
        # ... validation schema ...
        ...

    @classmethod
    def __get_pydantic_json_schema__(
        cls,
        schema: dict,
        handler: GetJsonSchemaHandler,
    ) -> JsonSchemaValue:
        json_schema = handler(schema)
        json_schema["format"] = "custom-format"
        json_schema["x-foo"] = "bar"
        return json_schema
```

Most teams don't need to do this. Reach for it only when you have a custom type that needs custom schema (e.g., a domain identifier with a specific format string).

---

## Schema validation modes

When you generate a schema, you can pick which "mode" the schema is for:

```python
class A(BaseModel):
    x: int

# Default — schema for validation
A.model_json_schema()
A.model_json_schema(mode="validation")

# Schema for serialization (what dump produces)
A.model_json_schema(mode="serialization")
```

These can differ when:
- Aliases differ between input and output.
- Computed fields exist (in serialization, not in validation).
- Some fields are excluded from output.

For OpenAPI request bodies, use `mode="validation"`. For response models, use `mode="serialization"`. FastAPI handles this for you.

---

## A worked example: a complete API model

```python
from datetime import datetime
from typing import Annotated, Literal
from pydantic import BaseModel, ConfigDict, Field, EmailStr, AwareDatetime

class CreateAppointmentRequest(BaseModel):
    """
    Request body for creating a new appointment.
    
    The patient must be authenticated; their identity is taken from the token,
    not this body. The doctor must be a valid doctor ID; use the
    /doctors/search endpoint to find one.
    """

    model_config = ConfigDict(
        title="CreateAppointment",
        extra="forbid",
        json_schema_extra={
            "examples": [
                {
                    "doctorId": "D-12345",
                    "scheduledFor": "2026-06-15T09:00:00+02:00",
                    "durationMinutes": 30,
                    "reason": "Annual checkup",
                    "preferredLocale": "fr-FR",
                }
            ]
        },
    )

    doctor_id: Annotated[
        str,
        Field(
            alias="doctorId",
            pattern=r"^D-\d{3,}$",
            description="Doctor identifier; use /doctors/search to find one.",
        ),
    ]
    scheduled_for: Annotated[
        AwareDatetime,
        Field(
            alias="scheduledFor",
            description="Appointment start time in ISO 8601 with timezone.",
        ),
    ]
    duration_minutes: Annotated[
        int,
        Field(
            alias="durationMinutes",
            gt=0,
            le=240,
            description="Length of the appointment in minutes.",
        ),
    ]
    reason: Annotated[
        str,
        Field(
            min_length=1,
            max_length=500,
            description="Patient's stated reason for the visit.",
        ),
    ]
    preferred_locale: Annotated[
        Literal["fr-FR", "de-DE", "en-GB"],
        Field(
            alias="preferredLocale",
            default="fr-FR",
            description="Preferred response language.",
        ),
    ]
    contact_email: Annotated[
        EmailStr | None,
        Field(
            alias="contactEmail",
            default=None,
            description="Optional email to confirm the booking.",
        ),
    ]
```

The generated OpenAPI fragment for this endpoint includes:
- The class docstring as the description.
- Per-field descriptions inline.
- Pattern, length, and value constraints.
- An example body for "Try it out" UI.
- The aliases as the wire-format property names.
- A clean enum for `preferredLocale`.

This level of completeness in the schema means consumers — front-end devs, API client generators, security reviewers, LLMs reading the API — all get the right information.

---

## Common pitfalls

### Forgetting `description`

The Pydantic-generated schema is **structurally** correct but unhelpful without descriptions:

```python
class A(BaseModel):
    x: int    # schema has type but no description
```

Add `description` for any field a consumer might be confused by. Especially for LLM tool calls — the description is *how the LLM understands what the field means*.

### Forgetting that the docstring is the model description

```python
class A(BaseModel):
    """This is the model description."""
    ...
```

The docstring becomes the OpenAPI `description` for the model. Use it.

### Letting auto-titles look ugly

```python
class A(BaseModel):
    user_id: int                              # title: "User Id" (ugly)
    user_id: Annotated[int, Field(title="User ID")]    # title: "User ID"
```

For external-facing fields, set explicit titles.

### Generating schema for types with custom validators

Custom validators (`@field_validator`, `@model_validator`) don't show up in the schema. Their logic is invisible to consumers. If a constraint is critical and not expressible in JSON Schema (like "end > start"), document it in `description`.

---

## Interview-ready checklist

- [ ] You can generate a JSON Schema from any model.
- [ ] You know how `Field(description=...)` shows up in the schema.
- [ ] You can add custom schema fields via `json_schema_extra`.
- [ ] You know discriminated unions render as `oneOf` with discriminator.
- [ ] You know FastAPI uses Pydantic's schema directly for OpenAPI.
- [ ] You can convert a Pydantic model to an Anthropic / OpenAI tool definition.
- [ ] You know `model_json_schema(mode="serialization")` differs from validation mode.
- [ ] You write descriptions for every field that has any non-obvious meaning.

---

**Next up:** [`07-settings.md`](07-settings.md) — `pydantic-settings`, env vars, and configuration.
