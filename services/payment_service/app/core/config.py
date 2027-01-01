from decimal import Decimal
from pydantic import Field
from pydantic import PositiveInt
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    RATE_LIMIT_PER_MINUTE: PositiveInt = 15

    REDIS_HOST: str = "localhost"
    REDIS_PORT: int = 6379
    EXCHANGE_RATE_API_KEY: str = ""
    EXCHANGE_RATE_MAX_AGE_HOURS: int = Field(default=24, ge=1, le=168)
    EXCHANGE_RATE_MAX_JUMP: Decimal = Field(default=Decimal("0.20"), gt=0, le=1)
    EXCHANGE_RATE_TIMEOUT_SECONDS: int = Field(default=10, ge=1, le=30)
    EXCHANGE_RATE_FETCH_ATTEMPTS: int = Field(default=3, ge=1, le=3)
    OTEL_SERVICE_NAME: str = "payment_service"

    SENTRY_DSN: str = ""

    ALLOW_ORIGINS: str = "*"

    PAYMENT_DATABASE_URL: str

    SERVICE_SHARED_KEY: str

    OTEL_EXPORTER_OTLP_ENDPOINT: str

    JWT_PRIVATE_KEY: str

    KAFKA_BOOTSTRAP_SERVERS: str

    AUTH_BASE_URL: str = "http://localhost:9001/api/v1"

    CIRCUIT_BREAKER_TIMEOUT_DURATION: int = 30

    CIRCUIT_BREAKER_FAIL_MAX: int = 5

    class Config:
        env_file = ".env"


settings = Settings()
