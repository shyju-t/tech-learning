# 09 — Streaming and Websockets

**The 60-second version:** FastAPI supports streaming responses (SSE, JSON Lines, binary) and websockets. **[v0.135+]** added a new shape: returning a generator from a path operation streams it directly. SSE is the right pattern for "server pushes events to a single client" (like LLM token streams). Websockets are for full-duplex real-time. JSON Lines streaming is great for paginated/large data dumps.

---

## When to stream vs return all-at-once

Stream when:
- Output size is unbounded or large (LLM tokens, log tail, big result sets).
- Latency matters — first byte should be early.
- Client wants to start processing as data arrives.
- Memory pressure — building the full response in memory is expensive.

Don't stream when:
- Output is small and fast (just return JSON).
- Clients can't handle streaming (older HTTP clients).
- The endpoint goes through a proxy that buffers (most CDNs).

---

## `StreamingResponse` — the basic primitive

```python
from fastapi.responses import StreamingResponse
import asyncio

@app.get("/stream")
async def stream():
    async def generator():
        for i in range(10):
            await asyncio.sleep(0.1)
            yield f"line {i}\n".encode()
    return StreamingResponse(generator(), media_type="text/plain")
```

The generator yields chunks (bytes or strings). The response has `Transfer-Encoding: chunked` automatically. The browser / client gets data as it arrives.

`StreamingResponse` accepts:
- `content` — the iterator (sync or async).
- `media_type` — content type.
- `headers` — extra response headers.
- `status_code`.
- `background` — a `BackgroundTask` to run after streaming.

---

## Server-Sent Events (SSE)

The standard for "server streams events to a client over HTTP." Used by ChatGPT, Anthropic, OpenAI streaming APIs.

```python
from fastapi.responses import StreamingResponse

@app.get("/sse")
async def sse():
    async def event_stream():
        for i in range(10):
            await asyncio.sleep(0.5)
            yield f"data: {i}\n\n"    # SSE format: "data: <payload>\n\n"
        yield "data: [DONE]\n\n"
    return StreamingResponse(event_stream(), media_type="text/event-stream")
```

The SSE format:
```
data: {"token": "Hello"}\n
\n
data: {"token": " world"}\n
\n
data: [DONE]\n
\n
```

Each event is `data: <payload>\n\n`. Multi-line events use multiple `data:` lines. Optional `event: <name>\n` precedes data for typed events.

Headers worth setting:

```python
return StreamingResponse(
    event_stream(),
    media_type="text/event-stream",
    headers={
        "Cache-Control": "no-cache",
        "Connection": "keep-alive",
        "X-Accel-Buffering": "no",    # disable Nginx buffering
    },
)
```

`X-Accel-Buffering: no` is critical when behind Nginx — without it, Nginx buffers the entire response, defeating streaming.

### Streaming LLM responses

The classic pattern for LLM streaming — stream tokens to the client as the model emits them:

```python
import json
from anthropic import AsyncAnthropic

@app.post("/chat/stream")
async def chat_stream(
    body: ChatRequest,
    llm: Annotated[AsyncAnthropic, Depends(get_llm)],
):
    async def event_stream():
        async with llm.messages.stream(
            model="claude-haiku-4-5",
            max_tokens=1024,
            messages=[{"role": "user", "content": body.message}],
        ) as stream:
            async for event in stream:
                if event.type == "content_block_delta":
                    payload = json.dumps({"text": event.delta.text})
                    yield f"data: {payload}\n\n"
            yield "data: [DONE]\n\n"
    return StreamingResponse(event_stream(), media_type="text/event-stream")
```

The frontend receives tokens as they're generated — feels instant.

### Client-side SSE

In JavaScript:

```js
const evtSource = new EventSource("/sse");
evtSource.onmessage = (e) => {
    if (e.data === "[DONE]") {
        evtSource.close();
        return;
    }
    const payload = JSON.parse(e.data);
    appendToken(payload.text);
};
```

Or with `fetch` for more control:

```js
const response = await fetch("/chat/stream", { method: "POST", body: ... });
const reader = response.body.getReader();
const decoder = new TextDecoder();
while (true) {
    const { done, value } = await reader.read();
    if (done) break;
    const chunk = decoder.decode(value);
    // parse chunk for "data: ..." lines
}
```

For the connection-management quirks of `EventSource` (it auto-reconnects, sends `Last-Event-Id` headers), use it. For more control, manual chunked-fetch is the way.

---

## JSON Lines streaming **[v0.135+]**

FastAPI 0.135+ added direct support for streaming JSON Lines via `yield` in path operations:

```python
from typing import AsyncIterator

@app.get("/patients/stream")
async def stream_patients() -> AsyncIterator[Patient]:
    async for patient in db.iter_patients():
        yield patient
```

Each yielded item becomes a JSON-encoded line in the response. Content type: `application/x-ndjson`. The client reads line-by-line:

```
{"id":"P-1","name":"Alice"}\n
{"id":"P-2","name":"Bob"}\n
{"id":"P-3","name":"Charlie"}\n
```

This is a *huge* convenience over manually building a `StreamingResponse`. Each yielded item is validated against the type annotation (Pydantic).

Use cases:
- Streaming large result sets (don't load 100k records into memory).
- Real-time log tails.
- Long-running batch processing with progress.

When the client wants to consume:

```python
import httpx
import json

async with httpx.AsyncClient() as client:
    async with client.stream("GET", "https://api/patients/stream") as response:
        async for line in response.aiter_lines():
            patient = json.loads(line)
            process(patient)
```

### Binary streaming **[v0.135+]**

Similarly, you can yield bytes directly:

```python
from typing import AsyncIterator

@app.get("/file/stream")
async def stream_file() -> AsyncIterator[bytes]:
    async with aiofiles.open("/path/large.bin", "rb") as f:
        while chunk := await f.read(8192):
            yield chunk
```

Content type: `application/octet-stream`. Useful for large file downloads, chunked binary data.

For more control over the response (custom headers, content type), keep using `StreamingResponse`.

---

## Streaming with backpressure

For streams where you want to slow down based on consumer speed, use `asyncio.Queue`:

```python
from asyncio import Queue

@app.get("/slow-consumer-aware")
async def stream_aware():
    queue: Queue[str | None] = Queue(maxsize=10)

    async def producer():
        for i in range(1000):
            await queue.put(f"item {i}")    # blocks if queue is full
        await queue.put(None)    # sentinel: end

    async def consumer():
        producer_task = asyncio.create_task(producer())
        try:
            while True:
                item = await queue.get()
                if item is None:
                    break
                yield f"data: {item}\n\n"
        finally:
            producer_task.cancel()
            try:
                await producer_task
            except asyncio.CancelledError:
                pass

    return StreamingResponse(consumer(), media_type="text/event-stream")
```

The `maxsize` on the queue is the backpressure knob. If the consumer (network) is slow, the producer blocks. Memory stays bounded.

For most streaming endpoints you don't need this complexity — the natural flow control of HTTP chunked encoding handles it. Reach for queues when you have a separate producer that's faster than the network.

---

## Cancellation when client disconnects

If the client disconnects mid-stream, you want the server to stop work:

```python
from fastapi import Request

@app.get("/long-stream")
async def long_stream(request: Request):
    async def generator():
        for i in range(1_000_000):
            if await request.is_disconnected():
                break
            await asyncio.sleep(0.01)
            yield f"item {i}\n".encode()
    return StreamingResponse(generator(), media_type="text/plain")
```

`request.is_disconnected()` checks if the client connection is gone. Polling it inside the generator stops work when the client is gone.

For LLM streaming, this is *critical* — you don't want to keep paying for tokens after the user closed the tab:

```python
async def event_stream():
    async with llm.messages.stream(...) as stream:
        async for event in stream:
            if await request.is_disconnected():
                break    # stop the LLM call
            ...
```

---

## Websockets

Full-duplex, bidirectional. Useful for real-time apps:
- Chat applications.
- Live dashboards.
- Real-time notifications.
- Multiplayer games.
- Voice agent control plane.

```python
from fastapi import WebSocket, WebSocketDisconnect

@app.websocket("/ws")
async def websocket_endpoint(websocket: WebSocket):
    await websocket.accept()
    try:
        while True:
            data = await websocket.receive_json()
            response = await process(data)
            await websocket.send_json(response)
    except WebSocketDisconnect:
        # client disconnected; clean up
        pass
```

Key methods:
- `await websocket.accept()` — required first thing.
- `await websocket.receive_text()`, `receive_bytes()`, `receive_json()` — read from client.
- `await websocket.send_text()`, `send_bytes()`, `send_json()` — send to client.
- `await websocket.close(code=1000)` — close gracefully.

### Connection manager pattern

For multi-client websockets:

```python
from typing import Set

class ConnectionManager:
    def __init__(self):
        self.active: Set[WebSocket] = set()

    async def connect(self, ws: WebSocket):
        await ws.accept()
        self.active.add(ws)

    def disconnect(self, ws: WebSocket):
        self.active.discard(ws)

    async def broadcast(self, message: dict):
        for ws in list(self.active):
            try:
                await ws.send_json(message)
            except Exception:
                self.disconnect(ws)

manager = ConnectionManager()

@app.websocket("/ws")
async def ws_endpoint(websocket: WebSocket):
    await manager.connect(websocket)
    try:
        while True:
            data = await websocket.receive_json()
            await manager.broadcast({"from": "anon", "payload": data})
    except WebSocketDisconnect:
        manager.disconnect(websocket)
```

This is the typical "chatroom" shape — one server, many clients, server broadcasts to all.

For **production multi-server** websocket setups (multiple FastAPI workers, all sharing connections), you need a pub/sub layer (Redis Pub/Sub, NATS, Kafka). The connection manager talks to Redis; Redis fans out to all servers. Out of scope for this file but worth knowing.

### Websocket dependencies

```python
async def get_user_from_ws(websocket: WebSocket) -> User:
    token = websocket.query_params.get("token")
    user = await verify_token(token)
    if user is None:
        await websocket.close(code=1008)    # 1008 = policy violation
        raise WebSocketDisconnect()
    return user

@app.websocket("/ws")
async def ws_endpoint(
    websocket: WebSocket,
    user: Annotated[User, Depends(get_user_from_ws)],
):
    await websocket.accept()
    ...
```

Dependencies work for websockets, similar to HTTP. Common pattern: pass the auth token as a query parameter (`?token=...`), since browsers can't set custom headers on websocket connections.

### Testing websockets

```python
def test_websocket():
    with TestClient(app) as client:
        with client.websocket_connect("/ws") as ws:
            ws.send_json({"hello": "world"})
            response = ws.receive_json()
            assert response["echo"] == "world"
```

`TestClient.websocket_connect()` returns a context manager that talks to your websocket endpoint synchronously.

---

## When to use SSE vs websockets

| Use case | SSE | Websockets |
|----------|-----|------------|
| Server pushes events; client mostly receives | ✓ | ✓ (overkill) |
| Bidirectional real-time | ✗ | ✓ |
| LLM token streaming | ✓ | ✓ (extra complexity) |
| Live notifications | ✓ | ✓ |
| Multiplayer game state | ✗ | ✓ |
| Voice agent control plane | ✗ | ✓ |
| Live dashboard updates | ✓ | ✓ |
| Browser support | All modern | All modern |
| Auto-reconnect | Built-in | Manual |
| Through HTTP/2 multiplexing | ✓ | ✓ (with HTTP/2 websockets) |
| Through proxies / CDNs | Usually OK | Sometimes flaky |

The rule of thumb: **SSE for one-way streaming, websockets for full-duplex.** SSE is simpler, has built-in reconnect, and goes through proxies cleanly. Websockets have more capability but more complexity.

For a typical LLM-backed app, SSE handles streaming responses; websockets are unnecessary unless you need realtime control (interruptions, two-way audio control, etc.).

---

## A worked example: LLM chat with SSE + cancellation

```python
import json
import asyncio
from fastapi import APIRouter, Depends, Request
from fastapi.responses import StreamingResponse
from anthropic import AsyncAnthropic

router = APIRouter()

@router.post("/chat")
async def chat(
    body: ChatRequest,
    request: Request,
    llm: Annotated[AsyncAnthropic, Depends(get_llm)],
    user: Annotated[User, Depends(get_current_user)],
):
    async def event_stream():
        # Initial event: the request was accepted
        yield f"data: {json.dumps({'type': 'start', 'request_id': request.state.request_id})}\n\n"

        try:
            async with asyncio.timeout(30.0):
                async with llm.messages.stream(
                    model="claude-haiku-4-5",
                    max_tokens=1024,
                    messages=[
                        {"role": "system", "content": SYSTEM_PROMPT},
                        {"role": "user", "content": body.message},
                    ],
                ) as stream:
                    async for event in stream:
                        if await request.is_disconnected():
                            return
                        if event.type == "content_block_delta":
                            payload = {"type": "token", "text": event.delta.text}
                            yield f"data: {json.dumps(payload)}\n\n"
                    final = await stream.get_final_message()
                    yield f"data: {json.dumps({'type': 'done', 'usage': final.usage.model_dump()})}\n\n"
        except TimeoutError:
            yield f"data: {json.dumps({'type': 'error', 'message': 'timeout'})}\n\n"
        except Exception as e:
            yield f"data: {json.dumps({'type': 'error', 'message': str(e)})}\n\n"

    return StreamingResponse(
        event_stream(),
        media_type="text/event-stream",
        headers={
            "Cache-Control": "no-cache",
            "X-Accel-Buffering": "no",
        },
    )
```

What this demonstrates:
- SSE event types: `start`, `token`, `done`, `error`.
- Cancellation: stop streaming if client disconnects.
- Timeout: 30 seconds for the entire stream.
- Final usage stats sent in `done` event.
- Error handling: errors become a final event, then stream closes.
- `X-Accel-Buffering` header for Nginx.

---

## Common pitfalls

### Forgetting `X-Accel-Buffering: no`

When deployed behind Nginx, the proxy buffers the entire response by default. Streaming feels broken from the client side. Set `X-Accel-Buffering: no` on the response.

### Streaming JSON instead of JSON Lines

```python
async def gen():
    yield '{"items": ['
    for item in items:
        yield json.dumps(item)
        yield ","
    yield "]}"
```

This is *malformed JSON* (trailing comma, no decoder support for partial parsing). Use JSON Lines or yield items separately. SSE wraps this naturally; manual JSON streaming is painful.

### Not handling client disconnect

LLM streaming endpoints that don't check `request.is_disconnected()` keep generating tokens (and burning money) after the user is gone. Always poll.

### Building large responses in memory before streaming

```python
@app.get("/big")
async def big():
    all_items = [item for item in db.fetch_all()]    # loads everything
    async def gen():
        for item in all_items:
            yield item
    return StreamingResponse(gen(), media_type="application/x-ndjson")
```

If you're going to load it all anyway, why stream? Either truly stream from the source (use cursor / pagination) or don't bother streaming.

### Using websockets when SSE would do

Websockets need bidirectional communication. If your client only receives, SSE is simpler — fewer edge cases, auto-reconnect, simpler proxy handling.

### Not closing websockets on errors

```python
@app.websocket("/ws")
async def ws(websocket):
    await websocket.accept()
    while True:
        data = await websocket.receive_json()
        # what if processing raises?
```

Handle exceptions and close gracefully:

```python
try:
    while True:
        data = await websocket.receive_json()
        ...
except Exception as e:
    logger.exception("ws error")
    await websocket.close(code=1011)    # 1011 = internal error
finally:
    cleanup_state()
```

### Not using JSON Lines content-type properly

If you stream JSON Lines, set `Content-Type: application/x-ndjson`. Clients (and CLIs like `jq`) detect this. Without it, naive consumers may try to parse the whole response as JSON.

---

## Interview-ready checklist

- [ ] You can write an SSE endpoint streaming events to a client.
- [ ] You set `X-Accel-Buffering: no` for Nginx-fronted streams.
- [ ] You poll `request.is_disconnected()` for long-running streams.
- [ ] You can stream LLM tokens to the client via SSE.
- [ ] You know **[v0.135+]** added direct `yield` for JSON Lines + binary streaming.
- [ ] You can write a websocket endpoint with proper accept/disconnect handling.
- [ ] You can use a connection-manager pattern for multi-client websockets.
- [ ] You know SSE for one-way, websockets for two-way (and the tradeoffs).
- [ ] You can test streaming endpoints (with `TestClient.stream` or `httpx.AsyncClient.stream`).

---

**Next up:** [`10-production.md`](10-production.md) — deployment, observability, and production hygiene.
