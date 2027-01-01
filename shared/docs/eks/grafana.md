# Cartord observability

The existing `cartord` dashboard is available at `https://grafana.devrayco.name.ng/d/advgrst/cartord`. Its JSON is managed in `k8s/dashboards/cartord.json` and mounted through the `cartord-grafana-dashboards` ConfigMap. Production Helm values provision the dashboard and both existing data sources, preserving their UIDs.

Prometheus scrapes `/api/v1/metrics` from all seven services. The dashboard provides a service filter, scrape reachability, request rates, HTTP 5xx rates, latency, process memory, slow routes, and errors over the selected time range. Request and latency panels exclude health, readiness, and metrics endpoints. Scrape reachability is not a full application dependency check. Idle services have no latency estimate. The existing duration histogram has finite buckets at 0.1, 0.5, and 1 second, so p95 is approximate and cannot accurately represent durations above one second. HTTP panels do not measure individual WebSocket messages or Kafka processing.

OpenTelemetry traces flow through `otel-collector:4317` to `jaeger-collector:4317`. Grafana's existing `jaeger` data source queries `http://jaeger-query:16686`. Use the dashboard's **Explore Jaeger traces** link, select a service, and run a search to inspect spans. Jaeger continues to use memory storage, and traces disappear on restart. Its history is capped at 2,000 traces with `--memory.max-traces=2000` after the previously unlimited store exhausted the pod's 512 MiB memory limit during verification. This bounds trace count, not memory bytes; large traces and concurrent searches can still require more memory.

Argo CD deploys these resources from `main` using `k8s/value-prod.yaml`. Grafana reloads dashboard files every 30 seconds. Data-source and provider changes are applied when its deployment rolls out. Removing a dashboard file does not delete the stored dashboard. UI edits are allowed, but later Git changes to the dashboard file replace those edits; copy intended UI changes back into Git.

The rollout retains the Grafana persistent volume and does not reset administrator credentials. GlitchTip remains the separate exception tracking system.
