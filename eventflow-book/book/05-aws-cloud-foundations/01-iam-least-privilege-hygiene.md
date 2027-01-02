# Phase 05 • Page 5.1 — IAM Least-Privilege & Account Hygiene

> **Goal:** Lock down the AWS account root user, establish role-based access in `us-east-1`, and attach scoped least-privilege IAM policies for EventFlow operators and CI/CD pipelines before provisioning a single cloud resource.

## Before You Begin

Use an AWS account you control, and confirm that the `eventflow-admin` profile is signed in to the intended account before changing account-wide settings or creating roles. These commands change access controls: an overly restrictive policy can block work, while an overly broad trust policy can grant unintended access. Review every policy and replace the account and repository placeholders before applying it. This page creates IAM configuration rather than compute or database resources, but role use and downstream AWS resources may incur charges.

You need the AWS CLI configured for IAM Identity Center (SSO) and permission to inspect account settings, update the account password policy, and create and manage IAM roles and policies. The next notes use the roles and region guardrail introduced here.

## Key Terms

- **Root user:** The original identity with unrestricted access to an AWS account. Keep it for rare account-recovery or billing tasks, not daily work.
- **IAM (Identity and Access Management):** AWS's system for deciding which identities may perform which actions on which resources.
- **Role:** An identity with a set of permissions that a trusted person or service can temporarily assume.
- **IAM Identity Center / SSO:** AWS's sign-in service for human users. It provides temporary role credentials instead of requiring a long-lived access key.
- **STS:** AWS Security Token Service, which issues temporary credentials for an assumed role.
- **Least privilege:** Grant only the actions and resources needed for a task.
- **OIDC:** OpenID Connect, a standard that lets an external identity provider—here, GitHub Actions—prove its identity and request temporary AWS credentials.
- **ARN (Amazon Resource Name):** AWS's identifier format for a specific resource, such as one ECR repository.

---

## Mental Model / Visual Diagram

```text
Root Account (MFA + Hardware Key, Locked Away)
   │
   └──▶ IAM Identity Center / Admin Role (SSO + Short-Lived STS Tokens)
           ├──▶ eventflow-infra-role     (Terraform: VPC, EKS, RDS, ECR in us-east-1)
           ├──▶ eventflow-ci-ecr-role    (GitHub OIDC: Push/Pull eventflow/* images only)
           └──▶ eventflow-readonly-role  (Auditors / On-Call: Describe* & ViewOnly)
                        │
                        ▼
        ZERO Long-Lived Static Access Keys · Explicit Deny Outside us-east-1
```

---

## Hands-On Implementation

### 1. Account Hygiene Baseline & CLI Profile Setup

Never use the root account for daily work and never commit long-lived access keys to disk. Configure an AWS SSO profile pinned to `us-east-1`:

The first commands set consistent defaults and sign in; the account-summary query then reports whether root MFA and access keys are configured. The password-policy update applies to IAM users in the account, including any break-glass user, so run it only after confirming the account and reviewing the intended policy.

```bash
# Set strict region default and verify caller identity
export AWS_DEFAULT_REGION="us-east-1"

aws configure set region us-east-1 --profile eventflow-admin
aws configure set output json --profile eventflow-admin

# Authenticate with short-lived STS credentials (Identity Center / SSO)
aws sso login --profile eventflow-admin

# Check account-wide password policy and root MFA status
aws iam get-account-summary --profile eventflow-admin \
  --query 'SummaryMap.{RootMFA:AccountMFAEnabled,AccessKeys:AccountAccessKeysPresent,Users:Users,Roles:Roles}' \
  --output table

# Enforce strong IAM password policy (for any break-glass IAM user)
aws iam update-account-password-policy --profile eventflow-admin \
  --minimum-password-length 16 \
  --require-symbols \
  --require-numbers \
  --require-uppercase-characters \
  --require-lowercase-characters \
  --allow-users-to-change-password \
  --max-password-age 90 \
  --password-reuse-prevention 12
```

### 2. Roles vs. Users Decision Matrix

Humans and automated workloads should normally use roles, because their temporary credentials can be replaced without distributing permanent keys. A static access key is a long-lived credential tied to an IAM user, so reserve it only for a legacy integration that cannot use a role.

| Identity Type | EventFlow Use Case | Credential Lifetime | Allowed? |
| --- | --- | --- | :---: |
| **Root user** | Account closure, billing plan change, support tier | MFA hardware key, stored offline | Break-glass only |
| **IAM Identity Center / SSO Role** | Human operators running Terraform or inspecting EKS | 1–8 hour temporary STS token | Yes (default) |
| **IAM Role + OIDC Trust** | GitHub Actions pushing `eventflow/*` images to ECR | 15–60 min federated token | Yes (default) |
| **IAM Role (IRSA / Pod Identity)** | `booking-api` (`:4000`) & `ticket-worker` (`:5000`) calling AWS APIs | Auto-rotated projected token | Yes (default) |
| **IAM User with static key** | Legacy third-party tool without OIDC/STS | Never expires until rotated | Avoid |

### 3. Least-Privilege Policy: GitHub Actions ECR Push (`us-east-1`)

An IAM policy is a JSON document that grants or denies specific API actions. This policy permits the listed image operations only on the three EventFlow repositories; `GetAuthorizationToken` uses `Resource: "*"`, as required for that ECR action. The final statement explicitly denies ECR actions outside the locked region.

Save as `infra/iam/eventflow-ci-ecr-policy.json`. Replace `123456789012` with your AWS account ID:

```bash
mkdir -p infra/iam
cat <<'EOF' > infra/iam/eventflow-ci-ecr-policy.json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "ECRAuthToken",
      "Effect": "Allow",
      "Action": "ecr:GetAuthorizationToken",
      "Resource": "*"
    },
    {
      "Sid": "EventFlowECRPushPull",
      "Effect": "Allow",
      "Action": [
        "ecr:BatchCheckLayerAvailability",
        "ecr:BatchGetImage",
        "ecr:CompleteLayerUpload",
        "ecr:DescribeImages",
        "ecr:DescribeRepositories",
        "ecr:GetDownloadUrlForLayer",
        "ecr:InitiateLayerUpload",
        "ecr:PutImage",
        "ecr:UploadLayerPart"
      ],
      "Resource": [
        "arn:aws:ecr:us-east-1:123456789012:repository/eventflow/web",
        "arn:aws:ecr:us-east-1:123456789012:repository/eventflow/booking-api",
        "arn:aws:ecr:us-east-1:123456789012:repository/eventflow/ticket-worker"
      ]
    },
    {
      "Sid": "DenyOutsideUsEast1",
      "Effect": "Deny",
      "Action": "ecr:*",
      "Resource": "*",
      "Condition": {
        "StringNotEquals": {
          "aws:RequestedRegion": "us-east-1"
        }
      }
    }
  ]
}
EOF
```

### 4. Region Guardrail Policy (Region Lock to `us-east-1`)

This separate policy is an account guardrail, not an ECR permission policy. The block below only writes the JSON file; it does not attach the policy. Attach it to developer/CI roles to prevent accidental VPC, RDS, or EKS sprawl in unintended regions. `NotAction` leaves the listed global/control-plane actions outside the region-based deny; review those exceptions against your account's needs before attaching the policy.

```bash
cat <<'EOF' > infra/iam/eventflow-region-lock.json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "DenyNonUsEast1Workloads",
      "Effect": "Deny",
      "NotAction": [
        "iam:*",
        "sts:*",
        "organizations:*",
        "route53:*",
        "cloudfront:*",
        "wafv2:*",
        "support:*",
        "budgets:*"
      ],
      "Resource": "*",
      "Condition": {
        "StringNotEquals": {
          "aws:RequestedRegion": "us-east-1"
        }
      }
    }
  ]
}
EOF
```

### 5. Create OIDC Trust Policy & IAM Role for CI

The trust policy answers **who may assume the role**; the permissions policy above answers **what the role may do**. The `sub` condition is deliberately restricted to a repository's `main` branch. Replace `your-org/eventflow` with the exact GitHub owner and repository before creating the role. The GitHub Actions OIDC provider must already be registered in this AWS account; this sequence does not create it. The commands render the account-specific permissions policy, write the trust policy, then create the role and attach its permissions.

```bash
ACCOUNT_ID=$(aws sts get-caller-identity --profile eventflow-admin --query Account --output text)

# Substitute account ID into a rendered copy
sed "s/123456789012/${ACCOUNT_ID}/g" infra/iam/eventflow-ci-ecr-policy.json \
  > /tmp/eventflow-ci-ecr-policy.rendered.json

cat <<EOF > infra/iam/eventflow-ci-trust.json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": {
        "Federated": "arn:aws:iam::${ACCOUNT_ID}:oidc-provider/token.actions.githubusercontent.com"
      },
      "Action": "sts:AssumeRoleWithWebIdentity",
      "Condition": {
        "StringEquals": {
          "token.actions.githubusercontent.com:aud": "sts.amazonaws.com"
        },
        "StringLike": {
          "token.actions.githubusercontent.com:sub": "repo:your-org/eventflow:ref:refs/heads/main"
        }
      }
    }
  ]
}
EOF

aws iam create-role \
  --profile eventflow-admin \
  --role-name eventflow-ci-ecr-role \
  --assume-role-policy-document file://infra/iam/eventflow-ci-trust.json \
  --description "Least-privilege GitHub Actions role for EventFlow ECR pushes"

aws iam put-role-policy \
  --profile eventflow-admin \
  --role-name eventflow-ci-ecr-role \
  --policy-name eventflow-ecr-push-only \
  --policy-document file:///tmp/eventflow-ci-ecr-policy.rendered.json

rm -f /tmp/eventflow-ci-ecr-policy.rendered.json
```

---

## Verification Checklist

The checks below inspect the active identity and account summary, validate the policy files as JSON, and ask IAM's policy simulator to evaluate one allowed and one denied ECR request. JSON parsing proves syntax only; the simulator result is a policy evaluation, not proof that a real GitHub workflow can assume the role.

```bash
# 1. Verify region and identity
aws sts get-caller-identity --profile eventflow-admin --output table

# 2. Confirm Root MFA is enabled (must equal 1) and root access keys = 0
aws iam get-account-summary --profile eventflow-admin \
  --query 'SummaryMap.[AccountMFAEnabled,AccountAccessKeysPresent]' --output text

# 3. Validate JSON syntax of all IAM policy files
python3 -m json.tool infra/iam/eventflow-ci-ecr-policy.json > /dev/null && echo "PASS: ECR policy JSON valid"
python3 -m json.tool infra/iam/eventflow-region-lock.json > /dev/null && echo "PASS: Region lock JSON valid"

# 4. Dry-run simulate policy: ECR push in us-east-1 allowed, eu-west-1 denied
ACCOUNT_ID=$(aws sts get-caller-identity --profile eventflow-admin --query Account --output text)
aws iam simulate-principal-policy \
  --profile eventflow-admin \
  --policy-source-arn "arn:aws:iam::${ACCOUNT_ID}:role/eventflow-ci-ecr-role" \
  --action-names ecr:PutImage \
  --resource-arns "arn:aws:ecr:us-east-1:${ACCOUNT_ID}:repository/eventflow/booking-api" \
  --context-entries ContextKeyName=aws:RequestedRegion,ContextKeyValues=us-east-1,ContextKeyType=string \
  --query 'EvaluationResults[0].EvalDecision' --output text

aws iam simulate-principal-policy \
  --profile eventflow-admin \
  --policy-source-arn "arn:aws:iam::${ACCOUNT_ID}:role/eventflow-ci-ecr-role" \
  --action-names ecr:PutImage \
  --resource-arns "arn:aws:ecr:eu-west-1:${ACCOUNT_ID}:repository/eventflow/booking-api" \
  --context-entries ContextKeyName=aws:RequestedRegion,ContextKeyValues=eu-west-1,ContextKeyType=string \
  --query 'EvaluationResults[0].EvalDecision' --output text
```

**Expected output:**

```text
1	0
PASS: ECR policy JSON valid
PASS: Region lock JSON valid
allowed
explicitDeny
```

The first line reports root MFA enabled (`1`) and no root access keys (`0`). The two JSON checks confirm that both local policy documents parse. The simulator should return `allowed` for the `us-east-1` repository and `explicitDeny` for the `eu-west-1` request. If the values differ, stop and review the account, role, policy attachment, and region condition before using the role.

---

## Production Gotchas

1. **Forgetting `Resource: "*"` on `ecr:GetAuthorizationToken`.**
   - *Symptom:* `docker login` against ECR fails with `AccessDeniedException` even though repository-scoped permissions are attached.
   - *Fix:* AWS requires `Resource: "*"` exclusively for `ecr:GetAuthorizationToken`, while keeping `PutImage`/`UploadLayerPart` strictly scoped to the three `eventflow/*` repository ARNs.
2. **Applying a region-lock `Deny` without excluding global IAM/STS/Route53 actions.**
   - *Symptom:* Operators lose the ability to run `iam:GetRole`, `sts:GetCallerIdentity`, or manage Route53 DNS zones because global services evaluate without `aws:RequestedRegion=us-east-1`.
   - *Fix:* Always use `NotAction` with global control-plane services (`iam:*`, `sts:*`, `route53:*`, `cloudfront:*`, `budgets:*`).
3. **Leaving an overly broad OIDC `sub` wildcard (`repo:your-org/eventflow:*`).**
   - *Symptom:* Any pull request branch from a fork or unreviewed feature branch can assume the role and push images to ECR.
   - *Fix:* Restrict `sub` to `refs/heads/main` or signed GitHub Environment claims (e.g., `repo:your-org/eventflow:environment:prod`).

## Takeaways

- Use SSO for people and narrowly scoped, short-lived roles for automation; avoid static user keys.
- Keep the GitHub trust condition tied to the intended repository and branch, and verify both allowed and denied policy outcomes.
- Continue with the VPC design in [Page 5.2](02-vpc-subnets-nat-routes.md).

