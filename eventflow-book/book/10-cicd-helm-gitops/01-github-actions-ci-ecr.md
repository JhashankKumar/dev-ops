# Phase 10 • Page 10.1 — GitHub Actions CI & Immutable ECR Push (OIDC)

> **Goal:** Build a complete GitHub Actions CI pipeline that authenticates to AWS `us-east-1` with keyless OIDC, lints and tests `web`, `booking-api`, and `ticket-worker`, validates the Helm chart, and pushes immutable Git-SHA-tagged Docker images to Amazon ECR.

This page follows one change from a pull request or push through checks and, for a successful push to `main`, into Amazon ECR. CI (continuous integration) checks whether the change is safe to build; the image pushed to ECR is the artifact later pages promote between environments.

**Credential safety:** OIDC lets GitHub exchange a short-lived identity token for temporary AWS credentials instead of storing long-lived AWS access keys in GitHub. Keep the trust policy restricted to the intended repository and branch, and do not put AWS keys or other secrets in the workflow, source, or image. The account ID and organization/repository values below are examples to replace with your own account and repository.

## Mental Model / Visual Diagram

![EventFlow GitHub Actions CI and ArgoCD GitOps Pipeline](../../assets/diagrams/phase-10/cicd-gitops-pipeline.svg)

The workflow deliberately separates checks from publishing: pull requests run tests and chart validation, while only a push to `main` can reach the image-publishing job. The Git-SHA tag identifies the source revision; ECR immutability prevents a later push from silently replacing an image with that same tag.

```text
Push / PR (main) ──▶ Lint & Unit Tests ──▶ OIDC Token Exchange (STS) ──▶ Docker Buildx ──▶ Amazon ECR (us-east-1)
                     web • booking-api     No AWS static keys!           tag: sha-<7chars>  eventflow/<svc>:<sha>
                     ticket-worker • helm                                Never :latest!
```

| IAM / CI Setting | Value | Why |
| --- | --- | --- |
| **Auth Method** | GitHub OIDC → `eventflow-github-actions-ecr-role` | Short-lived 15-min STS tokens; zero keys stored in GitHub Secrets |
| **Image Tag** | `sha-${GITHUB_SHA::7}` (immutable) | Guarantees reproducible rollbacks and auditability |
| **ECR Tag Mutability** | `IMMUTABLE` | Prevents accidentally overwriting a deployed image tag |
| **Workflow Permissions** | `id-token: write`, `contents: read` | Principle of least privilege per job |

## Hands-On Implementation

### 1. AWS IAM OIDC Role for GitHub Actions (One-Time Setup)

IAM is AWS's permission system. The trust policy says which GitHub workflow identity may assume this role; the attached policy then limits what that role may do in ECR. Replace `ORG/eventflow` with your GitHub organization and repository name, and replace the example AWS account ID with the account that owns the role and repositories. These files contain policy documents, not credentials.

The role setup is a one-time AWS administrator task. Review both policies before running the commands: the trust condition is the boundary on who can obtain temporary credentials, and the ECR policy is the boundary on what those credentials can access.

```bash
cat <<'EOF' > /tmp/gha-oidc-trust.json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Principal": {
        "Federated": "arn:aws:iam::123456789012:oidc-provider/token.actions.githubusercontent.com"
      },
      "Action": "sts:AssumeRoleWithWebIdentity",
      "Condition": {
        "StringEquals": {
          "token.actions.githubusercontent.com:aud": "sts.amazonaws.com"
        },
        "StringLike": {
          "token.actions.githubusercontent.com:sub": "repo:ORG/eventflow:ref:refs/heads/main"
        }
      }
    }
  ]
}
EOF

cat <<'EOF' > /tmp/gha-ecr-policy.json
{
  "Version": "2012-10-17",
  "Statement": [
    {
      "Effect": "Allow",
      "Action": ["ecr:GetAuthorizationToken"],
      "Resource": "*"
    },
    {
      "Effect": "Allow",
      "Action": [
        "ecr:BatchCheckLayerAvailability",
        "ecr:CompleteLayerUpload",
        "ecr:InitiateLayerUpload",
        "ecr:PutImage",
        "ecr:UploadLayerPart",
        "ecr:DescribeImages"
      ],
      "Resource": "arn:aws:ecr:us-east-1:123456789012:repository/eventflow/*"
    }
  ]
}
EOF

aws iam create-role \
  --role-name eventflow-github-actions-ecr-role \
  --assume-role-policy-document file:///tmp/gha-oidc-trust.json

aws iam put-role-policy \
  --role-name eventflow-github-actions-ecr-role \
  --policy-name EventFlowECRPushPolicy \
  --policy-document file:///tmp/gha-ecr-policy.json
```

### 2. Complete CI Workflow (`.github/workflows/ci-build-ecr.yml`)

The workflow below makes the gates explicit. The matrix runs the appropriate lint and test commands for each service; `helm-lint` checks the chart with each environment's values. The publishing job waits for both gates, and its condition limits AWS authentication and image pushes to successful pushes on `main`. `id-token: write` permits requesting the OIDC token; it is not an AWS access key.

```yaml
name: CI — Test, Lint & Push to ECR

on:
  pull_request:
    branches: [main]
  push:
    branches: [main]

permissions:
  contents: read
  id-token: write

env:
  AWS_REGION: us-east-1
  AWS_ACCOUNT_ID: "123456789012"
  AWS_ROLE_ARN: arn:aws:iam::123456789012:role/eventflow-github-actions-ecr-role
  ECR_REGISTRY: 123456789012.dkr.ecr.us-east-1.amazonaws.com

concurrency:
  group: ci-${{ github.ref }}
  cancel-in-progress: true

jobs:
  lint-and-test:
    name: Test (${{ matrix.service }})
    runs-on: ubuntu-latest
    strategy:
      fail-fast: false
      matrix:
        include:
          - service: web
            runtime: node
            working-dir: apps/web
          - service: booking-api
            runtime: node
            working-dir: apps/booking-api
          - service: ticket-worker
            runtime: python
            working-dir: apps/ticket-worker
    steps:
      - name: Checkout repository
        uses: actions/checkout@v4

      - name: Setup Node.js 20
        if: matrix.runtime == 'node'
        uses: actions/setup-node@v4
        with:
          node-version: "20"
          cache: npm
          cache-dependency-path: ${{ matrix.working-dir }}/package-lock.json

      - name: Lint & test Node service
        if: matrix.runtime == 'node'
        working-directory: ${{ matrix.working-dir }}
        run: |
          npm ci
          npm run lint
          npm test -- --ci

      - name: Setup Python 3.12
        if: matrix.runtime == 'python'
        uses: actions/setup-python@v5
        with:
          python-version: "3.12"
          cache: pip
          cache-dependency-path: ${{ matrix.working-dir }}/requirements.txt

      - name: Lint & test Python worker
        if: matrix.runtime == 'python'
        working-directory: ${{ matrix.working-dir }}
        run: |
          pip install --upgrade pip
          pip install -r requirements.txt pytest ruff
          ruff check .
          pytest -q

  helm-lint:
    name: Validate Helm Chart
    runs-on: ubuntu-latest
    steps:
      - name: Checkout repository
        uses: actions/checkout@v4

      - name: Install Helm
        uses: azure/setup-helm@v4
        with:
          version: v3.16.4

      - name: Lint chart across all environments
        run: |
          helm lint deploy/helm/eventflow -f deploy/helm/eventflow/values-dev.yaml
          helm lint deploy/helm/eventflow -f deploy/helm/eventflow/values-staging.yaml
          helm lint deploy/helm/eventflow -f deploy/helm/eventflow/values-prod.yaml

  build-and-push-ecr:
    name: Build & Push (${{ matrix.service }})
    runs-on: ubuntu-latest
    needs: [lint-and-test, helm-lint]
    if: github.event_name == 'push' && github.ref == 'refs/heads/main'
    strategy:
      fail-fast: true
      matrix:
        service: [web, booking-api, ticket-worker]
    steps:
      - name: Checkout repository
        uses: actions/checkout@v4

      - name: Compute immutable image tag
        id: meta
        run: |
          SHORT_SHA="${GITHUB_SHA::7}"
          echo "tag=sha-${SHORT_SHA}" >> "${GITHUB_OUTPUT}"

      - name: Configure AWS credentials via OIDC
        uses: aws-actions/configure-aws-credentials@v4
        with:
          role-to-assume: ${{ env.AWS_ROLE_ARN }}
          aws-region: ${{ env.AWS_REGION }}
          role-session-name: gha-${{ matrix.service }}-${{ github.run_id }}

      - name: Login to Amazon ECR
        id: ecr-login
        uses: aws-actions/amazon-ecr-login@v2

      - name: Set up Docker Buildx
        uses: docker/setup-buildx-action@v3

      - name: Build, scan & push image
        uses: docker/build-push-action@v6
        with:
          context: apps/${{ matrix.service }}
          file: apps/${{ matrix.service }}/Dockerfile
          push: true
          platforms: linux/amd64
          tags: |
            ${{ env.ECR_REGISTRY }}/eventflow/${{ matrix.service }}:${{ steps.meta.outputs.tag }}
          cache-from: type=gha,scope=${{ matrix.service }}
          cache-to: type=gha,mode=max,scope=${{ matrix.service }}
          labels: |
            org.opencontainers.image.revision=${{ github.sha }}
            org.opencontainers.image.source=${{ github.server_url }}/${{ github.repository }}
```

## Verification Checklist

Use these read-only AWS queries after the workflow completes. The first lists recent `booking-api` images and their push time and size; the second confirms that all three repositories reject tag replacement. A matching tag and `IMMUTABLE` status show that the build artifact was published under the intended naming and protection policy; they do not by themselves prove the application passed runtime checks.

```bash
aws ecr describe-images \
  --region us-east-1 \
  --repository-name eventflow/booking-api \
  --query "sort_by(imageDetails,& imagePushedAt)[-3:].{Tag:imageTags[0],Pushed:imagePushedAt,Bytes:imageSizeInBytes}" \
  --output table
```
Expected output:
```text
--------------------------------------------------------------------
|                          DescribeImages                          |
+--------------+----------------------------------+----------------+
|     Tag      |             Pushed               |     Bytes      |
+--------------+----------------------------------+----------------+
|  sha-a1b2c3d |  2026-12-29T10:15:42.112000+00:00|    68412992    |
+--------------+----------------------------------+----------------+
```

```bash
aws ecr describe-repositories \
  --region us-east-1 \
  --repository-names eventflow/web eventflow/booking-api eventflow/ticket-worker \
  --query "repositories[].{Name:repositoryName,Mutability:imageTagMutability}" \
  --output table
```
Expected output:
```text
---------------------------------------------------
|              DescribeRepositories               |
+---------------------------+---------------------+
|           Name            |     Mutability      |
+---------------------------+---------------------+
|  eventflow/booking-api    |  IMMUTABLE          |
|  eventflow/ticket-worker  |  IMMUTABLE          |
|  eventflow/web            |  IMMUTABLE          |
+---------------------------+---------------------+
```

## Production Gotchas

These cases explain why a valid trust boundary and immutable tags need to be considered during retries as well as the first run.

1. **`Not authorized to perform sts:AssumeRoleWithWebIdentity`**
   - **Cause:** The OIDC trust policy `:sub` condition does not match the exact branch/environment claim sent by GitHub (for PRs, GitHub sends `repo:ORG/eventflow:pull_request`, not `refs/heads/main`).
   - **Fix/Debug:** Keep image pushes scoped exclusively to `refs/heads/main` and confirm the IAM provider thumbprint/audience `sts.amazonaws.com` matches `gha-oidc-trust.json`.
2. **Re-running a failed workflow fails with `ImageTagAlreadyExistsException`**
   - **Cause:** Immutable ECR repos rightly block overwriting an existing `sha-<7chars>` tag.
   - **Fix/Debug:** Check whether the image already exists in ECR before building, or push a fresh commit. Never disable `IMMUTABLE` tags in production.
3. **Slow 8-minute Docker builds on every commit**
   - **Cause:** Missing Buildx cache scopes cause independent matrix jobs to overwrite each other's layer cache.
   - **Fix/Debug:** Keep `scope=${{ matrix.service }}` on `cache-from`/`cache-to` so `web`, `booking-api`, and `ticket-worker` maintain separate layer caches.

## Takeaways

The build-and-push workflow produces a versioned artifact only after code and chart checks pass. The next page describes how Helm uses shared templates and per-environment values to describe what should run.
