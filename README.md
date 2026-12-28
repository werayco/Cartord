<div align="center">
 <picture>
   <source media="(prefers-color-scheme: dark)" srcset="services/frontend-service/public/cartord-logo-dark.svg">
   <img src="services/frontend-service/public/cartord-logo-light.svg" alt="Cartord Logo" width="300">
 </picture>

 <sub>The Cartord logo was designed by <a href="https://www.linkedin.com/in/ayodeji-ray-a27547220">me</a> using Adobe Illustrator. Click <a href="shared/images/cartord-logo.ai">here</a> to view the editable file.</sub>

 <br/>

![Python](https://img.shields.io/badge/Python-3776AB?style=flat-square&logo=python&logoColor=white)
![FastAPI](https://img.shields.io/badge/FastAPI-009688?style=flat-square&logo=fastapi&logoColor=white)
![PostgreSQL](https://img.shields.io/badge/PostgreSQL-4169E1?style=flat-square&logo=postgresql&logoColor=white)
![Redis](https://img.shields.io/badge/Redis-DC382D?style=flat-square&logo=redis&logoColor=white)
![Elasticsearch](https://img.shields.io/badge/Elasticsearch-005571?style=flat-square&logo=elasticsearch&logoColor=white)
![Docker](https://img.shields.io/badge/Docker-2496ED?style=flat-square&logo=docker&logoColor=white)
<br/>

![Kubernetes](https://img.shields.io/badge/Kubernetes-326CE5?style=flat-square&logo=kubernetes&logoColor=white)
![JWT](https://img.shields.io/badge/JWT-000000?style=flat-square&logo=jsonwebtokens&logoColor=white)
![GitHub Actions](https://img.shields.io/badge/GitHub_Actions-2088FF?style=flat-square&logo=githubactions&logoColor=white)
![Prometheus](https://img.shields.io/badge/Prometheus-E6522C?style=flat-square&logo=prometheus&logoColor=white)
![Grafana](https://img.shields.io/badge/Grafana-F46800?style=flat-square&logo=grafana&logoColor=white)
![OpenTelemetry](https://img.shields.io/badge/OpenTelemetry-000000?style=flat-square&logo=opentelemetry&logoColor=white)
<br/>

![Kafka](https://img.shields.io/badge/Kafka-231F20?style=flat-square&logo=apachekafka&logoColor=white)
![Jaeger](https://img.shields.io/badge/Jaeger-66CFE3?style=flat-square&logo=jaeger&logoColor=white)
![Debezium](https://img.shields.io/badge/Debezium-EE3A43?style=flat-square&logoColor=white)
![GlitchTip](https://img.shields.io/badge/GlitchTip-8B5CF6?style=flat-square&logoColor=white)
![Saga Pattern](https://img.shields.io/badge/Saga_Pattern-6E56CF?style=flat-square&logoColor=white)
![Circuit Breaker](https://img.shields.io/badge/Circuit_Breaker-D97706?style=flat-square&logoColor=white)
<br/>

![Microservices](https://img.shields.io/badge/Microservices-0EA5E9?style=flat-square&logoColor=white)
![Makefile](https://img.shields.io/badge/Makefile-427819?style=flat-square&logoColor=white)

</div>
<br/>

# Cartord: Event-Driven Ordering Platform

An event-driven e-commerce ordering platform demonstrating resilient microservices, an AI shopping assistant, OTP-verified wallet transfers, and full observability on Docker Compose or Kubernetes.

## Microservices

| Service                  | Port   | Responsibility |
| ------------------------ | ------ | -------------- |
| **AI Service**           | `9000` | Conversational shopping assistant: RAG over product docs, tool-calling agent, WebSocket chat, embeddings (`pgvector`) |
| **Auth Service**         | `9001` | Auth and JWTs for buyers, sellers, and admins; optional TOTP MFA; Google OAuth |
| **Inventory Service**    | `9002` | Product catalog, stock source of truth (Postgres), product image metadata |
| **Notification Service** | `9003` | Event-driven email delivery (Resend, SMTP, or Mailpit for local dev) |
| **Order Service**        | `9004` | Order lifecycle, stock reservation orchestration, idempotent placement |
| **Payment Service**      | `9005` | Buyer/seller wallets, order payments, OTP-verified wallet-to-wallet transfers |
| **Search Service**       | `9007` | Read-optimized product search (Elasticsearch) |
| **Frontend Service**     | `8081` | React + Vite + TypeScript + Tailwind CSS web UI for buyers, sellers, and AI chat |

## Architecture & Stack

- **Communication:** Sync HTTP (protected by circuit breakers and Tenacity retries) for immediate operations like stock reservation; async **Kafka** topics (`order`, `inventory`, `payment`, `auth`, `chat`, plus `.dlq` per domain) for domain events.
- **Outbox + CDC:** Services write DB changes and outbox rows atomically; **Debezium** tails Postgres WAL and publishes events to Kafka.
- **Resilience:** Idempotency keys, circuit breakers (Order -> Inventory), exponential backoff retries, and Dead Letter Queues.
- **Storage:** **PostgreSQL** (`pgvector`) per service, **Redis** (idempotency, caching, short-lived state), **Elasticsearch** (search index), and **MinIO** (S3-compatible product images).
- **Observability:** **OpenTelemetry** -> **Jaeger** traces, **Prometheus + Grafana** metrics, **GlitchTip** error tracking.
- **Deployment:** Docker Compose (local dev) and Kubernetes Helm charts (`k8s/`).

---

# System Design

Excalidraw overview: [view diagram](https://excalidraw.com/#json=VO1WdblZfp9knItQtbI-Q,IRz6M5c0A1t55nCuJuPqeA).

## Ordering Request Cycle

```mermaid
flowchart LR
    Buyer([Buyer])
    OrderSvc[Order Service]
    InvSvc[Inventory Service]
    OrderDLQ[(Order DLQ)]
    CDC1{{CDC}}
    OrderTopic[[Order Topic]]
    PaySvc[Payment Service]
    PayDLQ[(Payment DLQ Topic)]
    CDC2{{CDC}}
    PayTopic[[Payment Topic]]
    NotifSvc[Notification Service]
    NotifDLQ[(Notification DLQ Topic)]

    Buyer -->|"(1) Place Order<br/>idempotency-key"| OrderSvc
    OrderSvc -->|response| Buyer

    OrderSvc -.->|"(2) reserve_item"| InvSvc
    OrderSvc -.-> InvSvc
    OrderSvc -.-> OrderDLQ

    OrderSvc -.->|"(3) order.created"| CDC1
    CDC1 -.->|"(4) order.created"| OrderTopic
    OrderTopic -->|"(5) order.created"| PaySvc
    PaySvc --> PayDLQ

    PaySvc -->|"(6) payment.succeeded / payment.failed"| CDC2
    CDC2 -.->|"(7) payment.succeeded / payment.failed"| PayTopic

    OrderSvc -.->|"(9) consumes payment.succeeded / payment.failed"| PayTopic
    NotifSvc -.->|"(8) consumes payment.succeeded / payment.failed"| PayTopic
    NotifSvc -.-> NotifDLQ

    classDef service fill:#3a3a3a,stroke:#888,color:#fff;
    classDef topic fill:#0f3d24,stroke:#2e8b57,color:#fff;
    classDef dlq fill:#0f3a3f,stroke:#2aa4a4,color:#fff;
    classDef cdc fill:#6b2b2b,stroke:#c05050,color:#fff;
    class OrderSvc,InvSvc,PaySvc,NotifSvc service;
    class OrderTopic,PayTopic topic;
    class OrderDLQ,PayDLQ,NotifDLQ dlq;
    class CDC1,CDC2 cdc;
```

## Inventory Request Cycle

```mermaid
flowchart LR
    Admin([Admin / Seller])
    InvSvc[Inventory Service]
    CDC{{CDC}}
    InvTopic[[Inventory Topic]]
    SearchSvc["Search Service<br/>(Elastic Search)"]
    InvDLQ[(Inventory DLQ Topic)]

    Admin -->|"request"| InvSvc
    InvSvc -->|"(1) inventory data / response"| Admin

    InvSvc -.->|"(3) inventory events"| CDC
    CDC -.->|"(4) inventory events"| InvTopic
    InvTopic -->|"(5) inventory events"| SearchSvc
    SearchSvc --> InvDLQ

    classDef service fill:#3a3a3a,stroke:#888,color:#fff;
    classDef topic fill:#0f3d24,stroke:#2e8b57,color:#fff;
    classDef dlq fill:#0f3a3f,stroke:#2aa4a4,color:#fff;
    classDef cdc fill:#6b2b2b,stroke:#c05050,color:#fff;
    class InvSvc,SearchSvc service;
    class InvTopic topic;
    class InvDLQ dlq;
    class CDC cdc;
```

## Authentication Request Cycle

```mermaid
flowchart LR
    User([Buyer / Seller])
    AuthSvc[Auth Service]
    CDC{{CDC}}
    AuthTopic[[Auth Topic]]
    PaySvc[Payment Service]
    AuthDLQ[(Auth DLQ Topic)]

    User -->|"request"| AuthSvc
    AuthSvc -->|"(1) response"| User

    AuthSvc -.->|"(3) auth events"| CDC
    CDC -.->|"(4) user.registered"| AuthTopic
    AuthTopic -->|"(5) user.registered"| PaySvc
    PaySvc --> AuthDLQ

    classDef service fill:#3a3a3a,stroke:#888,color:#fff;
    classDef topic fill:#0f3d24,stroke:#2e8b57,color:#fff;
    classDef dlq fill:#0f3a3f,stroke:#2aa4a4,color:#fff;
    classDef cdc fill:#6b2b2b,stroke:#c05050,color:#fff;
    class AuthSvc,PaySvc service;
    class AuthTopic topic;
    class AuthDLQ dlq;
    class CDC cdc;
```

## AI Chat Request Cycle

```mermaid
flowchart LR
    Buyer([Buyer])
    AISvc[AI Service]
    CDC{{CDC}}
    ChatTopic[[Chat Topic]]
    AIConsumer[AI Consumer]
    ChatDLQ[(Chat DLQ Topic)]

    Buyer -->|"{#quot;content#quot;: #quot;how are you?#quot;}"| AISvc
    AISvc -->|"(1) stream responses"| Buyer

    AISvc -.->|"(3) message.created"| CDC
    CDC -.->|"(4) message.created"| ChatTopic
    ChatTopic -->|"(5)"| AIConsumer
    AIConsumer --> ChatDLQ
    AIConsumer -->|"response"| AISvc

    classDef service fill:#3a3a3a,stroke:#888,color:#fff;
    classDef topic fill:#0f3d24,stroke:#2e8b57,color:#fff;
    classDef dlq fill:#0f3a3f,stroke:#2aa4a4,color:#fff;
    classDef cdc fill:#6b2b2b,stroke:#c05050,color:#fff;
    class AISvc,AIConsumer service;
    class ChatTopic topic;
    class ChatDLQ dlq;
    class CDC cdc;
```

## Wallet Transfers (Manual & AI-Assisted)

Buyer-to-buyer wallet transfers support two entry points, both secured with 6-digit email OTPs, idempotency keys, SHA-256 OTP hashing (10-minute expiry), self-transfer checks, and row-locked atomic settlement via the outbox/CDC pipeline.

- **Manual flow:**
  1. Look up recipient on Auth Service (`GET /api/v1/auth/buyer/recipient?query=<username_or_email>` or `GET /api/v1/auth/buyer/search?name=<query>&limit=5`, both Redis-cached).
  2. Start transfer: `POST /api/v1/wallets/transfers` (`recipient_id`, `amount`, `idempotency_key`).
  3. Confirm OTP: `POST /api/v1/wallets/transfers/{transfer_id}/verify-otp`.
  4. Check status: `GET /api/v1/wallets/transfers/{transfer_id}`.
- **AI-assisted flow** (`services/ai_service/app/nodes/rencie_flow.py` over `/api/v1/ws/chat`):
  1. Extracts recipient/amount slots (up to 3 lookup attempts) and validates via `GET /api/v1/auth/buyer/recipient`.
  2. Emits `transfer.initiate.requested` and `transfer.otp.requested` outbox events.
  3. Pauses via LangGraph `interrupt` with a summary card (supports OTP input, `resend`, or `cancel`; up to 3 invalid attempts).
  4. Emits `transfer.confirm.requested` so Payment Service settles atomically and emits `transfer.completed` or `transfer.failed`.

```mermaid
flowchart LR
    Buyer([Buyer])
    AuthSvc[Auth Service]
    AISvc[AI Service]
    PaySvc[Payment Service]
    NotifSvc[Notification Service]
    CDC{{CDC}}
    Kafka[[Kafka Topics]]

    Buyer -->|"(1) Lookup recipient<br/>/buyer/recipient"| AuthSvc
    Buyer -.->|"AI chat flow<br/>/ws/chat"| AISvc
    Buyer -->|"Manual API flow<br/>/wallets/transfers"| PaySvc

    AISvc -.->|"(2) transfer.initiate / otp / confirm"| CDC
    CDC -.-> Kafka
    Kafka -->|"(3) process transfer & OTP"| PaySvc
    Kafka -->|"(3) send OTP / result email"| NotifSvc
    PaySvc -.->|"(4) transfer.completed / failed"| CDC

    classDef service fill:#3a3a3a,stroke:#888,color:#fff;
    classDef topic fill:#0f3d24,stroke:#2e8b57,color:#fff;
    classDef cdc fill:#6b2b2b,stroke:#c05050,color:#fff;
    class AuthSvc,AISvc,PaySvc,NotifSvc service;
    class Kafka topic;
    class CDC cdc;
```

---

# Running with Docker Compose

**Prerequisites:** Docker + Docker Compose, `make`, Python 3.10+ (for host init scripts).

1. **Create the network:**
   ```bash
   docker network create mynet
   ```
2. **Configure env vars:**
   ```bash
   cp shared/compose_files/.env.example shared/compose_files/.env
   ```
   - Generate and set `JWT_PRIVATE_KEY` (HS256 shared secret) using `make gen-secret`.
   - For AI prompt-injection screening (off by default), set `PROMPT_INJECTION_GUARD_ENABLED=true` and `HF_TOKEN` (requires access to gated model `meta-llama/Llama-Prompt-Guard-2-22M`).
   - Change default MinIO credentials (`MINIO_ROOT_USER`, `MINIO_ROOT_PASSWORD`, `MINIO_ACCESS_KEY`, `MINIO_SECRET_KEY`) outside local dev, and include the frontend origin in `MINIO_CORS_ORIGINS`.
3. **Start the stack:**
   ```bash
   make run
   ```
   Starts infrastructure (`docker-compose.yml`), application services, frontend, and MinIO (`9100` API / `9101` console, volume `minio_data`).
4. **Initialize connectors, seed data, and topics:**
   ```bash
   make init
   ```
5. **Verify:**
   - Health check: `curl http://localhost:9001/api/v1/health`
   - Swagger UI: `http://localhost:<port>/docs`

| UI        | URL                      |
| --------- | ------------------------ |
| Frontend  | `http://localhost:8081`  |
| Kafka UI  | `http://localhost:8090`  |
| Grafana   | `http://localhost:3000`  |
| Jaeger    | `http://localhost:16686` |
| GlitchTip | `http://localhost:8080`  |
| Mailpit   | `http://localhost:8025`  |

### AI Service Evaluations

With the stack running, run opt-in intent and embedding evaluations:

```bash
docker compose -f shared/compose_files/services.docker-compose.yml exec ai_service \
  python -m app.evals.evaluate_intents
docker compose -f shared/compose_files/services.docker-compose.yml exec ai_service \
  python -m app.evals.evaluate_embeddings
```

Cases live in `services/ai_service/app/evals/`. These evaluate intent/slot accuracy and vector ranking (not end-to-end hybrid search) and may call configured model providers.

### Authenticator-App MFA

Buyers and sellers can enable optional TOTP MFA. Set `MFA_ENCRYPTION_KEY` (in Auth Service env or `cartord-secrets` on K8s) using:

```bash
python -c "from cryptography.fernet import Fernet; print(Fernet.generate_key().decode())"
```

Run `alembic upgrade head` in `services/auth_service` (tables are also created on startup). Back up this key; losing it makes enrolled secrets unreadable.

Under `/api/v1/auth/{buyer|seller}`:
1. `POST /mfa/enrollment` with `{"password":"..."}` (returns `otpauth_uri` and `secret`; expires in 10 minutes).
2. `POST /mfa/enrollment/verify` with `{"code":"123456"}` to activate MFA.
3. Log in via `/login`; when MFA is enabled, submit the returned `challenge_token` and 6-digit code to `/login/mfa`.

Rate limits: 5 attempts per enrollment, 5 attempts per account per 5 minutes on login, and no TOTP replay. Use HTTPS in production.

---

# Running on Kubernetes

## 1. Create secrets and install the umbrella chart

Create/update `cartord-secrets` from `shared/compose_files/.env.k8s` and install or upgrade via Helm:

```bash
make k8s-secret
make k8s
```

Kubernetes uses an external S3-compatible bucket (MinIO is not deployed by the chart). Set `inventory-service.productImages.endpoint`, `publicEndpoint`, `bucket`, and `corsOrigins` in Helm values, and add `MINIO_ACCESS_KEY`/`MINIO_SECRET_KEY` to `cartord-secrets`. Kafka runs with a single broker (replication factor `1`).

### Installing from the published Helm chart repo

Subcharts under `k8s/charts/` are published to GitHub Releases by `.github/workflows/release-charts.yaml`, with the index hosted on GitHub Pages at `https://werayco.github.io/Cartord/`:

```bash
helm repo add cartord https://werayco.github.io/Cartord/
helm repo update
helm search repo cartord
helm upgrade --install <release-name> cartord/<chart-name> -n cartord --create-namespace
```

Bump `version` in a subchart's `Chart.yaml` whenever updating it so `chart-releaser` publishes a new release and updates `index.yaml`.

## 2. Initialize data, topics, and Debezium connectors

```bash
make k8s-init
kubectl get jobs -n cartord -w
```

Wait for services and `debezium-connect` to roll out, then register connectors:

```bash
for d in order-service inventory-service payment-service ai-service debezium-connect; do
  kubectl rollout status deployment/$d -n cartord --timeout=5m
done
make k8s-debezium-register
kubectl get jobs -n cartord -w
```

Inspect Job output with `kubectl logs -n cartord job/<generated-job-name>`.

---

# Accessing Kubernetes Services with kubefwd

[kubefwd](https://github.com/txn2/kubefwd) forwards all services in the `cartord` namespace by service name instead of individual `kubectl port-forward` commands.

- **Install:**
  - Ubuntu: download the `.deb` from [releases](https://github.com/txn2/kubefwd/releases) and run `sudo dpkg -i kubefwd_<arch>.deb`.
  - Windows: `scoop install kubefwd` (or extract the release `.zip` onto `PATH`). Run on the same OS as your cluster.
- **Forward:**
  - Ubuntu: `sudo -E kubefwd svc -n cartord` (pass `--kubeconfig /abs/path/config --context <ctx>` if needed).
  - Windows (Admin PowerShell): `kubefwd svc -n cartord`.
- **Note:** `kubefwd` edits the real hosts file temporarily (backing up to `~/hosts.original`) and cleans up on normal exit. If killed abruptly, remove stale entries manually (or restore `~/hosts.original` if unchanged).

| Service / Component    | URL / Address                      |
| ---------------------- | ---------------------------------- |
| `ai-service`           | `http://ai-service:9000`           |
| `auth-service`         | `http://auth-service:9001`         |
| `inventory-service`    | `http://inventory-service:9002`    |
| `notification-service` | `http://notification-service:9003` |
| `order-service`        | `http://order-service:9004`        |
| `payment-service`      | `http://payment-service:9005`      |
| `search-service`       | `http://search-service:9007`       |
| `frontend-service`     | `http://frontend-service` (port 80) |
| Grafana / Prometheus   | `http://grafana` / `http://prometheus` |
| Jaeger UI              | `http://jaeger-query:16686`        |
| GlitchTip              | `https://errors.devrayco.name.ng`  |
| Elasticsearch          | `http://elasticsearch-master:9200` |
| Debezium               | `http://debezium-connect:8083`     |
| Postgres / Kafka / Redis | `cartord-postgres:5432` / `cartord-kafka:9092` / `cartord-redis-master:6379` |

---

# Other Make Targets

| Command | Description |
| ------- | ----------- |
| `make <service>` (`auth`, `order`, `payment`, `ai`, `db`, `kf`) | Tail container logs |
| `make build-all` / `make build-<service>-service` | Build Docker images (`$(IMAGE_REPO)/<service>:latest`) |
| `make push-all` | Push built images |
| `make services-all` | Rebuild and start all app services |
| `make rebuild SERVICE_NAME=<service>` | Rebuild and restart one service |
| `make recreate-all` / `make recreate SERVICE_NAME=<service>` | Force-recreate after `.env` changes |
| `make stop` / `make stop-v` | Stop stack (with `-v` removing volumes) |

---

# API Documentation

See [`shared/docs/setups/apis_setup.md`](shared/docs/setups/apis_setup.md) for the full, up-to-date endpoint reference (base URLs, payloads, and auth requirements).
