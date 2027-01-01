from pydantic import PositiveInt
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    RATE_LIMIT_PER_MINUTE: PositiveInt = 15

    OTEL_SERVICE_NAME: str = "ai_service"

    ALLOW_ORIGINS: str = "*"

    SENTRY_DSN: str = ""

    LLM_API_KEY: str = ""

    TEMPERATURE: float = 0.1

    PROMPT_INJECTION_GUARD_ENABLED: bool = False

    HF_TOKEN: str = ""

    REDIS_HOST: str

    REDIS_PORT: int

    KAFKA_BOOTSTRAP_SERVERS: str

    JWT_PRIVATE_KEY: str

    OTEL_EXPORTER_OTLP_ENDPOINT: str

    AI_DATABASE_URL: str

    LOCAL_EMBEDDING_MODEL: str = "Qwen/Qwen3-Embedding-0.6B"

    USE_LOCAL_EMBEDDING_MODEL: bool = True

    GEMINI_API_KEY: str = ""

    GEMINI_EMBEDDING_MODEL: str = "gemini-embedding-001"

    CHUNK_OVERLAP: int = 50

    CHUNK_SIZE: int = 500

    AUTH_BASE_URL: str = "http://auth_service:9001"

    AUTH_DELEGATION_SECRET: str

    USER_LLM_KEY_CACHE_SECONDS: int = 900

    ORDER_BASE_URL: str = "http://order_service:9004"

    SEARCH_BASE_URL: str = "http://search_service:9007"

    INVENTORY_BASE_URL: str = "http://inventory_service:9002"

    PAYMENT_BASE_URL: str

    CIRCUIT_BREAKER_TIMEOUT_DURATION: int = 30

    CIRCUIT_BREAKER_FAIL_MAX: int = 5

    LLM_PROVIDER: str = "groq"

    class Config:
        env_file = ".env"


settings = Settings()
