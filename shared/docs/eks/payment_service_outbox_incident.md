# Payment Service Wallet Provisioning Incident

## Summary

New buyer accounts were created, but the buyer dashboard returned HTTP 500 when
requesting the wallet balance. The auth outbox contained the registration
events, while `payment_db.user_wallet` was empty.

The incident path was:

```text
auth_db.auth_outbox_events -> Debezium -> Kafka auth topic
-> payment-service consumer -> payment_db.user_wallet
```

## What happened

1. Buyer registration committed a `buyer.registered` event to
   `auth_db.auth_outbox_events`.
2. PostgreSQL became temporarily unavailable.
3. The Debezium `auth-outbox-connector` task failed with `Connection refused`.
4. The event remained safely in the auth outbox and did not reach Kafka.
5. Restarting the Debezium task published the pending events to Kafka.
6. Payment-service was also restarting because its startup database connection
   failed.
7. Kafka eventually showed offset `4` and lag `0`, but no wallet rows existed.
8. The events had been acknowledged without successful wallet provisioning and
   required replay from the `auth` topic.

## Symptoms

- `GET /api/v1/wallets/buyer` returned `500 Internal Server Error`.
- FastAPI reported `ResponseValidationError` because the endpoint returned
  `None` where `WalletResponse` was expected.
- Debezium showed a `RUNNING` connector with a `FAILED` task.
- Payment-service restarted repeatedly while PostgreSQL was unavailable.
- `auth.dlq` was empty, so there was no normal poison-message failure record.

## Root causes

### Debezium task failure

The connector remained registered, but its task stopped after the PostgreSQL
outage. It required an explicit task restart before it resumed reading the
outbox.

### Non-resilient payment startup

Payment-service called `engine.begin()` during FastAPI startup. A temporary
database outage caused the process to exit instead of waiting for PostgreSQL.

### Incorrect acknowledgement semantics

The Kafka consumer committed messages after processing exceptions. Kafka offset
progress therefore did not prove that the wallet transaction succeeded.

### Missing-wallet API behavior

The wallet endpoint returned `None` when asynchronous wallet creation had not
completed, causing FastAPI response validation to fail.

## Recovery procedure

Check PostgreSQL:

```powershell
kubectl exec -n cartord cartord-postgres-0 -- pg_isready -U rayco -h localhost -p 5432
```

Check and restart the Debezium task when necessary:

```powershell
kubectl exec -n cartord debezium-connect-<pod> -- `
  curl -s http://localhost:8083/connectors/auth-outbox-connector/status

kubectl exec -n cartord debezium-connect-<pod> -- `
  curl -X POST -s `
  http://localhost:8083/connectors/auth-outbox-connector/tasks/0/restart
```

If Kafka shows no lag but wallets are missing, replay the `auth` partition. The
consumer group must be inactive before offsets can be reset:

```powershell
kubectl scale deployment/payment-service -n cartord --replicas=0
# Wait until the payment-service consumer leaves the group.
kubectl exec -n cartord cartord-kafka-controller-0 -- `
  kafka-consumer-groups.sh `
  --bootstrap-server localhost:9092 `
  --group payment-service `
  --topic auth:0 `
  --reset-offsets `
  --to-earliest `
  --execute
kubectl scale deployment/payment-service -n cartord --replicas=1
```

Verify the result:

```powershell
kubectl exec -n cartord cartord-postgres-0 -- `
  psql -U rayco -d payment_db -c `
  "SELECT customer_id, initial_amount, current_balance FROM user_wallet;"
```

## Fixes applied

- Payment-service retries PostgreSQL startup with exponential backoff.
- Transient Kafka processing failures remain uncommitted for retry.
- Malformed messages are sent to the source topic's DLQ.
- Buyer wallet lookup creates a missing wallet idempotently.
- CI builds immutable commit-SHA image tags and updates Helm values.
- Argo CD deploys the image tag committed to `main`; pushing an image alone does
  not change an existing Kubernetes Deployment.

## Verification checklist

```powershell
kubectl get application cartord -n argocd
kubectl get deployment payment-service -n cartord `
  -o jsonpath="{.spec.template.spec.containers[0].image}"
kubectl rollout status deployment/payment-service -n cartord
kubectl logs -n cartord deploy/payment-service --since=10m
```

Expected state: Argo CD is `Synced` and eventually `Healthy`, the payment
deployment uses an immutable commit-SHA tag, the pod has no recent restarts,
Kafka has zero lag, and every registered buyer has one wallet row.
