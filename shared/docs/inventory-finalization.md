# Durable inventory finalization

Checkout still reserves stock synchronously over HTTP so insufficient stock is reported immediately. After payment, Order no longer calls Inventory over HTTP to commit a sale or release its reservation.

## Transaction boundaries and events

1. Order consumes `payment.succeeded`, `payment.failed`, or `order.failed` from `payment`. It locks the order row. For a pending order, one transaction updates the payment outcome (`CONFIRMED` or `CANCELLED`), inserts a unique `order_inventory_operations` row, and inserts `inventory.finalization.requested` in the existing Order outbox. All three writes commit together or roll back together.
2. The existing Debezium Order connector publishes the request to `order`. Its payload contains version 1, operation ID, order ID, action (`commit`/`release`), and the full list of SKU quantities. The operation ID stays unchanged across retries; each publication gets a fresh outbox event ID.
3. Inventory's `inventory-finalization-v1` consumer processes these requests. One transaction claims a unique receipt per order, locks stock rows in SKU order, validates every line, applies all stock changes, and writes product update events plus `inventory.finalization.result` to its existing outbox. A commit subtracts both available and reserved quantities; a release subtracts only reserved quantities. If any line is invalid, none are changed: the receipt/result becomes `needs_review` with a bounded error code.
4. Debezium publishes the result to `inventory`. Order consumes it and marks the corresponding operation `completed` or `needs_review`, after checking the order ID and action. Product update events continue to feed Search.

The receipt prevents double application after duplicate delivery, concurrent delivery, a restart, or an acknowledgement lost after Inventory's database commit. An identical request re-emits the stored result without mutating stock again. A changed payload/operation ID/action for an already-recorded order is rejected. Keep receipts for as long as events can be replayed; do not truncate them during maintenance.

Both consumers commit the exact Kafka message offset synchronously only after successful processing. Database/network errors retain the offset and recreate the consumer with exponential retry delays (1–30 seconds). Malformed or conflicting messages also remain unacknowledged: they require operator investigation and can block progress in that partition. They are not silently discarded into an unconfirmed DLQ publication. Logs identify the failure; inspect the group's lag and the affected topic/partition before any manual offset adjustment.

## Reconciliation and visibility

Order's background reconciler scans due pending operations every 30 seconds, up to 50 per pass, using `FOR UPDATE SKIP LOCKED`. Republishing and scheduling the next attempt happen in one transaction. The delay increases to a five-minute maximum, with no retry-count cutoff. Multiple Order replicas can reconcile safely. This repairs lost requests and lost acknowledgements, provided the outbox/CDC pipeline and Kafka are functioning.

`GET /api/v1/order/{order_id}` and `/api/v1/order/summary` return a separate `inventory_status`: `not_requested`, `pending`, `completed`, `needs_review`, or `unknown_legacy`. `CONFIRMED` describes the payment outcome, not completed inventory processing or shipment. Fulfillment must wait for `inventory_status=completed`.

After rollout, inspect unfinished work with this read-only PowerShell command:

```powershell
docker exec order_service python -m app.jobs.reconcile_inventory
```

To immediately republish a bounded batch of already-due pending operations:

```powershell
docker exec order_service python -m app.jobs.reconcile_inventory --retry-due
```

The report includes status counts, up to 100 unfinished operations, and the count/sample IDs of non-pending historical orders with no operation record. It never automatically replays those historical orders: the old HTTP flow did not leave per-order inventory receipts, so aggregate reserved stock cannot prove whether their stock update already ran. Investigate `needs_review` and `unknown_legacy` orders using payment, stock, and reservation evidence before an audited repair. Do not clear a receipt and retry blindly.

## Rollout and limits

- Apply the additive `20261231_stock_finalization` migration in **each** service database through the controlled migration workflow. Order follows `20261227_order_items`; Inventory follows `c8f4e3a9d21b`. No historical mutation commands are backfilled. Downgrade is disabled to preserve duplicate protection.
- Roll out Inventory first, then Order, avoiding simultaneous old/new Order versions processing payment outcomes. Existing pending orders can enter the new flow; already-final historical orders remain review-only.
- The existing Order and Inventory Debezium outbox connectors must be running, and `order`, `inventory`, and `payment` topics must exist with suitable retention and persistent broker storage. There are no new topics or connector table captures. Losing Kafka data still requires infrastructure recovery; reconciliation does not restore full topic history.
- Monitor unfinished-operation age, `needs_review` counts, consumer lag, repeated consumer failures, and Debezium connector/task health. A successful HTTP health response alone does not prove CDC is working.
- Initial reservation and placement-failure compensation remain synchronous HTTP and are outside this finalization fix. They still need per-order reservation tracking to fully address crashes/ambiguous HTTP outcomes during initial placement. Historical inventory ownership cannot be reconstructed from SKU-level reservation totals.
- PostgreSQL tests exercise atomicity, concurrent duplicates, release semantics, rejected carts, missing acknowledgements, and migration creation. Consumer tests verify that failed processing does not acknowledge Kafka offsets. A live Kafka/Debezium end-to-end rollout check remains necessary; tests use isolated PostgreSQL and mocked broker clients.

## Repeat the isolated tests

Run from this checkout's root in PowerShell. These commands use the locally built service images and an internal network without published database ports. The test database is disposable; do not substitute a production database. The tests create and remove uniquely named test schemas only.

```powershell
docker network create --internal cartord-finalization-tests
docker run -d --name cartord-finalization-test-db --network cartord-finalization-tests --tmpfs /var/lib/postgresql/data -e POSTGRES_HOST_AUTH_METHOD=trust postgres:16-alpine
docker run --rm --network cartord-finalization-tests -v "${PWD}/services/order_service:/app:ro" -w /app -e PYTHONDONTWRITEBYTECODE=1 -e FINALIZATION_TEST_DATABASE_URL=postgresql+asyncpg://postgres@cartord-finalization-test-db/postgres --entrypoint python compose_files-order_service:latest -m unittest tests.test_finalization_postgres tests.test_finalization_consumer tests.test_cart_checkout -q
docker run --rm --network cartord-finalization-tests -v "${PWD}/services/inventory_service:/app:ro" -w /app -e PYTHONDONTWRITEBYTECODE=1 -e FINALIZATION_TEST_DATABASE_URL=postgresql+asyncpg://postgres@cartord-finalization-test-db/postgres --entrypoint python compose_files-inventory_service:latest -m unittest tests.test_finalization_postgres tests.test_finalization_consumer -q
```

After testing, remove only the disposable test container (deleting its temporary test data) and its network:

```powershell
docker rm -f cartord-finalization-test-db
docker network rm cartord-finalization-tests
```
