# Currency display (Phase 1)

NGN remains the sole stored and charged currency. USD is an approximate read-time display; the NGN amount stays visible. Empty and unsupported legacy preferences fall back to NGN. Checkout and Rencie transfer confirmations state that NGN is charged. No converted wallet balances are persisted.

## Rates and configuration

Payment owns `exchange_rates`. Its USD/NGN row means **NGN per 1 USD**, so USD = NGN / rate. Rates use NUMERIC(18,8); money uses Decimal and decimal JSON strings. The frontend uses decimal.js 10.6.0. Old numeric API/cache values are accepted for compatibility, but cannot recover precision previously lost.

The job calls ExchangeRate-API's authenticated standard USD endpoint. The [Free plan](https://www.exchangerate-api.com/) costs $0, allows 1,500 requests/month and updates daily. Hourly polling uses up to 744 requests in a 31-day month per environment, before retries. Three attempts every hour could exceed the free allowance during persistent failures; multiple environments share the account allowance. The advertised Pro plan is $10/month for 30,000 requests and hourly updates; no paid plan has been enabled. See [request documentation](https://www.exchangerate-api.com/docs/standard-requests) and [free-plan details](https://www.exchangerate-api.com/docs/free). Hourly polling does not make daily source data hourly.

Settings (example env files contain names/placeholders only):

| Setting | Default | Meaning |
| --- | --- | --- |
| EXCHANGE_RATE_API_KEY | empty | Supply privately through existing environment/Secret handling |
| EXCHANGE_RATE_MAX_AGE_HOURS | 24 | Maximum age of both provider update and local fetch |
| EXCHANGE_RATE_MAX_JUMP | 0.20 | Maximum relative movement from accepted rate |
| EXCHANGE_RATE_TIMEOUT_SECONDS | 10 | Timeout per provider attempt |
| EXCHANGE_RATE_FETCH_ATTEMPTS | 3 | Bounded attempts for network errors, 429 and 5xx |

Invalid, nonpositive, stale, future-dated, oversized or implausibly changed responses fail without replacing the previous rate. First acceptance has no previous rate for a jump comparison. Provider timestamps cannot move backwards. Repeated polling cannot extend the life of stale source data. A legitimate movement beyond the threshold requires operator review and a deliberate configuration change. Authentication errors are not retried. Logs omit provider URLs, keys and response bodies.

The authenticated GET `/api/v1/exchange-rates` returns decimal strings and expiry metadata. POST `/api/v1/exchange-rates/convert` accepts `amount_ngn` as a decimal string and `currency`. Both disable caching. Missing/stale rates use NGN only; the frontend also falls back on fetch failure and checks expiry while open.

Buyer wallets now convert on the server: `GET /api/v1/wallets/buyer?display_currency=USD` (also available at `/wallets/buyers`). The frontend supplies its existing preference; payment makes no extra auth-service request. Existing `initial_amount` and `current_balance` remain NGN decimal strings. The response adds `currency: "NGN"` and a `display` object containing amount, currency, approximate flag, rate, source timestamp and expiry. Omitted or empty currency means NGN; unsupported query currencies return 422. The controller calls the shared display service after retrieving the wallet. The UI formats that returned amount without converting again and falls back to NGN at expiry. Product/order displays still use the rate endpoint.

## Running and deployment

From the payment-service directory, with its normal environment configured, run:

```powershell
python -m app.jobs.fetch_exchange_rates
```

The command exits nonzero on failure. Compose's `rate-fetcher` runs the same job hourly and waits until the next scheduled attempt after failure. Helm uses an hourly UTC CronJob with `concurrencyPolicy: Forbid`, no Kubernetes retry amplification, and the payment chart's existing image/env/envFrom Secret settings. A PostgreSQL transaction advisory lock protects concurrent manual runs too. Enable only one scheduler per environment.

**Migration warning:** review `20261230_exchange_rates` before rollout. It creates the rates table and widens the two seller-wallet integer balance columns to NUMERIC(18,2), preserving existing values. ALTER TABLE can lock the table. No live migration has been run. Apply migrations before starting the updated application or scheduler: the existing application startup calls `create_all`, which is not a migration mechanism and could otherwise create the new table before Alembic. Automatic downgrade is disabled to avoid data loss. Use your existing backup and controlled migration procedure; no AWS deployment is part of this change.

## Wallet rate cache

Buyer-wallet USD displays use Redis as a best-effort rate cache. On a hit, the service rechecks source/fetch timestamps against the current freshness setting before converting. On a miss, malformed/stale entry, timeout or Redis error, it reads PostgreSQL. Valid database rates are cached under `cartord:payment:exchange-rate:v1:USD:NGN` for at most 300 seconds, shortened to the remaining freshness window. This means a newly fetched rate can take up to five minutes to appear in wallet displays. Cache hits do not extend the TTL. Redis operations have a 250 ms overall deadline; failure to populate Redis does not fail the wallet response. NGN displays skip both cache and rate queries. Only rate data is cached; wallet balances always come from PostgreSQL. The cache does not make wallets available during a wallet-database outage.

Payment uses the existing `REDIS_HOST`/`REDIS_PORT` environment settings (Compose shared env and Helm's existing Secret). Local defaults are localhost:6379. The API closes the shared Redis client at shutdown. No Redis deployment or infrastructure change is included.

## AI wallet display

The AI wallet tool and dedicated wallet-balance chat node share a preference helper. It reads `cartord:user:display-currency:v1:<authenticated-user-UUID>` from Redis, otherwise retrieves that user's auth preferences through delegated `users:read` access. Only NGN/USD is cached, for five minutes; no tokens, balances or converted amounts are cached. Redis operations are bounded to 250 ms. Auth preference retrieval has a five-second deadline; failure defaults to NGN without caching the failure. A successful preference save invalidates the user's cache after the database commit. If invalidation fails, TTL bounds stale preferences; a concurrent read/save race can also retain the previous preference until TTL expiry.

The AI passes the resolved currency as `display_currency` to payment and uses the returned display currency, including NGN fallback, in its answer. Both AI balance paths now include the currency label. Order affordability checks continue to compare original NGN amounts. Existing chat messages are not rewritten; ask for the balance again to see the new format.

## Budget audit

Saved preference budgets are not currently compared to product prices in the inspected recommendation/search flows. They are now stored as decimal strings alongside their preference currency. AI search price bounds continue to be explicit NGN bounds. No converted saved budget is written or silently compared against NGN product prices. Future use of saved USD budgets must multiply by a fresh USD/NGN rate before filtering NGN prices, with an explicit unavailable-rate path.

## Validation

Offline payment tests cover rate parsing, fragmented HTTP bodies, retries, rejected jumps, retained data, source staleness, conversion direction, exact rounding, API serialization and invalid amounts, job exit/logging and scheduler failure handling. Existing payment and order tests cover updated decimal-string events. Frontend unit assertions and a mocked-browser test cover product, wallet and cart amounts, NGN checkout notice, live preference changes, expiry, missing rates and empty preferences.

Frontend production build, Helm lint/render (including the umbrella chart) and Compose config validation passed. TypeScript checking still reports the same nine errors reproduced on the original frontend HEAD. PostgreSQL-dependent tests were skipped because Docker is unavailable; provider requests were mocked and no real provider key was used. Database migration execution and live CDC interoperability remain rollout prerequisites.

Phase 2 ledger and Phase 3 optional Airflow are intentionally outside this implementation.
