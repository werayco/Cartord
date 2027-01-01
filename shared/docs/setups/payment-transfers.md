# Payment-owned transfers

Recipient lookup goes to Auth Service:

- `GET /api/v1/auth/buyer/recipients?query=<username, email or full name>`
- Auth checks Redis first. On a miss, it queries the auth database and caches the result for 60 seconds.
- Registration, profile updates, and account deletion invalidate the cache generation.
- If Redis is unavailable, lookup falls back to the database. Authentication checks still run for every request.

The transfer dialog and chat use Payment Service for all transfer operations:

- `POST /api/v1/wallets/transfers` with `recipient_id`, `amount`, `currency` (NGN/USD, default NGN), `idempotency_key`, and optional `conversation_id`; atomically creates the transfer and quote for review
- `POST /api/v1/wallets/transfers/{id}/confirm` accepts the reviewed existing transfer and requests OTP
- `POST /api/v1/wallets/transfers/{id}/verify-otp` with `otp`
- `POST /api/v1/wallets/transfers/{id}/resend-otp`
- `POST /api/v1/wallets/transfers/{id}/cancel`
- `GET /api/v1/wallets/transfers/{id}` for status
- `GET /api/v1/wallets/transfers?limit=20&offset=0` for the signed-in sender's history

History includes all statuses, newest first, with a stable ID ordering when
timestamps match. The response contains `transfers` (each with `id`, `status`,
`amount`, `recipient_id`, and `created_at`), `limit`, `offset`, and `has_more`.
The limit defaults to 20 and is capped at 100; offset defaults to zero.
Increase offset by limit to fetch the next page. An empty history returns an
empty list. OTP data is never included.

Payment initially stores the transfer as `awaiting_confirmation` together with
its quote in one transaction. Confirmation changes it to `awaiting_otp` and
writes `transfer.otp.requested` to its own outbox in another transaction.
Notification sends the email. See [transfer quote details](../transfer-quotes.md).
Valid OTP verification changes the status to `processing` and writes
`transfer.execute.requested`. The payment consumer processes that event,
locks the wallets in a consistent order, and commits the debit, credit,
`completed` status, and completion outbox event together. Failed checks
produce `failed` without moving money. Duplicate requests and events do not
repeat the debit. The dialog polls every 2.5 seconds after each response.

Auth no longer exposes transfer initiation or OTP routes. Login and agent
token delegation remain authentication responsibilities; they do not create,
verify, or execute transfers. Payment validates those tokens locally.
Buyer registration events still create wallets; recipient identity is looked up through auth.
Old initiate/confirm events are accepted only for rollout compatibility.

## Existing deployment rollout

1. Back up the payment database and run `alembic upgrade head` from
   `services/payment_service` with `PAYMENT_DATABASE_URL` set.
2. Deploy auth (cached recipient lookup and `transfers:write` delegation), payment,
   AI, and frontend changes together. Auth's old transfer initiation/OTP URLs remain removed.
3. Confirm the payment outbox Debezium connector publishes to `payment`.
   Payment consumes execution requests; notification consumes OTP email events.

No recipient-directory backfill is needed. Payment validates the selected
recipient's wallet before creating the transfer. Auth handles recipient lookup
and authentication; it does not generate transfer OTPs or execute transfers.
