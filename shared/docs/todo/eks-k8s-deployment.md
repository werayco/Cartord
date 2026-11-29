# Cartord on EKS: Next-Steps Plan

Region: us-east-1. Cluster: `cartord-eks`. Domain: `devrayco.name.ng`.
Images: Docker Hub (`werayco/*`), not ECR.

## Where things stand

Done:
- [x] Cluster Active, managed node group `cartord-nodes` (m7i-flex.large, scales 0 to 3)
- [x] Add-ons healthy (VPC CNI, CoreDNS, kube-proxy, Pod Identity Agent, EBS CSI, Metrics Server)
- [x] Subnets tagged `kubernetes.io/role/elb=1`
- [x] IAM OIDC provider created
- [x] AWS Load Balancer Controller installed (2/2, with `region` and `vpcId` set)
- [x] `gp3` is the default StorageClass, and a test PVC bound, mounted and cleaned up
- [x] AWS CLI, eksctl and kubectl reconnected after the PC reformat
- [x] `cartord-init` image pushed to Docker Hub

To confirm:
- [ ] Frontend image pushed (`werayco/frontend-service:latest`)
- [ ] The 7 CI-built images exist on Docker Hub and the repos are public
- [ ] Access key pasted into chat earlier has been rotated

## What the repo review changed

- All services read one Secret, `cartord-secrets`, through `envFrom`. A single Secrets Manager JSON secret can fill it with no chart changes.
- `k8s/values.yaml` also reads `ELASTICSEARCH_PASSWORD` from that secret. It is missing from the `.env.example` files, so add it or the Elasticsearch pod will not start.
- The jobs in `k8s/jobs/` sit outside the Helm chart. ArgoCD will not deploy them.
- `seed-and-topics.yaml` line 25 uses `cartord-init:latest`. On EKS it must be `werayco/cartord-init:latest`.
- Every service chart has an Ingress template, but all are `enabled: false`. The overlay has to enable them.
- The Makefile installs with release name `cartord`. In-cluster hostnames (for example `cartord-kafka:9092`) depend on that name.
- CI pushes `:latest` and `:<commit sha>` tags for 7 services. It does not build the frontend or the init image.
- Redis and Kafka images come from `docker.io/bitnamilegacy`. Verify the tags still pull on first deploy. They get no security updates.

## Phase 0: Resume

1. Scale the node group to 3 and wait for 3 Ready nodes.
2. Confirm all images exist on Docker Hub and the repos are public.
3. Fix line 25 of `k8s/jobs/seed-and-topics.yaml` and commit it.

## Phase 1: Secrets Manager and External Secrets Operator

1. Build the JSON secret `cartord/prod/app` from the key names in the `.env.example` files, plus `ELASTICSEARCH_PASSWORD`.
   - Use in-cluster hostnames for database, Kafka, Redis and Elasticsearch values.
   - Write the multi-line `JWT_PRIVATE_KEY` with `\n` escapes.
   - Keep the working file outside the repo and never paste values into chat.
2. Create an IAM policy allowing `secretsmanager:GetSecretValue` and `DescribeSecret` on `cartord/prod/*` only.
3. Create the ESO role and service account with `eksctl create iamserviceaccount` (IRSA, reusing the existing OIDC provider).
4. Install ESO with Helm (check the current install docs first).
5. Apply a `ClusterSecretStore` with region `us-east-1` set explicitly, because pods cannot use the instance metadata service. Apply an `ExternalSecret` in namespace `cartord` that extracts the whole JSON into `cartord-secrets`.
6. Verify the ExternalSecret reports synced and the Secret has every expected key.

## Phase 2: First deploy by hand (before ArgoCD)

Debugging is easier with plain Helm than through ArgoCD.

1. Write `values-eks.yaml`:
   - Disable `glitchtip`, `jaeger`, `opentelemetry-operator`, `otel-collector`, `prometheus`, `grafana` (memory is tight).
   - Enable each service Ingress with class `alb`, `target-type: ip`, `group.name: cartord`, one host per service.
2. Run `helm template` first to catch dependency and render errors.
3. Deploy: `helm upgrade --install cartord ./k8s -n cartord --create-namespace -f k8s/values.yaml -f values-eks.yaml`.
4. Run the topics and seed job, then the Debezium registration job.
5. Check: pods Running, PVCs bound to `gp3`, ALB created, health checks passing.
6. Check how services behave without an OTLP endpoint.

## Phase 3: DNS and TLS

1. Request an ACM certificate in us-east-1 for `devrayco.name.ng` and a wildcard, using DNS validation.
2. Add the certificate ARN, HTTPS listener and redirect annotations to the Ingresses.
3. Create a CNAME for each host pointing to the ALB DNS name.
4. Add the frontend host to `ALLOW_ORIGINS` and set the frontend runtime URL variables (the frontend reads them at container start, so no rebuild is needed).

## Phase 4: ArgoCD

1. Install ArgoCD in namespace `argocd` (check the current install docs first).
2. Access the UI by `kubectl port-forward` only. Do not expose it publicly. Change the initial admin password, then delete the initial secret.
3. Commit `values-eks.yaml` to the repo. It holds no secrets, but it will expose your account ID and certificate ARN in a public repo.
4. Create an Application: path `k8s`, both values files, release name `cartord`, destination namespace `cartord`, manual sync first, automated sync once stable.
5. Keep the jobs outside ArgoCD. Run them manually once, or convert them to hooks later.
6. Image tags: `latest` never triggers a sync. Pin tags to the CI commit-SHA tags in values and bump them in git.
7. ESO manifests (`ClusterSecretStore`, `ExternalSecret`) can be adopted by a second Application later, after the CRDs exist.

## Phase 5: Hardening, cost and teardown

- Remove `AmazonEKS_CNI_Policy` from the node role once `aws-node` logs are clean.
- Delete the duplicate EBS CSI role if one exists.
- Scale the node group to 0 when not working. The control plane still bills while the cluster exists.
- Teardown order: delete the Argo Application and Ingresses first (so the ALB is removed), then Helm releases, node group, cluster, IAM roles and policies, the Secrets Manager secret, and the ACM certificate.

## Open questions

1. Where is DNS for `devrayco.name.ng` hosted (Route 53 or the registrar)? This decides how TLS validation works.
2. IRSA or Pod Identity for ESO? The default in this plan is IRSA.
3. Manual or automated ArgoCD sync? The default in this plan is manual first.