# Create the Cartord EKS cluster from the AWS Console

This replaces section 1 ("Create the EKS cluster") of `eks-deployment.md`. It uses the console's **Custom configuration** path with EKS Auto Mode off, which matches the Helm values in that guide (managed node group, EBS CSI, AWS Load Balancer Controller).

> **Do not pick "Quick configuration".** It turns on EKS Auto Mode, which changes how storage and load balancers work and does not match the Helm values in the main guide.

Names used below (change them if you like, but keep them consistent):

| Item | Value |
| --- | --- |
| Region | `eu-west-1` |
| Cluster | `cartord-eks` |
| VPC stack | `cartord-eks-vpc` |
| Cluster IAM role | `cartordEksClusterRole` |
| Node IAM role | `cartordEksNodeRole` |
| Node group | `cartord-nodes` |
| Kubernetes version | `1.36` |

---

## A. Before you click anything

1. Pick one region and keep it for everything. Check the region selector at the top right of each console page.
2. Sign in as an IAM user or role, not root. **The identity that creates the cluster is the only one with Kubernetes admin access.** Your CLI must use that same identity. Run `aws sts get-caller-identity` and confirm it matches who you are signed in as in the console.

## B. Create the VPC (CloudFormation console)

3. Open **CloudFormation**, then **Create stack**, then **With new resources**.
4. Choose **Choose an existing template**, then **Amazon S3 URL**, and paste:

   ```
   https://s3.us-west-2.amazonaws.com/amazon-eks/cloudformation/2020-10-29/amazon-eks-vpc-private-subnets.yaml
   ```

5. Name the stack `cartord-eks-vpc`, click through **Next**, then **Submit**. Wait for `CREATE_COMPLETE`.

This creates public and private subnets plus NAT gateways (billed hourly). Check that the subnets carry these tags, because the load balancer controller needs them. Add any that are missing in the VPC console:

- public subnets: `kubernetes.io/role/elb`
- private subnets: `kubernetes.io/role/internal-elb`

## C. Create two IAM roles (IAM console)

### Cluster role

6. **Roles**, then **Create role**. Choose **AWS service**, search for the **EKS** use case, and pick **EKS - Cluster**.
7. It attaches `AmazonEKSClusterPolicy`. Name the role `cartordEksClusterRole` and create it.

### Node role

8. **Create role** again. Choose **AWS service**, use case **EC2**.
9. Attach three policies:
   - `AmazonEKSWorkerNodePolicy`
   - `AmazonEC2ContainerRegistryPullOnly`
   - `AmazonEKS_CNI_Policy`
10. Name the role `cartordEksNodeRole` and create it.

The node role must differ from the cluster role. Attaching the CNI policy to the node role is the simplest first-run setup. AWS recommends a dedicated role for the VPC CNI later.

## D. Create the cluster (EKS console)

11. Open **EKS**, choose **Create cluster**, and select **Custom configuration**.
12. Turn **Use EKS Auto Mode** **off**.
13. **Configure cluster** page:
    - **Name:** `cartord-eks`
    - **Cluster IAM role:** `cartordEksClusterRole`
    - **Kubernetes version:** `1.36`. Versions 1.35 to 1.37 are all in standard support. 1.34 leaves standard support on December 2, 2026, so avoid it.
    - **Support type:** Standard support, to avoid extended-support charges.
    - **Cluster access:** leave the defaults (the creator keeps admin access).
14. **Specify networking:**
    - **VPC:** the one from `cartord-eks-vpc`
    - **Subnets:** keep all of them selected
    - **Security group:** the stack's `ControlPlaneSecurityGroup`
    - **IP family:** IPv4
    - **Endpoint access:** leave the default (public)
15. **Configure observability:** skip it (control-plane logs cost money). Click **Next**.
16. **Select add-ons:** keep the defaults (VPC CNI, CoreDNS, kube-proxy). Also tick:
    - **Amazon EKS Pod Identity Agent**
    - **Amazon EBS CSI Driver**
    - **Metrics Server**

    If the wizard offers to create an IAM role for the EBS CSI driver, accept it. If it does not, fix that in step 24.
17. Click **Next** through the add-on settings, then **Create** on the review page. The status shows **Creating** for about 10 to 15 minutes. Wait for **Active**. You cannot add nodes before that.

## E. Connect kubectl

18. On your machine, using the same identity as the console:

    ```bash
    aws eks update-kubeconfig --region eu-west-1 --name cartord-eks
    kubectl get svc
    ```

    You should see the `kubernetes` ClusterIP service. If you get `Unauthorized`, your CLI identity is not the one that created the cluster. Add yourself under the cluster's **Access** tab, then **Create access entry**.

## F. Add the node group

19. Open the cluster, then **Compute**, then **Add node group**.
20. **Configure node group:** name `cartord-nodes`, node IAM role `cartordEksNodeRole`. Click **Next**.
21. **Compute and scaling:**
    - **AMI type:** Amazon Linux 2023 (x86_64)
    - **Capacity type:** On-Demand
    - **Instance type:** `m5.xlarge`
    - **Disk size:** 100 GiB
    - **Desired / Min / Max:** 3 / 3 / 6
22. **Networking:** select the **private** subnets only. Skip SSH access (it cannot be enabled later, and SSM works instead). Click **Next**, then **Create**.
23. Wait for **Active**, then run:

    ```bash
    kubectl get nodes --watch
    ```

    until all 3 nodes are `Ready`.

## G. Finish the cluster setup

The console does not do these for you, and later steps in the main guide depend on them.

24. **EBS CSI role (only if step 16 did not create one).** On the cluster's **Add-ons** tab, edit **Amazon EBS CSI Driver** and assign an IAM role through Pod Identity. If you cannot, attach `AmazonEBSCSIDriverPolicy` to `cartordEksNodeRole` as a fallback. Without a working role, the Postgres, Kafka and Elasticsearch PVCs stay `Pending`. Check with:

    ```bash
    kubectl get sc
    kubectl get pods -n kube-system | grep ebs
    ```

25. **IAM OIDC provider.** The main guide's External Secrets steps use IRSA, which needs this. Either run:

    ```bash
    eksctl utils associate-iam-oidc-provider --cluster cartord-eks --region eu-west-1 --approve
    ```

    or in the console, copy **OpenID Connect provider URL** from the cluster's **Overview** tab, then go to **IAM**, **Identity providers**, **Add provider**, **OpenID Connect**, with audience `sts.amazonaws.com`.

26. **AWS Load Balancer Controller.** It is not an EKS add-on, so install it with Helm. These commands are from memory, not from this session's docs, so check them against the controller's install page before running them:

    ```bash
    curl -O https://raw.githubusercontent.com/kubernetes-sigs/aws-load-balancer-controller/main/docs/install/iam_policy.json
    aws iam create-policy --policy-name AWSLoadBalancerControllerIAMPolicy \
      --policy-document file://iam_policy.json

    eksctl create iamserviceaccount --cluster cartord-eks --region eu-west-1 \
      --namespace kube-system --name aws-load-balancer-controller \
      --attach-policy-arn arn:aws:iam::<ACCOUNT_ID>:policy/AWSLoadBalancerControllerIAMPolicy \
      --approve

    helm repo add eks https://aws.github.io/eks-charts && helm repo update
    helm upgrade --install aws-load-balancer-controller eks/aws-load-balancer-controller \
      -n kube-system \
      --set clusterName=cartord-eks --set region=eu-west-1 --set vpcId=<VPC_ID> \
      --set serviceAccount.create=false \
      --set serviceAccount.name=aws-load-balancer-controller

    kubectl rollout status deploy/aws-load-balancer-controller -n kube-system
    ```

## Back to the main guide

Skip section 1 and continue from section 2 (ECR). Two things to keep consistent:

- The External Secrets step uses `eksctl create iamserviceaccount`, which now works because of step 25.
- The cluster name and region in the main guide's shell variables must match what you used here.

## Teardown order

Delete Helm releases and Ingresses first so the ALB is removed, otherwise the VPC stack will fail to delete. Then, in this order:

1. node group
2. cluster
3. the `cartord-eks-vpc` CloudFormation stack
4. the two IAM roles

A running cluster bills continuously (control plane, nodes, NAT gateways, ALB, EBS), so tear it down when you are done testing.

## Sources

- [Create an Amazon EKS cluster](https://docs.aws.amazon.com/eks/latest/userguide/create-cluster.html)
- [Get started with Amazon EKS (console)](https://docs.aws.amazon.com/eks/latest/userguide/getting-started-console.html)
- [Create a managed node group](https://docs.aws.amazon.com/eks/latest/userguide/create-managed-node-group.html)
- [Amazon EKS node IAM role](https://docs.aws.amazon.com/eks/latest/userguide/create-node-role.html)
- [Create an EKS Auto Mode cluster with the console](https://docs.aws.amazon.com/eks/latest/userguide/automode-get-started-console.html)
- [Kubernetes version lifecycle on EKS](https://docs.aws.amazon.com/eks/latest/userguide/kubernetes-versions.html)
