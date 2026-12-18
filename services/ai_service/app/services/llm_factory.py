from langchain_core.language_models import BaseChatModel
from app.core.config import settings

_GROQ_MODELS = {
    "customer": "openai/gpt-oss-20b",
    "classifier": "openai/gpt-oss-20b",
    "slot": "openai/gpt-oss-20b",
    "title": "openai/gpt-oss-20b",
}

_GEMINI_MODELS = {
    "customer": "gemini-3.1-pro-preview",
    "classifier": "gemini-3.1-flash-lite",
    "slot": "gemini-3.1-flash-lite",
    "title": "gemini-3.1-flash-lite",
}

def get_model_name(role: str) -> tuple[str, str]:
    provider = settings.LLM_PROVIDER.lower()
    if provider == "gemini":
        return provider, _GEMINI_MODELS[role]
    if provider == "groq":
        return provider, _GROQ_MODELS[role]
    raise ValueError(f"Unknown LLM_PROVIDER: {provider!r}")

def get_chat_model(
    role: str,
    *,
    temperature: float = 0,
    streaming: bool = False,
    max_tokens: int | None = None,
    api_key: str | None = None,
) -> BaseChatModel:
    provider, model = get_model_name(role)
    if provider == "gemini":
        from langchain_google_genai import ChatGoogleGenerativeAI

        kwargs = {
            "model": model,
            "api_key": settings.GEMINI_API_KEY,
            "temperature": temperature,
        }
        if max_tokens is not None:
            kwargs["max_output_tokens"] = max_tokens
        return ChatGoogleGenerativeAI(**kwargs)
    if provider == "groq":
        from langchain_groq import ChatGroq

        kwargs = {
            "model": model,
            "api_key": api_key or settings.LLM_API_KEY,
            "temperature": temperature,
            "streaming": streaming,
            "reasoning_effort": "low",
        }
        if max_tokens is not None:
            kwargs["max_tokens"] = max_tokens
        return ChatGroq(**kwargs)
    raise ValueError(f"Unknown LLM_PROVIDER: {provider!r}")
