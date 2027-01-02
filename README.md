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
![Argo CD](https://img.shields.io/badge/Argo_CD-EF7B4D?style=flat-square&logo=argo&logoColor=white)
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

An event-driven e-commerce ordering platform demonstrating resilient microservices, an AI shopping assistant, OTP-verified wallet transfers, and full observability. Local development runs on Docker Compose; production runs on Amazon EKS with Argo CD for GitOps deployment.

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
- **Storage:** Separate logical service databases in one **PostgreSQL** instance (`pgvector` for AI retrieval), **Redis** (idempotency, caching, short-lived state), **Elasticsearch** (search index), and product images in **MinIO** locally or **Amazon S3** on EKS.
- **Observability:** **OpenTelemetry** -> **Jaeger** traces, **Prometheus + Grafana** metrics, **GlitchTip** error tracking.
- **Deployment:** Docker Compose (local dev), Amazon EKS, and Kubernetes Helm charts (`k8s/`). **GitHub Actions** builds and publishes container images; **Argo CD** continuously syncs the production cluster from Git.

## Observability

The observability stack runs in production across all seven backend services. OpenTelemetry sends traces through the Collector to Jaeger. Prometheus scrapes each service's `/api/v1/metrics` endpoint, and Grafana displays the metrics alongside a link to search Jaeger traces. GlitchTip is enabled in production and configured for error reporting across all seven backend services.

The [Cartord dashboard](https://grafana.devrayco.name.ng/d/advgrst/cartord) has 11 panels covering request rates, HTTP 5xx errors, latency, process memory, scrape reachability, and trace navigation, with a service filter. The process-memory panels use `process_resident_memory_bytes` from the Python Prometheus client's process collector, not cAdvisor or Kubernetes Metrics Server. Scrape reachability does not prove that an entire business workflow is healthy.

The dashboard definition lives in [`k8s/dashboards/cartord.json`](k8s/dashboards/cartord.json). On Kubernetes, Helm packages it into a ConfigMap and mounts it into Grafana. Docker Compose mounts the same dashboard directory read-only and provisions data sources using local service addresses. Grafana checks the dashboard directory every 30 seconds. UI edits are allowed, but later changes to the provisioned JSON can overwrite them; save intended changes back into Git.

On EKS, Prometheus and Grafana use persistent storage. Jaeger remains in memory, capped at 2,000 traces: older traces are evicted, and all remaining traces disappear on restart. Local Grafana uses the `grafana_data` Docker volume; local Prometheus currently has no persistent data volume.

Production error tracking is available at [GlitchTip](https://errors.devrayco.name.ng). Public and social registration are disabled, and email alerts are not configured. See the [Grafana runbook](shared/docs/eks/grafana.md) and [GlitchTip runbook](shared/docs/eks/glitchtip.md) for configuration and operations.

---

# System Design

Excalidraw overview: [view diagram](https://excalidraw.com/#json=SoocE1zfvD4vIlply1EJG,KMJ0V-AKUaF9Fqya4wGyPQ).

## Ordering Request Cycle

The diagrams below redraw the four request cycles in the [source drawing](shared/images/hld.png). Arrows show request or event delivery; Kafka consumers poll the topics. Database/outbox writes are atomic within each service.

Cart checkout creates one order ID for all items. See [cart checkout and migration notes](shared/docs/setups/cart-checkout.md) for the item format, retrieval endpoint, and deployment steps.

```mermaid
flowchart TB
    Buyer([Buyer]) -->|"1. Place cart order with idempotency key"| Order[Order Service]
    Order -->|"2. Reserve stock over HTTP"| Inventory[Inventory Service]
    Inventory -->|"Prices, sellers and reservation result"| Order
    Order -->|"3. Save pending order and event atomically"| OrderDB[(Order database and outbox)]
    Order -->|"Accepted order and payment references"| Buyer
    OrderDB --> OrderCDC{{Debezium CDC}}
    OrderCDC --> OrderTopic[[order topic]]
    OrderTopic -->|"4. order.created"| Payment[Payment Service]
    Payment -->|"5. Wallet changes, payment and result event"| PaymentDB[(Payment database and outbox)]
    PaymentDB --> PaymentCDC{{Debezium CDC}}
    PaymentCDC --> PaymentTopic[[payment topic]]
    PaymentTopic -->|"6. payment.succeeded or payment.failed"| Order
    PaymentTopic -->|"Independent consumer group"| Notify[Notification Service]
    Notify -->|"Payment outcome email"| Buyer
    Order -->|"7. Final order status, pending operation and request"| OrderDB
    OrderTopic -->|"8. inventory.finalization.requested: commit or release"| Inventory
    Inventory -->|"9. Stock, receipt and result in one transaction"| InventoryDB[(Inventory database and outbox)]
    InventoryDB --> InventoryCDC{{Debezium CDC}}
    InventoryCDC --> InventoryTopic[[inventory topic]]
    InventoryTopic -->|"10. inventory.finalization.result"| Order
    Order -->|"Record completed or needs_review"| OrderDB
    Retry[Reconciler: every 30 seconds] -->|"Republish overdue operations with the same operation ID"| OrderDB
    Payment -.->|"Failed order-event handling"| OrderDLQ[[order.dlq]]
    Notify -.->|"Failed notification handling"| PaymentDLQ[[payment.dlq]]
    classDef service fill:#303030,stroke:#888,color:#fff;
    classDef topic fill:#d3f9e8,stroke:#087f5b,color:#12372a;
    classDef store fill:#d0ebff,stroke:#1971c2,color:#183153;
    classDef cdc fill:#ffe3e3,stroke:#c92a2a,color:#5c2020;
    classDef failure fill:#fff3bf,stroke:#a66f00,color:#513c00;
    class Order,Inventory,Payment,Notify service;
    class OrderTopic,PaymentTopic,InventoryTopic topic;
    class OrderDB,PaymentDB,InventoryDB store;
    class OrderCDC,PaymentCDC,InventoryCDC cdc;
    class Retry,OrderDLQ,PaymentDLQ failure;
```

Order and Inventory retain failed finalization messages for retry rather than sending them to an Order DLQ. A confirmed order can still have pending inventory finalization.

## Inventory release and stock finalization through the outbox

Previously, Order saved its final status before calling Inventory over HTTP to finalize stock. If that call failed, the order could remain confirmed or cancelled while its reservation was still unfinished. Post-payment inventory release and stock commitment now use the transactional outbox, Debezium CDC, and Kafka, with a durable record of unfinished work.

### Payment outcome and inventory action

| Payment event | Order status | Inventory action | Stock changes |
| --- | --- | --- | --- |
| `payment.succeeded` | `confirmed` | `commit` | Reduce both `reserved_quantity` and `available_quantity` by the ordered quantity. |
| `payment.failed` | `cancelled` | `release` | Reduce `reserved_quantity`; leave `available_quantity` unchanged so the released units can be reserved again. |

For example, when payment fails after reserving three units, the release operation removes those three units from the reservation count. It does not add three to `available_quantity`, because reservation did not subtract them from that field.

### Release event flow

1. Order consumes `payment.failed` from the `payment` topic and locks the pending order.
2. **One Order database transaction** changes the order to `cancelled`, inserts a pending `order_inventory_operations` record, and writes an `inventory.finalization.requested` outbox event. The event contains `version`, `operation_id`, `order_id`, `action: "release"`, and the cart's SKU/quantity pairs. All three writes commit together or roll back together.
3. Debezium publishes the request to the `order` topic. Inventory's finalization consumer receives it; Order does not make a post-payment HTTP release call.
4. **One Inventory database transaction** locks the receipt and affected stock rows, validates every cart line, releases the reservations, records completion in `inventory_finalizations`, and writes `inventory.updated` events plus an `inventory.finalization.result` outbox event. A validation failure records `needs_review` without partially changing stock.
5. Debezium publishes the result to the `inventory` topic. Order matches its operation ID, order ID, and action, then records `completed` or `needs_review` on the pending operation.

Successful payments follow the same event flow with `action: "commit"`. These are separate local database transactions connected by events, not one transaction spanning both services. Consumers acknowledge handled messages only after processing succeeds.

### Retries, duplicate protection, and reconciliation

Order's background reconciler scans pending operations every 30 seconds, selecting up to 50 due operations per pass with `FOR UPDATE SKIP LOCKED`. It republishes requests with the **same operation ID**, updating the retry schedule in the same transaction. Retry delays increase up to five minutes, with no retry-count cutoff; pending work survives service restarts.

Inventory's saved receipt prevents duplicate releases or stock deductions. If Inventory finished but Order never received the result, a repeated request republishes the saved result without changing stock again. Recovery depends on the outbox connectors and Kafka becoming available.

The order detail and summary APIs expose `inventory_status` separately from the order's payment status. A `confirmed` order does not prove inventory processing has finished; fulfillment must wait for `inventory_status=completed`. Inconsistencies marked `needs_review`, and historical final orders without completion evidence (`unknown_legacy`), require investigation rather than automatic replay.

Inspect unfinished operations with this read-only PowerShell command:

```powershell
docker exec order_service python -m app.jobs.reconcile_inventory
```

Initial stock reservation and cleanup when initial order placement fails still use HTTP. This implementation covers inventory finalization after payment; it does not remove every Order-to-Inventory HTTP call.

See [inventory finalization, reconciliation, and rollout](shared/docs/inventory-finalization.md) for transaction boundaries, migrations, recovery commands, and remaining initial-reservation limitations.

```mermaid
sequenceDiagram
    participant P as Payment topic
    participant O as Order Service
    participant OD as Order DB and outbox
    participant C as Debezium and Kafka
    participant I as Inventory Service
    participant ID as Inventory DB and outbox
    P->>O: payment.succeeded or payment.failed
    O->>OD: Transaction: status, pending operation, request event
    OD-->>O: Commit
    O->>P: Commit handled Kafka offset
    OD-->>C: inventory.finalization.requested
    C->>I: Same operation ID, commit or release, cart items
    I->>ID: Lock receipt and stock; validate all items
    alt Valid pending operation
        I->>ID: Apply stock changes, completed receipt, update and result events
    else Stock or reservation inconsistency
        I->>ID: needs_review receipt and result; no stock changes
    else Matching duplicate
        I->>ID: Re-emit saved result; no stock changes
    end
    ID-->>I: Commit transaction
    I->>C: Commit handled Kafka offset
    ID-->>C: inventory.finalization.result
    C->>O: completed or needs_review
    O->>OD: Record matching operation result
    loop Pending operation is overdue
        O->>OD: Reconciler writes request with same operation ID
        OD-->>C: Republish request with capped backoff
    end
```

## Inventory Request Cycle

```mermaid
flowchart LR
    Seller([Admin or verified seller]) -->|"1. Create, update or delete own listing"| Inventory[Inventory Service]
    Inventory -->|"2. Product changes and event in one transaction"| DB[(Inventory database and outbox)]
    Inventory -->|"Response after database commit"| Seller
    DB --> CDC{{Debezium CDC}}
    CDC -->|"3. inventory.created / updated / deleted"| Topic[[inventory topic]]
    Topic -->|"4. Consume catalogue events"| Search[Search Service]
    Search -->|"Index, update or remove document"| ES[(Elasticsearch)]
    Search -.->|"Failed event handling"| DLQ[[inventory.dlq]]
    classDef service fill:#303030,stroke:#888,color:#fff;
    classDef topic fill:#d3f9e8,stroke:#087f5b,color:#12372a;
    classDef store fill:#d0ebff,stroke:#1971c2,color:#183153;
    classDef cdc fill:#ffe3e3,stroke:#c92a2a,color:#5c2020;
    class Inventory,Search service;
    class Topic,DLQ topic;
    class DB,ES store;
    class CDC cdc;
```

## Authentication Request Cycle

```mermaid
flowchart TB
    User([Buyer or seller]) -->|"1. Register, sign in or request account email"| Auth[Auth Service]
    Auth -->|"2. Validate request and return response"| User
    Auth -->|"Account changes and event in one transaction"| DB[(Auth database and outbox)]
    DB --> CDC{{Debezium CDC}}
    CDC -->|"3. Auth events"| Topic[[auth topic]]
    Topic -->|"4. buyer.registered / seller.registered"| Payment[Payment Service]
    Payment -->|"Create matching wallet"| WalletDB[(Payment database)]
    Topic -->|"5. account.verification.requested / password.reset.requested"| Notify[Notification Service]
    Notify -->|"6. Verification or password-reset email"| User
    Payment -.->|"Failed registration-event handling"| AuthDLQ[[auth.dlq]]
    Notify -.->|"Current notification failure destination"| NotifyDLQ[[payment.dlq]]
    classDef service fill:#303030,stroke:#888,color:#fff;
    classDef topic fill:#d3f9e8,stroke:#087f5b,color:#12372a;
    classDef store fill:#d0ebff,stroke:#1971c2,color:#183153;
    classDef cdc fill:#ffe3e3,stroke:#c92a2a,color:#5c2020;
    class Auth,Payment,Notify service;
    class Topic,AuthDLQ,NotifyDLQ topic;
    class DB,WalletDB store;
    class CDC cdc;
```

## AI Chat Request Cycle

```mermaid
flowchart TB
    Buyer([Buyer]) <-->|"1. Messages and streamed replies"| WS[WebSocket endpoint and Redis bridge]
    WS --> API[AI Service]
    API -->|"2. Save message and message.created atomically"| DB[(Chat database and outbox)]
    DB --> CDC{{Debezium CDC}}
    CDC -->|"3. message.created"| Topic[[chat topic]]
    Topic -->|"4. Consume message"| Consumer[AI Consumer]
    Consumer -->|"5. Run or resume conversation"| Agent[Cartord AI Agent / LangGraph]
    Agent -->|"6. Stream tokens, cards and questions"| Consumer
    Consumer -->|"7. Publish conversation updates"| Redis[(Redis Pub/Sub channel)]
    Redis -->|"8. Forward live updates"| WS
    Consumer -->|"Persist completed reply"| DB
    Consumer -.->|"Failed message handling"| DLQ[[chat.dlq]]
    Agent <--> Checkpoints[(PostgreSQL checkpoints)]
    subgraph Tools[Agent tools]
        direction TB
        Search[search_products_by_price]
        Address[change_delivery_address]
        Orders[get_order_summary]
        Balance[get_wallet_balance]
        Payment[get_payment_status]
        Transfer[get_transfer_status]
        History[get_transfer_history]
        FAQ[get_faq_response]
        Remember[remember_user_preference]
        Recall[search_user_memory]
        Forget[forget_user_memory]
    end
    Agent --> Search & Address & Orders & Balance & Payment & Transfer & History & FAQ & Remember & Recall & Forget
    classDef service fill:#303030,stroke:#888,color:#fff;
    classDef topic fill:#d3f9e8,stroke:#087f5b,color:#12372a;
    classDef store fill:#d0ebff,stroke:#1971c2,color:#183153;
    classDef cdc fill:#ffe3e3,stroke:#c92a2a,color:#5c2020;
    classDef tool fill:#f3e8ff,stroke:#845ec2,color:#42245e;
    class WS,API,Consumer,Agent service;
    class Topic,DLQ topic;
    class DB,Redis,Checkpoints store;
    class CDC cdc;
    class Search,Address,Orders,Balance,Payment,Transfer,History,FAQ,Remember,Recall,Forget tool;
```

## Wallet Transfers (Manual & AI-Assisted)

Buyer-to-buyer wallet transfers support manual and AI-assisted entry points, secured with 6-digit email OTPs, hashed OTP storage, idempotency keys, self-transfer checks, and row-locked atomic settlement via the outbox/CDC pipeline. Money is stored and moved only in NGN; a sender can enter an NGN or USD amount for review.

Both the transfer dialog and AI assistant look up recipients through **Auth Service**, which checks Redis first and queries its database on a cache miss. Transfer initiation, OTP verification, resend, cancellation, settlement, and status belong to **Payment Service**.

1. Find the recipient: `GET /api/v1/auth/buyer/recipients?query=<username_or_email>`.
2. Initialize: `POST /api/v1/wallets/transfers` with `recipient_id`, `amount` as a decimal string, `currency` (`NGN` or `USD`, default `NGN`), and `idempotency_key`. Optional fields are `recipient_name` and `conversation_id`.
3. **Payment wraps transfer and quote initialization in one database transaction (`async with db.begin()`).** It locks the sender wallet, checks idempotency and the recipient wallet, reads a fresh USD/NGN rate directly from PostgreSQL when needed, and calculates the NGN amount using `Decimal` with half-up rounding to two decimal places. It inserts both the `wallet_transfers` row in `awaiting_confirmation` status and its linked `transfer_quotes` row, then commits them together. Any failure rolls back both inserts. No OTP is sent and no balance is debited or reserved at this stage.
4. Review: the response contains `id` (transfer ID), `quote_id`, `status`, `amount`, `currency`, `amount_ngn`, `rate`, and `expires_at`. The UI shows the entered amount and actual NGN debit. A quote lasts at most five minutes and cannot outlive the source rate. Missing or stale USD rates block creation; USD is never silently treated as NGN. The converted amount must be between NGN 0.01 and NGN 1,000,000.
5. Confirm: `POST /api/v1/wallets/transfers/{id}/confirm` takes no monetary fields and creates no new transfer or quote. In a separate transaction, Payment locks the sender-owned transfer and quote, checks expiry and their matching NGN amount, changes the status to `awaiting_otp`, and writes `transfer.otp.requested` to the outbox atomically. Notification sends the email after CDC publishes the event. Repeated confirmation returns the existing status without issuing another OTP.
6. Verify: `POST /api/v1/wallets/transfers/{id}/verify-otp` authorizes the stored NGN amount. Payment changes the status to `processing` and queues `transfer.execute.requested`. OTP expiry is capped by the quote deadline. `POST /api/v1/wallets/transfers/{id}/resend-otp` retains the one-minute cooldown and cannot extend that deadline; pending transfers can be cancelled through `POST /api/v1/wallets/transfers/{id}/cancel`.
7. Settle: the payment consumer atomically debits the sender, credits the recipient, updates the status, and queues the result event. It uses the stored NGN amount without recalculating the exchange rate. The dialog polls `GET /api/v1/wallets/transfers/{id}` every 2.5 seconds after each response.

**Quote-to-transfer mapping:** `transfer_quotes.transfer_id` stores the associated `wallet_transfers.id` and is unique. The quote preserves the original input amount/currency, accepted rate, NGN amount, sender, recipient, creation time, and expiry; the transfer holds the NGN amount and execution state. For example, USD 10.00 at 1,500 NGN per USD produces a quote with `amount_ngn = 15000.00` and a linked transfer with `amount = 15000.00`. Recipient currency preferences do not change the amount credited.

Retries with the same idempotency key and matching details return the original transfer and quote, including their original rate. Reusing the key with different details is rejected. There is one creation endpoint, not separate quote and transfer creation requests. No database transaction remains open while the user reviews the transfer or enters the OTP.

The AI flow pauses for the OTP and uses the same payment endpoints; it does not generate or verify OTPs itself. Notification sends OTP emails from the payment outbox events.

**Existing installations:** apply the payment migrations through the controlled rollout workflow, including the exchange-rate and transfer-quote revisions. Reconcile any tables created by local startup with Alembic history first. See [quote mapping, transaction boundaries, and migration notes](shared/docs/transfer-quotes.md) and [payment transfer rollout instructions](shared/docs/setups/payment-transfers.md).

```mermaid
flowchart LR
    UI[Transfer dialog] -->|Recipient lookup| Auth[Auth API]
    AI[AI assistant] -->|Recipient lookup| Auth
    Auth -->|Check first| Redis[(Redis cache)]
    Auth -->|Cache miss| AuthDB[(Auth database)]
    UI -->|Initialize, confirm, verify, status| Pay[Payment API]
    AI -->|Initialize, confirm, verify| Pay
    Pay -->|One initialization transaction| Init[Transfer + linked quote]
    Init --> DB[(Payment database + outbox)]
    Pay -->|Confirmation transaction: OTP state + outbox event| DB
    DB --> CDC[Debezium]
    CDC --> Kafka[Payment topic]
    Kafka -->|OTP email| Notify[Notification service]
    Kafka -->|Execute authorized transfer| Worker[Payment consumer]
    Worker -->|Balances, final status and result event| DB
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

Open the local [Cartord dashboard](http://localhost:3000/d/advgrst/cartord) after signing in to Grafana. Its dashboard and provisioning mounts are defined in [`shared/compose_files/docker-compose.yml`](shared/compose_files/docker-compose.yml), with provisioning files under [`shared/bind_volumes/grafana/provisioning/`](shared/bind_volumes/grafana/provisioning/). Changes to Compose mounts require recreating Grafana; restarting an existing container does not apply new mounts. When upgrading an older container without a data volume, back up and migrate `/var/lib/grafana` before recreating it to preserve its login and settings.

### Optional Groq API key

When a signed-in buyer opens chat, the frontend asks Auth whether a Groq API key is configured. If no key is saved, a dismissible prompt offers **Save API key** or **Continue without a key**, explaining that responses or features may be limited without one. A successful save displays an acknowledgement. Keys can also be added, replaced, or removed in the buyer profile.

Auth encrypts saved keys; the status endpoint returns only the provider and configured status, never the saved key. The frontend does not store the entered key in browser storage. A failed status request does not count as confirmation that a key is missing.

### AI Service Evaluations

With the stack running, run opt-in intent and embedding evaluations:

```bash
docker compose -f shared/compose_files/services.docker-compose.yml exec ai_service \
  python -m app.evals.evaluate_intents
docker compose -f shared/compose_files/services.docker-compose.yml exec ai_service \
  python -m app.evals.evaluate_embeddings
```

Cases live in `services/ai_service/app/evals/`. These evaluate intent/slot accuracy and vector ranking (not end-to-end hybrid search) and may call configured model providers.

### Authenticator-App MFA (in progress)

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

## Production GitOps with Argo CD

Cartord uses **Argo CD for GitOps on Amazon EKS**. The [Argo CD Application](k8s/utils/cartord-application.yaml) watches `main`, renders the Helm chart in `k8s/` with `value-prod.yaml`, and deploys the `cartord` release into the `cartord` namespace.

The deployment flow is:

1. A push to `main` triggers the [GitHub Actions workflow](.github/workflows/workflows.yaml), which runs Semgrep, builds and publishes images to Docker Hub with commit-SHA tags, and runs Trivy scans.
2. After the image jobs succeed, the workflow commits the eight application image tags to `k8s/value-prod.yaml` on `main`.
3. Argo CD detects the Git change and automatically syncs the Helm resources to EKS. Kubernetes rolls out the updated images.

```mermaid
flowchart LR
    Code[Push to main] --> CI[GitHub Actions]
    CI --> Images[Docker Hub: commit-SHA images]
    CI --> Values[Commit production image tags to main]
    Values --> Argo[Argo CD: render and sync Helm chart]
    Argo --> EKS[Amazon EKS]
    Images -->|Pull images| EKS
```

Automated sync uses `selfHeal: true` to correct drift in managed resources. `prune: false` keeps resources from being automatically deleted when they are removed from Git. Production configuration changes belong in Git so Argo CD can reconcile them.

AWS Secrets Manager supplies `cartord/prod/app`; External Secrets Operator syncs it into the Kubernetes `cartord-secrets` Secret. Application database migrations and the seed/topic and Debezium registration jobs are separate operational steps, not automatic Argo CD sync hooks. GlitchTip has a separate `cartord/prod/glitchtip` secret and a versioned migration/bootstrap Job applied before its web deployment through Argo CD sync waves.

Check deployment status with:

```powershell
kubectl get application cartord -n argocd
kubectl get pods -n cartord
```

See the [EKS and Argo CD setup runbook](shared/docs/eks/cluster_setup.md) for bootstrap and operations. The steps below describe a manual Helm installation, including local development setup.

## 1. Install the umbrella chart

Run these commands from the repository root with your intended Kubernetes context selected:

```powershell
kubectl config current-context
helm repo add cartord https://werayco.github.io/Cartord/
helm repo update
helm upgrade --install cartord cartord/cartord-k8s -n cartord --create-namespace -f ./k8s/values-dev.yaml
```

For production on EKS, replace `./k8s/values-dev.yaml` with `./k8s/value-prod.yaml`. Development enables local MinIO; production uses the configured S3 bucket. Helm automatically loads the chart's bundled `values.yaml` defaults.

Development and production Kubernetes deployments share the same Helm templates, with environment-specific image tags, ingress, storage, and monitoring placement. Docker Compose provides a separate local setup and does not render those Helm templates. For the existing Argo CD-managed production installation, update Git rather than running a competing manual Helm upgrade.

The umbrella chart and individual service charts are published by `.github/workflows/release-charts.yaml`. Bump the relevant chart's `version` in `Chart.yaml` to publish changes as a new release.

## 2. Create the application secret

For a local or manually managed cluster, **create `cartord-secrets` before running the initialization jobs.** Production EKS uses the External Secrets Operator flow described above. For manual secret creation, populate your local `shared/compose_files/.env.k8s` with the database credentials, connection URLs, and other application settings for the target cluster, then run:

```powershell
kubectl create secret generic cartord-secrets -n cartord --from-env-file=shared/compose_files/.env.k8s --dry-run=client -o yaml | kubectl apply -f -
```

Keep this credentials file out of Git. Pods that depend on the secret may remain in `CreateContainerConfigError` until it exists. You can also create the secret before installing; avoid adding `--wait` to a first install if the required secret does not yet exist.

## 3. Seed data and create Kafka topics

Once PostgreSQL, Kafka, and MinIO are ready, create the local development initialization job:

```powershell
kubectl create -f k8s/jobs/seed-and-topics-local.yaml
kubectl get jobs -n cartord
```

This job creates Kafka topics and seeds inventory data using local MinIO and the `minio-credentials` Secret. For production on EKS, use `kubectl create -f k8s/jobs/seed-and-topics.yaml` instead; that manifest uses the configured S3 bucket and the `inventory-service` service account with AWS access.

Use the generated job name printed by `kubectl create` to follow its logs and wait for completion:

```powershell
kubectl logs -n cartord -f job/<generated-job-name>
kubectl wait -n cartord --for=condition=complete job/<generated-job-name> --timeout=10m
```

## 4. Register Debezium connectors

After initialization completes, wait for the application services and Debezium Connect to be ready, then create the connector registration job:

```powershell
kubectl rollout status deployment/order-service -n cartord --timeout=5m
kubectl rollout status deployment/inventory-service -n cartord --timeout=5m
kubectl rollout status deployment/payment-service -n cartord --timeout=5m
kubectl rollout status deployment/ai-service -n cartord --timeout=5m
kubectl rollout status deployment/debezium-connect -n cartord --timeout=5m
kubectl create -f k8s/jobs/debezium-register.yaml
```

Check this job's logs and completion using its generated name and the commands above. Both manifests use `generateName`, so use `kubectl create` to launch them. These jobs are separate from the Helm installation; installing the chart does not run them automatically.

Make equivalents are `make k8s-secret`, `make k8s-init`, and `make k8s-debezium-register`. To install from the local chart source instead of the published repository, use `make k8s`.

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

### HTTP rate limit

All seven backend services read `RATE_LIMIT_PER_MINUTE` from the environment. It defaults to `15` requests per client IP per minute and must be a positive integer. The existing route exclusions and rate-limit windows remain unchanged. Set it in each service `.env` locally or in the `cartord/prod/app` AWS Secrets Manager object in production. After updating the AWS value, refresh `cartord-secrets` and restart the application deployments so their environment picks up the new value.

### Password recovery

`/forgot-password` requests a reset email for a buyer or seller account. Auth issues a JWT with a dedicated password-reset purpose and audience, a unique `jti`, and a 15-minute expiry (`PASSWORD_RESET_EXPIRE_MINUTES`). The notification service delivers the absolute `${FRONTEND_BASE_URL}/reset-password?token=...` link through the existing outbox/Kafka flow.

The reset page collects and confirms a new password. Auth locks the account row and checks the stored token hash before updating the password and deleting the reset record in one transaction. New requests replace earlier links; email or password changes invalidate them. Requests return a generic response and have a one-minute per-account cooldown in addition to HTTP rate limiting. Refresh tokens are revoked on completion; already-issued access tokens remain valid until their normal expiry.

Apply the auth migration `20270102_password_reset` before deploying this feature. The JWT is included in the email outbox payload for delivery, so outbox data, Kafka messages, and dead-letter messages must retain their existing restricted access. No reset token is stored in browser storage.

### About page

The public `/about` page introduces Cartord, its creator Ayodeji Ray, and the main shopping and selling flows. It links to the repository, resume, and LinkedIn profile. To replace the circular photo placeholder, add a portrait to `services/frontend-service/public/ayodeji-ray.jpg` and set `creatorPhoto` to `/ayodeji-ray.jpg` in `services/frontend-service/src/pages/About.tsx`.
