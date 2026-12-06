# Cartord on EKS: how it was deployed

Written 2026-12-07. Region `us-east-1`, cluster `cartord-eks`, domain `devrayco.name.ng`.

This guide walks through the deployment in the order it happened, with the CLI commands used at each step, the problems hit along the way, the current state, and what is still open.

## 0. How to read this

**Placeholders.** Account-specific identifiers are replaced so this file is safe to commit to a public repo.

| Placeholder | Meaning |
|---|---|
| `ACCOUNT_ID` | Your 12-digit AWS account ID |
| `VPC_ID` | The default VPC of the cluster |
| `MONITORING_SUBNET` | The single us-east-1b subnet used by the monitoring node group |
| `CERT_ARN` | ARN of the ACM wildcard certificate |
| `ALB_HOSTNAME` | DNS name of the shared Application Load Balancer |
| `GIT_SHA` | Full 40-character commit SHA of `main` that CI tagged the images with |

**Shells.** The commands were run in both Windows cmd and PowerShell. They are written to work in both. Two rules matter:

- Any value containing commas goes in double quotes, for example `--scaling-config "minSize=0,maxSize=4,desiredSize=0"`. PowerShell splits unquoted commas and the AWS CLI then fails.
- Use `findstr`, not `find /c`, when piping (`find /c` is rejected by PowerShell). Use `git --no-pager` for `git log` so a pager does not swallow the next commands.

**What is exact and what is reconstructed.** Blocks marked *Reconstructed from notes* describe steps done in earlier sessions whose exact commands were not recorded. They show the standard form of the command, so check them against your shell history before reusing them. Everything else was run and its output seen.

## 1. Architecture at a glance

```
Browser
  -> Cloudflare DNS (grey cloud, DNS only)
  -> one shared AWS ALB (HTTPS 443 with an ACM wildcard certificate, HTTP 80 redirects to 443)
       -> 9 hostnames, one Ingress each (target-type ip, straight to pod IPs)
            cartord. auth. inventory. order. payment. notification. search. ai. grafana.
EKS cluster (Kubernetes 1.36, Auto Mode off)
  node group cartord-nodes       3 x m7i-flex.large, label workload=general
  node group cartord-monitoring  1 x m7i-flex.large, label workload=monitoring, taint NoSchedule
In the cartord namespace (release "cartord", umbrella chart in k8s/):
  7 FastAPI services + frontend (nginx), Kafka, Debezium, Postgres (pgvector), Redis, Elasticsearch
  Prometheus, Grafana, Jaeger, otel-collector, kube-state-metrics (pinned to the monitoring node)
Secrets: AWS Secrets Manager (cartord/prod/app) -> External Secrets Operator -> Secret cartord-secrets
GitOps: ArgoCD (namespace argocd, port-forward access only) tracks branch main, automated sync
```

Images come from Docker Hub (`werayco/*`), not ECR. CI (GitHub Actions) builds on every push to `main`, tagging each image `latest` and the full commit SHA.

## 2. Tools and checks before starting

AWS CLI, `eksctl`, `kubectl`, `helm`, Docker Desktop, VS Code, Git.

```
aws sts get-caller-identity
aws eks update-kubeconfig --name cartord-eks --region us-east-1
kubectl get nodes -L workload
helm version --short
```

The account is on the Free Tier plan, so only free-tier-eligible instance types launch (`m7i-flex.large` works). GPU types do not, which is why a GPU node was deferred.

## 3. Phase 0: cluster and node groups

The cluster `cartord-eks` was created in the AWS console (custom configuration, EKS Auto Mode off) in the default VPC. The public subnets carry the tag `kubernetes.io/role/elb=1`, which the load balancer controller needs.

Add-ons that must be healthy: VPC CNI, CoreDNS, kube-proxy, Pod Identity Agent, EBS CSI driver, Metrics Server.

The general node group `cartord-nodes` (3 nodes, `m7i-flex.large`, 50 GiB disk, spread over three zones) was created first. The monitoring node group was created from the CLI. The recorded command, with the arguments I did not capture elided:

```
aws eks create-nodegroup --cluster-name cartord-eks --nodegroup-name cartord-monitoring --region us-east-1 --subnets MONITORING_SUBNET --scaling-config "minSize=0,maxSize=1,desiredSize=1" --labels "workload=monitoring" --taints "key=workload,value=monitoring,effect=NO_SCHEDULE" ...
```

The monitoring group uses **one subnet on purpose**. EBS volumes live in a single availability zone, so a stateful pod with a volume can only run on a node in that zone. Pinning the group to one zone means its volumes (Prometheus, Grafana) always have a node to land on.

Verify:

```
aws eks describe-nodegroup --cluster-name cartord-eks --nodegroup-name cartord-nodes --region us-east-1 --query "nodegroup.[status,scalingConfig]"
aws eks describe-nodegroup --cluster-name cartord-eks --nodegroup-name cartord-monitoring --region us-east-1 --query "nodegroup.[status,scalingConfig]"
kubectl get nodes -L workload
```

## 4. Phase 1: OIDC, storage and the load balancer controller

> Reconstructed from notes: check against your shell history.

IAM OIDC provider (enables IAM roles for service accounts, IRSA):

```
eksctl utils associate-iam-oidc-provider --cluster cartord-eks --region us-east-1 --approve
```

Default storage class `gp3`, then a test volume that is mounted and cleaned up:

```
kubectl apply -f k8s/utils/gp3-sc.yaml
kubectl apply -f k8s/utils/pvc-test.yaml
kubectl get pvc,pod
kubectl delete -f k8s/utils/pvc-test.yaml
```

AWS Load Balancer Controller (Helm chart 1.14.0, 2 replicas, in `kube-system`). Its IAM policy is `AWSLoadBalancerControllerIAMPolicy`, attached to a role that `eksctl` created for the service account. The `region` and `vpcId` values **are required**, because pods cannot read the EC2 instance metadata service on these nodes:

```
eksctl create iamserviceaccount --cluster cartord-eks --namespace kube-system --name aws-load-balancer-controller --attach-policy-arn arn:aws:iam::ACCOUNT_ID:policy/AWSLoadBalancerControllerIAMPolicy --approve --region us-east-1
helm repo add eks https://aws.github.io/eks-charts
helm repo update
helm upgrade --install aws-load-balancer-controller eks/aws-load-balancer-controller -n kube-system --set clusterName=cartord-eks --set region=us-east-1 --set vpcId=VPC_ID --set serviceAccount.create=false --set serviceAccount.name=aws-load-balancer-controller
kubectl get deployment -n kube-system aws-load-balancer-controller
kubectl get ingressclass
```

## 5. Phase 2: secrets (Secrets Manager and External Secrets Operator)

All services read one Kubernetes Secret, `cartord-secrets`, through `envFrom`. That Secret is filled from a single AWS Secrets Manager JSON secret, `cartord/prod/app` (originally 55 keys, now 57 keys with `GRAFANA_ADMIN_USER` and `GRAFANA_ADMIN_PASSWORD`).

1. **Generate the JSON.** `shared/init_scripts/make_cartord_secret.py` reads `shared/compose_files/.env.k8s` and generates fresh Postgres, JWT, Fernet and delegation secrets. The output file holds every production secret, so keep it **outside the repo** and delete it right after upload.
2. **Create the secret** (reconstructed from notes):

```
aws secretsmanager create-secret --name cartord/prod/app --secret-string file://cartord-secret.json --region us-east-1
del cartord-secret.json
```

3. **IAM for ESO.** Policy `CartordESOSecretsReadPolicy` allows four read actions on `arn:aws:secretsmanager:us-east-1:ACCOUNT_ID:secret:cartord/prod/*` only. Role `CartordEksESORole` is bound to service account `external-secrets/external-secrets` (IRSA).
4. **Install ESO** (chart 2.15.0, reconstructed from notes):

```
helm repo add external-secrets https://charts.external-secrets.io
helm repo update
helm upgrade --install external-secrets external-secrets/external-secrets -n external-secrets --create-namespace --version 2.15.0 --set serviceAccount.create=false --set serviceAccount.name=external-secrets
```

5. **Store and ExternalSecret.** `k8s/utils/eso-store-and-secret.yaml` holds a `ClusterSecretStore` named `aws-secretsmanager` (apiVersion `external-secrets.io/v1`, region `us-east-1`) and an `ExternalSecret` named `cartord-secrets` in namespace `cartord` (`dataFrom: extract: key: cartord/prod/app`, refresh 1h):

```
kubectl create namespace cartord
kubectl apply -f k8s/utils/eso-store-and-secret.yaml
kubectl get clustersecretstore
kubectl get externalsecret -n cartord
kubectl describe secret cartord-secrets -n cartord
```

Expect the store `Valid`, the ExternalSecret `SecretSynced`, and 57 keys in the Secret (`55` initially, plus `GRAFANA_ADMIN_USER` and `GRAFANA_ADMIN_PASSWORD`). `describe secret` prints key names and sizes only, never values.

## 6. Phase 3: first deploy of the application chart

The `k8s/` folder is a Helm umbrella chart. Layered values files, in this order:

| File | Purpose |
|---|---|
| `values-dev.yaml` | The real base values |
| `values-eks.yaml` | EKS overlay: ALB Ingresses, HTTPS annotations, frontend URLs, Kafka and Elasticsearch resource sizes, monitoring disabled |
| `values-monitoring.yaml` | Re-enables Prometheus, Grafana, Jaeger and otel-collector and pins them to the monitoring node |

The release name must be `cartord`, because in-cluster hostnames (for example `cartord-kafka:9092`, `cartord-postgres:5432`) depend on it.

Render first, then deploy:

```
cd C:\Users\Ray\Documents\cartord
helm template cartord ./k8s -n cartord -f k8s/values-dev.yaml -f k8s/values-eks.yaml -f k8s/values-monitoring.yaml
helm upgrade --install cartord ./k8s -n cartord --create-namespace -f k8s/values-dev.yaml -f k8s/values-eks.yaml -f k8s/values-monitoring.yaml
```

Then run the two one-off jobs. They sit outside the chart and ArgoCD does not manage them:

```
kubectl create -f k8s/jobs/seed-and-topics.yaml
kubectl create -f k8s/jobs/debezium-register.yaml
kubectl get jobs -n cartord
```

The seed job creates 10 Kafka topics and 102 products. The registration job creates 5 Debezium outbox connectors (order, inventory, payment, chat, auth). Do **not** rerun the registration job: connector configs live in Kafka's own topics and survive restarts.

Confirm the connectors:

```
kubectl exec deploy/debezium-connect -n cartord -- curl -s "http://localhost:8083/connectors?expand=status"
```

Each should report `"state":"RUNNING"` for the connector and its task.

## 7. Phase 4: the monitoring node

Prometheus, Grafana, Jaeger (all-in-one), otel-collector and kube-state-metrics each carry `nodeSelector: workload: monitoring` plus a toleration for the `workload=monitoring:NoSchedule` taint. The taint keeps application pods off that node. The node-exporter DaemonSet tolerates all taints, so it runs on all four nodes, which is intended.

Always pass **all three** values files on every upgrade. `values-eks.yaml` alone disables the monitoring components.

Grafana is exposed at `https://grafana.devrayco.name.ng` through the shared ALB (`grafana:` ingress in `values-eks.yaml`, `healthcheck-path: /api/health`). Prometheus and Jaeger stay private because neither has built-in authentication — reach them through tunnels when needed:

```
kubectl port-forward svc/prometheus 9090:80 -n cartord
kubectl port-forward svc/jaeger-query 16686:16686 -n cartord
kubectl get pods -n cartord -o wide
```

Grafana's admin credentials come from `cartord-secrets` (`GRAFANA_ADMIN_USER`, `GRAFANA_ADMIN_PASSWORD`) through `grafana.admin.existingSecret` in `values-monitoring.yaml`. The earlier setup let Helm generate a random password on every render, which showed up as a permanent diff once ArgoCD was in place.

Grafana data sources configured:
- **`Prometheus`** (`http://prometheus:80`) — provisioned automatically by `values-dev.yaml`.
- **`jaeger`** (`http://jaeger-query:16686`) — added in the Grafana UI (persisted on Grafana's 2Gi PVC).

## 8. Phase 5: DNS and HTTPS

The first design used Traefik with Let's Encrypt behind an NLB. It was dropped in favour of the existing ALB with an ACM certificate. Reasons: Traefik's built-in ACME keeps certificates in a file on an EBS volume and cannot run as multiple replicas, the volume adds another zone pin on the front door, and ACM renews by itself with no rate limits.

DNS is on **Cloudflare**. All records are **DNS only (grey cloud)**, so browsers talk straight to the ALB, which holds the certificate.

**1. Request a wildcard certificate** (covers every subdomain, not the bare domain):

```
aws acm list-certificates --region us-east-1 --query "CertificateSummaryList[].[DomainName,Status,CertificateArn]" --output text
aws acm request-certificate --domain-name "*.devrayco.name.ng" --validation-method DNS --region us-east-1
aws acm describe-certificate --certificate-arn CERT_ARN --region us-east-1 --query "Certificate.DomainValidationOptions[0].ResourceRecord"
```

**2. Prove ownership.** In Cloudflare (DNS, Records, Add record) create the validation CNAME that command printed: type `CNAME`, the name and target exactly as given (Cloudflare adds the domain suffix), proxy status DNS only. **Keep this record forever.** ACM uses it to renew.

```
nslookup -type=CNAME VALIDATION_NAME.devrayco.name.ng 8.8.8.8
aws acm describe-certificate --certificate-arn CERT_ARN --region us-east-1 --query "Certificate.Status"
```

Wait for `"ISSUED"`.

**3. Create the 8 app records** (DNS only): `cartord`, `auth`, `inventory`, `order`, `payment`, `notification`, `search`, `ai`, each a CNAME to `ALB_HOSTNAME`. Test by name before enabling HTTPS:

```
curl.exe -i http://auth.devrayco.name.ng/api/v1/health
```

If a lookup fails, use `nslookup HOST 8.8.8.8` or run `ipconfig /flushdns`. A home resolver can cache "does not exist".

**4. Switch HTTPS on in `values-eks.yaml`.** Every one of the 8 Ingresses gets the same annotations, because they share one ALB through the `cartord` group and differing values could conflict:

```yaml
alb.ingress.kubernetes.io/listen-ports: '[{"HTTP":80},{"HTTPS":443}]'
alb.ingress.kubernetes.io/certificate-arn: "CERT_ARN"
alb.ingress.kubernetes.io/ssl-redirect: "443"
```

In the same change, the frontend URLs flip from `http://` to `https://` and `ws://` to `wss://`. Once port 80 redirects, an `http://` call from an HTTPS page would be blocked by the browser. The `ai` Ingress keeps `idle_timeout.timeout_seconds=300`, which is an ALB-wide setting, for the websocket.

**5. Render, then upgrade.** Before any `helm` command after a scale-up, the controller's webhook must have endpoints, or the upgrade fails:

```
kubectl get endpoints aws-load-balancer-webhook-service -n kube-system
helm template cartord ./k8s -n cartord -f k8s/values-dev.yaml -f k8s/values-eks.yaml -f k8s/values-monitoring.yaml | findstr /c:"certificate-arn"
helm upgrade --install cartord ./k8s -n cartord -f k8s/values-dev.yaml -f k8s/values-eks.yaml -f k8s/values-monitoring.yaml
helm list -n cartord
```

The render originally showed 8 `certificate-arn` lines (now 9 after adding the `grafana` Ingress in `values-eks.yaml`). The initial HTTPS upgrade reached **revision 7**.

**6. Test:**

```
curl.exe -I http://auth.devrayco.name.ng/api/v1/health
curl.exe -i https://auth.devrayco.name.ng/api/v1/health
curl.exe -s https://cartord.devrayco.name.ng/config.js
```

Results: http returns `301` to `https://auth.devrayco.name.ng:443/...`, https returns `200` with no certificate warning, and `config.js` shows the `https://` and `wss://` URLs. Note that `kubectl get ingress` still shows `PORTS 80`. That is normal for ALB-controller Ingresses, which take the certificate from an annotation, so that column proves nothing either way.

## 9. Phase 6: ArgoCD

ArgoCD makes Git the source of truth: it watches a branch and makes the cluster match it. Because it downloads the repo itself, first render a **fresh clone** to catch anything that only works on your PC:

```
git clone --branch main --single-branch https://github.com/werayco/Cartord.git C:\Users\Ray\cartord-clone-test
cd C:\Users\Ray\cartord-clone-test
helm template cartord ./k8s -n cartord -f k8s/values-dev.yaml -f k8s/values-eks.yaml -f k8s/values-monitoring.yaml | findstr /n "PGDATA"
helm template cartord ./k8s -n cartord -f k8s/values-dev.yaml -f k8s/values-eks.yaml -f k8s/values-monitoring.yaml | findstr /n /c:"kind: Ingress"
```

Expect one `PGDATA` line (the fixed Postgres chart, not a stale copy) and 9 Ingresses (8 application services plus `grafana`).

**Install** (v3.5.7, pinned as the docs recommend, applied server-side because the ApplicationSet CRD is too large for a client-side apply):

```
kubectl create namespace argocd
kubectl apply -n argocd --server-side --force-conflicts -f https://raw.githubusercontent.com/argoproj/argo-cd/v3.5.7/manifests/install.yaml
kubectl get pods -n argocd
```

- `--server-side` sends the whole manifest to the API server, which does the comparing, instead of storing a giant `last-applied-configuration` annotation.
- `--force-conflicts` lets the apply take ownership of fields another tool previously set. It is harmless on a fresh install.

**Access** only through a tunnel, never publicly. Leave the first command running and use a second terminal:

```
kubectl port-forward svc/argocd-server -n argocd 8080:443
powershell -NoProfile -Command "[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String((kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath='{.data.password}')))"
```

Open `https://localhost:8080` (click through the self-signed certificate warning, which is expected on a localhost tunnel) and log in as `admin`. Never paste that password anywhere. Then change the password under User Info, Update Password, and **only after** the new password works, delete the first-password secret:

```
kubectl delete secret argocd-initial-admin-secret -n argocd
```

**The Application** lives in `k8s/utils/cartord-application.yaml` and was applied with:

```
kubectl apply -f k8s/utils/cartord-application.yaml
kubectl get application -n argocd
```

It points at `github.com/werayco/Cartord`, branch **`main`**, path `k8s`, the three values files in order, release name `cartord`, destination namespace `cartord`. It now has automated sync on:

```
{"automated":{"prune":false,"selfHeal":true}}
```

- **Every commit to `main` deploys by itself.** To change what runs, change Git.
- **`selfHeal: true`** reverts manual `kubectl` edits to managed resources.
- **`prune: false`** means ArgoCD never deletes resources. Something removed from the chart stays in the cluster until you delete it.

Check it at any time:

```
kubectl get application cartord -n argocd
kubectl get application cartord -n argocd -o jsonpath="{.spec.source.targetRevision} {.spec.syncPolicy}"
```

The two jobs stay outside ArgoCD. The ESO manifests could later be adopted by a second Application.

## 10. Day-to-day operations

### Scale up (starts billing for 4 nodes)

```
aws eks update-nodegroup-config --cluster-name cartord-eks --nodegroup-name cartord-nodes --region us-east-1 --scaling-config "minSize=3,maxSize=4,desiredSize=3"
aws eks update-nodegroup-config --cluster-name cartord-eks --nodegroup-name cartord-monitoring --region us-east-1 --scaling-config "minSize=0,maxSize=1,desiredSize=1"
```

Wait 3 to 5 minutes, then check:

```
kubectl get nodes -L workload
kubectl get endpoints aws-load-balancer-webhook-service -n kube-system
kubectl get pods -n cartord
```

You want 4 nodes `Ready`, webhook endpoints listed, and pods `1/1`. A few services restarting once or twice right after a cold start has happened every time and settled by itself.

### Scale down (nothing is deleted)

```
aws eks update-nodegroup-config --cluster-name cartord-eks --nodegroup-name cartord-nodes --region us-east-1 --scaling-config "minSize=0,maxSize=4,desiredSize=0"
aws eks update-nodegroup-config --cluster-name cartord-eks --nodegroup-name cartord-monitoring --region us-east-1 --scaling-config "minSize=0,maxSize=1,desiredSize=0"
aws eks describe-nodegroup --cluster-name cartord-eks --nodegroup-name cartord-nodes --region us-east-1 --query "nodegroup.[status,scalingConfig]"
aws eks describe-nodegroup --cluster-name cartord-eks --nodegroup-name cartord-monitoring --region us-east-1 --query "nodegroup.[status,scalingConfig]"
```

Both groups must show `minSize` 0 and `desiredSize` 0. If `minSize` is above 0 the group replaces any terminated node. Wait about 10 minutes, then look for leftovers:

```
aws ec2 describe-instances --region us-east-1 --filters "Name=tag:eks:nodegroup-name,Values=cartord-nodes,cartord-monitoring" "Name=instance-state-name,Values=running,pending,shutting-down" --query "Reservations[].Instances[].InstanceId" --output text
```

Empty output means every node is gone. If the last node hangs (usually draining on a PodDisruptionBudget), check what is on it first:

```
kubectl get pods -A -o wide --field-selector spec.nodeName=NODE_NAME
```

Only after `desiredSize` is confirmed 0, and only if nothing but DaemonSet pods remain, terminate it. This is permanent for the instance, though the EBS volumes keep your data:

```
aws ec2 terminate-instances --instance-ids INSTANCE_ID --region us-east-1
```

**What still bills at zero nodes:** the EKS control plane, the ALB, about 64 GiB of EBS volumes (Elasticsearch 30, Kafka 8, Postgres 8, Redis 8, Prometheus 8, Grafana 2), and Secrets Manager. ACM public certificates are free.

### Useful checks

```
kubectl get pods -n cartord -o wide
kubectl describe pod POD_NAME -n cartord
kubectl logs POD_NAME -n cartord --previous
kubectl top nodes
kubectl get ingress -n cartord
helm list -n cartord
kubectl get sts cartord-kafka-controller elasticsearch-master -n cartord -o yaml | findstr "cpu memory"
```

In that last output, `limits` print **before** `requests`.

## 11. Problems hit and how they were fixed

| Symptom | Cause | Fix |
|---|---|---|
| Postgres refused to start on its EBS volume | The volume root holds `lost+found`, so `initdb` refused the mount point | Added `env: PGDATA=/var/lib/postgresql/data/pgdata` in `k8s/charts/postgres/templates/statefulset.yaml` |
| Helm rendered old chart versions | `k8s/charts/` held both each local chart folder and a stale `<chart>-0.1.0.tgz` from `helm dependency update` | Deleted the 10 local `.tgz` files. **Never run `helm dependency update` or `build`**, or they return. Remote chart `.tgz` files (redis, kafka, elasticsearch, prometheus and so on) must stay |
| Kafka and Elasticsearch `Pending` after a scale-up | Their EBS volumes are pinned to one zone, and chart default CPU requests (Elasticsearch 1 CPU, Kafka 500m) did not fit the crowded node in that zone | Lowered requests (Elasticsearch 500m and 2Gi, Kafka 250m and 1Gi, limits 1000m and 750m). Did not recur on later scale-ups |
| `helm upgrade` failed right after a scale-up | The load balancer controller's webhook had no endpoints, so every new Service was rejected | Wait until `kubectl get endpoints aws-load-balancer-webhook-service -n kube-system` lists IPs |
| Debezium crash-looped | It needs Kafka | Wait for Kafka `1/1`, then `kubectl delete pod -l app.kubernetes.io/name=debezium-connect -n cartord` once |
| Scale-down "worked" but a node came back | Unquoted commas in `--scaling-config` broke in PowerShell, so `desiredSize` stayed above 0 | Quote the value |
| ArgoCD showed a permanent diff on Grafana | The Grafana chart generates a random admin password on every render | `grafana.admin.existingSecret` pointing at `cartord-secrets`, then deleted old unused `Secret/grafana` |
| Grafana rejected the new `cartord-secrets` password on login | `grafana.db` on the 2Gi PVC kept the initial password from first boot; `GF_SECURITY_ADMIN_PASSWORD` only seeds an empty DB | Ran `kubectl exec -n cartord deploy/grafana -- grafana cli admin reset-admin-password <password>` |
| Grafana Ingress schema mismatch | Upstream `grafana` chart uses `ingressClassName` and flat `hosts: [...]` + `path`/`pathType` instead of `className` and `hosts: [{host, paths}]` | Used the upstream `grafana` chart schema (`ingressClassName: alb`, `hosts: [grafana.devrayco.name.ng]`, `path: /`, `pathType: Prefix`) in `values-eks.yaml` |
| Editor Find and Replace changed more than intended | Regex search matched a second file | Replace in one file only, or deliver the whole file |
| Several services restarted after a cold start | Not diagnosed. Likely a startup race with the database or Kafka (a guess, not confirmed) | They settle without action. Check `--previous` logs if the counts keep climbing |

## 12. Current state

**Done and verified**
- Cluster, both node groups, add-ons, load balancer controller, ESO with 57 synced keys (`cartord/prod/app` includes `GRAFANA_ADMIN_USER` and `GRAFANA_ADMIN_PASSWORD`).
- Application running with all pods `1/1`, 5 Debezium connectors `RUNNING`.
- HTTPS live on the shared ALB for all 8 app hosts plus `https://grafana.devrayco.name.ng`, http redirects to https, `config.js` shows `https` and `wss` URLs.
- ArgoCD v3.5.7 installed, admin password changed, initial secret deleted.
- The Application tracks `main` with automated sync (`prune: false`, `selfHeal: true`), and synced `89834d7` (`add ALB ingress for grafana`) automatically.
- Grafana credentials come from `cartord-secrets` (PVC DB password synced via `grafana cli`), with `Prometheus` (`http://prometheus:80`) and `jaeger` (`http://jaeger-query:16686`) datasources configured.
- CI is green on `main`, and 8 of 9 images were confirmed to have a SHA-tagged copy on Docker Hub.
- Chaos, resilience, and security test playbook documented in `shared/docs/todo/chaos-and-resilience-test-plan.md`.

**Open**
1. **Pin image tags.** Deployments use `:latest`, which never triggers an ArgoCD diff. A `values-eks.yaml` that adds `image.tag: GIT_SHA` for the 8 services was generated but not yet rendered locally or committed. Because auto-sync is on, pushing it rolls all 8 services within minutes. Commit only that file, watch `kubectl get pods -n cartord -w`, and roll back with `git revert` if needed.
2. **`cartord-init` SHA tag** returned no result in the Docker Hub check. Re-check before the seed job is used again.
3. **Prometheus and Jaeger access.** Keep Prometheus and Jaeger private on `kubectl port-forward` (neither has built-in auth). Also rotate `GRAFANA_ADMIN_PASSWORD` in AWS Secrets Manager + via `grafana cli` since Grafana is now public on `https://grafana.devrayco.name.ng`.
4. **Tighten CORS.** `ALLOW_ORIGINS` (from the secret) is probably `*`. Set it to `https://cartord.devrayco.name.ng` with `aws secretsmanager put-secret-value`, force an ESO sync, and restart the deployments, because `envFrom` is read only at pod start.
5. **Run chaos/resilience & browser tests** on `https://cartord.devrayco.name.ng` (login, product list, MFA, email, AI chat websocket, plus Saga / Circuit Breaker / Auth tests in `shared/docs/todo/chaos-and-resilience-test-plan.md`).
6. **Verify the rollout of recently merged code** (the AI admin guardrail and circuit breaker changes) by checking the running image tags after pinning.
7. **Housekeeping:**
   - Rotate the AWS access key for the CLI user if not done, and confirm app keys were rotated before the secret was generated.
   - Remove `AmazonEKS_CNI_Policy` from the node role once `aws-node` logs are clean, and delete the duplicate EBS CSI role if one exists.
   - Fix the Makefile (`values.yaml` should be `values-dev.yaml`).
   - Set `repository: ""` for the local dependencies in `Chart.yaml` so the stale-copy bug cannot return.
   - Add `__pycache__/` to `.gitignore`.
   - Optionally add a second ArgoCD Application for the ESO manifests, and revisit `prune: false`.
8. **Deferred:** a GPU node for a self-hosted LLM. It needs a Paid plan and a quota increase for G and VT instances, and costs several times all other nodes together.

## 13. Teardown order

Order matters, because some resources keep billing or block deletion.

1. Delete the ArgoCD Application, so it stops re-creating things. With `prune: false` it will not delete the resources for you.
2. Delete all Ingresses so the controller removes the ALB. Verify:

```
aws elbv2 describe-load-balancers --region us-east-1
```

3. `helm uninstall cartord -n cartord`, then delete the PVCs. EBS volumes survive `helm uninstall` and keep billing until the PVCs are deleted.
4. Delete both node groups, then the cluster.
5. Delete the IAM roles and policies created for the project (cluster, node, EBS CSI, load balancer controller, ESO), the OIDC provider, and the Secrets Manager secret `cartord/prod/app` (it has a recovery window).
6. Delete the ACM certificate and the Cloudflare records, including the validation CNAME.