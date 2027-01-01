from pydantic import PositiveInt
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    RATE_LIMIT_PER_MINUTE: PositiveInt = 15

    OTEL_SERVICE_NAME: str = "search_service"

    SENTRY_DSN: str = ""

    ALLOW_ORIGINS: str = "*"

    REDIS_HOST: str = "redis"
    REDIS_PORT: int = 6379

    ELASTICSEARCH_HOST: str

    ELASTICSEARCH_PORT: int

    ELASTICSEARCH_SCHEME: str = "http"

    ELASTICSEARCH_USER: str = ""

    ELASTICSEARCH_PASSWORD: str = ""

    ELASTICSEARCH_VERIFY_CERTS: bool = True

    JWT_PRIVATE_KEY: str

    KAFKA_CLIENT_ID: str

    KAFKA_BOOTSTRAP_SERVERS: str

    AUTH_BASE_URL: str = "http://auth_service:9001"

    OTEL_EXPORTER_OTLP_ENDPOINT: str

    class Config:
        env_file = ".env"


settings = Settings()
