# Phase 09 • Page 9.4 — `cert-manager` & Let's Encrypt TLS Certificates

> **Goal:** Install `cert-manager` on `eventflow-eks`, configure both staging and production Let's Encrypt `ClusterIssuer` resources using Route 53 DNS-01 validation via IRSA, and issue an auto-renewing TLS certificate for `eventflow.example.com`.

## Before You Begin

This assumes the Route 53 public hosted zone and cluster from Pages 9.1 and 9.3 exist, and that the example email, AWS account ID, and hosted-zone ID are replaced with values for resources you control. **TLS** encrypts traffic and lets clients verify the server's identity using a certificate. `cert-manager` automates requesting and renewing certificates. Let's Encrypt is a certificate authority; an ACME `Issuer` tells cert-manager which ACME service and validation method to use.

With **DNS-01**, cert-manager proves domain control by publishing a temporary TXT record under `_acme-challenge`. The challenge can issue wildcard certificates and does not require public port 80. IRSA lets cert-manager publish those records using narrowly scoped Route 53 permissions.

**Safety:** Let's Encrypt production has issuance limits, so test the DNS and IAM path against the staging issuer first. A staging certificate is intentionally not trusted by browsers. Do not expose or copy private-key Secrets. Deleting the live `eventflow-tls` Secret can interrupt TLS until a replacement is issued; inspect the issuer and certificate status before doing that.

**Cost:** This procedure does not create an ALB, but it adds cert-manager workloads to the existing EKS cluster and creates Route 53 challenge records. Account for the existing cluster and hosted-zone costs, and avoid deploying duplicate controllers.

## Mental Model / Visual Diagram

The `Certificate` resource is the request. cert-manager creates an ACME order and DNS challenge, waits for the authority to validate the TXT record, then stores the issued certificate and private key in the named Kubernetes Secret. It renews the certificate before it expires.

![cert-manager Automated ACME TLS Certificate Lifecycle](../../assets/diagrams/phase-09/cert-manager-tls-lifecycle.svg)

```text
Certificate CRD ──▶ Order (CSR) ──▶ Challenge (DNS-01 TXT) ──▶ Secret (eventflow-tls) ──▶ HTTPS Live
(eventflow-prod)   (Let's Encrypt) (_acme-challenge in R53)   (90-day validity)         (TLS 1.2 / 1.3)
       ▲                                                            │
       └────────────────── auto-renew 30 days before expiry ────────┘
```

| Challenge Type | Requires Public `:80`? | Supports Wildcards (`*.eventflow.example.com`)? | Recommended For |
| --- | :---: | :---: | --- |
| **DNS-01 (Route 53 + IRSA)** | No | **Yes** | EventFlow EKS (works even for private Ingresses) |
| **HTTP-01 (Ingress Solver)** | Yes | No | Simple single-host NGINX setups without DNS API |

> **ALB vs. In-Cluster TLS:** On AWS ALB Ingress, you can also use **AWS Certificate Manager (ACM)** with DNS validation for zero-touch renewal. Use **`cert-manager`** when terminating TLS inside Kubernetes (NGINX Ingress, Gateway API, internal mTLS, or multi-cloud portability).

This is a choice of where TLS terminates: ACM attaches a certificate to the AWS ALB; cert-manager stores a certificate in Kubernetes for an in-cluster proxy or workload. Do not configure both paths as though they were interchangeable—the selected Ingress controller must be configured to use the matching certificate.

## Hands-On Implementation

### 1. Create Route 53 IRSA Role for `cert-manager`

This role permits cert-manager's service account to create the DNS challenge records in the selected hosted zone and to check Route 53 change status. Verify the zone ID and account before creating the role and permissions.

```bash
HOSTED_ZONE_ID=$(aws route53 list-hosted-zones-by-name \
  --dns-name eventflow.example.com \
  --query "HostedZones[0].Id" --output text | sed 's|/hostedzone/||')

OIDC_URL=$(aws eks describe-cluster --name eventflow-eks --region us-east-1 \
  --query "cluster.identity.oidc.issuer" --output text)
OIDC_HOST=${OIDC_URL#https://}

cat <<EOF > /tmp/cert-manager-trust.json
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
          "${OIDC_HOST}:sub": "system:serviceaccount:cert-manager:cert-manager"
        }
      }
    }
  ]
}
EOF

cat <<EOF > /tmp/cert-manager-policy.json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": "route53:GetChange",
      "Resource": "arn:aws:route53:::change/*"
    },
    {
      "Effect": "Allow",
      "Action": [
        "route53:ChangeResourceRecordSets",
        "route53:ListResourceRecordSets"
      ],
      "Resource": "arn:aws:route53:::hostedzone/${HOSTED_ZONE_ID}"
    },
    {
      "Effect": "Allow",
      "Action": "route53:ListHostedZonesByName",
      "Resource": "*"
    }
  ]
}
EOF

aws iam create-role \
  --role-name eventflow-cert-manager-role \
  --assume-role-policy-document file:///tmp/cert-manager-trust.json

aws iam put-role-policy \
  --role-name eventflow-cert-manager-role \
  --policy-name EventFlowCertManagerRoute53 \
  --policy-document file:///tmp/cert-manager-policy.json
```

### 2. Install `cert-manager` via Helm

The chart installs cert-manager and its Kubernetes custom resource definitions (CRDs), which let Kubernetes accept `ClusterIssuer` and `Certificate` objects. The service-account annotation connects the controller to the role created above.

```bash
helm repo add jetstack https://charts.jetstack.io
helm repo update

helm upgrade --install cert-manager jetstack/cert-manager \
  --namespace cert-manager \
  --create-namespace \
  --version v1.17.1 \
  --set crds.enabled=true \
  --set serviceAccount.annotations."eks\.amazonaws\.com/role-arn"=arn:aws:iam::123456789012:role/eventflow-cert-manager-role \
  --set securityContext.fsGroup=1001 \
  --wait
```

### 3. Define `ClusterIssuer` (Staging + Production)

An issuer is the named certificate authority configuration referenced by a certificate. Apply these configurations, then test issuance with the staging issuer before switching a request to production. Staging certificates are not browser-trusted. Save as `k8s/tls/cluster-issuers.yaml`:

```yaml
apiVersion: cert-manager.io/v1
kind: ClusterIssuer
metadata:
  name: letsencrypt-staging
spec:
  acme:
    email: platform-ops@eventflow.example.com
    server: https://acme-staging-v02.api.letsencrypt.org/directory
    privateKeySecretRef:
      name: letsencrypt-staging-account-key
    solvers:
      - dns01:
          route53:
            region: us-east-1
---
apiVersion: cert-manager.io/v1
kind: ClusterIssuer
metadata:
  name: letsencrypt-prod
spec:
  acme:
    email: platform-ops@eventflow.example.com
    server: https://acme-v02.api.letsencrypt.org/directory
    privateKeySecretRef:
      name: letsencrypt-prod-account-key
    solvers:
      - dns01:
          route53:
            region: us-east-1
```

### 4. Request the EventFlow TLS Certificate

The `secretName` is where cert-manager stores the certificate and key for an Ingress or workload to use. The requested names include the apex and wildcard domain; wildcard coverage applies to subdomains, not the apex. Save as `k8s/tls/eventflow-certificate.yaml`. Before applying, confirm that `issuerRef.name` matches the intended test stage; the displayed manifest currently says `letsencrypt-prod`, while the instruction is to test with staging first.

```yaml
apiVersion: cert-manager.io/v1
kind: Certificate
metadata:
  name: eventflow-prod-tls
  namespace: eventflow-prod
spec:
  secretName: eventflow-tls
  duration: 2160h     # 90 days
  renewBefore: 720h   # auto-renew 30 days before expiry
  privateKey:
    algorithm: ECDSA
    size: 256
    rotationPolicy: Always
  dnsNames:
    - eventflow.example.com
    - "*.eventflow.example.com"
  issuerRef:
    name: letsencrypt-prod
    kind: ClusterIssuer
```

Apply both manifests:

The commands create cluster-wide issuer resources and a certificate request in `eventflow-prod`. Apply only after selecting the intended issuer in the certificate manifest. Do not switch to production until staging issuance is successful.

```bash
kubectl apply -f k8s/tls/cluster-issuers.yaml
kubectl apply -f k8s/tls/eventflow-certificate.yaml
```

> **HTTP-01 Alternative:** If you run NGINX Ingress without Route 53 IAM permissions, swap the `solvers` block to:
> ```yaml
>     solvers:
>       - http01:
>           ingress:
>             ingressClassName: nginx
> ```
> and remove the wildcard entry `"*.eventflow.example.com"`.

## Verification Checklist

The first command checks issuer readiness and the certificate/order/challenge states. A `READY=True` certificate means cert-manager has stored a certificate in the referenced Secret. The `describe` output gives the validity and scheduled renewal times; it does not by itself prove the public Ingress is serving that certificate.

```bash
kubectl get clusterissuer
kubectl get certificate,order,challenge -n eventflow-prod
```
Expected output:
```text
NAME                  READY   AGE
letsencrypt-prod      True    3m
letsencrypt-staging   True    3m

NAME                                             READY   SECRET          AGE
certificate.cert-manager.io/eventflow-prod-tls   True    eventflow-tls   2m
```

```bash
kubectl describe certificate eventflow-prod-tls -n eventflow-prod | grep -E "Not After|Renewal Time|Message:"
```
Expected output:
```text
  Message:               Certificate is up to date and has not expired
  Not After:             2027-03-29T10:00:00Z
  Renewal Time:          2027-02-27T10:00:00Z
```

## Production Gotchas

1. **Hitting Let's Encrypt production rate limits (HTTP 429)**
   - **Cause:** Debugging IAM/DNS issues directly against `letsencrypt-prod` triggers 5 failed orders per hour.
   - **Fix/Debug:** Check error details with `kubectl describe challenge -n eventflow-prod`; confirm DNS and IAM against `letsencrypt-staging` until the certificate is `READY=True`, then switch `issuerRef.name` to `letsencrypt-prod`.
2. **DNS-01 challenge stuck at `Waiting for DNS-01 challenge propagation`**
   - **Cause:** Cluster CoreDNS caches an older negative response or IAM lacks `route53:GetChange`.
   - **Fix/Debug:** Inspect `kubectl logs -n cert-manager -l app=cert-manager --tail=50`, check the challenge's events with `kubectl describe challenge -n eventflow-prod`, and verify `_acme-challenge.eventflow.example.com` TXT exists via `dig +short TXT _acme-challenge.eventflow.example.com`. Confirm the configured role can read the change status and update the correct hosted zone.
3. **Switching from staging to prod keeps serving the untrusted staging cert**
   - **Cause:** `eventflow-tls` Secret already exists and cert-manager waits for re-issuance.
   - **Fix/Debug:** First confirm the Certificate references the production issuer and inspect its events. Deleting the Secret forces replacement but can interrupt TLS; do so only during an acceptable window and after confirming cert-manager can issue successfully: `kubectl delete secret eventflow-tls -n eventflow-prod`.

## Takeaways

- DNS-01 uses a temporary TXT record to prove control of a domain; it supports wildcard names without opening port 80.
- Test the full IAM and DNS flow against staging before selecting the production issuer.
- A ready certificate in a Kubernetes Secret is only useful when the selected Ingress/controller actually serves it; Page 9.5 verifies the public TLS endpoint.
