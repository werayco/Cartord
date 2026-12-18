import asyncio
from threading import Lock
from typing import Any

from app.core.config import settings

MODEL_ID = "meta-llama/Llama-Prompt-Guard-2-22M"

BENIGN_LABELS = {"BENIGN", "LABEL_0"}
INJECTION_LABELS = {"INJECTION", "JAILBREAK", "MALICIOUS", "LABEL_1"}

INJECTION_SCORE_THRESHOLD = 0.5

CHUNK_TOKENS = 500
CHUNK_OVERLAP = 50
BATCH_SIZE = 8

_classifier: Any | None = None
_classifier_lock = Lock()


def _get_classifier() -> Any:
    global _classifier

    with _classifier_lock:
        if _classifier is None:
            from transformers import pipeline

            _classifier = pipeline(
                "text-classification",
                model=MODEL_ID,
                device=-1,
            )

        return _classifier


def _split_into_chunks(classifier: Any, text: str) -> list[str]:
    tokenizer = classifier.tokenizer
    ids = tokenizer.encode(text, add_special_tokens=False)

    if len(ids) <= CHUNK_TOKENS:
        return [text]

    chunks: list[str] = []
    step = CHUNK_TOKENS - CHUNK_OVERLAP

    for start in range(0, len(ids), step):
        window = ids[start : start + CHUNK_TOKENS]
        chunks.append(tokenizer.decode(window))
        if start + CHUNK_TOKENS >= len(ids):
            break

    return chunks


def _is_injection(predictions: list[dict[str, Any]]) -> bool:
    for prediction in predictions:
        label = prediction["label"].upper()

        if label not in INJECTION_LABELS and label not in BENIGN_LABELS:
            raise RuntimeError(f"Unexpected prompt guard label: {label}")

        if (
            label in INJECTION_LABELS
            and float(prediction["score"]) >= INJECTION_SCORE_THRESHOLD
        ):
            return True

    return False


def _classify(text: str) -> bool:
    if not text or not text.strip():
        return False

    classifier = _get_classifier()
    chunks = _split_into_chunks(classifier, text)

    results = classifier(
        chunks,
        top_k=None,
        truncation=True,
        max_length=512,
        batch_size=BATCH_SIZE,
    )

    return any(_is_injection(chunk_predictions) for chunk_predictions in results)


async def detect_prompt_injection(text: str) -> bool:
    if not settings.PROMPT_INJECTION_GUARD_ENABLED:
        return False

    return await asyncio.to_thread(_classify, text)


async def warm_up_prompt_guard() -> None:
    """Load the model at startup so the first user message does not pay for it."""
    if not settings.PROMPT_INJECTION_GUARD_ENABLED:
        return

    await asyncio.to_thread(_get_classifier)