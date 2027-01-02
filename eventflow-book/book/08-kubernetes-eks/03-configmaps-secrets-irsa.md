# Phase 08 • Page 8.3 — ConfigMaps, External Secrets Operator & IRSA

> **Goal:** Separate non-sensitive EventFlow configuration into ConfigMaps and sync runtime credentials from AWS Secrets Manager into Kubernetes Secrets automatically via External Secrets Operator (ESO) authenticated with IRSA — zero static IAM keys anywhere.

## Mental Model / Visual Diagram

![Kubernetes Probe Lifecycle and Secretless IRSA Flow](../../assets/diagrams/phase-08/k8s-probe-irsa-flow.svg)

Configuration that is safe to share belongs in a ConfigMap; credentials belong in a secret manager. External Secrets Operator (ESO) reads selected values from AWS Secrets Manager and keeps a Kubernetes Secret synchronized for the application. IAM Roles for Service Accounts (IRSA) gives ESO temporary AWS credentials tied to a specific Kubernetes ServiceAccount, rather than embedding long-lived AWS keys in a manifest or pod.

```text
ConfigMap (non-secret env) ───────────────────────────────────────┐
                                                                  ▼
ServiceAccount (eso-sa) ──▶ EKS OIDC + STS ──▶ Secrets Mgr ──▶ ExternalSecret ──▶ K8s Secret ──▶ App Pods
(role-arn annotation)       (1h temp creds)   eventflow/prod/app (refresh: 1h)   eventflow-secrets (booking-api,
                                                                                                   ticket-worker)
```

| Storage Mechanism | Use For | Commit to Git? |
| --- | --- | :---: |
| **ConfigMap (`eventflow-config`)** | `NODE_ENV`, `PORT`, `QUEUE_NAME=ticket:jobs`, `LOG_LEVEL`, `AWS_REGION=us-east-1` | Yes |
| **AWS Secrets Manager** | `DATABASE_URL`, `REDIS_URL`, `JWT_SIGNING_KEY`, `QR_HMAC_SECRET` | Never |
| **ExternalSecret CRD** | Declarative mapping from Secrets Manager JSON keys → Kubernetes `Secret` | Yes (contains paths only, no values) |

The `ExternalSecret` describes which remote keys to copy; it does not contain their values. The ServiceAccount identity, IAM trust policy, and least-privilege permissions together constrain which AWS secret ESO can read.

## Hands-On Implementation

### 1. Create IAM Role for IRSA (Least Privilege to `eventflow/prod/app`)

The trust policy answers who may assume the role: it restricts access to the cluster's OIDC provider and the `eso-sa` identity in `eventflow-prod`. The permissions policy answers what that role may read: the EventFlow production secret path only. The commands first discover the cluster's OIDC issuer, then construct policy documents and create the role and inline policy. Replace `123456789012` and `<OIDC_ID>` with your cluster values before running the commands.

```bash
OIDC_URL=$(aws eks describe-cluster --name eventflow-eks --region us-east-1 \
  --query "cluster.identity.oidc.issuer" --output text)
OIDC_HOST=${OIDC_URL#https://}

cat <<EOF > /tmp/eso-trust-policy.json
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
          "${OIDC_HOST}:sub": "system:serviceaccount:eventflow-prod:eso-sa"
        }
      }
    }
  ]
}
EOF

cat <<EOF > /tmp/eso-secrets-policy.json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": [
        "secretsmanager:GetSecretValue",
        "secretsmanager:DescribeSecret"
      ],
      "Resource": "arn:aws:secretsmanager:us-east-1:123456789012:secret:eventflow/prod/app-*"
    }
  ]
}
EOF

aws iam create-role \
  --role-name eventflow-prod-eso-role \
  --assume-role-policy-document file:///tmp/eso-trust-policy.json

aws iam put-role-policy \
  --role-name eventflow-prod-eso-role \
  --policy-name EventFlowProdSecretsRead \
  --policy-document file:///tmp/eso-secrets-policy.json
```

The AWS CLI should report the role and policy operations as successful. Keep the policy files private and do not put secret values in them; these documents define access rather than application credentials.

### 2. Install External Secrets Operator via Helm

Helm installs ESO and its custom resource definitions (CRDs), which add Kubernetes resource types such as `SecretStore` and `ExternalSecret`. `--wait` makes Helm wait for the release's resources to become ready before returning.

```bash
helm repo add external-secrets https://charts.external-secrets.io
helm repo update

helm upgrade --install external-secrets external-secrets/external-secrets \
  --namespace external-secrets \
  --create-namespace \
  --set installCRDs=true \
  --wait
```

### 3. ConfigMap for Non-Sensitive EventFlow Settings

This ConfigMap holds runtime settings that are not credentials. It is safe to version the manifest, and the `envFrom` references in Page 8.2 make these values available to the API and worker containers.

Save as `k8s/config/eventflow-configmap.yaml`:

```yaml
apiVersion: v1
kind: ConfigMap
metadata:
  name: eventflow-config
  namespace: eventflow-prod
  labels:
    app.kubernetes.io/part-of: eventflow
data:
  NODE_ENV: "production"
  AWS_REGION: "us-east-1"
  API_PORT: "4000"
  WORKER_PORT: "5000"
  QUEUE_NAME: "ticket:jobs"
  SEAT_LOCK_TTL_MS: "300000"
  LOG_FORMAT: "json"
  LOG_LEVEL: "info"
```

### 4. ServiceAccount + `SecretStore` + `ExternalSecret`

The annotated ServiceAccount is the Kubernetes identity associated with the IAM role. The namespaced `SecretStore` tells ESO to use AWS Secrets Manager in `us-east-1` with that identity. The `ExternalSecret` maps four remote JSON properties into the Kubernetes Secret named `eventflow-secrets`; `refreshInterval` controls how often ESO checks for changes.

Save as `k8s/config/external-secrets.yaml`:

```yaml
apiVersion: v1
kind: ServiceAccount
metadata:
  name: eso-sa
  namespace: eventflow-prod
  annotations:
    eks.amazonaws.com/role-arn: arn:aws:iam::123456789012:role/eventflow-prod-eso-role
---
apiVersion: external-secrets.io/v1beta1
kind: SecretStore
metadata:
  name: aws-secretsmanager
  namespace: eventflow-prod
spec:
  provider:
    aws:
      service: SecretsManager
      region: us-east-1
      auth:
        jwt:
          serviceAccountRef:
            name: eso-sa
---
apiVersion: external-secrets.io/v1beta1
kind: ExternalSecret
metadata:
  name: eventflow-secrets
  namespace: eventflow-prod
spec:
  refreshInterval: 1h
  secretStoreRef:
    name: aws-secretsmanager
    kind: SecretStore
  target:
    name: eventflow-secrets
    creationPolicy: Owner
    deletionPolicy: Retain
  data:
    - secretKey: DATABASE_URL
      remoteRef:
        key: eventflow/prod/app
        property: DATABASE_URL
    - secretKey: REDIS_URL
      remoteRef:
        key: eventflow/prod/app
        property: REDIS_URL
    - secretKey: JWT_SIGNING_KEY
      remoteRef:
        key: eventflow/prod/app
        property: JWT_SIGNING_KEY
    - secretKey: QR_HMAC_SECRET
      remoteRef:
        key: eventflow/prod/app
        property: QR_HMAC_SECRET
```

Apply the non-secret configuration and ESO mapping after ESO is installed and the IAM role is ready. The first apply creates the ConfigMap; the second creates the ServiceAccount, store, and synchronization request:

```bash
kubectl apply -f k8s/config/eventflow-configmap.yaml
kubectl apply -f k8s/config/external-secrets.yaml
```

The apply response confirms that Kubernetes accepted the declarations, not that AWS access or synchronization has succeeded. Use the status checks below to confirm ESO validated the store and created the target Secret before starting the workloads.

> **Note:** Repeat the same pattern with namespace-scoped IAM roles (`eventflow-dev-eso-role`, `eventflow-staging-eso-role`) and secret paths (`eventflow/dev/app`, `eventflow/staging/app`) so `eventflow-dev` can never read production secrets.

## Verification Checklist

Check both the `SecretStore` and `ExternalSecret` status. A ready store confirms the backend configuration is valid; `SecretSynced` and `READY True` indicate the requested Kubernetes Secret was populated. The sample ages and status text are illustrative.

```bash
kubectl get secretstore,externalsecret -n eventflow-prod
```
Expected output:
```text
NAME                                               AGE   STATUS   CAPABILITIES   READY
secretstore.external-secrets.io/aws-secretsmanager 1m    Valid    ReadWrite      True

NAME                                             STORE                REFRESH INTERVAL   STATUS         READY
externalsecret.external-secrets.io/eventflow-secrets aws-secretsmanager 1h               SecretSynced   True
```

Then inspect only the keys in the resulting Secret. This confirms the expected entries exist without printing their encoded values:

```bash
kubectl get secret eventflow-secrets -n eventflow-prod -o jsonpath='{.data}' | jq 'keys'
```
Expected output (keys only — never print decoded secret values in shared logs!):
```json
[
  "DATABASE_URL",
  "JWT_SIGNING_KEY",
  "QR_HMAC_SECRET",
  "REDIS_URL"
]
```

## Production Gotchas

1. **`AccessDenied` when `SecretStore` validates IRSA**
   - **Cause:** Trust policy condition `:sub` mismatch (wrong namespace or ServiceAccount name) or missing `arn:aws:secretsmanager:...-*` suffix wildcard (Secrets Manager appends a 6-character random suffix to ARNs).
   - **Fix/Debug:** Check `kubectl describe externalsecret eventflow-secrets -n eventflow-prod` and verify the exact `:sub` claim matches `system:serviceaccount:eventflow-prod:eso-sa`.
2. **Pods keep stale credentials after Secrets Manager rotation**
   - **Cause:** ESO updates the Kubernetes `Secret` object every `1h`, but pods injecting secrets via `envFrom` only read environment variables at container startup.
   - **Fix/Debug:** Run Stakater Reloader (annotation `reloader.stakater.com/auto: "true"`) or trigger a rolling restart: `kubectl rollout restart deploy/booking-api deploy/ticket-worker -n eventflow-prod`.
3. **Accidentally decoding secrets in CI or terminal transcripts**
   - **Cause:** Running `kubectl get secret eventflow-secrets -o yaml` pastes base64-encoded secrets directly into logs.
   - **Fix/Debug:** Inspect only keys with `jq 'keys'`. Treat base64 as plaintext encoding, never encryption.

## Takeaways

- Keep ordinary settings in ConfigMaps and credentials in a managed secret store.
- IRSA uses a scoped ServiceAccount identity and temporary credentials instead of static AWS keys.
- Verify synchronization status and inspect secret key names only; never print credential values.
