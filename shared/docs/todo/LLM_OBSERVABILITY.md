# LLM Observability

The AI service already has OpenTelemetry traces, Prometheus metrics, and FastAPI/SQLAlchemy/aiohttp instrumentation. The missing piece is instrumentation around the LLM calls themselves.

## Current LLM paths

- `app/nodes/customer_agent.py`: streaming customer responses
- `app/nodes/intent_classifier.py`: structured, non-streaming classification
- `app/nodes/rencie_flow.py`: slot extraction
- `app/services/title_generator.py`: title generation
- `app/services/llm_factory.py`: provider abstraction

Some nodes instantiate `ChatGroq` directly, so the preferred long-term approach is to route all model creation through the factory.

## Metrics to capture

For every LLM invocation, record:

- `llm_request_duration_seconds`: complete provider request duration
- `llm_ttft_seconds`: time until the first output token/chunk
- `llm_tpot_seconds`: average time per output token after the first token
- `llm_input_tokens_total`
- `llm_output_tokens_total`
- `llm_total_tokens_total`
- `llm_requests_total`
- `llm_errors_total`
- `llm_streamed_tokens_total`

Recommended metric dimensions:

```text
provider
model
operation        # customer, classifier, slot, title
streaming
status           # success/error
```

Do not use `conversation_id`, `user_id`, message IDs, prompt text, or response text as metric labels. They create high-cardinality metrics and may expose sensitive information.

## TTFT and TPOT

The main streaming path is the `graph.astream()` loop in `app/kafka/consumer.py`:

```python
request_started = time.perf_counter()
first_token_at = None
last_token_at = None

async for mode, data in graph.astream(...):
    if mode != "messages":
        continue

    message, metadata = data

    if isinstance(message, AIMessage) and message.content:
        now = time.perf_counter()

        if first_token_at is None:
            first_token_at = now
            ttft = now - request_started

        last_token_at = now
        full_reply += message.content
```

Definitions:

```text
TTFT = first_output_chunk_time - request_start_time

TPOT = (last_output_time - first_output_time)
       / (output_tokens - 1)
```

`message.content` may contain more than one token. For accurate TPOT, use provider usage or token metadata when available. Otherwise, count tokens after completion with the model tokenizer and mark the result as approximate.

Capture two latency values:

- `provider_ttft`: time until the first chunk arrives from the LLM provider
- `app_ttft`: time until the first token is published to Redis/websocket

This separates provider latency from internal LangGraph, Redis, serialization, and scheduling delays.

## Token usage

LangChain responses commonly expose usage through one of these fields:

```python
response.usage_metadata
response.response_metadata.get("token_usage")
response.response_metadata.get("usage")
```

Use a provider-neutral normalizer:

```python
def extract_usage(message) -> dict[str, int]:
    usage = getattr(message, "usage_metadata", None) or {}
    response_metadata = getattr(message, "response_metadata", None) or {}

    provider_usage = (
        response_metadata.get("token_usage")
        or response_metadata.get("usage")
        or {}
    )

    return {
        "input_tokens": (
            usage.get("input_tokens")
            or provider_usage.get("prompt_tokens")
            or provider_usage.get("input_tokens")
            or 0
        ),
        "output_tokens": (
            usage.get("output_tokens")
            or provider_usage.get("completion_tokens")
            or provider_usage.get("output_tokens")
            or 0
        ),
        "total_tokens": (
            usage.get("total_tokens")
            or provider_usage.get("total_tokens")
            or 0
        ),
    }
```

For streaming responses, usage may only be present on the final chunk. Accumulate usage metadata and emit metrics when graph execution completes. For non-streaming calls, record usage immediately after `ainvoke()` returns.

## Prometheus implementation

Add a module such as:

```text
app/services/llm_observability.py
```

It should own Prometheus counters and histograms, usage normalization, streaming timing state, and final metric emission.

Example definitions:

```python
from prometheus_client import Counter, Histogram

LLM_REQUESTS = Counter(
    "ai_llm_requests_total",
    "Total LLM requests",
    ["provider", "model", "operation", "streaming", "status"],
)

LLM_LATENCY = Histogram(
    "ai_llm_request_duration_seconds",
    "Total LLM request latency",
    ["provider", "model", "operation"],
)

LLM_TTFT = Histogram(
    "ai_llm_ttft_seconds",
    "Time to first output token",
    ["provider", "model", "operation"],
)

LLM_TPOT = Histogram(
    "ai_llm_tpot_seconds",
    "Average time per output token",
    ["provider", "model", "operation"],
)

LLM_TOKENS = Counter(
    "ai_llm_tokens_total",
    "LLM token usage",
    ["provider", "model", "operation", "direction"],
)
```

Because the service already uses `prometheus-fastapi-instrumentator`, these metrics should be exposed at:

```text
/api/v1/metrics
```

## OpenTelemetry spans

Add an `llm.generate` span around each logical model invocation:

```python
from opentelemetry import trace

tracer = trace.get_tracer("cartord.ai.llm")

with tracer.start_as_current_span("llm.generate") as span:
    span.set_attribute("llm.provider", provider)
    span.set_attribute("llm.model", model)
    span.set_attribute("llm.operation", operation)
    span.set_attribute("llm.streaming", streaming)

    result = await llm.ainvoke(messages, config)

    usage = extract_usage(result)
    span.set_attribute("llm.input_tokens", usage["input_tokens"])
    span.set_attribute("llm.output_tokens", usage["output_tokens"])
```

Do not attach raw prompts, user messages, generated responses, tool arguments, or account data to spans by default.

## Recommended integration

Wrap models created by `app/services/llm_factory.py`:

```python
def get_chat_model(...):
    model = ChatGroq(...)  # or ChatGoogleGenerativeAI(...)
    return ObservableChatModel(model, operation=role)
```

Then migrate the direct model declarations in:

- `customer_agent.py`
- `intent_classifier.py`
- `rencie_flow.py`
- `title_generator.py`

This keeps Groq and Gemini metrics consistent and avoids duplicated instrumentation.

## Suggested implementation order

1. Instrument streaming calls in `customer_agent.py` and the `graph.astream()` loop.
2. Capture TTFT when the first non-empty AI message chunk arrives.
3. Capture final token usage from the final AI message or provider metadata.
4. Add Prometheus histograms and counters.
5. Add an OpenTelemetry `llm.generate` span.
6. Apply the wrapper to classifier, slot extraction, and title generation calls.

## Dashboard panels

Recommended panels:

- p50/p95/p99 TTFT by model
- p50/p95/p99 total request latency
- TPOT by model
- input and output tokens by operation
- estimated cost by provider and model
- error rate by provider and model
- streamed output tokens per second
- application TTFT versus provider TTFT
- latency split: Kafka → graph → LLM → Redis → websocket

## Logging and privacy

The current streaming path logs complete stream data:

```python
logger.info(f"Received stream mode: {mode}, data: {data}")
```

Reduce this to debug-level logging or log only event type, chunk size, and timing. Full stream data can expose prompts, responses, tool arguments, credentials, and financial information.
