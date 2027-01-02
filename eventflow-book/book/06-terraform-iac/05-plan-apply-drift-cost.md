# Phase 06 • Page 6.5 — Saved Plans, Drift Detection & Cost Guardrails

> **Goal:** Run deterministic, peer-reviewed Terraform deployments using saved plan files, catch console drift early with `-detailed-exitcode`, enforce EventFlow budget alerts in `us-east-1`, and safely destroy non-prod stacks without touching data.

Terraform **plan** compares the desired configuration with state and refreshed AWS information, then shows proposed changes. A saved plan file records that proposal for a later apply. **Drift** means the live AWS resources no longer match the configuration and state. Infracost estimates infrastructure cost from Terraform configuration; AWS Budgets provides a separate account-side alert.

**Safety and cost gate:** A plan is for review, not permission to proceed. Inspect the full plan and cost estimate before applying, confirm the target environment, and stop if any replacement or deletion is unexpected. Applying or destroying resources changes AWS and may incur charges; the production destroy warning below is intentional.

---

## Mental Model / Visual Diagram

```text
PR Opened ──▶ terraform plan -out=tfplan ──▶ Human Review + Infracost Diff
                                                       │
                                                       ▼ (merged to main)
                                            terraform apply tfplan  (EXACT reviewed diff!)
                                                       │
Nightly Cron ──▶ terraform plan -detailed-exitcode ────┴──▶ Exit 0: Clean · Exit 2: DRIFT ALERT! · Exit 1: Error
```

The pull-request path creates a plan and a readable review file. Only after the reviewed change is merged does the workflow apply that same saved plan, rather than generating a new proposal at apply time.

---

## Hands-On Implementation

### 1. Deterministic Saved Plan + Apply Workflow

Never run bare `terraform apply` in production — always execute the exact binary plan reviewed in the pull request. Before the `apply` step, confirm the plan and its target environment with the intended reviewers. Plan files can contain sensitive values, so do not commit them.

```bash
cd infra/terraform/envs/dev

# Generate immutable plan artifact (NEVER commit *.tfplan — it may hold sensitive values)
terraform plan -var-file="terraform.tfvars" -out="dev.tfplan"

# Render human-readable summary for PR review
terraform show -no-color dev.tfplan | tee dev-plan-review.txt

# Apply ONLY the exact reviewed plan (zero auto-approve surprises)
terraform apply "dev.tfplan"
rm -f dev.tfplan dev-plan-review.txt
```

The `terraform show` output is the human-readable review view; the binary `dev.tfplan` is what the apply command consumes. If review finds an unexpected change, do not apply that file; revise the configuration and review a newly generated plan.

### 2. Automated Drift Detection Script (`-detailed-exitcode`)

Save as `infra/terraform/scripts/check-drift.sh`. This refresh-only plan checks whether live resources differ without applying corrective changes. Exit code `0` means no changes were found, `2` means the plan found changes (reported here as drift), and `1` means the command failed. Treat exit `2` as a signal to investigate, not as an instruction to accept the change.

```bash
mkdir -p infra/terraform/scripts
cat <<'EOF' > infra/terraform/scripts/check-drift.sh
#!/usr/bin/env bash
set -euo pipefail

ENV="${1:-dev}"
WORKDIR="infra/terraform/envs/${ENV}"

terraform -chdir="$WORKDIR" init -input=false >/dev/null

set +e
terraform -chdir="$WORKDIR" plan -refresh-only -detailed-exitcode -input=false -var-file="terraform.tfvars"
RC=$?
set -e

case "$RC" in
  0) echo "CLEAN: ${ENV} matches Terraform state." ;;
  2) echo "DRIFT DETECTED: ${ENV} has manual console changes!" >&2; exit 2 ;;
  *) echo "ERROR: Drift check failed for ${ENV} (exit ${RC})." >&2; exit 1 ;;
esac
EOF
chmod +x infra/terraform/scripts/check-drift.sh
```

### 3. Cost Guardrails: Infracost + AWS Budgets

Run **Infracost** on PRs to estimate cost changes before apply. It can help surface surprises (like accidentally flipping `single_nat_gateway = false` or `db.r6g.4xlarge` in `dev`), but an estimate is a review input rather than a guarantee of the final bill.

```bash
# Estimate monthly EventFlow dev cost directly from Terraform HCL
infracost breakdown --path infra/terraform/envs/dev --terraform-var-file terraform.tfvars

# Compare PR branch delta against main
infracost diff --path infra/terraform/envs/dev --compare-to infracost-base.json
```

Pair pre-merge estimates with a live **AWS Budgets** alarm so billing surprises page you at 80% forecast:

```bash
cat <<'EOF' > infra/terraform/envs/dev/budgets.tf
resource "aws_budgets_budget" "eventflow_monthly" {
  name         = "eventflow-${var.env}-monthly-cap"
  budget_type  = "COST"
  limit_amount = var.env == "prod" ? "450" : "120"
  limit_unit   = "USD"
  time_unit    = "MONTHLY"

  notification {
    comparison_operator        = "GREATER_THAN"
    threshold                  = 80
    threshold_type             = "PERCENTAGE"
    notification_type          = "FORECASTED"
    subscriber_email_addresses = ["ops-alerts@example.com"]
  }
}
EOF
```

Treat both checks as gates: review the estimate delta and verify the budget notification destination and threshold before deploying a cost-changing plan. The budget resource is configuration until it is applied.

### 4. Clean Non-Prod Destroy Sequence (Cost Reset)

EKS (~$73/mo control plane + nodes) and NAT GW (~$32/mo) keep billing while idle. The commands below remove `dev` infrastructure after a destroy plan review. Confirm the working directory and that the target is `dev`; never proceed on a production environment without the snapshot and change ticket called out in the command.

```bash
# 1. Remove Kubernetes Ingress/ALB resources first so no orphan ENIs block subnet deletion
kubectl delete ingress --all -n eventflow-dev --ignore-not-found

# 2. Preview destroy plan before confirming
cd infra/terraform/envs/dev
terraform plan -destroy -var-file="terraform.tfvars" -out="destroy.tfplan"

# 3. Destroy only after confirming dev env (NEVER run on prod without snapshot + change ticket)
terraform apply "destroy.tfplan"
rm -f destroy.tfplan
```

---

## Verification Checklist

The ignore check should print its PASS message only when the plan file matches a Git ignore rule. Note that the `printf` command below appends patterns to `.gitignore`; it changes the file rather than only checking it. The syntax check should exit successfully and print its PASS message. The drift script's `CLEAN` result means its refresh-only plan found no changes for that environment; exit `2` instead signals reported drift, and exit `1` signals an error.

```bash
# 1. Confirm plan & state files are gitignored
printf '*.tfplan\n*.tfstate*\n.terraform/\n' >> .gitignore
git check-ignore -q infra/terraform/envs/dev/dev.tfplan && echo "PASS: .tfplan ignored by Git"

# 2. Validate drift detection script syntax & run dry check
bash -n infra/terraform/scripts/check-drift.sh && echo "PASS: check-drift.sh syntax valid"
./infra/terraform/scripts/check-drift.sh dev
```

The displayed `CLEAN` line is a possible result, not a guaranteed one: it depends on the current AWS account, backend state, and live resources. A successful syntax check only checks the shell script; this checklist does not validate the budget resource.

**Expected output:**

```text
PASS: .tfplan ignored by Git
PASS: check-drift.sh syntax valid
CLEAN: dev matches Terraform state.
```

---

## Production Gotchas

1. **Committing `*.tfplan` binary artifacts to Git.**
   - *Symptom:* Sensitive values or ARNs leak permanently into Git history (even if deleted in a later commit).
   - *Fix:* Store plans only as short-lived encrypted CI job artifacts and always add `*.tfplan` to `.gitignore`.
2. **Orphaned AWS EBS volumes or Classic ELBs after `terraform destroy`.**
   - *Symptom:* Monthly AWS bill continues charging after you thought `eventflow-dev` was deleted.
   - *Fix:* Delete Kubernetes PVCs/Ingresses first, then audit lingering resources in `us-east-1` with `aws ec2 describe-nat-gateways`, `aws elbv2 describe-load-balancers`, and `aws ec2 describe-volumes --filters Name=status,Values=available`.
3. **Treating `terraform refresh-only` as fixing drift automatically.**
   - *Symptom:* Running `apply -refresh-only` updates state to match a bad console click instead of reverting AWS back to Git.
   - *Fix:* Review **why** drift occurred first; only accept into state when intentional (e.g., emergency outage mitigation), otherwise run a normal `plan`/`apply` to restore desired state.

## Takeaways

- Review and apply the same saved plan; stop at unexpected replacements, deletions, or costs.
- Use drift alerts to investigate manual changes, and pair estimates with a live budget notification.
- Destroy only the intended non-production environment after reviewing its destroy plan and completing the stated cleanup.
- Next: Phase 07 — Ansible Configuration.
