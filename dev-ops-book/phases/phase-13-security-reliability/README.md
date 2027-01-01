# Phase 13: Security, Reliability, Disaster Recovery, and Interview Prep

## Outcome

Apply restricted Pod Security Admission to TicketFlow environments, constrain
gateway ingress with an EKS NetworkPolicy example, rehearse a safe single-pod
failure, and prove that the encrypted Phase 6 RDS backups can restore into a new,
private database instance. Use the same controls to explain production tradeoffs in
an interview.

## Security baseline

The Phase 6 foundation already encrypts RDS and EKS secrets with a rotated KMS key,
stores the generated database master password in Secrets Manager, keeps RDS private,
enables Multi-AZ and seven days of automated backups, and protects RDS from accidental
deletion. Phase 10 adds immutable ECR tags, image scanning, and short-lived GitHub OIDC
credentials. Phase 11's workloads use a non-root identity, read-only root filesystem,
capability drops, seccomp `RuntimeDefault`, resource bounds, and no default API token.

Apply restricted Pod Security labels after all three environment namespaces exist:

```sh
kubectl config current-context
kubectl apply --dry-run=server -f manifests/namespace-security.yaml
kubectl apply -f manifests/namespace-security.yaml
kubectl get namespaces ticketflow-dev ticketflow-staging ticketflow-prod \
  --show-labels
```

The enforce/audit/warn labels apply to the three TicketFlow namespaces only. The
restricted policy can reject pods that do not meet the cluster's current PSA rules;
check the warning and audit results before applying it to a new workload. Do not
disable a control to make an incompatible chart deploy.

### Optional gateway NetworkPolicy

`manifests/gateway-network-policy.example.yaml` allows gateway traffic only from
`frontend` and the observability namespace. It leaves egress unselected so existing
approved database, cache, queue, and DNS flows are not silently blocked. This policy
is an example for `ticketflow-dev`, not a substitute for AWS security groups.

Apply it only after confirming the Amazon VPC CNI NetworkPolicy enforcement agent is
enabled and that the cluster's actual pod labels and network paths match the example.
Without an enforcing CNI, a NetworkPolicy object may have no effect. First inspect the
target context and current resources:

```sh
kubectl config current-context
kubectl -n ticketflow-dev get pods,services
kubectl apply --dry-run=server -f manifests/gateway-network-policy.example.yaml
```

If the test plan is approved, apply the policy and verify frontend-to-gateway calls,
Prometheus scrapes, and all required egress before promoting it to staging. Never
apply an untested network policy to production.

```sh
kubectl apply -f manifests/gateway-network-policy.example.yaml
```

## SLOs and incident response

Start with measurable service-level indicators; the example targets below are
discussion values, not a production commitment:

| Indicator | Example objective | Signal |
| --- | --- | --- |
| Successful user requests | 99.9% over 30 days | Prometheus request counters and edge health |
| Request latency | p95 below 500 ms | Histogram instrumentation required before using this target |
| Booking durability | No acknowledged booking lost | Database recovery and reconciliation drill |
| Recovery point | At most 15 minutes | Confirm actual RDS point-in-time recovery window |
| Recovery time | At most 4 hours | Time a complete restore and application reconnection drill |

Phase 12 currently exports request counts, not latency histograms. Do not claim or
alert on a latency SLO until histogram instrumentation exists. Define error-budget
policy, paging thresholds, owners, and support windows with the service stakeholders.

For an incident: identify the affected user journey and time window; check the Phase
12 service targets, 5xx alerts, logs, traces, and dependency health; preserve relevant
logs and deployment/image SHAs; assign an incident lead and communications owner;
mitigate using the last verified immutable image or a reviewed GitOps rollback; then
record impact, root cause, and follow-up actions. Do not copy tokens, payment data, or
unredacted personal information into tickets or chat.

## Safe resilience exercise

Run this only in `ticketflow-staging` during an approved window, with a second
replica healthy and an observer watching Phase 12. It deletes one specifically named
frontend pod so its controller recreates it; it does not stop a node or touch data.

```sh
kubectl config current-context
kubectl -n ticketflow-staging get pods \
  --selector=app.kubernetes.io/name=frontend
# Choose one running pod name from the reviewed output.
export TARGET_FRONTEND_POD="REPLACE_WITH_ONE_RUNNING_FRONTEND_POD"
case "$TARGET_FRONTEND_POD" in
  frontend-*) ;;
  *) printf 'Refusing unexpected pod name: %s\n' "$TARGET_FRONTEND_POD" >&2; exit 2 ;;
esac
kubectl -n ticketflow-staging delete pod "$TARGET_FRONTEND_POD" --wait=true --timeout=2m
kubectl -n ticketflow-staging rollout status deployment/frontend --timeout=5m
kubectl -n ticketflow-staging get pods \
  --selector=app.kubernetes.io/name=frontend
```

Expected: the replacement pod becomes Ready, the Deployment returns to its desired
replica count, and the ServiceMonitor continues to show healthy targets. Stop if a
second replica is unhealthy, the target context is unexpected, or user-facing staging
checks fail. Do not run chaos experiments or fault injection against production from
this playbook.

## RDS point-in-time restore drill

Phase 6 retains seven days of automated backups. The script below restores the latest
available point into a **new** private instance; it never replaces the source. It
creates billable AWS resources. Run only with explicit approval in a non-production
account, after confirming the account, region, subnet group, and RDS security group.

```sh
export AWS_PROFILE=ticketflow-dev
export AWS_REGION=us-east-1
export EXPECTED_AWS_ACCOUNT_ID="111122223333"
export CONFIRM_NONPRODUCTION_RESTORE="I_APPROVE_NONPRODUCTION_RESTORE"
export SOURCE_DB_IDENTIFIER="ticketflow-postgres"
export RESTORE_DB_IDENTIFIER="ticketflow-drill-20260115"
export DB_SUBNET_GROUP="ticketflow-data"
export RDS_SECURITY_GROUP_ID="sg-0123456789abcdef0"
scripts/restore_rds_instance.sh
```

Set the confirmation value only after an authorized reviewer approves this
non-production restore. Replace all examples with reviewed values. The restore identifier must start with
`ticketflow-drill-` and must not already exist. The script verifies the AWS account,
uses the latest restorable point, requests the reviewed database subnet group and
security group, disables public accessibility, and waits for the new instance to
become available. Verify the endpoint remains private, confirm the restored security
group rules, check application-level row counts and referential integrity using
approved read-only credentials, then record measured RPO/RTO. Do not connect
application production traffic to a drill instance.

The playbook does not automate cross-region recovery. A regional DR commitment needs
a separately approved backup-copy plan, destination KMS key and grants, replicated
secrets/configuration, network prerequisites, and a tested recovery exercise. A
successful in-region restore is not proof of regional recovery.

## Interview review

1. **Why immutable image tags?** A full commit SHA makes the scanned artifact
   identifiable and prevents a deployment tag from silently changing contents.
2. **Why OIDC instead of AWS keys in GitHub?** The workflow gets a short-lived role
   session constrained by repository and branch trust conditions.
3. **What does GitOps change during rollback?** Revert the desired-state commit and
   let Argo CD reconcile; avoid editing live resources that Git will overwrite.
4. **How do readiness and liveness differ?** Readiness controls traffic eligibility;
   liveness detects a process that should be restarted.
5. **How do you know metrics are useful?** They answer a defined SLI/SLO question with
   bounded labels and actionable alerts.
6. **Why keep logs and traces private?** They can reveal internal topology and
   sensitive business data; restrict access, redact content, and set retention.
7. **What proves a backup is usable?** A timed restore into isolation plus data and
   application-level validation, not merely a green backup status.
8. **How do you reduce blast radius?** Least-privilege roles, private data services,
   namespace boundaries, resource quotas, admission controls, and staged promotion.
9. **How should a team respond to an exhausted error budget?** Pause risky releases,
   prioritize reliability work, and communicate the measured impact and plan.
10. **What changes before a production chaos test?** Written hypothesis, owner,
    approved window, abort thresholds, observability, and a tested recovery path.

## Verification

From this directory:

```sh
bash -n scripts/restore_rds_instance.sh
PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v
python3 - <<'PY'
from pathlib import Path
import yaml

for manifest in sorted(Path("manifests").glob("*.yaml")):
    list(yaml.safe_load_all(manifest.read_text(encoding="utf-8")))
    print(f"PASS {manifest}")
PY
```

Expected: shell syntax passes, both safety tests pass without contacting AWS, and the
Kubernetes manifests parse. The RDS script intentionally contacts AWS and creates an
instance; do not run it as a syntax check.
PSA admission, NetworkPolicy enforcement, alert delivery, chaos recovery, and RDS
restore must be verified against an approved non-production EKS environment.
