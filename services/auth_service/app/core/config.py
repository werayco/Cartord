from pydantic import PositiveInt
from pydantic_settings import BaseSettings


class Settings(BaseSettings):
    RATE_LIMIT_PER_MINUTE: PositiveInt = 15
    PASSWORD_RESET_EXPIRE_MINUTES: PositiveInt = 15

    OTEL_SERVICE_NAME: str = "auth_service"

    ALLOW_ORIGINS: str = "*"

    SENTRY_DSN: str = ""

    AUTH_DATABASE_URL: str

    REDIS_HOST: str

    REDIS_PORT: int

    JWT_PRIVATE_KEY: str

    MFA_ENCRYPTION_KEY: str = ""

    LLM_API_KEY_ENCRYPTION_KEY: str = ""

    ACCESS_TOKEN_EXPIRE_MINUTES: int

    REFRESH_TOKEN_EXPIRE_DAYS: int

    ADMIN_COUNT: int

    ADMIN_NAME: str

    ADMIN_PASSWORD: str

    ADMIN_EMAIL: str

    ADMIN_USERNAME: str

    OTEL_EXPORTER_OTLP_ENDPOINT: str

    CIRCUIT_BREAKER_TIMEOUT_DURATION: int = 30

    CIRCUIT_BREAKER_FAIL_MAX: int = 5

    PAYMENT_BASE_URL: str

    SERVICE_SHARED_KEY: str

    AI_AGENT_SECRET_HASH: str = ""

    GOOGLE_CLIENT_ID: str = ""

    GOOGLE_CLIENT_SECRET: str = ""

    GOOGLE_REDIRECT_URI: str = "http://localhost:9001/api/v1/auth/google/callback"

    FRONTEND_BASE_URL: str = "http://localhost:8081"

    PROFILE_PICTURE_S3_BUCKET: str = ""

    PROFILE_PICTURE_S3_REGION: str = "us-east-1"

    MINIO_ENDPOINT: str = ""

    MINIO_PRESIGN_ENDPOINT: str = ""

    MINIO_PUBLIC_ENDPOINT: str = ""

    MINIO_ACCESS_KEY: str = ""

    MINIO_SECRET_KEY: str = ""

    MINIO_BUCKET: str = "product-images"

    PROFILE_PICTURE_UPLOAD_TTL_SECONDS: int = 300

    PROFILE_PICTURE_MAX_SIZE_BYTES: int = 5242880

    class Config:
        env_file = ".env"


settings = Settings()
