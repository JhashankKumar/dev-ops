# Phase 09 • Page 9.3 — Route 53 DNS Records & ExternalDNS Automation

> **Goal:** Map human-friendly EventFlow domains (`eventflow.example.com`, `staging.eventflow.example.com`, `dev.eventflow.example.com`) to AWS ALBs using Route 53 Alias A/AAAA records managed automatically by ExternalDNS with zone-scoped IRSA.

## Before You Begin

This page assumes the cluster and its ALB are available, and that you control `eventflow.example.com`. A **hosted zone** is Route 53's authoritative collection of DNS records for a domain. DNS lets clients look up a hostname and find where to connect. An Alias record is Route 53's AWS-specific pointer to an AWS resource such as an ALB. ExternalDNS watches Kubernetes resources and updates DNS to match their hostname annotations; IRSA limits its AWS access to a Kubernetes service account.

**Cost and safety:** A Route 53 hosted zone has an ongoing charge, and public DNS changes affect every client using the name. Creating a zone does not itself make it authoritative: its name servers must be delegated at the registrar. Confirm whether the zone already exists before running the create command. The ExternalDNS role can change records in its configured zone; verify the zone ID, domain filter, TXT owner, and `upsert-only` policy before installing it.

## Mental Model / Visual Diagram

The hostname annotation is the desired name. ExternalDNS compares it with the DNS records it owns, then creates or updates records and a TXT ownership marker. The marker helps distinguish records managed by this cluster from other DNS records.

```text
Ingress Annotation                          ExternalDNS Pod (IRSA)             Amazon Route 53 Hosted Zone
external-dns.alpha.kubernetes.io/hostname ──▶ Watches Ingress & Service ──▶ Upserts Alias A / AAAA records
  = eventflow.example.com                     (scoped to 1 Zone ID!)         + TXT ownership marker record
                                                                                  │
User Browser ──▶ dig eventflow.example.com ──▶ ALB Dualstack IPs (AZ a/b) ────────┘
```

| Environment | Hostname | Record Type | Managed By |
| --- | --- | --- | --- |
| `eventflow-dev` | `dev.eventflow.example.com` | Route 53 Alias `A` + `AAAA` | ExternalDNS |
| `eventflow-staging` | `staging.eventflow.example.com` | Route 53 Alias `A` + `AAAA` | ExternalDNS |
| `eventflow-prod` | `eventflow.example.com` (apex) | Route 53 Alias `A` + `AAAA` | ExternalDNS |

> **Why Alias instead of CNAME?** DNS RFC forbids `CNAME` records at a zone apex (`eventflow.example.com`). Route 53 **Alias** records resolve cleanly at the apex, track ALB IP changes automatically, and incur **zero DNS query charges** for AWS ALB targets.

The record type is `A` for IPv4 and `AAAA` for IPv6. The table uses both so clients can resolve either address family when the ALB supports it. A TXT ownership record is metadata for ExternalDNS, not a client-facing destination.

## Hands-On Implementation

### 1. Look Up (or Create) the Route 53 Hosted Zone

The following command creates a new public hosted zone and returns its delegation name servers. Do not run it if you already have the intended zone: first find and use that zone's ID, or a duplicate zone may be created. After creation, verify the returned name servers and delegate them at your registrar; DNS changes may take time to become visible.

```bash
aws route53 create-hosted-zone \
  --name eventflow.example.com \
  --caller-reference "eventflow-$(date +%s)" \
  --hosted-zone-config Comment="EventFlow public DNS zone"

HOSTED_ZONE_ID=$(aws route53 list-hosted-zones-by-name \
  --dns-name eventflow.example.com \
  --query "HostedZones[0].Id" --output text | sed 's|/hostedzone/||')

echo "HOSTED_ZONE_ID=${HOSTED_ZONE_ID}"

# Display NS records to delegate at your domain registrar
aws route53 get-hosted-zone --id "${HOSTED_ZONE_ID}" \
  --query "DelegationSet.NameServers" --output table
```

### 2. Create Least-Privilege IAM Role for ExternalDNS (IRSA)

The role's trust policy restricts which service account may assume it. Its permissions allow record changes only in the selected hosted zone while permitting the listed read operations. Check that `HOSTED_ZONE_ID` is the intended zone before creating the role and inline policy.

```bash
OIDC_URL=$(aws eks describe-cluster --name eventflow-eks --region us-east-1 \
  --query "cluster.identity.oidc.issuer" --output text)
OIDC_HOST=${OIDC_URL#https://}

cat <<EOF > /tmp/external-dns-trust.json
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
          "${OIDC_HOST}:sub": "system:serviceaccount:external-dns:external-dns"
        }
      }
    }
  ]
}
EOF

cat <<EOF > /tmp/external-dns-policy.json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": ["route53:ChangeResourceRecordSets"],
      "Resource": "arn:aws:route53:::hostedzone/${HOSTED_ZONE_ID}"
    },
    {
      "Effect": "Allow",
      "Action": [
        "route53:ListHostedZones",
        "route53:ListResourceRecordSets",
        "route53:ListTagsForResource"
      ],
      "Resource": "*"
    }
  ]
}
EOF

aws iam create-role \
  --role-name eventflow-external-dns-role \
  --assume-role-policy-document file:///tmp/external-dns-trust.json

aws iam put-role-policy \
  --role-name eventflow-external-dns-role \
  --policy-name EventFlowExternalDNSPolicy \
  --policy-document file:///tmp/external-dns-policy.json
```

### 3. Install ExternalDNS via Helm (With `upsert-only` Safety)

The chart gives ExternalDNS permission to watch Ingresses and publish matching hostnames. `policy=upsert-only` permits additions and updates but prevents automatic deletion if an Ingress temporarily disappears. This avoids one class of accidental outage; it also means retired records must be reviewed and removed deliberately.

```bash
helm repo add external-dns https://kubernetes-sigs.github.io/external-dns/
helm repo update

helm upgrade --install external-dns external-dns/external-dns \
  --namespace external-dns \
  --create-namespace \
  --version 1.15.2 \
  --set provider.name=aws \
  --set env[0].name=AWS_DEFAULT_REGION \
  --set env[0].value=us-east-1 \
  --set domainFilters[0]=eventflow.example.com \
  --set txtOwnerId=eventflow-eks \
  --set txtPrefix=_externaldns. \
  --set policy=upsert-only \
  --set sources[0]=ingress \
  --set serviceAccount.create=true \
  --set serviceAccount.name=external-dns \
  --set serviceAccount.annotations."eks\.amazonaws\.com/role-arn"=arn:aws:iam::123456789012:role/eventflow-external-dns-role \
  --wait
```

### 4. Manual Alias Record Reference (When Not Using ExternalDNS)

This is a reference for manual bootstrapping, not an additional step when ExternalDNS owns the record. A Route 53 `UPSERT` creates or replaces the named record, so confirm the name and ALB target before submitting a change.

Save as `k8s/ingress/route53-alias-change.json` if you ever bootstrap a record directly with AWS CLI:

```json
{
  "Comment": "EventFlow prod ALB Alias A record",
  "Changes": [
    {
      "Action": "UPSERT",
      "ResourceRecordSet": {
        "Name": "eventflow.example.com",
        "Type": "A",
        "AliasTarget": {
          "HostedZoneId": "Z35SXDOTRQ7X7K",
          "DNSName": "k8s-eventflo-eventflo-8f2a9c1b23-123456789.us-east-1.elb.amazonaws.com",
          "EvaluateTargetHealth": true
        }
      }
    }
  ]
}
```

> `Z35SXDOTRQ7X7K` is the fixed AWS Canonical Hosted Zone ID for ALBs in **`us-east-1`**. Verify via `aws elbv2 describe-load-balancers --region us-east-1`.

## Verification Checklist

The controller logs show whether ExternalDNS planned and successfully submitted changes. Then `dig` asks DNS for the currently visible IPv4 addresses. A missing response can mean the record has not propagated or the domain is not delegated to this hosted zone; it does not by itself distinguish those causes.

```bash
kubectl logs -n external-dns -l app.kubernetes.io/name=external-dns --tail=20
```
Expected output contains:
```text
level=info msg="Desired change: CREATE eventflow.example.com A"
level=info msg="Desired change: CREATE eventflow.example.com AAAA"
level=info msg="1 record(s) in zone eventflow.example.com. [Id: /hostedzone/Z0123456789] were successfully updated"
```

```bash
dig +short eventflow.example.com A
```
Expected output:
```text
52.71.104.22
3.224.198.11
```

## Production Gotchas

1. **ExternalDNS creates duplicate records fighting another cluster**
   - **Cause:** Two clusters share the same Route 53 Hosted Zone and same `txtOwnerId`.
   - **Fix/Debug:** Compare each cluster's configured `txtOwnerId` and inspect TXT ownership records with `dig +short TXT _externaldns.a-eventflow.example.com`. Assign unique owner IDs per cluster (e.g., `eventflow-eks-prod` vs `eventflow-eks-nonprod`) only after deciding which cluster should own each record.
2. **Stale negative DNS caching after registrar NS switch**
   - **Cause:** Local ISP resolvers cache `NXDOMAIN` during propagation of new Route 53 NS delegation.
   - **Fix/Debug:** Query authoritative Route 53 nameservers directly: `dig @ns-123.awsdns-15.com eventflow.example.com A`. If that succeeds but a recursive resolver does not, compare the registrar's NS delegation and allow cached results to expire before making further record changes.
3. **Accidentally wiping prod records with `policy=sync`**
   - **Cause:** Deleting a Helm release or renaming an Ingress immediately deletes its Route 53 record under `policy=sync`.
   - **Fix/Debug:** Confirm the live chart policy before changing or deleting an Ingress/Helm release. Keep `policy=upsert-only` for production clusters and prune retired records deliberately via change review.

## Takeaways

- DNS connects a readable hostname to the ALB; it is separate from the ALB's routing rules and TLS certificate.
- Use one intended hosted zone, zone-scoped permissions, and a distinct TXT owner for each cluster.
- Check delegation, controller logs, ownership markers, and DNS responses in that order when a name does not resolve.
- Page 9.4 uses Route 53 DNS validation to obtain a certificate for the domain.
