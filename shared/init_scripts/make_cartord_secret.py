#!/usr/bin/env python3
"""Generate the JSON for the AWS Secrets Manager secret `cartord/prod/app`.

Run it on your own machine with no arguments:

    python make_cartord_secret.py

What it does:
  1. Reads the .env file(s) listed in ENV_FILES below.
  2. Takes the values only you know (admin account, Groq and Gemini keys,
     email settings, app tuning values) from those files.
  3. Generates fresh random values for every cryptographic secret and for the
     Postgres password. These are NEVER copied from the .env files, so an old or
     leaked value in a .env cannot end up in the cluster.
  4. Writes one JSON file outside any git repository.

It never prints secret values, only key names.
"""
import base64
import hashlib
import json
import os
import secrets
import string
import sys
from pathlib import Path

# ----------------------------------------------------------------------------
# Settings. Edit these if your paths differ.
# ----------------------------------------------------------------------------
# Files are read in order. A later file overrides an earlier one. Missing files
# are skipped with a notice.
ENV_FILES = [
    Path(r"C:\Users\Ray\Documents\cartord\shared\compose_files\.env.k8s"),
]
OUT_FILE = Path("./cartord-secret.json")
OVERWRITE = False  # set to True to replace an existing OUT_FILE

# ----------------------------------------------------------------------------

ALNUM = string.ascii_letters + string.digits

# Keys copied from the .env files when present and non-empty. The value on the
# right is the default used when the key is missing or empty.
FROM_ENV_WITH_DEFAULT = {
    "ADMIN_USERNAME": "admin",
    "ADMIN_NAME": "admin",
    "ADMIN_EMAIL": "admin@example.com",
    "ADMIN_COUNT": "1",
    "ACCESS_TOKEN_EXPIRE_MINUTES": "30",
    "REFRESH_TOKEN_EXPIRE_DAYS": "7",
    "ALLOW_ORIGINS": "*",
    "CIRCUIT_BREAKER_TIMEOUT_DURATION": "30",
    "CIRCUIT_BREAKER_FAIL_MAX": "5",
    "LOW_STOCK_THRESHOLD": "10",
    "GEMINI_EMBEDDING_MODEL": "gemini-embedding-001",
    "LOCAL_EMBEDDING_MODEL": "Qwen/Qwen3-Embedding-0.6B",
    "TEMPERATURE": "0.1",
    "CHUNK_SIZE": "500",
    "CHUNK_OVERLAP": "50",
    "EMAIL_PROVIDER": "resend",
    "EMAIL_FROM": "noreply@example.com",
    "SMTP_HOST": "",
    "SMTP_PORT": "587",
    "SMTP_USERNAME": "",
    "SMTP_USE_TLS": "true",
    "MAILPIT_HOST": "mailpit",
    "MAILPIT_PORT": "1025",
}

# Sensitive values you supply. Copied from the .env files when present, unless
# the value looks like a placeholder. Empty when missing (except ADMIN_PASSWORD,
# which is generated when missing).
SENSITIVE_FROM_ENV = [
    "ADMIN_PASSWORD",
    "LLM_API_KEY",
    "GEMINI_API_KEY",
    "RESEND_API_KEY",
    "SMTP_PASSWORD",
]

PLACEHOLDER_MARKERS = ("changeme", "change_me", "replace_me", "your_", "your-", "xxxx", "todo")

# Keys every service needs from the secret (checked at the end).
REQUIRED = {
    "ACCESS_TOKEN_EXPIRE_MINUTES", "ADMIN_COUNT", "ADMIN_EMAIL", "ADMIN_NAME",
    "ADMIN_PASSWORD", "ADMIN_USERNAME", "AI_DATABASE_URL", "AUTH_DATABASE_URL",
    "AUTH_DELEGATION_SECRET", "AI_AGENT_SECRET_HASH", "MFA_ENCRYPTION_KEY",
    "ELASTICSEARCH_HOST", "ELASTICSEARCH_PORT", "ELASTICSEARCH_PASSWORD",
    "INVENTORY_DATABASE_URL", "JWT_PRIVATE_KEY", "KAFKA_BOOTSTRAP_SERVERS",
    "KAFKA_CLIENT_ID", "ORDER_DATABASE_URL", "PAYMENT_DATABASE_URL",
    "REDIS_HOST", "REDIS_PORT", "REFRESH_TOKEN_EXPIRE_DAYS", "SERVICE_SHARED_KEY",
    "POSTGRES_USER", "POSTGRES_PASSWORD",
    "GLITCHTIP_AI_DSN", "GLITCHTIP_AUTH_DSN", "GLITCHTIP_INVENTORY_DSN",
    "GLITCHTIP_NOTIFICATION_DSN", "GLITCHTIP_ORDER_DSN", "GLITCHTIP_PAYMENT_DSN",
    "GLITCHTIP_SEARCH_DSN",
}


def rand_alnum(n: int = 32) -> str:
    # Letters and digits only, so the value is safe inside a database URL.
    return "".join(secrets.choice(ALNUM) for _ in range(n))


def parse_env_file(path: Path) -> dict:
    """Minimal .env parser: KEY=VALUE, optional 'export ', quotes, # comments."""
    values = {}
    for raw in path.read_text(encoding="utf-8-sig").splitlines():
        line = raw.strip()
        if not line or line.startswith("#"):
            continue
        if line.startswith("export "):
            line = line[len("export "):].lstrip()
        if "=" not in line:
            continue
        key, _, val = line.partition("=")
        key, val = key.strip(), val.strip()
        if not key:
            continue
        if val[:1] in ("'", '"'):
            quote = val[0]
            end = val.find(quote, 1)
            val = val[1:end] if end != -1 else val[1:]
        else:
            cut = val.find(" #")
            if cut != -1:
                val = val[:cut].rstrip()
        values[key] = val
    return values


def load_env_files() -> dict:
    merged = {}
    found_any = False
    for path in ENV_FILES:
        if path.is_file():
            found_any = True
            data = parse_env_file(path)
            merged.update(data)
            print(f"Loaded {len(data)} keys from {path}")
        else:
            print(f"Not found, skipped: {path}")
    if not found_any:
        print("\nNo .env file was found. Edit ENV_FILES at the top of this script.")
        sys.exit(1)
    return merged


def looks_like_placeholder(value: str) -> bool:
    low = value.lower()
    return any(marker in low for marker in PLACEHOLDER_MARKERS)


def inside_git_repo(path: Path) -> bool:
    return any((p / ".git").exists() for p in [path.parent, *path.parent.parents])


def main() -> int:
    out = OUT_FILE.expanduser().resolve()

    env = load_env_files()

    # Plain values with defaults.
    cfg = {}
    from_env = []
    for key, default in FROM_ENV_WITH_DEFAULT.items():
        val = env.get(key, "").strip()
        if val:
            cfg[key] = val
            from_env.append(key)
        else:
            cfg[key] = default

    # Sensitive values you supply.
    sens = {}
    ignored_placeholders = []
    for key in SENSITIVE_FROM_ENV:
        val = env.get(key, "").strip()
        if val and looks_like_placeholder(val):
            ignored_placeholders.append(key)
            val = ""
        sens[key] = val
        if val:
            from_env.append(key)

    generated_admin_password = not sens["ADMIN_PASSWORD"]
    if generated_admin_password:
        sens["ADMIN_PASSWORD"] = rand_alnum(20)

    pg_password = rand_alnum(32)
    pg_user = "rayco"  # fixed: the postgres init SQL runs ALTER ROLE rayco

    def db_url(db: str) -> str:
        return f"postgresql+asyncpg://{pg_user}:{pg_password}@cartord-postgres:5432/{db}"

    delegation_secret = secrets.token_urlsafe(48)
    use_local_embeddings = env.get("USE_LOCAL_EMBEDDING_MODEL", "").strip() or (
        "False" if sens["GEMINI_API_KEY"] else "True"
    )

    doc = {
        # Postgres (always generated fresh)
        "POSTGRES_USER": pg_user,
        "POSTGRES_PASSWORD": pg_password,
        "AUTH_DATABASE_URL": db_url("auth_db"),
        "INVENTORY_DATABASE_URL": db_url("inventory_db"),
        "ORDER_DATABASE_URL": db_url("order_db"),
        "PAYMENT_DATABASE_URL": db_url("payment_db"),
        "AI_DATABASE_URL": db_url("ai_db"),
        # In-cluster dependencies (release name must be `cartord`)
        "REDIS_HOST": "cartord-redis-master",
        "REDIS_PORT": "6379",
        "KAFKA_BOOTSTRAP_SERVERS": "cartord-kafka:9092",
        "KAFKA_CLIENT_ID": "cartord",
        "ELASTICSEARCH_HOST": "elasticsearch-master",
        "ELASTICSEARCH_PORT": "9200",
        "ELASTICSEARCH_PASSWORD": rand_alnum(24),
        # Auth and signing (always generated fresh)
        "JWT_PRIVATE_KEY": secrets.token_urlsafe(64),
        "SERVICE_SHARED_KEY": secrets.token_urlsafe(48),
        "MFA_ENCRYPTION_KEY": base64.urlsafe_b64encode(os.urandom(32)).decode(),
        "AUTH_DELEGATION_SECRET": delegation_secret,
        "AI_AGENT_SECRET_HASH": hashlib.sha256(delegation_secret.encode()).hexdigest(),
        # Admin account
        "ADMIN_COUNT": cfg["ADMIN_COUNT"],
        "ADMIN_USERNAME": cfg["ADMIN_USERNAME"],
        "ADMIN_NAME": cfg["ADMIN_NAME"],
        "ADMIN_EMAIL": cfg["ADMIN_EMAIL"],
        "ADMIN_PASSWORD": sens["ADMIN_PASSWORD"],
        "ACCESS_TOKEN_EXPIRE_MINUTES": cfg["ACCESS_TOKEN_EXPIRE_MINUTES"],
        "REFRESH_TOKEN_EXPIRE_DAYS": cfg["REFRESH_TOKEN_EXPIRE_DAYS"],
        # App config
        "ALLOW_ORIGINS": cfg["ALLOW_ORIGINS"],
        "CIRCUIT_BREAKER_TIMEOUT_DURATION": cfg["CIRCUIT_BREAKER_TIMEOUT_DURATION"],
        "CIRCUIT_BREAKER_FAIL_MAX": cfg["CIRCUIT_BREAKER_FAIL_MAX"],
        "LOW_STOCK_THRESHOLD": cfg["LOW_STOCK_THRESHOLD"],
        # AI service
        "LLM_API_KEY": sens["LLM_API_KEY"],
        "GEMINI_API_KEY": sens["GEMINI_API_KEY"],
        "GEMINI_EMBEDDING_MODEL": cfg["GEMINI_EMBEDDING_MODEL"],
        "LOCAL_EMBEDDING_MODEL": cfg["LOCAL_EMBEDDING_MODEL"],
        "USE_LOCAL_EMBEDDING_MODEL": use_local_embeddings,
        "TEMPERATURE": cfg["TEMPERATURE"],
        "CHUNK_SIZE": cfg["CHUNK_SIZE"],
        "CHUNK_OVERLAP": cfg["CHUNK_OVERLAP"],
        # Notification
        "EMAIL_PROVIDER": cfg["EMAIL_PROVIDER"].lower(),
        "EMAIL_FROM": cfg["EMAIL_FROM"],
        "RESEND_API_KEY": sens["RESEND_API_KEY"],
        "SMTP_HOST": cfg["SMTP_HOST"],
        "SMTP_PORT": cfg["SMTP_PORT"],
        "SMTP_USERNAME": cfg["SMTP_USERNAME"],
        "SMTP_PASSWORD": sens["SMTP_PASSWORD"],
        "SMTP_USE_TLS": cfg["SMTP_USE_TLS"],
        "MAILPIT_HOST": cfg["MAILPIT_HOST"],
        "MAILPIT_PORT": cfg["MAILPIT_PORT"],
        # Error tracking: charts read these keys even with GlitchTip disabled.
        # An empty value is fine, the services skip Sentry when it has no "@".
        "GLITCHTIP_AI_DSN": "",
        "GLITCHTIP_AUTH_DSN": "",
        "GLITCHTIP_INVENTORY_DSN": "",
        "GLITCHTIP_NOTIFICATION_DSN": "",
        "GLITCHTIP_ORDER_DSN": "",
        "GLITCHTIP_PAYMENT_DSN": "",
        "GLITCHTIP_SEARCH_DSN": "",
    }

    missing = REQUIRED - doc.keys()
    if missing:
        print(f"Internal check failed, missing keys: {sorted(missing)}")
        return 1

    out.parent.mkdir(parents=True, exist_ok=True)
    flags = os.O_WRONLY | os.O_CREAT | (os.O_TRUNC if OVERWRITE else os.O_EXCL)
    fd = os.open(out, flags, 0o600)
    with os.fdopen(fd, "w", encoding="utf-8") as fh:
        json.dump(doc, fh, indent=2)
        fh.write("\n")

    print(f"\nWrote {len(doc)} keys to {out}")
    print("Taken from your .env (names only): " + ", ".join(sorted(from_env)))
    if ignored_placeholders:
        print("Ignored placeholder-looking values for: " + ", ".join(ignored_placeholders))
    if generated_admin_password:
        print("No ADMIN_PASSWORD in the .env, so one was generated. Read it from the file once.")
    empty_important = [k for k in ("LLM_API_KEY", "GEMINI_API_KEY") if not doc[k]]
    if empty_important:
        print("Empty in the output (the AI service needs them): " + ", ".join(empty_important))
    print("\nNext:")
    print(f"  aws secretsmanager create-secret --name cartord/prod/app --region us-east-1 --secret-string file://{out}")
    print("Then delete the file, and never commit it.")
    return 0


if __name__ == "__main__":
    sys.exit(main())