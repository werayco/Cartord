# Cartord on EKS: complete setup and deployment guide

Last updated 2026-12-07. Region `us-east-1`, cluster `cartord-eks`, domain `devrayco.name.ng`.

This guide covers everything from the AWS account to a running, HTTPS-enabled application managed by ArgoCD. It follows the order things were built:

- **Part 1, foundation:** account and access, network, IAM roles, cluster, add-ons, node groups, `kubectl`.
- **Part 2, platform and application:** storage, load balancer controller, secrets, Helm deploy, monitoring node, DNS and HTTPS, ArgoCD.
- **Part 3, operations:** scaling, daily checks, problems and fixes, concepts, open items, teardown.

## Contents

**Part 1: Foundation**
1. Overview
2. Placeholders and shell rules
3. Account and access
4. Networking
5. IAM roles
6. Creating the cluster
7. Add-ons and Pod Identity
8. Node groups
9. kubectl access

**Part 2: Platform and application**

10. OIDC, storage and the load balancer controller
11. Secrets: Secrets Manager and External Secrets Operator
12. First deploy of the application chart
13. The monitoring node
14. The shared ALB, DNS and HTTPS
15. ArgoCD

**Part 3: Operations**

16. Scaling up and down
17. Everyday checks, including pods on a specific node
18. Problems hit and how they were fixed
19. Concepts cheat sheet
20. Current state and open items
21. Teardown
22. Sources

---

# Part 1: Foundation

## 1. Overview

`cartord-eks` is a running EKS cluster with the Cartord application deployed on it, served over HTTPS through one shared Application Load Balancer, and managed from Git by ArgoCD.

| Item | Value |
| --- | --- |
| Region | us-east-1 |
| Cluster | `cartord-eks`, Kubernetes 1.36, EKS Auto Mode off |
| Network | Default VPC, three public subnets (us-east-1b, 1c, 1d) |
| Node groups | `cartord-nodes`: 3 × `m7i-flex.large`, label `workload=general`. `cartord-monitoring`: 1 × `m7i-flex.large`, label `workload=monitoring`, tainted `NoSchedule`, one subnet only. Both Amazon Linux 2023 (x86\_64), 50 GiB disk, On-Demand |
| Add-ons | VPC CNI, CoreDNS, kube-proxy, EKS Pod Identity Agent, Amazon EBS CSI Driver, Metrics Server |
| In-cluster platform | AWS Load Balancer Controller, External Secrets Operator, ArgoCD |
| IAM roles | `cartordEksClusterRole`, `cartordEksNodeRole`, `AmazonEKS_CNI_PodIdentityRole`, `AmazonEKS_EBS_CSI_DriverRole`, plus IRSA roles for the load balancer controller (`AWSLoadBalancerControllerIAMPolicy`) and External Secrets (`CartordEksESORole`) |
| Application | Helm release `cartord` (umbrella chart in `k8s/`), namespace `cartord`. Images from Docker Hub (`werayco/*`). Managed by ArgoCD, branch `main`, automated sync |
| Public hosts | `cartord.` (frontend), `auth.`, `inventory.`, `order.`, `payment.`, `notification.`, `search.`, `ai.` under `devrayco.name.ng` |
| DNS and TLS | Cloudflare DNS (DNS only, grey cloud). ACM wildcard certificate `*.devrayco.name.ng` on the ALB |
| CLI access | IAM user `rayco-cli` plus an EKS access entry (check with `aws sts get-caller-identity`) |
| Billing that never stops | The EKS control plane, about $0.10 per hour ($2.40 per day), while the cluster exists. Also the ALB, EBS volumes and Secrets Manager. Worker nodes cost nothing at desired size 0 |

### Architecture

```
Browser
  -> Cloudflare DNS (grey cloud, DNS only)
  -> one shared AWS ALB (HTTPS 443 with an ACM wildcard certificate, HTTP 80 redirects to 443)
       -> 8 hostnames, one Ingress each (target-type ip, straight to pod IPs)
EKS cluster
  node group cartord-nodes       3 nodes, workload=general
  node group cartord-monitoring  1 node, workload=monitoring, taint NoSchedule
In the cartord namespace (release "cartord", umbrella chart in k8s/):
  7 FastAPI services + frontend (nginx), Kafka, Debezium, Postgres (pgvector), Redis, Elasticsearch
  Prometheus, Grafana, Jaeger, otel-collector, kube-state-metrics (pinned to the monitoring node)
Secrets: AWS Secrets Manager (cartord/prod/app) -> External Secrets Operator -> Secret cartord-secrets
GitOps: ArgoCD (namespace argocd, port-forward access only) tracks branch main
CI: GitHub Actions builds 9 images on every push to main (tags: latest and the full commit SHA)
```

## 2. Placeholders and shell rules

Account-specific identifiers are replaced with placeholders so this file is safe to commit to a public repo.

| Placeholder | Replace with |
| --- | --- |
| `ACCOUNT_ID` | Your 12-digit AWS account ID |
| `VPC_ID` | The default VPC of the cluster |
| `SUBNET_1B`, `SUBNET_1C`, `SUBNET_1D` | The three default subnet IDs (from `aws ec2 describe-subnets`) |
| `CERT_ARN` | ARN of the ACM wildcard certificate |
| `ALB_HOSTNAME` | DNS name of the shared Application Load Balancer |
| `LOAD_BALANCER_ARN` | ARN of that load balancer |
| `GIT_SHA` | Full 40-character commit SHA of `main` that CI tagged the images with |
| `NODE_NAME`, `POD_NAME`, `INSTANCE_ID` | Names from `kubectl get nodes`, `kubectl get pods`, or EC2 |

Commands were run in both Windows cmd and PowerShell, so they are written to work in both:

- Put any value containing commas in **double quotes**: `--scaling-config "minSize=0,maxSize=4,desiredSize=0"`. PowerShell splits unquoted commas and the AWS CLI then fails. This once left a node group at the wrong desired size and a terminated node came back.
- Never use angle brackets as placeholders in commands. cmd reads `<` and `>` as redirection. That is why placeholders here are uppercase words.
- Use `findstr` for filtering, not `find /c`, which PowerShell rejects.
- Use `git --no-pager log`, or a pager opens and swallows the next commands.
- Use `curl.exe`, not `curl`, because PowerShell aliases `curl`.
- The repo folder is `C:\Users\Ray\Documents\cartord`. Run anything using `./k8s` from there.

**Exact versus reconstructed.** Blocks marked *Reconstructed from notes* describe steps done in earlier sessions whose exact commands were not recorded. They show the standard form, so check them against your shell history before reusing them.

## 3. Account and access

The AWS account is on the Free Tier plan, and the console login is the root user, so the CLI runs as a separate IAM user.

- **Free Tier plan:** only free-tier-eligible EC2 instance types launch. This blocked the first node group (section 8). GPU types are not eligible, so a GPU node would need a Paid plan and a quota increase for "Running On-Demand G and VT instances".
- **Root user:** the IAM users list was empty, so the console session is the root user. The identity that creates a cluster is the only one with Kubernetes admin access by default, and that identity was root.
- **CLI user:** IAM user `rayco-cli` has `AdministratorAccess` and an access key for the CLI. Root access keys are not used.

Setup steps on Windows:

1. Install the tools: `winget install Amazon.AWSCLI`, then `kubectl`, `helm` and `eksctl`.
2. In IAM, open Users, then Create user, name it `rayco-cli`, leave console access off, attach `AdministratorAccess`.
3. Open the user, Security credentials, Create access key, choose Command Line Interface. Copy the key ID and secret straight away, because the secret is shown once.
4. Run `aws configure` with region `us-east-1` and output `json`.
5. Run `aws sts get-caller-identity`. It must show your account and the `rayco-cli` ARN.
6. In the EKS console, open `cartord-eks`, then Access, then Create access entry. Choose `rayco-cli`, type Standard, and attach `AmazonEKSClusterAdminPolicy` with Cluster scope. Without this, `kubectl` returns `Unauthorized`.

Keep the access key out of chats, screenshots and Git. If a key was ever pasted anywhere, rotate it.

```
aws sts get-caller-identity
```

## 4. Networking

The cluster uses the account's default VPC and its three default subnets, which the console preselected.

| Subnet | Availability Zone | CIDR |
| --- | --- | --- |
| `SUBNET_1B` | us-east-1b | 172.31.80.0/20 |
| `SUBNET_1C` | us-east-1c | 172.31.16.0/20 |
| `SUBNET_1D` | us-east-1d | 172.31.32.0/20 |

**Why EKS needs a VPC and subnets**

- Worker nodes are EC2 instances, and each lives in a subnet.
- The VPC CNI gives every pod a real VPC IP address from the node's subnet.
- The control plane places network interfaces in at least two subnets in different zones.
- Load balancers and EBS volumes are bound to subnets and zones.

**Public subnets.** The default subnets are public, and nodes receive public IPs. That lets them reach the cluster endpoint and pull images without a NAT gateway. An earlier plan used a CloudFormation VPC with private subnets and NAT gateways, which costs more per hour. We chose the default VPC instead.

**Subnet tags for the load balancer.** The AWS Load Balancer Controller finds subnets by tag. Internet-facing load balancers need `kubernetes.io/role/elb = 1` on the public subnets. Without it the Ingress exists but no ALB appears, and the controller logs `unable to resolve at least 2 qualified subnets`.

```
aws ec2 create-tags --region us-east-1 --resources SUBNET_1B SUBNET_1C SUBNET_1D --tags Key=kubernetes.io/role/elb,Value=1
aws ec2 describe-subnets --region us-east-1 --subnet-ids SUBNET_1B --query "Subnets[0].Tags"
```

Confirmed: all three subnets carry the tag, and the ALB exists. An alternative is the annotation `alb.ingress.kubernetes.io/subnets` on each Ingress.

## 5. IAM roles

Four roles exist for the cluster itself. Two are created before the cluster and two are Pod Identity roles for add-ons. Two more (IRSA) are added in Part 2.

| Role | Trusted principal | Permissions | Used by |
| --- | --- | --- | --- |
| `cartordEksClusterRole` | `eks.amazonaws.com` | `AmazonEKSClusterPolicy` | The EKS control plane |
| `cartordEksNodeRole` | `ec2.amazonaws.com` | `AmazonEKSWorkerNodePolicy`, `AmazonEC2ContainerRegistryPullOnly`, `AmazonEKS_CNI_Policy` | Worker node EC2 instances |
| `AmazonEKS_CNI_PodIdentityRole` | `pods.eks.amazonaws.com` | `AmazonEKS_CNI_Policy` | `aws-node` (VPC CNI) pods |
| `AmazonEKS_EBS_CSI_DriverRole` | `pods.eks.amazonaws.com` | `AmazonEBSCSIDriverPolicy` | EBS CSI controller pods |

**Trust policy versus permissions.** The trust policy says who may assume the role. The attached policies say what the role can do. They are separate, and both must be right.

**Creating the cluster and node roles (IAM console)**

1. Roles, Create role, AWS service, use case EKS, then EKS - Cluster. It attaches `AmazonEKSClusterPolicy`. Name it `cartordEksClusterRole`.
2. Create role again, AWS service, use case EC2. Attach `AmazonEKSWorkerNodePolicy`, `AmazonEC2ContainerRegistryPullOnly` and `AmazonEKS_CNI_Policy`. Name it `cartordEksNodeRole`.

**Node role mistakes that were fixed**

- The node role had been created with a Pod Identity trust (`pods.eks.amazonaws.com`) instead of EC2. Nodes cannot use a role that EC2 is not allowed to assume, so the trust policy was edited to the AWS service `ec2.amazonaws.com`.
- At one point the role showed 0 attached permission policies. A node group launched from it would have failed to join the cluster, so the three policies above were attached before creating the node group.

The cluster role and the node role must be different roles.

## 6. Creating the cluster

The cluster was created in the console with Custom configuration and EKS Auto Mode off. Quick configuration turns Auto Mode on, which changes how compute, storage and load balancers work. The Helm values in this guide assume a managed node group, the EBS CSI driver and the AWS Load Balancer Controller.

| Wizard page | Choice |
| --- | --- |
| Configuration | Custom configuration, Use EKS Auto Mode off |
| Name | `cartord-eks` |
| Cluster IAM role | `cartordEksClusterRole` |
| Kubernetes version | 1.36 (versions 1.35 to 1.37 were in standard support when chosen; 1.34 leaves standard support on December 2, 2026) |
| Support type | Standard |
| Cluster access | Defaults, so the creator keeps admin access |
| Networking | Default VPC, the three preselected subnets, IPv4, public endpoint |
| Observability | Skipped, because control-plane logs cost money |
| Add-ons | Defaults plus Pod Identity Agent, EBS CSI Driver and Metrics Server (section 7) |

Creation takes 10 to 15 minutes. You cannot add nodes until the status is Active. The cluster stays at "Nodes 0" until a node group exists, and the add-ons show Degraded in that state. The optional Node monitoring agent was skipped.

## 7. Add-ons and Pod Identity

Six add-ons run in `kube-system`. Two of them hold AWS permissions through EKS Pod Identity, and the other four need no role.

| Add-on | Version seen | AWS role | Service account |
| --- | --- | --- | --- |
| Amazon VPC CNI | v1.22.4-eksbuild.14 | `AmazonEKS_CNI_PodIdentityRole` | `aws-node` |
| Amazon EBS CSI Driver | v1.68.1-eksbuild.1 | `AmazonEKS_EBS_CSI_DriverRole` | `ebs-csi-controller-sa` |
| EKS Pod Identity Agent | v1.4.1-eksbuild.3 | Not required | none |
| CoreDNS | v1.14.7-eksbuild.35 | Not required | none |
| kube-proxy | v1.36.0-eksbuild.65 | Not required | none |
| Metrics Server | n/a | Not required | none |

No Kubernetes service account was created by hand for these. The add-ons create `aws-node` and `ebs-csi-controller-sa`. A **Pod Identity association** links one namespace and service account to one IAM role, and the console creates it when you pick a role in the add-on settings.

**EBS CSI driver.** It creates EBS volumes for PersistentVolumeClaims, which Postgres, Kafka, Elasticsearch, Redis, Prometheus and Grafana need. The wizard offered to create the role and it was accepted. Both controller pods run 6/6 once nodes exist. The default StorageClass is `gp3`, and a test volume bound, mounted and was cleaned up (section 10). An unused duplicate EBS CSI role may exist in IAM, so check and delete it.

**VPC CNI.** The `aws-node` DaemonSet runs on every node. It keeps a warm pool of IP addresses per node by calling the EC2 API to attach network interfaces and assign private IPs, then hands those IPs to new pods. It needs `AmazonEKS_CNI_Policy` to do that. There are two ways to supply it:

- **Fallback (what the cluster started with).** With the add-on role left as "Not set", `aws-node` uses the node role's credentials from the instance metadata service. This works because the node role carries `AmazonEKS_CNI_Policy`.
- **Dedicated role (added later).** Only the CNI pods hold the permission. When an association exists, `aws-node` uses it and does not fall back.

During cluster creation the add-on role was set by mistake to the node role, then the cluster role. The final review showed VPC CNI as "Not set", and the cluster was created that way.

**Creating `AmazonEKS_CNI_PodIdentityRole`.** The "EKS - Pod Identity" use case did not appear in the role wizard, so Custom trust policy was used:

```json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": { "Service": "pods.eks.amazonaws.com" },
      "Action": ["sts:AssumeRole", "sts:TagSession"]
    }
  ]
}
```

1. Create role, Custom trust policy, paste the JSON, attach `AmazonEKS_CNI_Policy`, name it `AmazonEKS_CNI_PodIdentityRole`.
2. In EKS, open `cartord-eks`, Add-ons, Amazon VPC CNI, Edit. Under Pod Identity choose that role and save.
3. The Pod Identities count on the cluster overview goes up by one.
4. On a cluster that already has nodes, restart the pods:

```
kubectl rollout restart daemonset aws-node -n kube-system
```

`AmazonEKS_CNI_Policy` was kept on the node role as a safety net. Once the logs show no `AccessDenied`, it can be removed from the node role:

```
kubectl logs -n kube-system -l k8s-app=aws-node --tail=20
```

## 8. Node groups

### The first node group failed

The first node group failed because the account is on the Free Tier plan and `m5.xlarge` is not a free-tier-eligible instance type. The second attempt, with `m7i-flex.large`, worked.

| Attempt | Instance type | Scaling | Disk | Result |
| --- | --- | --- | --- | --- |
| 1 | `m5.xlarge` | 3 / 3 / 6 | 100 GiB | `CREATE_FAILED` after about 30 minutes |
| 2 | `m7i-flex.large` | 3 / 3 / 4 (min / desired / max) | 50 GiB | Active, 3 nodes Ready about 2 minutes after creation |

**What the failure looked like**

- The node group stayed on Creating with Health issues at 0.
- EC2 showed no instances. (The list was filtered to `running`, which also hides pending and terminated ones.)
- The Auto Scaling group name was blank on the node group's Details tab.

**How the cause was found**

1. EC2, Auto Scaling Groups, open the `eks-cartord-nodes-...` group, Activity tab. Every launch attempt was Failed with: `InvalidParameterCombination - The specified instance type is not eligible for Free Tier.`
2. `aws eks describe-nodegroup` later confirmed it with `CREATE_FAILED` and the issue code `AsgInstanceLaunchFailures`.
3. The first guess, an EC2 vCPU quota limit, was wrong.

**Picking an eligible type.** This command lists them:

```
aws ec2 describe-instance-types --region us-east-1 --filters Name=free-tier-eligible,Values=true --query "InstanceTypes[*].[InstanceType,VCpuInfo.DefaultVCpus,MemoryInfo.SizeInMiB]" --output table
```

| Type | vCPU | Memory (MiB) | Architecture |
| --- | --- | --- | --- |
| `m7i-flex.large` | 2 | 8192 | x86\_64 |
| `c7i-flex.large` | 2 | 4096 | x86\_64 |
| `t3.small` | 2 | 2048 | x86\_64 |
| `t3.micro` | 2 | 1024 | x86\_64 |
| `t4g.small`, `t9g.small`, `t8i.small` | 2 | 2048 | t4g, t9g: ARM. t8i: not checked |
| `t4g.micro`, `t9g.micro`, `t8i.micro` | 2 | 1024 | t4g, t9g: ARM. t8i: not checked |

`m7i-flex.large` was chosen: the most memory, and x86, so the existing Docker images run. The `t4g` and `t9g` families are ARM and would need ARM images.

**The fix.** A failed node group cannot be repaired, and instance types cannot be edited later. Delete it, wait until it disappears, then create a new one:

```
aws eks delete-nodegroup --cluster-name cartord-eks --nodegroup-name cartord-nodes --region us-east-1
aws eks create-nodegroup --cluster-name cartord-eks --nodegroup-name cartord-nodes --region us-east-1 --node-role arn:aws:iam::ACCOUNT_ID:role/cartordEksNodeRole --subnets SUBNET_1B SUBNET_1C SUBNET_1D --instance-types m7i-flex.large --ami-type AL2023_x86_64_STANDARD --capacity-type ON_DEMAND --disk-size 50 --scaling-config "minSize=3,maxSize=4,desiredSize=3"
kubectl get nodes --watch
```

After that, `aws-node`, `kube-proxy`, `ebs-csi-node` and `eks-pod-identity-agent` run on each node, and the CoreDNS, EBS CSI controller and Metrics Server pods move from Pending to Running. These nodes carry the label `workload=general` (how that label was added was not recorded).

### The monitoring node group

A second node group, `cartord-monitoring`, holds Prometheus, Grafana, Jaeger and the otel-collector, so monitoring cannot starve the application. It uses the same instance spec as the first group, plus a label, a taint and **one subnet only**:

```
aws eks create-nodegroup --cluster-name cartord-eks --nodegroup-name cartord-monitoring --region us-east-1 --node-role arn:aws:iam::ACCOUNT_ID:role/cartordEksNodeRole --subnets SUBNET_1B --instance-types m7i-flex.large --ami-type AL2023_x86_64_STANDARD --capacity-type ON_DEMAND --disk-size 50 --scaling-config "minSize=0,maxSize=1,desiredSize=1" --labels "workload=monitoring" --taints "key=workload,value=monitoring,effect=NO_SCHEDULE"
```

(Assembled from the recorded arguments: the subnet, scaling, label and taint were recorded, and the rest repeats the first group.)

- **One subnet on purpose.** EBS volumes live in a single availability zone, so a stateful pod with a volume can only run on a node in that zone. Pinning this group to one zone means the Prometheus and Grafana volumes always have a node to land on.
- **The taint** `workload=monitoring:NoSchedule` repels every pod that does not carry a matching toleration, which keeps application pods off this node. A taint never evicts pods already running.

```
aws eks describe-nodegroup --cluster-name cartord-eks --nodegroup-name cartord-nodes --region us-east-1 --query "nodegroup.[status,scalingConfig,health.issues]"
aws eks describe-nodegroup --cluster-name cartord-eks --nodegroup-name cartord-monitoring --region us-east-1 --query "nodegroup.[status,scalingConfig,health.issues]"
kubectl get nodes -L workload
```

### Capacity

Three general nodes give 6 vCPUs and 24 GiB, with about 21 GiB usable. That is tight for Kafka, Elasticsearch, Postgres and the services together, which is why the monitoring stack has its own node and why Kafka and Elasticsearch CPU requests were lowered (section 18).

## 9. kubectl access

`kubectl` connects from the Windows machine through the cluster's public endpoint, using the AWS CLI identity.

```
aws eks update-kubeconfig --region us-east-1 --name cartord-eks
kubectl config get-contexts
kubectl get svc
kubectl get nodes
```

- `update-kubeconfig` adds a context named `arn:aws:eks:us-east-1:ACCOUNT_ID:cluster/cartord-eks`.
- `kubectl get svc` returns the `kubernetes` ClusterIP service (10.100.0.1), which proves authentication and reachability.
- `kubectl get nodes` returns `No resources found` until a node group exists.

**If you get `Unauthorized`.** The CLI identity is not the one that created the cluster and has no access entry. In the EKS console, open the cluster, then Access, then Create access entry. Add the IAM principal with `AmazonEKSClusterAdminPolicy` at Cluster scope.

**If the connection times out.** Check the cluster's Networking tab for public endpoint access.

**CloudShell alternative.** AWS CloudShell is already signed in as the console identity, but `kubectl`, `helm` and `eksctl` must be installed there and Docker builds do not work.

---

# Part 2: Platform and application

## 10. OIDC, storage and the load balancer controller

> Reconstructed from notes: check against your shell history.

**IAM OIDC provider** (enables IAM roles for service accounts, IRSA):

```
aws iam list-open-id-connect-providers
eksctl utils associate-iam-oidc-provider --cluster cartord-eks --region us-east-1 --approve
```

**Default storage class `gp3`**, then a test volume that is mounted and cleaned up:

```
kubectl apply -f k8s/utils/gp3-sc.yaml
kubectl apply -f k8s/utils/pvc-test.yaml
kubectl get sc
kubectl get pvc,pod
kubectl delete -f k8s/utils/pvc-test.yaml
```

**AWS Load Balancer Controller** (Helm chart 1.14.0, 2 replicas, in `kube-system`). Its IAM policy is `AWSLoadBalancerControllerIAMPolicy`, attached to a role that `eksctl` created for the service account. The `region` and `vpcId` values **are required**, because pods cannot read the EC2 instance metadata service on these nodes:

```
eksctl create iamserviceaccount --cluster cartord-eks --namespace kube-system --name aws-load-balancer-controller --attach-policy-arn arn:aws:iam::ACCOUNT_ID:policy/AWSLoadBalancerControllerIAMPolicy --approve --region us-east-1
helm repo add eks https://aws.github.io/eks-charts
helm repo update
helm upgrade --install aws-load-balancer-controller eks/aws-load-balancer-controller -n kube-system --set clusterName=cartord-eks --set region=us-east-1 --set vpcId=VPC_ID --set serviceAccount.create=false --set serviceAccount.name=aws-load-balancer-controller
kubectl get deployment -n kube-system aws-load-balancer-controller
kubectl get ingressclass
```

Expect the deployment 2/2 and an IngressClass named `alb`.

**Why this matters later.** With the controller down, its admission webhook rejects every new Service, so `helm upgrade` fails. After any scale-up, wait until the webhook has endpoints before running `helm`:

```
kubectl get endpoints aws-load-balancer-webhook-service -n kube-system
```

## 11. Secrets: Secrets Manager and External Secrets Operator

All services read one Kubernetes Secret, `cartord-secrets`, through `envFrom`. That Secret is filled from a single AWS Secrets Manager JSON secret, `cartord/prod/app` (55 keys, including `ELASTICSEARCH_PASSWORD`, `GRAFANA_ADMIN_USER` and `GRAFANA_ADMIN_PASSWORD`).

1. **Generate the JSON.** `shared/init_scripts/make_cartord_secret.py` reads `shared/compose_files/.env.k8s` and generates fresh Postgres, JWT, Fernet and delegation secrets. The output file holds every production secret, so keep it **outside the repo** and delete it right after upload.
2. **Create the secret** (reconstructed from notes):

```
aws secretsmanager create-secret --name cartord/prod/app --secret-string file://cartord-secret.json --region us-east-1
del cartord-secret.json
```

To change a value later, use `put-secret-value`, then force an External Secrets sync and restart the deployments (`envFrom` is read only at pod start):

```
aws secretsmanager put-secret-value --secret-id cartord/prod/app --secret-string file://cartord-secret.json --region us-east-1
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

Expect the store `Valid`, the ExternalSecret `SecretSynced`, and 55 keys in the Secret. `describe secret` prints key names and sizes only, never values.

## 12. First deploy of the application chart

The `k8s/` folder is a Helm umbrella chart. Layered values files, in this order:

| File | Purpose |
| --- | --- |
| `values-dev.yaml` | The real base values |
| `values-eks.yaml` | EKS overlay: ALB Ingresses, HTTPS annotations, frontend URLs, Kafka and Elasticsearch resource sizes, monitoring disabled |
| `values-monitoring.yaml` | Re-enables Prometheus, Grafana, Jaeger and otel-collector and pins them to the monitoring node |

The release name must be `cartord`, because in-cluster hostnames (for example `cartord-kafka:9092`, `cartord-postgres:5432`, `cartord-redis-master:6379`) depend on it.

**Images and CI.** Every service chart uses a Docker Hub image `werayco/<service>:<tag>`, not ECR. The GitHub Actions workflow runs a Semgrep scan, then builds and pushes 9 images (7 services, the frontend and `cartord-init`) on every push to `main`, tagging each `latest` and the full commit SHA, then runs a Trivy scan. Nodes are x86 and the images are linux/amd64.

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

**Two chart fixes that must stay in Git:**

- **Postgres on EBS.** `env: PGDATA=/var/lib/postgresql/data/pgdata` in `k8s/charts/postgres/templates/statefulset.yaml`, because the EBS volume root contains `lost+found` and `initdb` refuses a non-empty mount point.
- **No stale chart archives.** `k8s/charts/` must not contain `<local-chart>-0.1.0.tgz` files. The remote chart archives (redis, kafka, elasticsearch, prometheus and so on) must stay. Never run `helm dependency update` or `build`.

## 13. The monitoring node

Prometheus, Grafana, Jaeger (all-in-one), otel-collector and kube-state-metrics each carry `nodeSelector: workload: monitoring` plus a toleration for the `workload=monitoring:NoSchedule` taint. The node-exporter DaemonSet tolerates all taints, so it runs on all four nodes, which is intended.

Always pass **all three** values files on every upgrade. `values-eks.yaml` alone disables the monitoring components.

Nothing in monitoring is public. Reach it through tunnels:

```
kubectl port-forward svc/grafana 3000:80 -n cartord
kubectl port-forward svc/prometheus 9090:80 -n cartord
```

Grafana's admin credentials come from `cartord-secrets` (`GRAFANA_ADMIN_USER`, `GRAFANA_ADMIN_PASSWORD`) through `grafana.admin.existingSecret` in `values-monitoring.yaml`. The earlier setup let Helm generate a random password on every render, which showed up as a permanent diff once ArgoCD was in place.

## 14. The shared ALB, DNS and HTTPS

### Design decision

The first design used Traefik with Let's Encrypt behind an NLB. It was dropped in favour of the existing ALB with an ACM certificate. Reasons: Traefik's built-in ACME keeps certificates in a file on an EBS volume and cannot run as multiple replicas, the volume adds another zone pin on the front door, and ACM renews by itself with no rate limits.

### How the ALB is configured

We never create the ALB by hand. The load balancer controller builds and updates it from annotations on the 8 Ingresses in `values-eks.yaml`. Every Ingress carries the same annotations, because they share one ALB through the `cartord` group and differing values could conflict.

| Annotation | What it does |
| --- | --- |
| `scheme: internet-facing` | Puts the ALB on the public internet |
| `target-type: ip` | Sends traffic straight to pod IPs, skipping the node and kube-proxy |
| `group.name: cartord` | Merges all 8 Ingresses into one shared ALB |
| `listen-ports: '[{"HTTP":80},{"HTTPS":443}]'` | Opens both ports |
| `certificate-arn: "CERT_ARN"` | Attaches the ACM wildcard certificate to the 443 listener |
| `ssl-redirect: "443"` | Makes the port 80 listener redirect to HTTPS (the port must also appear in `listen-ports`) |
| `healthcheck-path` | The URL the ALB pings: `/api/v1/health` for services, `/` for the frontend |
| `load-balancer-attributes: idle_timeout.timeout_seconds=300` (on `ai`) | Keeps the AI websocket alive. This is an ALB-wide setting, so it applies to every host |

**One request, start to finish**

1. **DNS.** Cloudflare answers the CNAME with the ALB hostname (grey cloud, so Cloudflare never touches the traffic).
2. **TLS.** The browser connects on 443, the ALB shows the ACM certificate, and encryption ends at the ALB.
3. **Rule matching.** The ALB reads the `Host` header and picks the rule built from that Ingress's `hosts:` entry.
4. **To the pod.** The ALB forwards plain HTTP to a pod IP in the target group and health-checks each pod, dropping unhealthy ones. Traffic between the ALB and the pod is plain HTTP inside the VPC, so pods never need certificates.
5. **Back out.** The pod replies and the ALB encrypts the reply.

### DNS is on Cloudflare

DNS for `devrayco.name.ng` is on Cloudflare (free plan), not Route 53. All records are **DNS only (grey cloud)**, so browsers talk straight to the ALB, which holds the certificate. If Cloudflare proxying is ever turned on, its SSL mode must be Full (strict), and the redirect, certificate and websocket behaviour need rechecking.

### Request and validate the certificate

A wildcard covers every subdomain but not the bare domain.

```
aws acm list-certificates --region us-east-1 --query "CertificateSummaryList[].[DomainName,Status,CertificateArn]" --output text
aws acm request-certificate --domain-name "*.devrayco.name.ng" --validation-method DNS --region us-east-1
aws acm describe-certificate --certificate-arn CERT_ARN --region us-east-1 --query "Certificate.DomainValidationOptions[0].ResourceRecord"
```

If the describe prints `null`, wait 30 seconds and rerun it. In Cloudflare (DNS, Records, Add record) create the validation CNAME it printed: type `CNAME`, the name and target exactly as given without the trailing dot (Cloudflare adds the domain suffix), proxy status DNS only. **Keep this record forever.** ACM uses it to renew the certificate.

```
nslookup -type=CNAME VALIDATION_NAME.devrayco.name.ng 8.8.8.8
aws acm describe-certificate --certificate-arn CERT_ARN --region us-east-1 --query "Certificate.Status"
```

Wait for `"ISSUED"` (a few minutes). This is the same idea as an HTTP or DNS challenge: AWS looks for its own code in your DNS and concludes you control the domain.

### Create the 8 app records

In Cloudflare create 8 CNAME records, each DNS only, each pointing at `ALB_HOSTNAME`: `cartord`, `auth`, `inventory`, `order`, `payment`, `notification`, `search`, `ai`. Test by name:

```
curl.exe -i http://auth.devrayco.name.ng/api/v1/health
```

If a lookup fails, use `nslookup HOST 8.8.8.8` or run `ipconfig /flushdns`. A home resolver can cache "does not exist".

### Switch HTTPS on

In `values-eks.yaml`, every Ingress gets the three HTTPS annotations from the table above. In the same change, the frontend URLs flip from `http://` to `https://` and `ws://` to `wss://`, because once port 80 redirects, an `http://` call from an HTTPS page would be blocked by the browser.

Before any `helm` command after a scale-up, check the webhook has endpoints (section 10). Then render, check, and upgrade:

```
helm template cartord ./k8s -n cartord -f k8s/values-dev.yaml -f k8s/values-eks.yaml -f k8s/values-monitoring.yaml | findstr /c:"certificate-arn"
helm upgrade --install cartord ./k8s -n cartord -f k8s/values-dev.yaml -f k8s/values-eks.yaml -f k8s/values-monitoring.yaml
helm list -n cartord
```

The render should show 8 `certificate-arn` lines. The upgrade reached **revision 7**.

### Test

```
curl.exe -I http://auth.devrayco.name.ng/api/v1/health
curl.exe -i https://auth.devrayco.name.ng/api/v1/health
curl.exe -s https://cartord.devrayco.name.ng/config.js
```

Results: http returns `301` to `https://auth.devrayco.name.ng:443/...`, https returns `200` with no certificate warning, and `config.js` shows the `https://` and `wss://` URLs. `kubectl get ingress` still shows `PORTS 80`. That is normal for ALB-controller Ingresses, which take the certificate from an annotation, so that column proves nothing either way.

### Verify the ALB from the AWS side

Not yet run. These are read-only:

```
aws elbv2 describe-load-balancers --region us-east-1 --query "LoadBalancers[].[LoadBalancerName,LoadBalancerArn,Scheme,DNSName]" --output text
aws elbv2 describe-listeners --load-balancer-arn LOAD_BALANCER_ARN --region us-east-1 --query "Listeners[].[Port,Protocol,DefaultActions[0].Type]" --output text
aws elbv2 describe-load-balancer-attributes --load-balancer-arn LOAD_BALANCER_ARN --region us-east-1 --query "Attributes[?Key=='idle_timeout.timeout_seconds']"
```

Expect one load balancer, port 80 with a redirect action, port 443 with HTTPS and a forward action, and an idle timeout of 300. No `ssl-policy` annotation is set, so the ALB uses the controller's default security policy. To list the available ones: `aws elbv2 describe-ssl-policies --region us-east-1 --query "SslPolicies[].Name"`.

## 15. ArgoCD

ArgoCD makes Git the source of truth: it watches a branch and makes the cluster match it. Because it downloads the repo itself, first render a **fresh clone** to catch anything that only works on your PC:

```
git clone --branch main --single-branch https://github.com/werayco/Cartord.git C:\Users\Ray\cartord-clone-test
cd C:\Users\Ray\cartord-clone-test
helm template cartord ./k8s -n cartord -f k8s/values-dev.yaml -f k8s/values-eks.yaml -f k8s/values-monitoring.yaml | findstr /n "PGDATA"
helm template cartord ./k8s -n cartord -f k8s/values-dev.yaml -f k8s/values-eks.yaml -f k8s/values-monitoring.yaml | findstr /n /c:"kind: Ingress"
git ls-files k8s/Chart.lock
kubectl top nodes
```

Expect one `PGDATA` line (the fixed Postgres chart, not a stale copy), 8 Ingresses, a committed `Chart.lock`, and plenty of free CPU and memory.

**Install** (v3.5.7, pinned as the docs recommend, applied server-side because the ApplicationSet CRD is too large for a client-side apply):

```
kubectl create namespace argocd
kubectl apply -n argocd --server-side --force-conflicts -f https://raw.githubusercontent.com/argoproj/argo-cd/v3.5.7/manifests/install.yaml
kubectl get pods -n argocd
```

- `--server-side` sends the whole manifest to the API server, which does the comparing, instead of storing a giant `last-applied-configuration` annotation.
- `--force-conflicts` lets the apply take ownership of fields another tool previously set. It is harmless on a fresh install.

Expect 7 pods, all `1/1 Running`.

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

It points at `github.com/werayco/Cartord`, branch **`main`**, path `k8s`, the three values files in order, release name `cartord`, destination namespace `cartord`. Automated sync is on:

```
{"automated":{"prune":false,"selfHeal":true}}
```

- **Every commit to `main` deploys by itself.** To change what runs, change Git.
- **`selfHeal: true`** reverts manual `kubectl` edits to managed resources.
- **`prune: false`** means ArgoCD never deletes resources. Something removed from the chart stays in the cluster until you delete it.

```
kubectl get application cartord -n argocd
kubectl get application cartord -n argocd -o jsonpath="{.spec.source.targetRevision} {.spec.syncPolicy}"
```

The two jobs stay outside ArgoCD. The ESO manifests could later be adopted by a second Application.

**Image tags.** The charts default to `tag: "latest"`, which never changes in Git, so ArgoCD would not see a new image. Pinning each service to the CI commit SHA (`image.tag: GIT_SHA` under the 8 services in `values-eks.yaml`) makes an image change a visible Git diff and gives a rollback button. Check the tag exists first (`200` yes, `404` no):

```
curl.exe -s -o NUL -w "%{http_code}\n" https://hub.docker.com/v2/repositories/werayco/auth-service/tags/GIT_SHA
```

Render and check the image lines, then commit only that file. Because auto-sync is on, the push rolls all 8 services within minutes:

```
helm template cartord ./k8s -n cartord -f k8s/values-dev.yaml -f k8s/values-eks.yaml -f k8s/values-monitoring.yaml | findstr /c:"image: \"werayco"
git add k8s/values-eks.yaml
git commit -m "pin service images to ci commit sha"
git push
kubectl get pods -n cartord -w
```

Roll back with `git revert`, then push.

---

# Part 3: Operations

## 16. Scaling up and down

Scaling a node group to 0 stops the compute cost, but the EKS control plane keeps billing until the cluster is deleted.

| Item | Billing behaviour |
| --- | --- |
| EKS control plane | About $0.10 per hour, always, while the cluster exists |
| Worker nodes | Per hour while running; zero at desired size 0 |
| Node EBS volumes (50 GiB each) | While the instances exist |
| Public IPv4 addresses on nodes | Per hour while the instances run |
| Application EBS volumes (about 64 GiB: Elasticsearch 30, Kafka 8, Postgres 8, Redis 8, Prometheus 8, Grafana 2) | Always, until the PVCs are deleted |
| ALB and Secrets Manager | Always, while they exist |

ACM public certificates are free.

### Scale up (starts billing for 4 nodes)

Always scale **both** groups. Quoted values are required:

```
aws eks update-nodegroup-config --cluster-name cartord-eks --nodegroup-name cartord-nodes --region us-east-1 --scaling-config "minSize=3,maxSize=4,desiredSize=3"
aws eks update-nodegroup-config --cluster-name cartord-eks --nodegroup-name cartord-monitoring --region us-east-1 --scaling-config "minSize=0,maxSize=1,desiredSize=1"
```

Wait 3 to 5 minutes, then check, in this order:

```
kubectl get nodes -L workload
kubectl get endpoints aws-load-balancer-webhook-service -n kube-system
kubectl get pods -n cartord
```

You want 4 nodes `Ready`, the webhook listing IPs, and pods `1/1`. A few services restarting once or twice right after a cold start has settled by itself every time. **Do not run any `helm` command until the webhook has endpoints.**

Note that on a fresh node, every image is pulled again. With `:latest` tags, that means the newest code goes live on a scale-up, which is another reason to pin tags to commit SHAs.

### Scale down (nothing is deleted)

`minSize` must be 0, or the group replaces any node you terminate:

```
aws eks update-nodegroup-config --cluster-name cartord-eks --nodegroup-name cartord-nodes --region us-east-1 --scaling-config "minSize=0,maxSize=4,desiredSize=0"
aws eks update-nodegroup-config --cluster-name cartord-eks --nodegroup-name cartord-monitoring --region us-east-1 --scaling-config "minSize=0,maxSize=1,desiredSize=0"
aws eks describe-nodegroup --cluster-name cartord-eks --nodegroup-name cartord-nodes --region us-east-1 --query "nodegroup.[status,scalingConfig]"
aws eks describe-nodegroup --cluster-name cartord-eks --nodegroup-name cartord-monitoring --region us-east-1 --query "nodegroup.[status,scalingConfig]"
```

Both groups must show `minSize` 0 and `desiredSize` 0. Wait about 10 minutes, then look for leftovers:

```
aws ec2 describe-instances --region us-east-1 --filters "Name=tag:eks:nodegroup-name,Values=cartord-nodes,cartord-monitoring" "Name=instance-state-name,Values=running,pending,shutting-down" --query "Reservations[].Instances[].InstanceId" --output text
```

Empty output means every node is gone.

### When the last node gets stuck draining

When scaling to 0, one node can stay at `Ready,SchedulingDisabled` for a long time.

1. EKS cordons a node and drains it before the Auto Scaling group terminates it.
2. CoreDNS, the EBS CSI controller and Metrics Server each run two replicas, protected by PodDisruptionBudgets that allow one unavailable pod at a time.
3. EKS evicts one replica of each from the last node. The replacements stay `Pending`, because no other node can take them.
4. With one replica already down, each budget shows `ALLOWED DISRUPTIONS 0`. The second replica can never be evicted, so the drain waits indefinitely.

The node group itself is already `ACTIVE` with `desiredSize: 0`. To check what is holding the node:

```
kubectl get pdb -A
kubectl get pods -A -o wide --field-selector spec.nodeName=NODE_NAME
```

If only DaemonSet pods and the stuck system pods remain (nothing like Postgres, Kafka or Elasticsearch still terminating), the instance can be terminated. **This is permanent for that instance**, though its EBS volumes keep the data. Only do it after `desiredSize` is confirmed 0:

```
aws ec2 terminate-instances --region us-east-1 --instance-ids INSTANCE_ID
```

Because desired size is 0, the Auto Scaling group does not replace it. If a stateful pod is still `Terminating`, wait a few minutes first so it can flush to disk.

## 17. Everyday checks

### Pods on a specific node

Find the node names first. Add `-L workload` to see the label:

```
kubectl get nodes -L workload
kubectl get nodes -l workload=monitoring
kubectl get nodes -l workload=general
```

**All pods on one node, in every namespace:**

```
kubectl get pods -A -o wide --field-selector spec.nodeName=NODE_NAME
```

Only the `cartord` namespace, or filter the wide listing when you only remember part of the name:

```
kubectl get pods -n cartord -o wide --field-selector spec.nodeName=NODE_NAME
kubectl get pods -A -o wide | findstr NODE_NAME
```

The node's own view (the "Non-terminated Pods" section lists everything on it, with requests and events):

```
kubectl describe node NODE_NAME
```

Show which node every pod landed on, in a compact form:

```
kubectl get pods -n cartord -o wide
kubectl get pods -n cartord -o custom-columns="POD:.metadata.name,NODE:.spec.nodeName"
```

How much of a node is really used:

```
kubectl top nodes
kubectl top pods -n cartord
```

Notes: `--field-selector spec.nodeName=...` needs the **exact** node name, with `.ec2.internal`. Node names change after every scale-down and scale-up, so never hard-code them. Pods still on a `SchedulingDisabled` node are usually DaemonSet pods or pods blocked by a PodDisruptionBudget.

### Health and diagnosis

```
kubectl get pods -n cartord -o wide -w
kubectl describe pod POD_NAME -n cartord
kubectl logs POD_NAME -n cartord
kubectl logs POD_NAME -n cartord --previous
kubectl get ingress -n cartord
kubectl describe ingress -n cartord
helm list -n cartord
kubectl get pods -n kube-system
```

`describe pod` shows an `Events:` section at the bottom, which is the first place to look for `Pending` or crash causes. `--previous` shows the logs of the container that just crashed.

Read the live CPU and memory settings of the stateful sets. In this output, `limits` print **before** `requests`:

```
kubectl get sts cartord-kafka-controller elasticsearch-master -n cartord -o yaml | findstr "cpu memory"
```

Restart deployments so they re-read secrets or pull a new image, or delete one pod so its controller recreates it:

```
kubectl rollout restart deployment auth-service inventory-service order-service payment-service ai-service search-service notification-service frontend-service -n cartord
kubectl delete pod -l app.kubernetes.io/name=debezium-connect -n cartord
```

Health checks for every host:

```
curl.exe -i https://auth.devrayco.name.ng/api/v1/health
curl.exe -i https://inventory.devrayco.name.ng/api/v1/health
curl.exe -i https://order.devrayco.name.ng/api/v1/health
curl.exe -i https://payment.devrayco.name.ng/api/v1/health
curl.exe -i https://notification.devrayco.name.ng/api/v1/health
curl.exe -i https://search.devrayco.name.ng/api/v1/health
curl.exe -i https://ai.devrayco.name.ng/api/v1/health
```

## 18. Problems hit and how they were fixed

| Symptom | Cause | Fix |
| --- | --- | --- |
| Node group stuck on Creating, no instances, then `CREATE_FAILED` | `m5.xlarge` is not free-tier eligible, so every launch failed with `InvalidParameterCombination` (found in the Auto Scaling group's Activity tab) | Delete the group and create it again with `m7i-flex.large` |
| Nodes could not use the node role | Role was created with a Pod Identity trust instead of EC2, and at one point had 0 policies attached | Trust principal changed to `ec2.amazonaws.com`, three policies attached |
| Postgres refused to start on its EBS volume | The volume root holds `lost+found`, so `initdb` refused the mount point | `env: PGDATA=/var/lib/postgresql/data/pgdata` in the Postgres StatefulSet template |
| Helm rendered old chart versions | `k8s/charts/` held both each local chart folder and a stale `<chart>-0.1.0.tgz` from `helm dependency update` | Deleted the 10 local `.tgz` files. Never run `helm dependency update` or `build`. Remote chart `.tgz` files must stay |
| Kafka and Elasticsearch `Pending` after a scale-up | Their EBS volumes are pinned to one zone, and chart default CPU requests (Elasticsearch 1 CPU, Kafka 500m) did not fit the crowded node in that zone | Lowered requests (Elasticsearch 500m and 2Gi, Kafka 250m and 1Gi, limits 1000m and 750m). Did not recur on later scale-ups |
| `helm upgrade` failed right after a scale-up | The load balancer controller's webhook had no endpoints, so every new Service was rejected | Wait until `kubectl get endpoints aws-load-balancer-webhook-service -n kube-system` lists IPs |
| Debezium crash-looped | It needs Kafka | Wait for Kafka `1/1`, then delete the Debezium pod once. Do not rerun the registration job |
| Scale-down "worked" but a node came back | Unquoted commas in `--scaling-config` broke in PowerShell, so `desiredSize` stayed above 0 | Quote the value |
| Last node stuck at `Ready,SchedulingDisabled` | PodDisruptionBudgets deadlocked the drain (section 16) | Check the pods on it, then terminate the instance once `desiredSize` is 0 |
| `kubectl` returned `Unauthorized` | The CLI identity had no EKS access entry | Create an access entry with `AmazonEKSClusterAdminPolicy` |
| ArgoCD showed a permanent diff on Grafana | The Grafana chart generates a random admin password on every render | `grafana.admin.existingSecret` pointing at `cartord-secrets` |
| Editor Find and Replace changed more than intended | Regex search matched a second file | Replace in one file only, or deliver the whole file |
| `find /c` rejected, `git log` swallowed commands | PowerShell and the git pager | Use `findstr`, and `git --no-pager` |
| Several services restarted after a cold start | Not diagnosed. Likely a startup race with the database or Kafka (a guess, not confirmed) | They settle without action. Check `--previous` logs if the counts keep climbing |

## 19. Concepts cheat sheet

The confusing part of this setup was who assumes a role and who merely uses its credentials. The short version: the EC2 instance assumes the node role, and pods use credentials they are handed.

**Three kinds of roles in EKS**

- **Cluster role:** assumed by the EKS service to manage the control plane.
- **Node role:** assumed by the EC2 instance (through an instance profile, which EKS creates for managed node groups).
- **Pod roles:** given to specific pods through IRSA or Pod Identity.

**Assume versus use**

- The trust policy decides who may assume a role. For the node role that is `ec2.amazonaws.com`, and the EC2 instance does it once.
- The instance metadata service (IMDS, at `169.254.169.254`, version 2) then serves the temporary credentials to anything on that instance that asks. Pods that fall back to IMDS are using those credentials. They are not assuming the role. On these nodes, pods cannot reach IMDS, so anything that needs a region or VPC ID must be told explicitly.
- A pod that sits behind a Pod Identity association does not use IMDS at all. It receives credentials from the Pod Identity Agent.

**How the AWS SDK finds credentials, in order**

1. Environment variables
2. IRSA web identity token
3. Pod Identity container credentials
4. Shared config files
5. IMDS (the node role)

With a Pod Identity association present, the SDK uses it and does not fall back to IMDS. This is why a wrong association breaks a pod even when the node role would have worked.

**IRSA versus Pod Identity**

| | IRSA | Pod Identity |
| --- | --- | --- |
| Needs an OIDC provider on the cluster | Yes | No |
| Needs the Pod Identity Agent add-on | No | Yes |
| Role trust principal | The cluster's OIDC provider, with conditions on namespace and service account | `pods.eks.amazonaws.com` with `sts:AssumeRole` and `sts:TagSession` |
| Link to the pod | Annotation on the service account | Association: cluster, namespace, service account, role |
| Where we use it | AWS Load Balancer Controller and External Secrets Operator | VPC CNI and EBS CSI |

**Scheduling**

- A **taint** repels pods. A **toleration** is a pass that lets a pod ignore a taint but does not attract it. A **nodeSelector** is a filter on node labels, not a pin to one node. Pinning a pod to the monitoring node needs both the selector and the toleration.
- `NoSchedule` never evicts pods that are already running.
- EBS volumes belong to one availability zone, so a pod with a volume can only run on a node in that zone. A StatefulSet will not replace a pod that never became Ready, so after changing its spec, delete the pod once.
- Helm **lists replace** instead of merging, so overriding an `env` list means restating the whole list. Helm **maps merge**.

## 20. Current state and open items

**Done and verified**
- Cluster, both node groups, add-ons, load balancer controller, ESO with 55 synced keys.
- Application running with all pods `1/1`, 5 Debezium connectors `RUNNING`.
- HTTPS live on the ALB (Helm revision 7): http redirects to https, `config.js` shows `https` and `wss` URLs.
- ArgoCD v3.5.7 installed, admin password changed, initial secret deleted.
- The Application tracks `main` with automated sync, and showed `Synced` and `Healthy`.
- Grafana credentials come from the secret.
- CI is green on the latest `main` commit, and 8 of 9 images were confirmed to have a SHA-tagged copy on Docker Hub.

**Open**
1. **Pin image tags** (section 15). A `values-eks.yaml` with `image.tag` pins for the 8 services was generated but not yet rendered locally or committed. Pushing it rolls all 8 services.
2. **`cartord-init` SHA tag** returned no result in the Docker Hub check. Re-check before the seed job is used again.
3. **Verify the ALB with `aws elbv2`** (section 14). The curl tests imply the listeners work, but they were not inspected directly. Test the other 7 hostnames by name, and the AI websocket in a browser.
4. **Ingress for Grafana, Prometheus and Jaeger.** Not decided. Prometheus and Jaeger have no login. Recommended: expose Grafana only, add the other two as data sources, and keep them on `kubectl port-forward`. Do it as its own commit, separate from the image pin.
5. **Tighten CORS.** `ALLOW_ORIGINS` (from the secret) is probably `*`. Set it to `https://cartord.devrayco.name.ng` with `put-secret-value`, force an ESO sync, and restart the deployments.
6. **Browser test** on `https://cartord.devrayco.name.ng`: login, product list, MFA, email, and the AI chat websocket.
7. **Housekeeping:**
   - Rotate the AWS access key for the CLI user if not done, and confirm app keys were rotated before the secret was generated.
   - Remove `AmazonEKS_CNI_Policy` from the node role once `aws-node` logs are clean, and delete the duplicate EBS CSI role if one exists.
   - Fix the Makefile (`values.yaml` should be `values-dev.yaml`).
   - Set `repository: ""` for the local dependencies in `Chart.yaml` so the stale-copy bug cannot return.
   - Add `__pycache__/` to `.gitignore`.
   - Update `shared/docs/todo/eks-k8s-deployment.md`, which still describes the early plan. The earlier `eks-deployment.md` guide used `eu-west-1`, and this document replaces it.
   - Optionally add a second ArgoCD Application for the ESO manifests, and revisit `prune: false`.
8. **Deferred:** a GPU node for a self-hosted LLM. It needs a Paid plan and a quota increase for G and VT instances, and costs several times all other nodes together.

## 21. Teardown

Order matters, because some resources keep billing or block deletion.

1. Delete the ArgoCD Application, so it stops re-creating things. With `prune: false` it will not delete the resources for you.
2. Delete all Ingresses so the controller removes the ALB. Verify:

```
aws elbv2 describe-load-balancers --region us-east-1
```

3. `helm uninstall cartord -n cartord`, then delete the PVCs. EBS volumes survive `helm uninstall` and keep billing until the PVCs are deleted.
4. Delete both node groups, wait until they are gone, then the cluster. Rebuilding takes about 30 minutes:

```
aws eks delete-nodegroup --cluster-name cartord-eks --nodegroup-name cartord-monitoring --region us-east-1
aws eks delete-nodegroup --cluster-name cartord-eks --nodegroup-name cartord-nodes --region us-east-1
aws eks delete-cluster --name cartord-eks --region us-east-1
```

5. Delete the IAM roles and policies created for the project (cluster, node, Pod Identity roles, load balancer controller, ESO), the OIDC provider, and the Secrets Manager secret `cartord/prod/app` (it has a recovery window). IAM roles and users cost nothing, so they can stay if you plan to rebuild.
6. Delete the ACM certificate and the Cloudflare records, including the validation CNAME.

## 22. Sources

AWS documentation consulted for the foundation:

- [Create an Amazon EKS cluster](https://docs.aws.amazon.com/eks/latest/userguide/create-cluster.html)
- [Get started with Amazon EKS (console)](https://docs.aws.amazon.com/eks/latest/userguide/getting-started-console.html)
- [Create a managed node group](https://docs.aws.amazon.com/eks/latest/userguide/create-managed-node-group.html)
- [Amazon EKS node IAM role](https://docs.aws.amazon.com/eks/latest/userguide/create-node-role.html)
- [Kubernetes version lifecycle on EKS](https://docs.aws.amazon.com/eks/latest/userguide/kubernetes-versions.html)

Consulted for the platform and application:

- [AWS Load Balancer Controller: Ingress annotations](https://github.com/kubernetes-sigs/aws-load-balancer-controller/blob/master/docs/guide/ingress/annotation.md)
- [AWS Load Balancer Controller: SSL redirect](https://kubernetes-sigs.github.io/aws-load-balancer-controller/v2.5/guide/tasks/ssl_redirect)
- [Argo CD getting started](https://argo-cd.readthedocs.io/en/latest/getting_started/)
- [Argo CD Application specification](https://argo-cd.readthedocs.io/en/release-3.5/user-guide/application-specification/)