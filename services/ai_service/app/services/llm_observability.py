from __future__ import annotations

import time
from collections.abc import Sequence
from typing import Any

from opentelemetry import trace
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
    "Time to first output chunk",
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

tracer = trace.get_tracer("cartord.ai.llm")


def model_info(llm: Any) -> tuple[str, str]:
    provider = type(llm).__module__.split(".")[1] if "." in type(llm).__module__ else "unknown"
    model = getattr(llm, "model_name", None) or getattr(llm, "model", None) or "unknown"
    return str(provider), str(model)


def extract_usage(result: Any) -> dict[str, int]:
    usage = getattr(result, "usage_metadata", None) or {}
    metadata = getattr(result, "response_metadata", None) or {}
    provider_usage = metadata.get("token_usage") or metadata.get("usage") or {}

    input_tokens = usage.get("input_tokens") or provider_usage.get("prompt_tokens") or provider_usage.get("input_tokens") or 0
    output_tokens = usage.get("output_tokens") or provider_usage.get("completion_tokens") or provider_usage.get("output_tokens") or 0
    total_tokens = usage.get("total_tokens") or provider_usage.get("total_tokens") or input_tokens + output_tokens
    return {"input_tokens": int(input_tokens), "output_tokens": int(output_tokens), "total_tokens": int(total_tokens)}


def record_usage(provider: str, model: str, operation: str, result: Any) -> dict[str, int]:
    usage = extract_usage(result)
    for direction in ("input", "output", "total"):
        LLM_TOKENS.labels(provider, model, operation, direction).inc(usage[f"{direction}_tokens"])
    return usage


async def ainvoke_with_metrics(llm: Any, messages: Sequence[Any], operation: str, config: Any = None) -> Any:
    provider, model = model_info(llm)
    started = time.perf_counter()
    span = tracer.start_span("llm.generate")
    span.set_attributes({"llm.provider": provider, "llm.model": model, "llm.operation": operation, "llm.streaming": False})
    try:
        result = await (llm.ainvoke(messages) if config is None else llm.ainvoke(messages, config))
        usage = record_usage(provider, model, operation, result)
        span.set_attributes({"llm.input_tokens": usage["input_tokens"], "llm.output_tokens": usage["output_tokens"]})
        LLM_REQUESTS.labels(provider, model, operation, "false", "success").inc()
        return result
    except Exception as exc:
        LLM_REQUESTS.labels(provider, model, operation, "false", "error").inc()
        span.record_exception(exc)
        raise
    finally:
        LLM_LATENCY.labels(provider, model, operation).observe(time.perf_counter() - started)
        span.end()


class StreamMetrics:
    def __init__(self, provider: str, model: str, operation: str):
        self.provider = provider
        self.model = model
        self.operation = operation
        self.started = time.perf_counter()
        self.first_chunk_at: float | None = None
        self.last_chunk_at: float | None = None

    def observe_chunk(self) -> None:
        now = time.perf_counter()
        if self.first_chunk_at is None:
            self.first_chunk_at = now
            LLM_TTFT.labels(self.provider, self.model, self.operation).observe(now - self.started)
        self.last_chunk_at = now

    def finish(self, output_tokens: int = 0, status: str = "success") -> None:
        elapsed = time.perf_counter() - self.started
        LLM_LATENCY.labels(self.provider, self.model, self.operation).observe(elapsed)
        LLM_REQUESTS.labels(self.provider, self.model, self.operation, "true", status).inc()
        if self.first_chunk_at and self.last_chunk_at and output_tokens > 1:
            LLM_TPOT.labels(self.provider, self.model, self.operation).observe(
                (self.last_chunk_at - self.first_chunk_at) / (output_tokens - 1)
            )
