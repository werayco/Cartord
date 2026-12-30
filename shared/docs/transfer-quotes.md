# Transfer creation and quotes

`POST /api/v1/wallets/transfers` is the single creation endpoint. It accepts recipient_id, optional recipient_name, amount as a decimal string, currency (NGN/USD, default NGN), idempotency_key, and optional conversation_id. It validates the wallets, calculates the NGN amount, and inserts both a wallet_transfers record and its linked transfer_quotes record inside one explicit database transaction. Any failure rolls back both. The transfer starts as awaiting_confirmation; no OTP is sent and no money moves at creation.

The response includes id (transfer ID), status, quote_id, amount, currency, amount_ngn, rate, and expires_at. Retrying with the same idempotency key returns the same records and original rate. Reusing a key with different amount, currency, recipient, or conversation is rejected. The frontend keeps its key for retries and generates a new one when details are edited or an expired quote is replaced.

USD rates come directly from PostgreSQL and must be fresh. The calculation uses Decimal and half-up rounding to NGN cents. A quote lasts at most five minutes and cannot outlive its rate. The NGN equivalent must be between 0.01 and 1,000,000 NGN. USD is never silently reinterpreted as NGN.

`POST /api/v1/wallets/transfers/{transfer_id}/confirm` accepts the reviewed existing transfer. It creates no transfer or quote. In a transaction, it locks the sender-owned transfer and quote, validates expiry and matching NGN amount, changes status to awaiting_otp, and queues the OTP outbox event. Repeated confirmation returns the existing status without sending another OTP. No transaction is held open while the user reviews or enters OTP.

`POST /api/v1/wallets/transfers/{transfer_id}/verify-otp` authorizes execution. OTP expiry cannot exceed quote expiry; resend retains its cooldown and cannot extend that deadline. The existing worker then debits and credits the stored NGN amount without recalculating the rate. Pending transfers can also be cancelled. Status is retrieved with GET /api/v1/wallets/transfers/{transfer_id}.

The separate POST /transfers/quotes and POST /transfers/quotes/{quote_id}/confirm routes were removed. The frontend and AI transfer flow use the single creation endpoint followed by confirmation of the same transfer. The AI's existing NGN flow requests OTP through the new confirmation endpoint; the user still authorizes money movement by entering OTP. Legacy Kafka processing remains supported internally.

## Rollout

Local repair: development reload had created `transfer_quotes` before `otp_last_sent_at` was added. The missing nullable timestamp column was subsequently added directly to the local payment database with bounded lock/statement timeouts, preserving all rows. Revision `20261230_quote_otp_timestamp` records an idempotent repair for this column. Local Alembic history was observed at `20261228_transfer_name` and was not stamped forward; reconcile the auto-created tables with migration history before a full upgrade.

Review additive Alembic revision `20261230_transfer_quotes` after `20261230_exchange_rates`. No migration command or AWS deployment was executed for this change. Apply the migration using the normal controlled workflow before rollout. The application's existing startup `create_all` can create missing tables during local reload, but it does not update Alembic history; check the local schema/history before applying migrations. Automatic downgrade is disabled to preserve financial audit records.

Offline tests cover quote arithmetic, validation, limits, ownership filtering, locking, idempotent replay and transactional linkage. Mocked browser checks cover USD/NGN input, review, confirmation, OTP, completion and expired-quote recovery. Real PostgreSQL concurrency and live CDC execution require integration validation before production rollout.
