# How money transfers work in Cartord

This document describes the implementation as of 22 December 2026.

A transfer moves balance between two buyers' Cartord wallets. The payment service owns the wallet balances and performs both the debit and credit in one PostgreSQL transaction. The dashboard and AI chat provide two ways to request a transfer; neither updates wallet balances itself.

This flow does not call a bank or external payment provider. Wallets currently have a default starting balance of 100,000 in the model, and the frontend presents amounts as NGN. Account funding and withdrawals are outside this transfer flow.

## Which service does what?

| Component | Responsibility |
| --- | --- |
| Frontend | Collect recipient and amount, ask for confirmation and OTP, display transfer status. |
| Auth | Resolve a recipient's username/email to a buyer ID; provide the authenticated identity used by payment. |
| Payment | Validate requests, store transfers, verify dashboard OTPs, and update balances. |
| PostgreSQL | Store wallets, transfer state, and outgoing event records. |
| Debezium | Capture committed outbox inserts and publish them to Kafka. |
| Kafka | Carry transfer requests, OTP notification requests, and transfer results between services. |
| Notification | Consume OTP notification requests and send the email. |
| AI | Collect transfer details in chat, manage the chat OTP interaction, and deliver results to the conversation. |
| Redis | Store the AI flow's temporary OTP and HTTP rate-limit counters; carry chat updates through Pub/Sub. Dashboard OTP verification uses the payment database. |

## Dashboard transfer, step by step

### 1. Find and review the recipient

The transfer wizard calls auth's `GET /api/v1/auth/buyer/recipient?query=...` with the entered username or email. It receives the recipient's buyer ID and displays their name before asking the sender to confirm.

The wizard creates an `idempotency_key` UUID when it opens and reuses that key for creation retries during that wizard session. The key is not persisted across closing and reopening the wizard.

### 2. Create the transfer and request an OTP email

The frontend calls payment:

```http
POST /api/v1/wallets/transfers
Authorization: Bearer <access-token>
Content-Type: application/json

{
  "recipient_id": "<recipient-buyer-uuid>",
  "amount": "2500.00",
  "idempotency_key": "<client-generated-uuid>"
}
```

Payment gets the sender ID and email from the access token. The sender must be a buyer. The request cannot supply a different sender ID: the request schema rejects extra fields.

Payment checks that the amount is positive, at most 1,000,000, and has no more than two decimal places. It rejects transfers to the sender's own wallet and requires both wallets to exist. Sufficient balance is checked later, at settlement; creation does not reserve funds.

Payment then commits these records together:

- A `wallet_transfers` row with status `awaiting_otp`, the recipient, amount, sender, idempotency key, OTP hash, and expiry time.
- A `payment_outbox_events` row with event type `transfer.otp.requested` and the email delivery payload.

The response is HTTP 201 with `{ "id": "<transfer-id>", "status": "awaiting_otp" }`. No balance has changed yet. This response confirms the database commit, not email delivery.

Debezium's `payment-outbox-connector` publishes the outbox event to the `payment` Kafka topic. The notification service consumes it and sends the six-digit OTP to the sender's email.

### 3. Verify the OTP

The frontend submits the code to payment:

```http
POST /api/v1/wallets/transfers/<transfer-id>/verify-otp
Authorization: Bearer <access-token>
Content-Type: application/json

{ "otp": "123456" }
```

Payment locks the transfer row and verifies that it belongs to the authenticated sender and the manual-transfer flow.

- The code expires after ten minutes. Expiry is recorded as `expired` when verification detects it; there is no expiry sweeper in this flow.
- Five incorrect, correctly formatted OTP submissions lock the transfer as `locked`.
- Malformed codes are rejected by request validation before the controller increments the attempt counter.
- A correct code changes the transfer to `pending`, clears its OTP hash and expiry, and creates a `transfer.execute.requested` outbox row in the same transaction.

The execution event contains the transfer ID and sender ID. The amount and recipient are read from the stored transfer when processing the event.

**`pending` means authorization succeeded and settlement is queued. It does not mean the recipient has received the money.**

### 4. Settle the transfer

Debezium publishes the execution event to `payment`. The payment Kafka consumer handles it through `process_authorized_transfer()`.

The consumer locks the transfer and checks that it is a manual transfer, the sender matches, its status is `pending`, and its OTP hash has been cleared. It then calls `_settle_transfer()`.

Settlement locks both wallet rows in a consistent customer-ID order and checks the sender's current balance. If either wallet is missing or the balance is insufficient, payment commits `failed` and a `transfer.failed` outbox event without changing either balance.

Otherwise, one database transaction:

1. Subtracts the stored amount from the sender's balance.
2. Adds the same amount to the recipient's balance.
3. Sets the transfer to `completed`.
4. Inserts a `transfer.completed` outbox event, using the transfer ID as the reference.

For example, sending NGN 2,500 from a wallet containing NGN 10,000 to one containing NGN 1,000 produces balances of NGN 7,500 and NGN 3,500. There is no transfer fee deduction in this implementation.

The buyer wallet columns use `NUMERIC(18,2)` and the transfer calculations use decimal amounts. If the settlement transaction fails before committing, its balance and status changes are not committed separately.

### 5. Display the result

The dashboard polls payment's sender-only endpoint:

```http
GET /api/v1/wallets/transfers/<transfer-id>
Authorization: Bearer <access-token>
```

It returns the transfer ID, status, amount, and recipient ID. The wizard currently polls every 2.5 seconds until it sees `completed` or `failed`; successful completion triggers the caller's refresh callback.

```mermaid
sequenceDiagram
    participant U as Sender / frontend
    participant P as Payment
    participant D as PostgreSQL
    participant K as Debezium + Kafka
    participant N as Notification
    U->>P: Create transfer
    P->>D: Commit awaiting_otp + OTP outbox event
    P-->>U: Transfer ID, awaiting_otp
    D-->>K: Committed outbox insert
    K->>N: transfer.otp.requested
    N-->>U: OTP email
    U->>P: Verify OTP
    P->>D: Commit pending + execution outbox event
    P-->>U: pending
    D-->>K: Committed outbox insert
    K->>P: transfer.execute.requested
    P->>D: Lock rows; commit balances, result, and outbox event
    U->>P: Read transfer status
    P-->>U: completed or failed
```

## Transfer statuses

| Status | Meaning |
| --- | --- |
| `awaiting_otp` | Created and waiting for authorization; no money moved. |
| `pending` | Dashboard OTP accepted; settlement still needs to run. Older chat transfers may also use this status before OTP confirmation. |
| `completed` | Both wallet updates committed successfully. |
| `failed` | Settlement rejected, or the chat confirmation handler rejected an invalid/expired OTP. |
| `expired` | Dashboard verification detected that the OTP expired. |
| `locked` | Dashboard verification reached five incorrect OTP attempts. |

New dashboard transfers normally follow `awaiting_otp → pending → completed/failed`, with `expired` and `locked` as alternative outcomes during verification.

## How the AI chat flow differs

The chat flow collects the recipient and amount through `rencie_flow.py`. It uses the same payment settlement code but a different authorization path:

1. AI generates a six-digit OTP and stores it in Redis at `transfer:otp:<transfer-id>` for ten minutes.
2. AI writes `transfer.initiate.requested` and `transfer.otp.requested` through its outbox. Debezium publishes these to the `chat` topic.
3. Payment consumes initiation and calls `_create_transfer()` with AI's transfer ID and OTP, creating an `awaiting_otp` transfer. Payment does not send a second OTP email; notification handles the AI event.
4. AI checks the submitted OTP against Redis. The conversation allows three incorrect attempts before stopping the flow.
5. AI emits `transfer.confirm.requested` with the transfer ID, sender ID, and OTP.
6. Payment locks the transfer, validates sender and OTP again against the stored transfer, and calls `_settle_transfer()`. It accepts `awaiting_otp` and legacy `pending` records, but rejects manual-transfer records from this handler.
7. AI consumes `transfer.completed` or `transfer.failed`, saves a reply, and publishes a `transfer_result` to the conversation's Redis channel for delivery to the chat client.

The chat path can go directly from `awaiting_otp` to `completed` or `failed`. Its three-attempt conversation limit is separate from the dashboard's five-attempt database limit.

The AI code emits cancellation and OTP-resend requests, but the current payment consumer has no handlers for `transfer.cancel.requested` or `transfer.otp.resend.requested`. Emitting those events does not currently cancel the stored transfer or issue a replacement OTP.

## Retries and duplicate requests

Payment stores dashboard idempotency keys as `manual:<sender-id>:<client-key>`, with a unique constraint on the stored key. Repeating creation with that key and the same details returns the existing transfer; changing the details returns HTTP 409. The sender-wallet lock serializes concurrent creation attempts for the same sender.

Repeating OTP verification for a transfer already `pending`, `completed`, or `failed` returns its current state without creating another execution event. The settlement handler locks the transfer and ignores records no longer in the required state. This prevents a redelivered execution event from debiting a completed transfer again.

Kafka offsets are committed after successful processing. If the database commits but the Kafka acknowledgment fails, the event may be delivered again; the persisted transfer state makes that retry safe. This is application-level duplicate protection, not a claim of exactly-once Kafka delivery.

The payment consumer seeks back to a failed event and waits five seconds before retrying general processing exceptions. Pydantic validation failures go to `<source-topic>.dlq`; the source offset is committed only after confirmed dead-letter delivery. Not every permanent error is classified this way: other exceptions can continue retrying.

## Limits and operational behavior

- Dashboard creation allows one new transfer per sender per minute. An identical idempotency retry is checked before this limit.
- The HTTP middleware separately allows five requests per IP per 60-second window in each service. Payment creation, verification, status polling, and other payment HTTP routes share that counter; health and metrics are excluded.
- The wizard's 2.5-second polling interval can exhaust that shared HTTP allowance. A 429 response can delay visible confirmation even when the underlying transfer completes. The current wizard retries and does not use `Retry-After` to schedule its next poll.
- If rate-limit Redis is unavailable, protected HTTP requests return 503. Dashboard transfer records and authorized settlement work remain in PostgreSQL/Kafka; the Kafka consumer is not subject to HTTP middleware.
- An `awaiting_otp` transfer with no email calls for checking the outbox connector, Kafka delivery, and notification service. A persistent `pending` transfer calls for checking the execution outbox event and payment consumer.
- The outbox `status` field is not a delivery receipt. Debezium publishes committed inserts; connector/task state and consumer processing determine delivery progress.
- The transfer row stores an OTP hash, but OTP email payloads contain the code in the outbox and Kafka. AI also stores its code temporarily in Redis.
- The old auth transfer-creation endpoint returns HTTP 410. Its legacy OTP confirmation endpoint remains for older issued transfers; new dashboard transfers use payment directly.

## Code references

- [Dashboard transfer wizard](../../services/frontend-service/src/components/TransferWizard.tsx)
- [Payment creation and OTP routes](../../services/payment_service/app/routers/transfers.py)
- [Payment status and wallet routes](../../services/payment_service/app/routers/payment_router.py)
- [Transfer validation, authorization, and settlement](../../services/payment_service/app/controllers/payment_controller.py)
- [Transfer model](../../services/payment_service/app/models/transfer.py) and [buyer wallet model](../../services/payment_service/app/models/customer_wallet.py)
- [Payment Kafka consumer](../../services/payment_service/app/kafka/consumer.py)
- [Debezium connector registration](../init_scripts/debezium_setup.py)
- [Notification consumer](../../services/notification_service/app/kafka/consumer.py)
- [AI transfer flow](../../services/ai_service/app/nodes/rencie_flow.py), [OTP storage](../../services/ai_service/app/services/otp_generator.py), and [result consumer](../../services/ai_service/app/kafka/consumer.py)
- [Payment middleware registration](../../services/payment_service/app/main.py)
- [Migration and rollout notes](payment-owned-transfers.md)
