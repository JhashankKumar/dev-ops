# Phase 09 • Page 9.1 — AWS Load Balancer Controller vs. NGINX Ingress

> **Goal:** Compare AWS Load Balancer Controller (ALB) against NGINX Ingress Controller using concrete EventFlow requirements, then install the AWS Load Balancer Controller on `eventflow-eks` in `us-east-1` with IRSA.

## Before You Begin

This page assumes `eventflow-eks` already exists and that your AWS CLI, `kubectl`, and Helm are pointed at the account and cluster you intend to use. The account ID `123456789012` and other example identifiers in this phase are placeholders; substitute values for resources you control before running commands.

An **Ingress** is a Kubernetes rule describing which incoming web requests go to which Services. An **Ingress controller** watches those rules and makes them real. The AWS Load Balancer Controller (AWS LBC) asks AWS to create and configure an Application Load Balancer (ALB); NGINX Ingress instead runs a proxy inside the cluster. The ALB handles Layer 7 web traffic (for example, routing by URL path), while an NLB handles lower-level TCP traffic.

**Cost and safety:** An ALB is billable while it exists (the comparison below estimates about `$18–$25/mo + LCU`; actual cost varies). Creating an ALB can also expose services publicly. Check which AWS account and cluster are active, and do not create duplicate controller roles or policies if this setup already exists. IRSA (IAM Roles for Service Accounts) gives the controller AWS permissions through its Kubernetes service account instead of broad node credentials.

## Mental Model / Visual Diagram

The arrows show where requests travel. With `target-type: ip`, ALB targets are Pod IPs, so traffic does not take a NodePort hop. NGINX adds an in-cluster proxy hop, but provides more control over rewrites and headers.

```text
Option A (AWS Load Balancer Controller — EventFlow Primary):
Internet ──▶ AWS ALB (Public Subnets, ACM/WAF) ──▶ target-type: ip ──▶ web:3000 / booking-api:4000 Pods

Option B (NGINX Ingress Controller — Multi-Cloud / Fine-Grained Rewrites):
Internet ──▶ AWS NLB (L4 Passthrough) ──▶ NGINX Pods (L7 Routing/Headers) ──▶ ClusterIP Services ──▶ Pods
```

| Evaluation Axis | AWS Load Balancer Controller (ALB) | NGINX Ingress Controller |
| --- | --- | --- |
| **Traffic Hop Count** | 1 hop directly to Pod IP (`target-type: ip`) | 2 hops (NLB → NGINX Pod → App Pod) |
| **AWS WAF & Shield** | Native attach via single annotation | Requires extra CloudFront/ALB layer |
| **TLS Certificates** | Native ACM (free auto-renew) or `cert-manager` | `cert-manager` TLS Secrets (Let's Encrypt) |
| **Cost Pattern** | 1 ALB per IngressGroup (~$18–$25/mo + LCU) | 1 NLB + cluster CPU/RAM for NGINX replicas |
| **URL Rewrites / Custom Headers** | Limited compared to NGINX snippets | Rich regex rewrites, rate-limiting, CSP headers |
| **Portability** | AWS EKS only | Any Kubernetes (EKS, GKE, AKS, on-prem) |

> **EventFlow Decision:** Use **AWS Load Balancer Controller** with `group.name: eventflow-public` so dev, staging, and prod can share or isolate ALBs cleanly with native AWS WAF and direct pod routing — while keeping **NGINX** inside the `web` (`:3000`) container for SPA fallback and strict HTTP security headers (Page 9.5).

## Hands-On Implementation

### 1. Download Official IAM Policy & Create IRSA Role

The policy defines what AWS actions the controller may take. The trust policy limits which Kubernetes service account may assume the role. Review both before creating them; they grant cloud access and create persistent IAM resources.

```bash
curl -fsSL -o /tmp/alb-iam-policy.json \
  https://raw.githubusercontent.com/kubernetes-sigs/aws-load-balancer-controller/v2.11.0/docs/install/iam_policy.json

aws iam create-policy \
  --policy-name EventFlowAWSLoadBalancerControllerIAMPolicy \
  --policy-document file:///tmp/alb-iam-policy.json

OIDC_URL=$(aws eks describe-cluster --name eventflow-eks --region us-east-1 \
  --query "cluster.identity.oidc.issuer" --output text)
OIDC_HOST=${OIDC_URL#https://}

cat <<EOF > /tmp/alb-trust-policy.json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": {
        "Federated": "arn:aws:iam::123456789012:oidc-provider/${OIDC_HOST}"
      },
      "Action": "sts:AssumeRoleWithWebIdentity",
      "Condition": {
        "StringEquals": {
          "${OIDC_HOST}:aud": "sts.amazonaws.com",
          "${OIDC_HOST}:sub": "system:serviceaccount:kube-system:aws-load-balancer-controller"
        }
      }
    }
  ]
}
EOF

aws iam create-role \
  --role-name eventflow-alb-controller-role \
  --assume-role-policy-document file:///tmp/alb-trust-policy.json

aws iam attach-role-policy \
  --role-name eventflow-alb-controller-role \
  --policy-arn arn:aws:iam::123456789012:policy/EventFlowAWSLoadBalancerControllerIAMPolicy
```

### 2. Verify Subnet Discovery Tags (Required for ALB Placement)

An ALB needs public subnets to receive internet traffic. AWS LBC discovers eligible subnets from tags provisioned in Phase 06 Terraform. Run this check before installing or creating an Ingress; an empty result means subnet discovery is not ready.

```bash
aws ec2 describe-subnets \
  --region us-east-1 \
  --filters "Name=tag:kubernetes.io/role/elb,Values=1" \
  --query "Subnets[].{SubnetId:SubnetId,AZ:AvailabilityZone,CIDR:CidrBlock}" \
  --output table
```

### 3. Install AWS Load Balancer Controller with Helm

The controller watches Kubernetes Ingress resources and reconciles the corresponding AWS load balancer configuration. Passing the VPC ID and region explicitly avoids depending on node metadata lookup; two replicas provide controller availability. Helm's `--wait` waits for the release's resources to become ready.

```bash
VPC_ID=$(aws eks describe-cluster --name eventflow-eks --region us-east-1 \
  --query "cluster.resourcesVpcConfig.vpcId" --output text)

helm repo add eks https://aws.github.io/eks-charts
helm repo update

helm upgrade --install aws-load-balancer-controller eks/aws-load-balancer-controller \
  --namespace kube-system \
  --version 1.11.0 \
  --set clusterName=eventflow-eks \
  --set region=us-east-1 \
  --set vpcId="${VPC_ID}" \
  --set serviceAccount.create=true \
  --set serviceAccount.name=aws-load-balancer-controller \
  --set serviceAccount.annotations."eks\.amazonaws\.com/role-arn"=arn:aws:iam::123456789012:role/eventflow-alb-controller-role \
  --set replicaCount=2 \
  --wait
```

### 4. Register the Default `alb` IngressClass

An `IngressClass` tells Kubernetes which controller should handle an Ingress. Marking `alb` as the default allows Ingress resources without an explicit class to use this controller; apply it only if that default is intended for this cluster.

Save as `k8s/ingress/ingressclass-alb.yaml`:

```yaml
apiVersion: networking.k8s.io/v1
kind: IngressClass
metadata:
  name: alb
  annotations:
    ingressclass.kubernetes.io/is-default-class: "true"
spec:
  controller: ingress.k8s.aws/alb
```

```bash
kubectl apply -f k8s/ingress/ingressclass-alb.yaml
```

## Verification Checklist

The first command pair checks that Kubernetes sees two ready controller replicas and that the `alb` class is registered. The log check confirms the controller started its health probe and Ingress reconciliation loop; it does not yet prove that an application ALB or target group is healthy.

```bash
kubectl get deployment aws-load-balancer-controller -n kube-system
kubectl get ingressclass alb
```
Expected output:
```text
NAME                           READY   UP-TO-DATE   AVAILABLE   AGE
aws-load-balancer-controller   2/2     2            2           1m

NAME   CONTROLLER            PARAMETERS   AGE
alb    ingress.k8s.aws/alb   <none>       1m
```

```bash
kubectl logs -n kube-system -l app.kubernetes.io/name=aws-load-balancer-controller --tail=20
```
Expected output contains:
```text
"msg":"starting server","kind":"health probe","addr":"[::]:61779"
"msg":"Starting Controller","controller":"ingress"
```

## Production Gotchas

1. **`Failed build model due to couldn't auto-discover subnets`**
   - **Cause:** Public subnets are missing `kubernetes.io/role/elb=1` and `kubernetes.io/cluster/eventflow-eks=shared` tags.
   - **Fix/Debug:** Add both tags in your Phase 06 Terraform VPC module (not manually in Console) so drift stays zero. Re-run the subnet query in step 2 and confirm the expected public subnets appear.
2. **ALB controller fails with `couldn't find AWS VPC ID` on private nodes**
   - **Cause:** Worker nodes cannot reach EC2 Instance Metadata Service (IMDSv2 hop limit = `1`), blocking automatic VPC lookup.
   - **Fix/Debug:** Explicitly pass `--set vpcId="${VPC_ID}"` and `--set region=us-east-1` in Helm (done above). If the issue remains, inspect the node launch template's IMDS settings; the note's proposed `http_put_response_hop_limit = 2` is an infrastructure change to review in Phase 06 before applying.
3. **One accidental ALB spawned per Ingress resource (cost creep)**
   - **Cause:** Omitting `alb.ingress.kubernetes.io/group.name` creates a separate billable ALB for every namespace or service.
   - **Fix/Debug:** Inspect Ingress annotations and the existing load balancers before changing grouping. Share one ALB across Ingresses via `alb.ingress.kubernetes.io/group.name: eventflow-shared` (shown on Page 9.2) or keep strictly one Ingress per environment; compare the resulting exposure and cost first.

## Takeaways

- Choose ALB when AWS-native integration and direct Pod targets fit; choose NGINX when its portability or richer proxy controls matter more.
- The controller needs narrowly scoped IAM permissions, discoverable subnets, and an explicit intended Ingress class.
- An Ingress does not prove the app is reachable; verify routing and target health in Page 9.2.

