# Production GlitchTip

GlitchTip runs at `https://errors.devrayco.name.ng` through the shared EKS ALB and its ACM wildcard certificate. Cloudflare must have a DNS-only CNAME named `errors` pointing to the same ALB as the application domains.

The existing GlitchTip Helm dependency is pinned to chart 9.0.1, with image 6.2.3 explicitly selected in `k8s/value-prod.yaml`. The single web replica includes its background worker and runs on the monitoring node. It uses the existing PostgreSQL instance's dedicated `glitchtip` database, owned by `glitchtip_app`, and Redis logical database 2. This shares the cluster's database and Redis availability; it is not a separate highly available installation.

## Secrets and first login

AWS Secrets Manager `cartord/prod/glitchtip` contains the database connection, application key, Redis connection, and initial `ADMIN_EMAIL` / `ADMIN_PASSWORD`. Retrieve the administrator credentials privately from the AWS console and change the password after signing in. The stored bootstrap password is an initial credential; changing the password in GlitchTip does not update that AWS field.

External Secrets Operator creates two Kubernetes Secrets: `glitchtip-secrets` supplies runtime settings, and `glitchtip-bootstrap` supplies administrator credentials only to the migration job. Credentials are not stored in Git.

Argo CD applies the ExternalSecrets at sync wave -2, then the versioned migration job at wave -1, before exposing the web service. The job migrates the schema, creates the administrator only if absent, and marks that administrator's email verified. It does not reset an existing administrator's password.

`ENABLE_USER_REGISTRATION=false` and `ENABLE_SOCIAL_APPS_USER_REGISTRATION=false` disable subsequent public signups. The administrator is created before the ingress, closing the first-user registration window. Organization creation is restricted to administrators. Email delivery is disabled with Django's dummy email backend until a production email provider is configured.

## Operations

```powershell
kubectl get application cartord -n argocd
kubectl get externalsecret glitchtip-secrets glitchtip-bootstrap -n cartord
kubectl get job glitchtip-migrate-6-2-3 -n cartord
kubectl rollout status deployment/glitchtip-web -n cartord
```

The ALB and Kubernetes probes use `/_health/`. Error retention is set to 30 days. Error records are stored in PostgreSQL, so include the `glitchtip` database in backup and restore procedures.

For an image upgrade, review the release's migration requirements and back up the database before changing the pinned image tag. The tag forms part of the migration job name, so a new version receives a new migration job before rollout. Argo CD pruning remains disabled; completed migration jobs from older versions require explicit cleanup.

Backend project DSNs belong in the `GLITCHTIP_*_DSN` keys of `cartord/prod/app`. The in-cluster ingest address is `http://glitchtip-web`; use project keys from this production database, not the local development instance. After updating those keys, force the existing ExternalSecret to refresh and restart the affected application deployments.
