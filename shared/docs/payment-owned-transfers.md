# Payment-owned manual transfers

For a walkthrough of the dashboard and AI flows, see [How money transfers work](money-transfers.md).

The dashboard uses auth only to resolve the recipient's username/email to a buyer ID.
It sends transfer creation and OTP verification directly to payment:

- `POST /api/v1/wallets/transfers`: `{recipient_id, amount, idempotency_key}`.
  The key is a client-generated UUID retained across request retries. Sender identity
  and OTP email come from the authenticated access token, never the request body.
- `POST /api/v1/wallets/transfers/{id}/verify-otp`: `{otp}`.
- `GET /api/v1/wallets/transfers/{id}`: sender-only status polling.

Creation commits an `awaiting_otp` transfer and `transfer.otp.requested` outbox row
in one transaction. The notification consumer already listens to `payment` and
sends the code. OTPs expire after ten minutes; five wrong attempts lock the transfer.
Creation is limited to one new transfer per sender per minute. Repeating the same
idempotency key returns the original transfer; changing its details returns 409.

Successful verification commits `pending` and a `transfer.execute.requested`
outbox row together. That event contains only the transfer ID and sender ID; the
consumer reads the persisted amount and recipient. Repeating verification does not
enqueue another event. OTP material is cleared from the transfer on authorization.

The existing `payment-outbox-connector` in `shared/init_scripts/debezium_setup.py`
publishes inserts from `payment_outbox_events` to `payment`. No additional polling
publisher is needed. Debezium owns delivery; the outbox's legacy `status` column is
not a delivery receipt. OTP notification payloads contain the code for the existing
mail consumer, so restrict access to the outbox/topic and retain them only as needed.

The payment consumer subscribes to `payment` as well as its existing topics. It locks
the transfer and both wallets (in consistent owner-ID order), then commits both
balance changes, terminal status, and the completion/failure outbox row atomically.
Redelivery cannot debit a completed transfer again. A processing failure seeks back
to the failed Kafka offset before polling again, preventing later commits from
skipping it. New consumer groups start at earliest; existing group offsets remain.

## Rollout

1. Apply payment migration `20261222_payment_transfers` before starting updated
   payment workers/API: `alembic upgrade head` from `services/payment_service` with
   the deployment's payment configuration. This assumes the existing installation's
   baseline migrations are already applied. The migration adds OTP attempt tracking
   and converts buyer wallet amounts to `NUMERIC(18,2)` so fractional amounts are exact.
2. Ensure the existing payment Debezium connector is running and captures the outbox.
   Its topic mapping does not change. Payment needs consume permission on `payment`.
3. Deploy payment, then the updated frontend and auth service.

Auth's old creation route returns 410. Its old verification route and legacy payment
consumer handlers remain to drain already-issued OTPs and preserve the separate AI
chat transfer workflow. Both HTTP creation and AI initiation events now use
`PaymentProcessorController._create_transfer()` for amount/wallet validation,
idempotency checks, OTP storage, and persistence. Both create `awaiting_otp` rows.
The AI adapter supplies its existing OTP and transfer ID; its own outbox still sends
that OTP email, so payment does not enqueue another notification. The dashboard's
one-minute creation limit stays on its HTTP entry point. AI confirmation accepts
both new `awaiting_otp` rows and older `pending` rows for compatibility.
The downgrade removes attempt tracking but deliberately preserves decimal balances.

## Tests

With the payment requirements installed, set `TRANSFER_DB_TESTS=1` and point
`PAYMENT_DATABASE_URL` at a disposable PostgreSQL database, plus the service's required
configuration. Run `python -m unittest tests.test_transfers -v` from the payment service.
Tests use isolated schemas and cover concurrent retries, OTP limits and expiry,
ownership, insufficient funds, fractional balances, rollback, and migration.
