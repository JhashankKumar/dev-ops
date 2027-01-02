# Phase 05 • Page 5.4 — Amazon ECR Registry & Lifecycle Policies

> **Goal:** Provision immutable, encrypted, scan-on-push Amazon ECR repositories in `us-east-1` for `eventflow/web`, `eventflow/booking-api`, and `eventflow/ticket-worker`, with automated lifecycle cleanup to prevent runaway storage costs.

## Before You Begin

Use an AWS account you control and verify that the AWS CLI is using the intended account and `us-east-1`. These commands do not specify `--profile`, so make sure the AWS CLI's default profile is the intended account; setting `AWS_DEFAULT_REGION` selects a region, not an account. You need the IAM role/policy from Page 5.1, permission to manage ECR repositories and images, Docker, and the EventFlow service build contexts referenced below. Repository creation, image storage, scanning, and data transfer can incur charges; check current AWS pricing and the lifecycle policy before pushing images. The commands are not cleanup commands: avoid running them in a production account without reviewing retention requirements.

## Key Terms

- **Amazon ECR:** AWS's managed container image registry, where EventFlow stores images for later deployment.
- **Container image:** A packaged filesystem and application definition used to start a container.
- **Tag:** A human-readable label attached to an image. Here, `sha-<commit>` ties an image to a source revision.
- **Immutable tag:** A tag that cannot be overwritten after it is assigned. This prevents a deployment tag from silently pointing to different image content.
- **Lifecycle policy:** Rules that expire images based on tag status, age, or count. Expiration is permanent for the matching image.
- **Scan on push:** ECR starts a vulnerability scan after an image is pushed; findings may not be available immediately.

---

## Mental Model / Visual Diagram

```text
CI Build (Git SHA: a1b2c3d) ──▶ docker build ──▶ docker push
                                                      │
                                                      ▼
        Amazon ECR (us-east-1, IMMUTABLE tags, AES256, scanOnPush=true)
          ├── eventflow/web           (:a1b2c3d) ──▶ Keep last 20 tagged, expire untagged > 7d
          ├── eventflow/booking-api   (:a1b2c3d) ──▶ Keep last 20 tagged, expire untagged > 7d
          └── eventflow/ticket-worker (:a1b2c3d) ──▶ Keep last 20 tagged, expire untagged > 7d
                                                      │
                                                      ▼
                                        EKS Nodes (pull via IAM role)
```

---

## Hands-On Implementation

### 1. Define Shared ECR Lifecycle Policy

This lifecycle policy is installed on each repository. It expires untagged images older than seven days and keeps up to 20 matching tagged images; inspect the selection rules carefully because expired images are no longer available for rollback.

```bash
mkdir -p infra/ecr
cat <<'EOF' > infra/ecr/lifecycle-policy.json
{
  "rules": [
    {
      "rulePriority": 1,
      "description": "Expire untagged images older than 7 days",
      "selection": {
        "tagStatus": "untagged",
        "countType": "sinceImagePushed",
        "countUnit": "days",
        "countNumber": 7
      },
      "action": {
        "type": "expire"
      }
    },
    {
      "rulePriority": 2,
      "description": "Retain last 20 tagged images for rollback safety",
      "selection": {
        "tagStatus": "tagged",
        "tagPrefixList": ["sha-", "v", "release-"],
        "countType": "imageCountMoreThan",
        "countNumber": 20
      },
      "action": {
        "type": "expire"
      }
    }
  ]
}
EOF
```

### 2. Create the Three EventFlow Repositories in `us-east-1`

The loop creates one encrypted repository for each service, enables immutable tags and scan-on-push, then attaches the shared cleanup policy. Repository creation and image storage can incur charges; the policy is intended to limit, not eliminate, storage costs.

```bash
export AWS_DEFAULT_REGION="us-east-1"

for REPO in eventflow/web eventflow/booking-api eventflow/ticket-worker; do
  aws ecr create-repository \
    --repository-name "$REPO" \
    --image-tag-mutability IMMUTABLE \
    --image-scanning-configuration scanOnPush=true \
    --encryption-configuration encryptionType=AES256 \
    --tags Key=Project,Value=eventflow Key=ManagedBy,Value=cli-bootstrap

  aws ecr put-lifecycle-policy \
    --repository-name "$REPO" \
    --lifecycle-policy-text file://infra/ecr/lifecycle-policy.json
done
```

### 3. Authenticate, Build, Tag (Immutable SHA), and Push

The AWS CLI obtains a short-lived ECR login token for Docker. The loop builds each service from its listed directory, tags it with the current short Git commit ID, and pushes it to the matching repository. A successful push makes that exact image available to later deployment steps.

```bash
ACCOUNT_ID=$(aws sts get-caller-identity --query Account --output text)
ECR_REGISTRY="${ACCOUNT_ID}.dkr.ecr.us-east-1.amazonaws.com"
GIT_SHA=$(git rev-parse --short=7 HEAD)

# Exchange IAM/STS token for a 12-hour Docker registry login
aws ecr get-login-password --region us-east-1 \
  | docker login --username AWS --password-stdin "$ECR_REGISTRY"

# Build & push all 3 EventFlow services with immutable sha- tags
for SVC in web booking-api ticket-worker; do
  IMAGE_URI="${ECR_REGISTRY}/eventflow/${SVC}:sha-${GIT_SHA}"
  docker build -t "$IMAGE_URI" "./apps/${SVC}"
  docker push "$IMAGE_URI"
done
```

> **Why `sha-<7chars>` instead of `:latest`?** Because `IMMUTABLE` tag mutability rejects overwriting `:latest` — guaranteeing that every Kubernetes Deployment manifest points to an auditable, reproducible artifact that cannot silently change between `eventflow-staging` and `eventflow-prod`.

---

## Verification Checklist

The first command reports repository settings, the second reads back the attached lifecycle policy, and the third asks for scan findings for the current `booking-api` tag. A scan can still be in progress after the push, so an empty or unavailable findings result is not by itself proof that no vulnerabilities were found.

```bash
# 1. Verify all 3 repos have IMMUTABLE tags and scanOnPush=true
aws ecr describe-repositories \
  --repository-names eventflow/web eventflow/booking-api eventflow/ticket-worker \
  --query 'repositories[].{Repo:repositoryName,Mutability:imageTagMutability,ScanOnPush:imageScanningConfiguration.scanOnPush,Encryption:encryptionConfiguration.encryptionType}' \
  --output table

# 2. Check lifecycle policy attachment
aws ecr get-lifecycle-policy --repository-name eventflow/booking-api --query 'lifecyclePolicyText' --output text | python3 -m json.tool

# 3. Inspect scan findings for pushed booking-api image
aws ecr describe-image-scan-findings \
  --repository-name eventflow/booking-api \
  --image-id "imageTag=sha-${GIT_SHA}" \
  --query 'imageScanFindings.findingSeverityCounts' \
  --output json
```

**Expected output:**

```text
----------------------------------------------------------------------------
|                           DescribeRepositories                           |
+-------------+-------------+--------------------------+-------------------+
| Encryption  | Mutability  |           Repo           |    ScanOnPush     |
+-------------+-------------+--------------------------+-------------------+
|  AES256     |  IMMUTABLE  |  eventflow/booking-api   |  True             |
|  AES256     |  IMMUTABLE  |  eventflow/ticket-worker |  True             |
|  AES256     |  IMMUTABLE  |  eventflow/web           |  True             |
+-------------+-------------+--------------------------+-------------------+
```

The table should show all three repository names with `IMMUTABLE` tags, `True` for `ScanOnPush`, and `AES256` encryption. The lifecycle policy output should parse as JSON and contain the configured expiration rules. For scan findings, interpret the severity counts returned by ECR; this query does not establish that an image has zero vulnerabilities unless it returns zero counts after the scan completes.

---

## Production Gotchas

1. **Pushing `:latest` twice against an `IMMUTABLE` repository.**
   - *Symptom:* CI fails with `ImageTagAlreadyExistsException: The image tag 'latest' already exists`.
   - *Fix:* Tag exclusively with `sha-<git_short_sha>` or immutable semver (`v1.4.2`). Treat `IMMUTABLE` as a guardrail, never disable it to fix a broken pipeline.
2. **ECR login tokens expire after 12 hours.**
   - *Symptom:* Long-running build servers or manual sessions suddenly fail `docker push` with `no basic auth credentials`.
   - *Fix:* Re-run `aws ecr get-login-password` right before each push step in CI; on EKS, kubelet automatically refreshes credentials via the node IAM role.
3. **Architecture mismatch (`exec format error`) when building on Apple Silicon.**
   - *Symptom:* Images built on ARM64 laptops crash-loop on `amd64` EKS worker nodes.
   - *Fix:* Build multi-arch or pin `--platform linux/amd64` via `docker buildx build --platform linux/amd64 --push ...`.

## Takeaways

- Immutable commit-based tags make the image reference stable across environments.
- Lifecycle expiration controls storage growth but also removes rollback artifacts; choose retention deliberately.
- Continue with the managed data services in [Page 5.5](05-rds-postgres-elasticache-redis.md).

