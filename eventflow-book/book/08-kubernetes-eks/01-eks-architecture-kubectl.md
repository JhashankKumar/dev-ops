# Phase 08 • Page 8.1 — EKS Architecture & `kubectl` Bootstrap

> **Goal:** Understand how Amazon EKS separates the AWS-managed control plane from your private worker nodes, connect `kubectl` securely in `us-east-1`, and carve out isolated namespaces for `eventflow-dev`, `eventflow-staging`, and `eventflow-prod`.

## Mental Model / Visual Diagram

![EventFlow Amazon EKS Cluster Topology](../../assets/diagrams/phase-08/eks-eventflow-cluster.svg)

Amazon EKS runs the Kubernetes control plane for you; the worker nodes that run EventFlow pods remain in your AWS account. `kubectl` sends requests to the Kubernetes API server, and the controllers and scheduler act on the desired state you declare.

```text
Developer / Admin              AWS Managed Control Plane            Private Subnets (EKS Data Plane)
aws eks update-kubeconfig ──▶  kube-apiserver + etcd (Multi-AZ) ──▶ Node Group (us-east-1a / us-east-1b)
(--region us-east-1)           kube-scheduler + controllers         ├── ns: eventflow-dev
                               IAM Auth + KMS + OIDC Provider       ├── ns: eventflow-staging
                                                                    └── ns: eventflow-prod
                                                                          ├── web (:3000)
                                                                          ├── booking-api (:4000)
                                                                          └── ticket-worker (:5000)
```

| Layer | Who Manages It | What Runs Here for EventFlow |
| --- | --- | --- |
| **Control Plane** | AWS (Multi-AZ SLA) | `kube-apiserver`, `etcd` (KMS encrypted), `kube-scheduler`, `kube-controller-manager` |
| **Data Plane** | You (via EKS Managed Node Groups) | EC2 worker nodes in private subnets hosting `web`, `booking-api`, `ticket-worker` pods |
| **Cluster Add-ons** | EKS Managed Add-ons / Helm | CoreDNS, `kube-proxy`, Amazon VPC CNI, EBS CSI Driver (`gp3`), External Secrets Operator |
| **Environment Boundaries** | Kubernetes Namespaces + RBAC | `eventflow-dev`, `eventflow-staging`, `eventflow-prod` (separate quotas, secrets, and policies) |

Namespaces group Kubernetes objects into named environments inside one cluster. They help organize and scope access, quotas, and policies, but they are not the same isolation boundary as separate AWS accounts or clusters.

## Hands-On Implementation

### 1. Update `kubeconfig` and Verify Cluster Identity

`kubeconfig` is the local file `kubectl` uses to find a cluster and select credentials. First check which AWS IAM identity the CLI is using; that identity must be authorized in the EKS cluster access entries (`eventflow-eks` in `us-east-1`). Then add the cluster connection and confirm the selected context and reachable cluster:

```bash
aws sts get-caller-identity --region us-east-1

aws eks update-kubeconfig \
  --region us-east-1 \
  --name eventflow-eks \
  --alias eventflow-eks

kubectl config current-context
kubectl cluster-info
kubectl get nodes -o wide --show-labels
```

The identity command should return the expected AWS account and principal. A working context and cluster-info response confirm that `kubectl` can reach the API server; the node listing shows whether worker nodes have joined and are ready.

### 2. Inspect Core Add-ons and Enable OIDC Check

The OpenID Connect (OIDC) issuer lets AWS map a Kubernetes service account to a temporary IAM role instead of storing long-lived AWS keys in a pod. Confirm that the cluster reports an issuer (needed for IRSA in Page 8.3 and ALB/ExternalDNS in Phase 09), and inspect system pods to see the cluster add-ons:

```bash
aws eks describe-cluster \
  --region us-east-1 \
  --name eventflow-eks \
  --query "cluster.{Status:status,Version:version,Endpoint:endpoint,OIDC:identity.oidc.issuer}" \
  --output table

kubectl get pods -n kube-system -o wide
```

The cluster description should show the cluster status, version, endpoint, and OIDC issuer. The system-pod listing helps identify add-ons that are not running; it does not by itself verify every add-on's configuration.

### 3. Create Environment Namespaces with Resource Quotas

This manifest creates three namespaces and applies the Pod Security Standards `restricted` policy labels to each. It also places a `ResourceQuota` and `LimitRange` in `eventflow-prod`: the quota caps aggregate namespace consumption, while the limit range supplies default per-container requests and limits when a container omits them. These controls make resource use more predictable; they do not create separate clusters.

Save as `k8s/base/namespaces.yaml`:

```yaml
apiVersion: v1
kind: Namespace
metadata:
  name: eventflow-dev
  labels:
    app.kubernetes.io/part-of: eventflow
    environment: dev
    pod-security.kubernetes.io/enforce: restricted
    pod-security.kubernetes.io/warn: restricted
---
apiVersion: v1
kind: Namespace
metadata:
  name: eventflow-staging
  labels:
    app.kubernetes.io/part-of: eventflow
    environment: staging
    pod-security.kubernetes.io/enforce: restricted
    pod-security.kubernetes.io/warn: restricted
---
apiVersion: v1
kind: Namespace
metadata:
  name: eventflow-prod
  labels:
    app.kubernetes.io/part-of: eventflow
    environment: prod
    pod-security.kubernetes.io/enforce: restricted
    pod-security.kubernetes.io/warn: restricted
---
apiVersion: v1
kind: ResourceQuota
metadata:
  name: eventflow-prod-quota
  namespace: eventflow-prod
spec:
  hard:
    requests.cpu: "8"
    requests.memory: 16Gi
    limits.cpu: "16"
    limits.memory: 24Gi
    pods: "60"
    persistentvolumeclaims: "10"
---
apiVersion: v1
kind: LimitRange
metadata:
  name: default-container-limits
  namespace: eventflow-prod
spec:
  limits:
    - type: Container
      default:
        cpu: 500m
        memory: 512Mi
      defaultRequest:
        cpu: 100m
        memory: 128Mi
```

Apply the namespaces and verify default Pod Security Standards labels:

```bash
kubectl apply -f k8s/base/namespaces.yaml
kubectl config set-context --current --namespace=eventflow-dev
```

The first command creates or updates the objects declared in the file. The second changes the default namespace for the current context to `eventflow-dev`; it does not change the namespace of existing resources. Check the apply response for created/configured objects, then use the verification commands below to confirm the namespaces and production quota exist.

> **Production Note:** In this playbook, `eventflow-dev`, `eventflow-staging`, and `eventflow-prod` share one `eventflow-eks` cluster to keep sandbox AWS costs low. In regulated production enterprises, isolate `eventflow-prod` into a dedicated AWS account and EKS cluster to limit blast radius.

## Verification Checklist

These read-only checks answer three different questions: are worker nodes registered, were the EventFlow namespaces created, and is the production quota in place? The sample output is illustrative; node names, ages, and quota usage vary by cluster.

```bash
kubectl get nodes
```
Expected output:
```text
NAME                          STATUS   ROLES    AGE   VERSION
ip-10-0-11-42.ec2.internal    Ready    <none>   2d    v1.31.4-eks-aeac579
ip-10-0-12-89.ec2.internal    Ready    <none>   2d    v1.31.4-eks-aeac579
```

```bash
kubectl get namespaces -l app.kubernetes.io/part-of=eventflow
```
Expected output:
```text
NAME                STATUS   AGE
eventflow-dev       Active   1m
eventflow-prod      Active   1m
eventflow-staging   Active   1m
```

```bash
kubectl describe resourcequota eventflow-prod-quota -n eventflow-prod
```
Expected output:
```text
Name:            eventflow-prod-quota
Namespace:       eventflow-prod
Resource         Used  Hard
--------         ----  ----
limits.cpu       0     16
limits.memory    0     24Gi
pods             0     60
requests.cpu     0     8
requests.memory  0     16Gi
```

An `Active` namespace confirms Kubernetes recognizes the namespace. The quota output's `Hard` column is the configured ceiling; `Used` shows current consumption and should initially be zero in a new namespace.

## Production Gotchas

1. **`error: You must be logged in to the server (Unauthorized)`**
   - **Cause:** `kubectl` is authenticated using a different IAM role/user than the one granted EKS Access Entry (or legacy `aws-auth` ConfigMap).
   - **Fix/Debug:** Run `aws sts get-caller-identity` and compare with `aws eks list-access-entries --region us-east-1 --cluster-name eventflow-eks`. Switch AWS profiles (`export AWS_PROFILE=eventflow-admin`) and re-run `aws eks update-kubeconfig --region us-east-1 --name eventflow-eks`.
2. **Pods rejected by `pod-security.kubernetes.io/enforce: restricted`**
   - **Cause:** Container lacks `runAsNonRoot: true`, `allowPrivilegeEscalation: false`, `capabilities.drop: ["ALL"]`, or `seccompProfile`.
   - **Fix/Debug:** Check `kubectl get events -n eventflow-prod --sort-by=.lastTimestamp` for `violates PodSecurity "restricted:latest"` and add the full hardened `securityContext` shown on Page 8.2.
3. **Accidental commands executed against `eventflow-prod`**
   - **Cause:** Forgetting which namespace is set as default in your current `kubeconfig` context.
   - **Fix/Debug:** Always pass `-n eventflow-<env>` explicitly in runbooks/scripts, and install `kubectx`/`kubens` or display the active context in your shell prompt.

## Takeaways

- EKS manages the control plane; your node group runs the application pods.
- Use an explicit cluster identity and namespace when working with production resources.
- Namespace quotas and restricted Pod Security labels set useful guardrails, but shared namespaces remain within one cluster's isolation boundary.

