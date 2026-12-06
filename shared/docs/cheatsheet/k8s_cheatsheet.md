# Cartord Kubernetes & EKS Command Cheatsheet

Every command used while deploying and operating Cartord on EKS, plus a general `kubectl` quick reference. Cluster `cartord-eks`, region `us-east-1`, namespace `cartord`.

## Contents

1. Placeholders and shell rules
2. Top `kubectl` quick reference
3. Pods on a specific node
4. `kubectl` (Cartord EKS + general reference)
5. `helm`
6. `aws` CLI
7. `eksctl`
8. `git`
9. DNS and HTTP checks (`nslookup`, `curl`)
10. Windows shell helpers
11. Safe scale-up, scale-down, and rollout routines
12. Never run these

---

## 1. Placeholders and shell rules

| Placeholder | Replace with |
|---|---|
| `NODE_NAME` | A node name such as `ip-172-31-30-160.ec2.internal` (from `kubectl get nodes`) |
| `POD_NAME` | A pod name from `kubectl get pods -n cartord` |
| `INSTANCE_ID` | An EC2 instance ID such as `i-0abc...` |
| `CERT_ARN` | The ARN of the ACM wildcard certificate |
| `GIT_SHA` | The full 40-character commit SHA of `main` |
| `ACCOUNT_ID`, `VPC_ID` | Your AWS account ID and the cluster VPC ID |

Rules that avoid the errors we hit:

- Put any value containing commas in double quotes: `--scaling-config "minSize=0,maxSize=4,desiredSize=0"`.
- Use `findstr` for filtering output. `find /c` fails in PowerShell.
- Use `git --no-pager log`, or `git log` opens a pager that swallows the next commands.
- Never use angle brackets as placeholders in Windows cmd; cmd treats `<` and `>` as redirection.
- The repo folder is `C:\Users\Ray\Documents\cartord`. Run anything using `./k8s` from there.

---

## 2. Top `kubectl` quick reference

| Command | Purpose |
|---|---|
| `kubectl get pods -n cartord` | List pods in `cartord` |
| `kubectl get deployments -n cartord` | List deployments |
| `kubectl get services -n cartord` | List services |
| `kubectl get nodes -L workload` | List cluster nodes with workload labels |
| `kubectl describe pod POD_NAME -n cartord` | Show detailed pod info and `Events:` |
| `kubectl logs POD_NAME -n cartord` | View pod logs (`--previous` for last crashed run) |
| `kubectl logs -f POD_NAME -n cartord` | Stream pod logs |
| `kubectl exec -it POD_NAME -n cartord -- /bin/sh` | Open a shell inside a container |
| `kubectl apply -f FILE.yaml` | Create or update resources from a manifest |
| `kubectl apply -k DIRECTORY` | Apply a Kustomize directory |
| `kubectl delete -f FILE.yaml` | Delete resources from a manifest |
| `kubectl delete pod POD_NAME -n cartord` | Delete a pod so its controller recreates it |
| `kubectl rollout restart deployment/DEPLOY_NAME -n cartord` | Restart a deployment |
| `kubectl rollout status deployment/DEPLOY_NAME -n cartord` | Watch deployment rollout status |
| `kubectl scale deployment/DEPLOY_NAME --replicas=COUNT -n cartord` | Scale a deployment |
| `kubectl port-forward svc/SVC_NAME LOCAL_PORT:SVC_PORT -n cartord` | Access a service locally |
| `kubectl get events -n cartord --sort-by=.lastTimestamp` | Show cluster events chronologically |
| `kubectl top pods -n cartord` | View pod CPU and memory usage |
| `kubectl top nodes` | View node CPU and memory usage |
| `kubectl config get-contexts` | List Kubernetes contexts |
| `kubectl wait --for=condition=Ready pod/POD_NAME -n cartord` | Wait for a resource to reach a condition |

---

## 3. Pods on a specific node

Find the node names first. Add `-L workload` to see the label (`general` or `monitoring`):

```powershell
kubectl get nodes -L workload
```

Only the monitoring node, or only the general nodes:

```powershell
kubectl get nodes -l workload=monitoring
kubectl get nodes -l workload=general
```

**All pods on one node, in every namespace (used when a node would not drain):**

```powershell
kubectl get pods -A -o wide --field-selector spec.nodeName=NODE_NAME
```

Same thing, but only the `cartord` namespace:

```powershell
kubectl get pods -n cartord -o wide --field-selector spec.nodeName=NODE_NAME
```

Filter the wide listing instead (works when you only remember part of the name):

```powershell
kubectl get pods -A -o wide | findstr NODE_NAME
```

The node's own view: the "Non-terminated Pods" section lists everything running on it, with CPU and memory requests, and the bottom shows allocated resources and events:

```powershell
kubectl describe node NODE_NAME
```

Show which node every pod landed on (the NODE column), and watch pods move:

```powershell
kubectl get pods -n cartord -o wide
kubectl get pods -n cartord -o wide -w
```

Show only the node name and pod name, with no extra columns:

```powershell
kubectl get pods -n cartord -o custom-columns="POD:.metadata.name,NODE:.spec.nodeName"
```

How much of a node is really used, and the busiest pods on it:

```powershell
kubectl top nodes
kubectl top pods -n cartord
```

Notes:

- `--field-selector spec.nodeName=...` needs the **exact** node name, with `.ec2.internal`.
- Pods that still appear on a node marked `SchedulingDisabled` are usually DaemonSet pods (`aws-node`, `kube-proxy`, `ebs-csi-node`, `node-exporter`) or pods blocked by a PodDisruptionBudget.
- Node names change after every scale-down and scale-up. Never hard-code them.

---

## 4. `kubectl`

### Cluster, contexts, and namespaces

```powershell
kubectl config get-contexts
kubectl config current-context
kubectl config use-context CONTEXT_NAME
kubectl config set-context --current --namespace=cartord
kubectl get ns
kubectl get nodes -L workload
kubectl get nodes -w
kubectl get pods -n kube-system
kubectl top nodes
```

### Pods and workloads

List pods in the app namespace, with node and IP, and watch live:

```powershell
kubectl get pods -n cartord
kubectl get pods -n cartord -o wide
kubectl get pods -n cartord -o wide -w
kubectl get all -n cartord
```

Explain why a pod is `Pending` or crashing. The `Events:` section at the bottom is what matters:

```powershell
kubectl describe pod POD_NAME -n cartord
```

Logs, including streaming and the crashed container's last run:

```powershell
kubectl logs POD_NAME -n cartord
kubectl logs -f POD_NAME -n cartord
kubectl logs POD_NAME -n cartord --previous
```

Open an interactive shell or run a command inside a container:

```powershell
kubectl exec -it POD_NAME -n cartord -- /bin/sh
kubectl exec deploy/debezium-connect -n cartord -- curl -s "http://localhost:8083/connectors?expand=status"
```

Restart deployments so they re-read `envFrom` secrets or pull a new image:

```powershell
kubectl rollout restart deployment auth-service inventory-service order-service payment-service ai-service search-service notification-service frontend-service -n cartord
```

Delete one pod so its controller recreates it (used once for Debezium after Kafka came up, and once for a Pending StatefulSet pod):

```powershell
kubectl delete pod -l app.kubernetes.io/name=debezium-connect -n cartord
```

### Waiting for resources

```powershell
kubectl wait --for=condition=Ready pod/POD_NAME -n cartord --timeout=120s
kubectl wait --for=condition=Available deployment/auth-service -n cartord --timeout=120s
kubectl wait --for=condition=Ready pod -l app.kubernetes.io/name=kafka -n cartord --timeout=180s
```

### StatefulSets, volumes, jobs

Read the live CPU and memory settings. `limits` print **before** `requests`:

```powershell
kubectl get sts cartord-kafka-controller elasticsearch-master -n cartord -o yaml | findstr "cpu memory"
```

Volumes and the test pod used for the gp3 check:

```powershell
kubectl get pvc,pod -n cartord
kubectl get jobs -n cartord
```

### Namespaces, apply and delete

```powershell
kubectl create namespace cartord
kubectl create namespace argocd
kubectl apply -f k8s/utils/gp3-sc.yaml
kubectl apply -f k8s/utils/pvc-test.yaml
kubectl delete -f k8s/utils/pvc-test.yaml
kubectl apply -f k8s/utils/eso-store-and-secret.yaml
kubectl apply -f k8s/utils/cartord-application.yaml
```

Run the one-off jobs (outside Helm and ArgoCD). **Do not rerun the registration job:**

```powershell
kubectl create -f k8s/jobs/seed-and-topics.yaml
kubectl create -f k8s/jobs/debezium-register.yaml
```

Server-side apply, used for the ArgoCD manifest because its ApplicationSet definition is too large for a client-side apply:

```powershell
kubectl apply -n argocd --server-side --force-conflicts -f https://raw.githubusercontent.com/argoproj/argo-cd/v3.5.7/manifests/install.yaml
```

### Networking and ingress

Load balancer controller health. The webhook must list IPs before any `helm` command after a scale-up:

```powershell
kubectl get endpoints aws-load-balancer-webhook-service -n kube-system
kubectl get deployment -n kube-system aws-load-balancer-controller
kubectl get ingressclass
```

Ingresses and the shared ALB hostname. A `PORTS` value of `80` is normal even with HTTPS on, because ALB-controller Ingresses take the certificate from an annotation:

```powershell
kubectl get ingress -n cartord
kubectl describe ingress -n cartord
```

### Secrets (never print values)

Key names and sizes only:

```powershell
kubectl describe secret cartord-secrets -n cartord
kubectl describe secret cartord-secrets -n cartord | findstr GRAFANA
```

External Secrets state. Expect `Valid` and `SecretSynced`:

```powershell
kubectl get clustersecretstore
kubectl get externalsecret -n cartord
```

### Port-forward (private access, leave running in its own terminal)

```powershell
kubectl port-forward svc/argocd-server -n argocd 8080:443
kubectl port-forward svc/grafana 3000:80 -n cartord
kubectl port-forward svc/prometheus 9090:80 -n cartord
kubectl port-forward svc/jaeger-query 16686:16686 -n cartord
```

### ArgoCD from `kubectl`

```powershell
kubectl get pods -n argocd
kubectl get application -n argocd
kubectl get application cartord -n argocd -o jsonpath="{.spec.source.targetRevision} {.spec.syncPolicy}"
kubectl delete secret argocd-initial-admin-secret -n argocd
```

Read the first admin password (prints on screen only, never paste it anywhere):

```powershell
powershell -NoProfile -Command "[Text.Encoding]::UTF8.GetString([Convert]::FromBase64String((kubectl -n argocd get secret argocd-initial-admin-secret -o jsonpath='{.data.password}')))"
```

### Inspecting, editing, and cluster maintenance

```powershell
kubectl get events -n cartord --sort-by=.lastTimestamp
kubectl rollout status deployment auth-service -n cartord
kubectl rollout history deployment auth-service -n cartord
kubectl rollout undo deployment auth-service -n cartord
kubectl edit deployment DEPLOY_NAME -n cartord
kubectl explain deployment.spec
kubectl cordon NODE_NAME
kubectl drain NODE_NAME --ignore-daemonsets --delete-emptydir-data
```

`rollout undo` is overruled by ArgoCD self-heal if the change is not in Git. `cordon` stops new pods landing on a node, and `drain` also evicts the existing ones.

---

## 5. `helm`

Render without touching the cluster (always do this before an upgrade). Count lines to check a change landed:

```powershell
cd C:\Users\Ray\Documents\cartord
helm template cartord ./k8s -n cartord -f k8s/values-dev.yaml -f k8s/values-eks.yaml -f k8s/values-monitoring.yaml
helm template cartord ./k8s -n cartord -f k8s/values-dev.yaml -f k8s/values-eks.yaml -f k8s/values-monitoring.yaml | findstr /c:"certificate-arn"
helm template cartord ./k8s -n cartord -f k8s/values-dev.yaml -f k8s/values-eks.yaml -f k8s/values-monitoring.yaml | findstr /n "PGDATA"
helm template cartord ./k8s -n cartord -f k8s/values-dev.yaml -f k8s/values-eks.yaml -f k8s/values-monitoring.yaml | findstr /n /c:"kind: Ingress"
```

Check which images the render would use (should show the pinned SHA, not `latest`):

```powershell
helm template cartord ./k8s -n cartord -f k8s/values-dev.yaml -f k8s/values-eks.yaml -f k8s/values-monitoring.yaml | findstr /c:"image: \"werayco"
```

Deploy or update. **Always pass all three values files, in this order.** Leaving out `values-monitoring.yaml` removes the monitoring pods:

```powershell
helm upgrade --install cartord ./k8s -n cartord --create-namespace -f k8s/values-dev.yaml -f k8s/values-eks.yaml -f k8s/values-monitoring.yaml
```

Release status, revision numbers and version:

```powershell
helm list -n cartord
helm version --short
```

Chart repositories:

```powershell
helm repo add traefik https://traefik.github.io/charts
helm repo update
helm search repo traefik/traefik
```

*(Those three were for the Traefik plan, which was dropped. The pattern is the same for any repo.)*

Related Helm commands:

```powershell
helm get values cartord -n cartord
helm history cartord -n cartord
helm uninstall cartord -n cartord
helm lint ./k8s
```

---

## 6. `aws` CLI

### Identity and kubeconfig

```powershell
aws sts get-caller-identity
aws eks update-kubeconfig --name cartord-eks --region us-east-1
```

### Node groups

Scale up (starts billing). Quoted values are required:

```powershell
aws eks update-nodegroup-config --cluster-name cartord-eks --nodegroup-name cartord-nodes --region us-east-1 --scaling-config "minSize=3,maxSize=4,desiredSize=3"
aws eks update-nodegroup-config --cluster-name cartord-eks --nodegroup-name cartord-monitoring --region us-east-1 --scaling-config "minSize=0,maxSize=1,desiredSize=1"
```

Scale down. `minSize` must be 0 or the group replaces any node you terminate:

```powershell
aws eks update-nodegroup-config --cluster-name cartord-eks --nodegroup-name cartord-nodes --region us-east-1 --scaling-config "minSize=0,maxSize=4,desiredSize=0"
aws eks update-nodegroup-config --cluster-name cartord-eks --nodegroup-name cartord-monitoring --region us-east-1 --scaling-config "minSize=0,maxSize=1,desiredSize=0"
```

Confirm the scaling settings took effect:

```powershell
aws eks describe-nodegroup --cluster-name cartord-eks --nodegroup-name cartord-nodes --region us-east-1 --query "nodegroup.[status,scalingConfig]"
aws eks describe-nodegroup --cluster-name cartord-eks --nodegroup-name cartord-monitoring --region us-east-1 --query "nodegroup.[status,scalingConfig]"
```

Create the monitoring group (recorded form, other arguments elided):

```powershell
aws eks create-nodegroup --cluster-name cartord-eks --nodegroup-name cartord-monitoring --region us-east-1 --scaling-config "minSize=0,maxSize=1,desiredSize=1" --labels "workload=monitoring" --taints "key=workload,value=monitoring,effect=NO_SCHEDULE" ...
```

### EC2 (leftover node check and last-resort termination)

Any instance still running, pending or shutting down in the two groups. Empty output means all nodes are gone:

```powershell
aws ec2 describe-instances --region us-east-1 --filters "Name=tag:eks:nodegroup-name,Values=cartord-nodes,cartord-monitoring" "Name=instance-state-name,Values=running,pending,shutting-down" --query "Reservations[].Instances[].InstanceId" --output text
```

**Permanent for that instance.** Only after `desiredSize` is confirmed 0 and only DaemonSet pods remain on it. Its EBS volumes keep your data:

```powershell
aws ec2 terminate-instances --instance-ids INSTANCE_ID --region us-east-1
```

### ACM (certificates)

```powershell
aws acm list-certificates --region us-east-1 --query "CertificateSummaryList[].[DomainName,Status,CertificateArn]" --output text
aws acm request-certificate --domain-name "*.devrayco.name.ng" --validation-method DNS --region us-east-1
aws acm describe-certificate --certificate-arn CERT_ARN --region us-east-1 --query "Certificate.DomainValidationOptions[0].ResourceRecord"
aws acm describe-certificate --certificate-arn CERT_ARN --region us-east-1 --query "Certificate.Status"
```

The first describe prints the validation CNAME to add in Cloudflare. If it prints `null`, wait 30 seconds and rerun it. The second should end at `"ISSUED"`.

### Secrets Manager

```powershell
aws secretsmanager create-secret --name cartord/prod/app --secret-string file://cartord-secret.json --region us-east-1
aws secretsmanager put-secret-value --secret-id cartord/prod/app --secret-string file://cartord-secret.json --region us-east-1
```

The first was reconstructed from notes and the second is used to update keys (such as CORS). The JSON file holds every production secret, so keep it outside the repo and delete it straight after use.

### Load balancers

```powershell
aws elbv2 describe-load-balancers --region us-east-1
aws elbv2 describe-listeners --load-balancer-arn LOAD_BALANCER_ARN --region us-east-1
aws elbv2 describe-ssl-policies --region us-east-1 --query "SslPolicies[].Name"
```

Use these to confirm the ALB has an HTTPS listener on 443 with the certificate and a redirect on 80, and to confirm the ALB is gone after teardown.

---

## 7. `eksctl`

Reconstructed from notes: check against your shell history.

```powershell
eksctl utils associate-iam-oidc-provider --cluster cartord-eks --region us-east-1 --approve
eksctl create iamserviceaccount --cluster cartord-eks --namespace kube-system --name aws-load-balancer-controller --attach-policy-arn arn:aws:iam::ACCOUNT_ID:policy/AWSLoadBalancerControllerIAMPolicy --approve --region us-east-1
```

The first enables IAM roles for service accounts (IRSA). The second creates the role and Kubernetes service account for the load balancer controller. The same pattern was used for the External Secrets role. The installed version was 0.232.0.

The load balancer controller itself was installed with Helm, and `region` and `vpcId` are required because pods cannot reach the instance metadata service:

```powershell
helm upgrade --install aws-load-balancer-controller eks/aws-load-balancer-controller -n kube-system --set clusterName=cartord-eks --set region=us-east-1 --set vpcId=VPC_ID --set serviceAccount.create=false --set serviceAccount.name=aws-load-balancer-controller
```

---

## 8. `git`

Where am I, and what changed? `--short` is compact, and `-sb` also shows whether the branch is ahead of GitHub:

```powershell
git branch --show-current
git status --short
git status -sb
git --no-pager branch -a
```

History and comparisons:

```powershell
git --no-pager log --oneline -8
git --no-pager log --oneline origin/main..HEAD
```

The second lists commits your branch has that `main` does not.

What is tracked, and what a committed file really contains (checks what ArgoCD will see):

```powershell
git ls-files k8s/charts
git ls-files k8s/values-eks.yaml k8s/values-dev.yaml
git --no-pager ls-files k8s/charts | findstr tgz
git --no-pager show HEAD:k8s/values-eks.yaml | findstr /n "certificate-arn wss://"
```

Commit one file only. **Never `git add .`** when unrelated files are modified:

```powershell
git add k8s/utils/cartord-application.yaml
git commit -m "add argocd application manifest for cartord"
git push
```

Fresh clone of a branch into a new folder, to render exactly what ArgoCD would:

```powershell
git clone --branch main --single-branch https://github.com/werayco/Cartord.git C:\Users\Ray\cartord-clone-test
```

Find the latest commit SHA of `main` (the tag CI puts on the Docker images):

```powershell
git ls-remote https://github.com/werayco/Cartord.git refs/heads/main
```

---

## 9. DNS and HTTP checks

### `nslookup`

Where the domain's DNS lives, and a lookup that bypasses a flaky home resolver by asking Google (`8.8.8.8`):

```powershell
nslookup -type=NS devrayco.name.ng
nslookup -type=NS devrayco.name.ng 8.8.8.8
nslookup auth.devrayco.name.ng 8.8.8.8
nslookup -type=CNAME VALIDATION_NAME.devrayco.name.ng 8.8.8.8
```

Names containing `cloudflare` mean DNS is on Cloudflare. The last one confirms the ACM validation record is publicly visible.

### `curl`

Use `curl.exe`, not `curl`, because PowerShell aliases `curl` to another command.

HTTP redirects to HTTPS (expect `301` and a `Location: https://...` header):

```powershell
curl.exe -I http://auth.devrayco.name.ng/api/v1/health
```

HTTPS works (expect `200`, no certificate error):

```powershell
curl.exe -i https://auth.devrayco.name.ng/api/v1/health
```

The frontend's runtime configuration (public URLs only, safe to read):

```powershell
curl.exe -s https://cartord.devrayco.name.ng/config.js
```

Check that a SHA-tagged image exists on Docker Hub (`200` yes, `404` no). Change the repository name for each service:

```powershell
curl.exe -s -o NUL -w "%{http_code}\n" https://hub.docker.com/v2/repositories/werayco/auth-service/tags/GIT_SHA
```

Health checks for all hosts, one at a time:

```powershell
curl.exe -i https://inventory.devrayco.name.ng/api/v1/health
curl.exe -i https://order.devrayco.name.ng/api/v1/health
curl.exe -i https://payment.devrayco.name.ng/api/v1/health
curl.exe -i https://notification.devrayco.name.ng/api/v1/health
curl.exe -i https://search.devrayco.name.ng/api/v1/health
curl.exe -i https://ai.devrayco.name.ng/api/v1/health
```

---

## 10. Windows shell helpers

```powershell
ipconfig /flushdns
dir cartord-secret.json
del cartord-secret.json
copy "C:\Users\Ray\Downloads\values-eks.yaml" "C:\Users\Ray\Documents\cartord\k8s\values-eks.yaml"
cd C:\Users\Ray\Documents\cartord
```

- `ipconfig /flushdns` clears a cached "does not exist" answer after you add a DNS record.
- `dir` and `del` on the secret JSON: the file must not exist inside the repo folder.
- `findstr /n` shows line numbers, `findstr /c:"text with spaces"` matches a phrase.
- To use two terminals in VS Code, click the `+` in the terminal panel. A `port-forward` keeps its terminal busy.

---

## 11. Safe routines

### Scale up, then verify

1. Run both scale-up commands (section 6).
2. Wait 3 to 5 minutes.
3. Check, in this order:

```powershell
kubectl get nodes -L workload
kubectl get endpoints aws-load-balancer-webhook-service -n kube-system
kubectl get pods -n cartord
```

You want 4 nodes `Ready`, the webhook listing IPs, and pods `1/1`. A few services restarting once or twice on a cold start has settled by itself every time. **Do not run any `helm` command until the webhook has endpoints.**

### Scale down, then verify

1. Run both scale-down commands (section 6).
2. Run both `describe-nodegroup` checks. `minSize` and `desiredSize` must be 0.
3. Wait about 10 minutes.
4. Run the leftover-instance check. Empty output is the goal.
5. If one instance lingers, list its pods first (section 3). Terminate only if `desiredSize` is 0 and only DaemonSet pods remain.

Still billing at zero nodes: the EKS control plane, the ALB, about 64 GiB of EBS volumes, and Secrets Manager.

### Roll out an image change through ArgoCD

1. Edit `k8s/values-eks.yaml` (the `image.tag` values).
2. Render and check the image lines (section 5).
3. Commit only that file and push (section 8). Automated sync deploys within minutes.
4. Watch it: `kubectl get pods -n cartord -w` and `kubectl get application -n argocd`.
5. Roll back with `git revert`, then push.

---

## 12. Never run these

| Command | Why not |
|---|---|
| `helm dependency update` or `helm dependency build` | Brings back the stale local `.tgz` chart copies and the old Postgres bug |
| `git add .` or `git commit -a` | Sweeps in dozens of unrelated modified files and any stray secrets |
| `kubectl create -f k8s/jobs/debezium-register.yaml` (again) | Connectors already exist in Kafka's topics. Re-running can create duplicates or errors |
| `aws ec2 terminate-instances` while `desiredSize` is above 0 | The node group simply replaces the instance |
| `helm upgrade` with fewer than all three `-f` files | Removes the monitoring pods or reverts the HTTPS settings |
| `helm upgrade` right after a scale-up, before the webhook has endpoints | Fails, because every new Service is rejected |
| Pasting `argocd-initial-admin-secret` output, `cartord-secret.json` contents or access keys into any chat or file | They are credentials |
