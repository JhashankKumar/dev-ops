# Phase 06 • Page 6.1 — Remote S3 State & Locking (`us-east-1`)

> **Goal:** Bootstrap an encrypted, versioned Amazon S3 backend in `us-east-1` with native S3 lockfile protection (Terraform 1.10+ `use_lockfile = true`) and optional DynamoDB compatibility so teammates and CI never corrupt EventFlow's state file.

Terraform **state** is Terraform's record of the resources it manages and their current identities. A **backend** is where that record is stored. Keeping state in a shared S3 backend lets teammates and CI work from the same record; a lock prevents two runs from changing it at the same time.

**Before you begin:** This page bootstraps persistent AWS resources. Use the admin SSO profile described below, confirm that the account is one you control, and verify that `us-east-1` is the intended region. Do not continue if the account or region is wrong.

---

## Mental Model / Visual Diagram

```text
Developer A ──┐                                    ┌──▶ S3 Bucket (versioned, SSE-KMS/AES256, private)
              ├──▶ terraform plan / apply ─────────┤      └── envs/prod/terraform.tfstate
CI Runner   ──┘      (acquire state lock first)    └──▶ Lock (use_lockfile=true .tflock OR DynamoDB table)
                                                              │
                                                              ▼
                                           Concurrent apply? BLOCKED with LockInfo!
```

The diagram shows both operators using one shared state object. Terraform obtains the lock before a plan or apply that uses the backend; a second concurrent operation waits or fails rather than writing state at the same time.

![Terraform Remote S3 State Storage and Distributed Locking](../../assets/diagrams/phase-06/terraform-state-locking.svg)

---

## Hands-On Implementation

The sequence first creates and protects the storage that Terraform cannot create for itself on its first run. Only after that bootstrap is complete do you point an environment root at the shared backend.

### 1. Bootstrap the State Bucket Once (`us-east-1`)

State storage cannot manage itself on day zero. This one-time script creates the bucket and applies its protections. S3 storage and requests, and the optional DynamoDB table, can incur charges; check current AWS pricing and your account budget before creating them. Review the account and bucket name before running the commands with your admin SSO profile; they change AWS resources.

```bash
export AWS_DEFAULT_REGION="us-east-1"
ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
STATE_BUCKET="eventflow-tfstate-${ACCOUNT_ID}-us-east-1"

# 1. Create S3 bucket (us-east-1 omits LocationConstraint)
aws s3api create-bucket \
  --bucket "$STATE_BUCKET" \
  --region us-east-1

# 2. Enable versioning (instant rollback for damaged state)
aws s3api put-bucket-versioning \
  --bucket "$STATE_BUCKET" \
  --versioning-configuration Status=Enabled

# 3. Enforce server-side encryption (AES256 default; KMS optional for regulated prod)
aws s3api put-bucket-encryption \
  --bucket "$STATE_BUCKET" \
  --server-side-encryption-configuration '{
    "Rules": [{"ApplyServerSideEncryptionByDefault": {"SSEAlgorithm": "AES256"}, "BucketKeyEnabled": true}]
  }'

# 4. Block ALL public access
aws s3api put-public-access-block \
  --bucket "$STATE_BUCKET" \
  --public-access-block-configuration \
    BlockPublicAcls=true,IgnorePublicAcls=true,BlockPublicPolicy=true,RestrictPublicBuckets=true

# 5. Enforce TLS-only access via bucket policy
cat <<EOF > /tmp/tfstate-tls-policy.json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Sid": "DenyInsecureTransport",
      "Effect": "Deny",
      "Principal": "*",
      "Action": "s3:*",
      "Resource": [
        "arn:aws:s3:::${STATE_BUCKET}",
        "arn:aws:s3:::${STATE_BUCKET}/*"
      ],
      "Condition": {
        "Bool": { "aws:SecureTransport": "false" }
      }
    }
  ]
}
EOF
aws s3api put-bucket-policy --bucket "$STATE_BUCKET" --policy file:///tmp/tfstate-tls-policy.json
rm -f /tmp/tfstate-tls-policy.json
```

### 2. Optional DynamoDB Lock Table (for Terraform < 1.10 Compatibility)

If all operators use Terraform 1.10+, native S3 locking (`use_lockfile = true`) eliminates the need for DynamoDB. If any team tool still runs Terraform 1.5–1.9, the lock table is a compatibility requirement: create it in the same intended account and region before initializing the backend.

```bash
aws dynamodb create-table \
  --table-name eventflow-tf-locks \
  --attribute-definitions AttributeName=LockID,AttributeType=S \
  --key-schema AttributeName=LockID,KeyType=HASH \
  --billing-mode PAY_PER_REQUEST \
  --region us-east-1 \
  --tags Key=Project,Value=eventflow Key=ManagedBy,Value=bootstrap
```

### 3. Configure `backend.tf` (Per Environment)

The backend block tells Terraform where to find the shared state and which lock mechanism to use. Create `infra/terraform/envs/dev/backend.tf`; repeat for `staging` and `prod` with distinct `key` paths. Each environment needs its own state file so a command for one environment cannot act on another environment's state.

```hcl
terraform {
  backend "s3" {
    bucket       = "eventflow-tfstate-123456789012-us-east-1"
    key          = "envs/dev/terraform.tfstate"
    region       = "us-east-1"
    encrypt      = true
    use_lockfile = true
    # For Terraform < 1.10, replace use_lockfile with:
    # dynamodb_table = "eventflow-tf-locks"
  }
}
```

### 4. Initialize the Backend

Initialize from the environment root so Terraform connects that root to its configured backend. `-reconfigure` tells Terraform to use this backend configuration rather than keep a prior backend setup.

```bash
cd infra/terraform/envs/dev
terraform init -reconfigure
```

---

## Verification Checklist

These read-back commands check the bucket settings that protect state. `Enabled` and `AES256` confirm versioning and default encryption; the table should show all four public-access protections as `True`. The final `state list` command may return no resources for a new environment. However, its `|| true` also suppresses nonzero exits caused by errors, so its output alone cannot prove that the backend query succeeded.

```bash
# 1. Verify versioning = Enabled
aws s3api get-bucket-versioning --bucket "$STATE_BUCKET" --query 'Status' --output text

# 2. Verify all 4 public access block flags are True
aws s3api get-public-access-block --bucket "$STATE_BUCKET" \
  --query 'PublicAccessBlockConfiguration' --output table

# 3. Verify AES256 encryption default
aws s3api get-bucket-encryption --bucket "$STATE_BUCKET" \
  --query 'ServerSideEncryptionConfiguration.Rules[0].ApplyServerSideEncryptionByDefault.SSEAlgorithm' --output text

# 4. Confirm Terraform backend initialized cleanly
terraform -chdir=infra/terraform/envs/dev state list || true
```

Together, these checks confirm the displayed settings and allow Terraform to query the configured backend. The TLS-only policy is applied in the bootstrap step; this checklist does not print or independently inspect that policy.
The command requests all four public-access-block flags, but the sample table below displays only three; verify `IgnorePublicAcls` in the actual response as well.

**Expected output:**

```text
Enabled
---------------------------------------------------------------
|                    GetPublicAccessBlock                     |
+------------------+-------------------+----------------------+
| BlockPublicAcls  | BlockPublicPolicy | RestrictPublicBuckets|
+------------------+-------------------+----------------------+
|  True            |  True             |  True                |
+------------------+-------------------+----------------------+
AES256
```

---

## Production Gotchas

1. **Passing `LocationConstraint=us-east-1` to `s3api create-bucket`.**
   - *Symptom:* AWS returns `InvalidLocationConstraint: The unspecified location constraint is incompatible for the region specific endpoint`.
   - *Fix:* Because `us-east-1` is AWS's historical default S3 region, **omit** `--create-bucket-configuration` when creating buckets in `us-east-1`.
2. **Stale state lock left behind after a killed CI job.**
   - *Symptom:* Next run fails with `Error acquiring the state lock` even though no `apply` is running.
   - *Fix:* First verify in CI logs that zero jobs are actively mutating AWS resources, then release the specific lock ID with `terraform force-unlock <LOCK_ID>`. Never force-unlock blindly.
3. **Treating `terraform.tfstate` as safe because secrets aren't in `.tf` files.**
   - *Symptom:* An operator commits or shares a state file containing RDS endpoints, ARNs, or secret attributes in plaintext JSON.
   - *Fix:* Keep `*.tfstate*` in `.gitignore`, restrict S3 bucket IAM access to `eventflow-infra-role` only, and use AWS Secrets Manager (`manage_master_user_password = true`) for DB passwords.

## Takeaways

- Shared remote state gives operators one Terraform record; locking prevents concurrent state writes.
- Protect the bucket before configuring environment backends, and use a distinct backend key for each environment.
- Next: [organize reusable modules and environment roots](02-modular-repo-layout.md).
