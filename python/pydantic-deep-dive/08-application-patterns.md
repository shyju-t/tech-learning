# 08 — Application Patterns

**The 60-second version:** This is where the previous chapters pay off. The two highest-leverage Pydantic uses in 2026 Python are: (1) FastAPI for request/response validation with auto-generated OpenAPI docs; (2) LLM tool calling and structured outputs. Both rely on the same Pydantic primitives — models, JSON Schema, validation. Mastering these two patterns is what makes Pydantic skill compound.

---

## Pattern 1: FastAPI request/response

The canonical setup:

```python
from datetime import datetime
from typing import Annotated
from fastapi import FastAPI, Depends, HTTPException
from pydantic import BaseModel, Field, EmailStr, AwareDatetime, ConfigDict

app = FastAPI(title="MediBook API", version="1.0")

# Boundary types
class CreateAppointmentRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    doctor_id: Annotated[str, Field(pattern=r"^D-\d{3,}$")]
    patient_id: Annotated[str, Field(pattern=r"^P-\d{5,}$")]
    scheduled_for: AwareDatetime
    reason: Annotated[str, Field(min_length=1, max_length=500)]

class AppointmentResponse(BaseModel):
    id: str
    doctor_id: str
    patient_id: str
    scheduled_for: AwareDatetime
    confirmation_sent: bool

class ErrorResponse(BaseModel):
    error: str
    detail: str | None = None

# Endpoint
@app.post(
    "/appointments",
    response_model=AppointmentResponse,
    responses={
        409: {"model": ErrorResponse, "description": "Slot already booked"},
        404: {"model": ErrorResponse, "description": "Doctor or patient not found"},
    },
)
async def create_appointment(
    req: CreateAppointmentRequest,
) -> AppointmentResponse:
    try:
        appointment = await booking_service.create(
            doctor_id=req.doctor_id,
            patient_id=req.patient_id,
            scheduled_for=req.scheduled_for,
            reason=req.reason,
        )
    except SlotUnavailable:
        raise HTTPException(409, detail="Slot already booked")
    except (DoctorNotFound, PatientNotFound) as e:
        raise HTTPException(404, detail=str(e))
    return AppointmentResponse(
        id=appointment.id,
        doctor_id=appointment.doctor_id,
        patient_id=appointment.patient_id,
        scheduled_for=appointment.scheduled_for,
        confirmation_sent=appointment.notification_sent,
    )
```

What you get for free:
- Request body validation (`req` is a typed `CreateAppointmentRequest` or the request returns 422).
- Response body validation (returns 500 if your code returns the wrong shape — useful for catching bugs).
- OpenAPI docs at `/docs` showing exact request/response shapes, examples, error responses.
- Generated TypeScript / Go / Python clients.

### The "input model" / "output model" pattern

Important to internalize: **input models and output models are different**.

- Input has things like `doctor_id` you accept.
- Output has things like `id`, `confirmation_sent` that you produce.
- Sometimes overlap (e.g., the `scheduled_for` you accepted is in the response too).
- Different validation rules (input strict; output reflects what the system produced).

Resist the temptation to use one model for both. Two models is more code but clearer boundaries:

```python
# WRONG — one model for both
class Appointment(BaseModel):
    id: str | None = None       # set on output, not input
    doctor_id: str
    ...

# RIGHT — two models
class CreateAppointmentRequest(BaseModel):
    doctor_id: str
    ...

class AppointmentResponse(BaseModel):
    id: str
    doctor_id: str
    ...
```

The two-model pattern is more typo-friendly, makes the API contract explicit, and gives you OpenAPI docs that read correctly.

### Common request validation patterns

**Path params**:

```python
@app.get("/doctors/{doctor_id}", response_model=DoctorResponse)
async def get_doctor(
    doctor_id: Annotated[str, Field(pattern=r"^D-\d{3,}$")],
) -> DoctorResponse:
    ...
```

The `Annotated[str, Field(...)]` validation works on path/query parameters, not just request bodies.

**Query params with constraints**:

```python
@app.get("/doctors")
async def list_doctors(
    specialty: str | None = None,
    city: str | None = None,
    limit: Annotated[int, Field(gt=0, le=100)] = 20,
) -> list[DoctorResponse]:
    ...
```

**Header / cookie / form**:

```python
from fastapi import Header, Cookie, Form

@app.post("/upload")
async def upload(
    user_agent: Annotated[str, Header()],
    csrf: Annotated[str, Cookie()],
    file_name: Annotated[str, Form()],
) -> dict:
    ...
```

### Error handling

FastAPI's default 422 response for validation errors is fine, but for production you often want to wrap it:

```python
from fastapi import Request
from fastapi.exceptions import RequestValidationError
from fastapi.responses import JSONResponse

@app.exception_handler(RequestValidationError)
async def validation_exception_handler(request: Request, exc: RequestValidationError):
    return JSONResponse(
        status_code=422,
        content={
            "error": "Validation failed",
            "details": exc.errors(),
        },
    )
```

Now bad input gets a consistent shape:

```json
{
  "error": "Validation failed",
  "details": [
    {"loc": ["body", "doctor_id"], "msg": "...", "type": "string_pattern_mismatch"}
  ]
}
```

### Dependency injection with Pydantic

```python
from typing import Annotated
from fastapi import Depends

class CurrentUser(BaseModel):
    id: str
    role: str
    email: str

async def get_current_user(token: Annotated[str, Header()]) -> CurrentUser:
    user = await auth_service.verify(token)
    return CurrentUser.model_validate(user, from_attributes=True)

@app.get("/me", response_model=CurrentUser)
async def me(user: Annotated[CurrentUser, Depends(get_current_user)]) -> CurrentUser:
    return user
```

This is the "auth context" pattern — every endpoint that needs auth gets the typed user injected. The Pydantic model means you can't accidentally use a field that doesn't exist (mypy catches it).

---

## Pattern 2: LLM tool calling

The defining application of Pydantic in 2026 AI work. The flow:

1. Define tools as Pydantic models.
2. Generate JSON Schema from each model.
3. Pass schemas to the LLM as tool definitions.
4. LLM emits tool calls with arguments matching the schema.
5. Validate the arguments through Pydantic.
6. Run the tool, return the result to the LLM.
7. LLM emits final response.

### Defining tools

```python
from datetime import datetime
from typing import Annotated, Literal
from pydantic import BaseModel, Field

class BookAppointmentArgs(BaseModel):
    """Book an appointment for the patient on the chosen doctor's calendar."""

    doctor_id: Annotated[
        str,
        Field(description="ID of the doctor; use search_doctors to find one."),
    ]
    start_time: Annotated[
        datetime,
        Field(description="Start time, ISO 8601 in UTC."),
    ]
    duration_minutes: Annotated[
        int,
        Field(gt=0, le=240, description="Length of the appointment in minutes."),
    ]
    reason: Annotated[
        str,
        Field(min_length=1, description="Patient's stated reason for visit."),
    ]


class SearchDoctorsArgs(BaseModel):
    """Search for doctors by specialty and location."""

    specialty: str
    city: str
    available_from: datetime | None = None
    max_results: Annotated[int, Field(gt=0, le=20, default=5)]


class CancelAppointmentArgs(BaseModel):
    """Cancel an existing appointment."""

    appointment_id: str
    reason: str = "patient_request"
```

Each:
- Is documented (docstring + field descriptions).
- Has constraints (so the LLM gets validated arguments).
- Is testable as a pure dataclass.

### Tool registry

```python
from typing import Awaitable, Callable
from pydantic import BaseModel, ValidationError

class Tool[T: BaseModel]:
    def __init__(
        self,
        name: str,
        args_model: type[T],
        handler: Callable[[T], Awaitable[str]],
    ):
        self.name = name
        self.args_model = args_model
        self.handler = handler

    @property
    def schema(self) -> dict:
        return {
            "name": self.name,
            "description": self.args_model.__doc__ or "",
            "input_schema": self.args_model.model_json_schema(),
        }

    async def call(self, raw_args: dict) -> str:
        try:
            args = self.args_model.model_validate(raw_args)
        except ValidationError as e:
            return f"ERROR: invalid arguments: {e}"
        try:
            return await self.handler(args)
        except Exception as e:
            return f"ERROR: tool failed: {e}"


class ToolRegistry:
    def __init__(self, tools: list[Tool]):
        self._by_name = {t.name: t for t in tools}

    def schemas(self) -> list[dict]:
        return [t.schema for t in self._by_name.values()]

    async def dispatch(self, name: str, args: dict) -> str:
        tool = self._by_name.get(name)
        if tool is None:
            return f"ERROR: unknown tool {name!r}"
        return await tool.call(args)
```

Critical detail: **validation errors are returned to the LLM as strings**, not raised. The LLM should see "your args were wrong, here's why" and try again with corrected args. Raising would break the conversation.

### Wiring it together

```python
import anthropic

async def chat_with_tools(user_message: str, tools: ToolRegistry) -> str:
    client = anthropic.AsyncAnthropic()
    messages = [{"role": "user", "content": user_message}]

    for turn in range(10):    # bound the loop
        response = await client.messages.create(
            model="claude-opus-4-7",
            max_tokens=1024,
            tools=tools.schemas(),
            messages=messages,
        )

        if response.stop_reason != "tool_use":
            return response.content[0].text

        # LLM wants to call tools
        messages.append({"role": "assistant", "content": response.content})

        tool_results = []
        for block in response.content:
            if block.type == "tool_use":
                result = await tools.dispatch(block.name, block.input)
                tool_results.append({
                    "type": "tool_result",
                    "tool_use_id": block.id,
                    "content": result,
                })

        messages.append({"role": "user", "content": tool_results})

    return "Sorry, I couldn't complete that. Let me transfer you to a human."
```

Use:

```python
async def book_handler(args: BookAppointmentArgs) -> str:
    booking = await booking_service.create(
        doctor_id=args.doctor_id,
        start_time=args.start_time,
        duration_minutes=args.duration_minutes,
        reason=args.reason,
    )
    return f"Booked. Confirmation: {booking.id}"

async def search_handler(args: SearchDoctorsArgs) -> str:
    results = await search_service.search(
        specialty=args.specialty,
        city=args.city,
        max_results=args.max_results,
    )
    return "\n".join(f"- {d.id}: {d.name} ({d.specialty})" for d in results)

tools = ToolRegistry([
    Tool("search_doctors", SearchDoctorsArgs, search_handler),
    Tool("book_appointment", BookAppointmentArgs, book_handler),
    Tool("cancel_appointment", CancelAppointmentArgs, cancel_handler),
])

answer = await chat_with_tools(
    "Book me with Dr. Martin tomorrow at 9am for a checkup",
    tools,
)
```

The LLM might:
1. Call `search_doctors` for "Dr. Martin" to get a doctor_id.
2. Call `book_appointment` with the resolved doctor_id, time, etc.
3. Return a confirmation message.

All of that is orchestrated by the loop above. Pydantic handles validation at every tool call.

---

## Pattern 3: Structured LLM outputs

When you don't need a tool — you just want the LLM to return data in a specific shape:

```python
from pydantic import BaseModel
from typing import Literal

class IntentClassification(BaseModel):
    """Classify the patient's intent from their utterance."""
    intent: Literal["book", "cancel", "reschedule", "ask_question", "unknown"]
    confidence: float = Field(ge=0, le=1)
    extracted_doctor_name: str | None = None
    urgency_level: Literal["routine", "elevated", "urgent"]


async def classify_intent(utterance: str) -> IntentClassification:
    response = await client.messages.create(
        model="claude-haiku-4-5",
        max_tokens=200,
        messages=[
            {
                "role": "user",
                "content": f"Classify this patient utterance: {utterance!r}\n\n"
                           f"Respond with JSON matching this schema:\n"
                           f"{IntentClassification.model_json_schema()}",
            },
        ],
    )
    return IntentClassification.model_validate_json(response.content[0].text)
```

The LLM sees the schema, produces matching JSON, and Pydantic validates. The result is a typed object.

This works but isn't bullet-proof — LLMs can still produce slightly malformed JSON. Add a retry loop:

```python
async def classify_intent_with_retry(utterance: str, max_attempts: int = 3) -> IntentClassification:
    schema_str = IntentClassification.model_json_schema()
    messages = [
        {
            "role": "user",
            "content": f"Classify: {utterance!r}\n\nRespond with JSON matching:\n{schema_str}",
        },
    ]
    for attempt in range(max_attempts):
        response = await client.messages.create(model="claude-haiku-4-5", max_tokens=200, messages=messages)
        text = response.content[0].text
        try:
            return IntentClassification.model_validate_json(text)
        except ValidationError as e:
            if attempt == max_attempts - 1:
                raise
            messages.append({"role": "assistant", "content": text})
            messages.append({
                "role": "user",
                "content": f"That JSON failed validation: {e}. Return only valid JSON matching the schema."
            })
    raise RuntimeError("unreachable")
```

For high-volume / cost-sensitive paths, use a tool-call shape instead — the SDK's tool format guarantees the args match the schema, no retry needed.

### Forced tool-call as structured output

```python
async def classify_intent_via_tool(utterance: str) -> IntentClassification:
    response = await client.messages.create(
        model="claude-haiku-4-5",
        max_tokens=200,
        tools=[{
            "name": "submit_classification",
            "description": "Submit the intent classification.",
            "input_schema": IntentClassification.model_json_schema(),
        }],
        tool_choice={"type": "tool", "name": "submit_classification"},
        messages=[{"role": "user", "content": f"Classify: {utterance}"}],
    )
    for block in response.content:
        if block.type == "tool_use" and block.name == "submit_classification":
            return IntentClassification.model_validate(block.input)
    raise RuntimeError("LLM didn't call the classification tool")
```

`tool_choice` *forces* the model to call the named tool. The args come back validated against the schema, no retry needed. This is the cleanest pattern for structured output in 2026.

---

## Pattern 4: RAG payloads

For Retrieval-Augmented Generation, Pydantic structures the document chunks and search results:

```python
from datetime import datetime
from pydantic import BaseModel, Field

class DocumentChunk(BaseModel):
    document_id: str
    chunk_id: str
    text: str
    embedding: list[float] | None = None
    metadata: dict = Field(default_factory=dict)
    indexed_at: datetime

class SearchResult(BaseModel):
    chunk: DocumentChunk
    score: float = Field(ge=0, le=1)
    highlights: list[str] = []

class SearchResponse(BaseModel):
    query: str
    results: list[SearchResult]
    total_candidates: int
    latency_ms: float
```

These shapes flow through your stack:
- Indexer produces `DocumentChunk` (input from pre-processing).
- Search service produces `SearchResult` (combining chunk + score).
- Endpoint returns `SearchResponse` (with metadata).

Each layer's contract is explicit. New developers reading the code can trace exactly what shape data has at each boundary.

---

## Pattern 5: Webhook payloads

Webhooks are the canonical "untrusted input" — third-party services POST data to your endpoint. Validation is non-negotiable.

```python
from typing import Annotated, Literal
from pydantic import BaseModel, Field, AwareDatetime

class StripePaymentSucceeded(BaseModel):
    type: Literal["payment_intent.succeeded"]
    data: dict      # would be a PaymentIntentData submodel in real code

class StripePaymentFailed(BaseModel):
    type: Literal["payment_intent.payment_failed"]
    data: dict

StripeEvent = Annotated[
    StripePaymentSucceeded | StripePaymentFailed,
    Field(discriminator="type"),
]

class StripeWebhook(BaseModel):
    id: str
    api_version: str
    created: int    # unix timestamp
    livemode: bool
    type: str
    request: dict | None = None
    object: Literal["event"]
    data: dict
    pending_webhooks: int

@app.post("/webhooks/stripe")
async def handle_stripe_webhook(payload: dict, signature: Annotated[str, Header(alias="stripe-signature")]):
    # Verify signature first (out of scope here)
    verify_signature(payload, signature)

    # Validate shape
    try:
        event = StripeWebhook.model_validate(payload)
    except ValidationError as e:
        raise HTTPException(400, detail=f"Invalid webhook: {e}")

    match event.type:
        case "payment_intent.succeeded":
            await handle_payment_success(event)
        case "payment_intent.payment_failed":
            await handle_payment_failure(event)
        case _:
            log.info(f"Ignored event type: {event.type}")

    return {"received": True}
```

Webhooks should also send a `200` even for unhandled types (to prevent retries). Pydantic validation comes *after* signature verification — never trust the payload shape if you can't trust the source.

---

## Pattern 6: API client SDK

When you build an SDK that wraps another HTTP API, Pydantic models the responses:

```python
import httpx
from pydantic import BaseModel

class WeatherCondition(BaseModel):
    main: str
    description: str
    temperature_c: float

class WeatherResponse(BaseModel):
    city: str
    country: str
    current: WeatherCondition

class WeatherClient:
    def __init__(self, api_key: str, base_url: str = "https://api.weather.example"):
        self.api_key = api_key
        self.client = httpx.AsyncClient(base_url=base_url)

    async def get_weather(self, city: str) -> WeatherResponse:
        response = await self.client.get("/current", params={"q": city, "key": self.api_key})
        response.raise_for_status()
        return WeatherResponse.model_validate(response.json())

# Use:
weather = await WeatherClient("...").get_weather("Paris")
print(weather.current.temperature_c)
```

The SDK consumer gets a typed `WeatherResponse`, not a raw dict. If the upstream API changes shape, your SDK fails loudly at validation, not silently when someone calls `weather.unknown_field`.

---

## Pattern 7: Background job payloads

For Celery / RQ / Dramatiq jobs, the payload is dict-shaped on the wire but you want typed access:

```python
class SendEmailJob(BaseModel):
    to: EmailStr
    subject: str
    template: str
    context: dict

@celery_app.task
def send_email(payload: dict):
    job = SendEmailJob.model_validate(payload)
    # job is now typed
    rendered = render_template(job.template, job.context)
    smtp.send(to=job.to, subject=job.subject, body=rendered)

# Caller:
send_email.delay(SendEmailJob(
    to="user@example.com",
    subject="Welcome!",
    template="welcome",
    context={"name": "Alice"},
).model_dump())
```

The `model_dump()` on the producer side and `model_validate()` on the consumer side ensure the contract is consistent. If the producer omits a field, the consumer's validation fails fast.

---

## Bringing it all together: a tiny health-Q&A backend

A complete example using everything:

```python
from datetime import datetime
from typing import Annotated, Literal
from fastapi import FastAPI, HTTPException
from pydantic import BaseModel, ConfigDict, Field, EmailStr, AwareDatetime, ValidationError

app = FastAPI(title="Health Q&A")

# Settings (file 07)
from pydantic_settings import BaseSettings
class Settings(BaseSettings):
    llm_api_key: SecretStr
    llm_model: str = "claude-haiku-4-5"
    log_level: str = "INFO"

settings = Settings()

# Domain types (file 03)
def trim_nonempty(v: str) -> str:
    v = v.strip()
    if not v:
        raise ValueError("must be non-empty")
    return v

NonEmptyStr = Annotated[str, AfterValidator(trim_nonempty)]
PatientId = Annotated[str, Field(pattern=r"^P-\d{5,}$")]

# Boundary models (file 01, 02)
class HealthQueryRequest(BaseModel):
    model_config = ConfigDict(extra="forbid", str_strip_whitespace=True)

    patient_id: PatientId
    question: NonEmptyStr
    locale: Literal["fr-FR", "de-DE", "en-GB"] = "fr-FR"

class HealthQueryResponse(BaseModel):
    answer: str
    sources: list[str] = []
    is_urgent: bool
    request_id: str

# Tool args (file 06)
class SearchDoctorsArgs(BaseModel):
    """Search for doctors by specialty and city."""
    specialty: str
    city: str
    max_results: Annotated[int, Field(gt=0, le=20, default=5)]

# Endpoint
@app.post("/query", response_model=HealthQueryResponse)
async def health_query(req: HealthQueryRequest) -> HealthQueryResponse:
    request_id = str(uuid4())
    log.info("health query", extra={"request_id": request_id, "patient_id": req.patient_id})

    intent = await classify_intent(req.question)
    if intent.urgency_level == "urgent":
        await notifier.notify_on_call(req.patient_id, req.question)
        return HealthQueryResponse(
            answer="This sounds urgent. A doctor will call you back shortly.",
            is_urgent=True,
            request_id=request_id,
        )

    answer = await llm_with_tools(req.question, req.locale)
    return HealthQueryResponse(
        answer=answer.text,
        sources=answer.sources,
        is_urgent=False,
        request_id=request_id,
    )
```

What you've now seen Pydantic do:
- Settings loaded from env (file 07).
- Domain types built from `Annotated[T, AfterValidator(...)]` (file 03).
- Request validation with `extra="forbid"` (file 01).
- Constraints via `Field()` (file 01).
- Discriminated unions for tool args (file 03).
- JSON Schema generated for LLM tool definitions (file 06).
- Response shape validated by FastAPI (this file).

Every boundary has a Pydantic model. Every transformation is typed. Every validation surfaces clear errors.

---

## Interview-ready checklist

- [ ] You can write a FastAPI endpoint with separate request and response Pydantic models.
- [ ] You can define an LLM tool with a Pydantic args model and convert it to the SDK's schema.
- [ ] You know `tool_choice={"type": "tool", "name": "..."}` is the cleanest path to structured output.
- [ ] You can validate webhook payloads and discriminate on event type.
- [ ] You use Pydantic for SDK responses (not raw dicts).
- [ ] You use Pydantic for background-job payloads to enforce contracts.
- [ ] You can articulate why "input model" and "output model" should be separate types.
- [ ] You can write a chat-with-tools loop with bounded turns and validation-error-as-string.

---

**Next up:** [`09-performance-and-internals.md`](09-performance-and-internals.md) — the Rust core, `model_construct`, and when Pydantic is the bottleneck.
