# Phase 10: CI/CD Pipelines with GitHub Actions

## Outcome

Validate TicketFlow playbook code and the service image on every pull request, scan the
exact image that passed verification, then publish that exact image to the seven
immutable ECR repositories from `main`. GitHub obtains temporary AWS credentials through
OIDC; no AWS access key is stored in repository secrets.

## Prerequisites

- Phase 6 ECR repositories exist with immutable tags and scan-on-push enabled
- Phase 8 EKS worker nodes can pull from those repositories
- GitHub Actions enabled for the repository
- An AWS IAM OIDC provider for `token.actions.githubusercontent.com`
- A dedicated IAM role configured with
  [`github-ecr-push-trust-policy.json.example`](iam/github-ecr-push-trust-policy.json.example)
  and [`ecr-push-policy.json`](iam/ecr-push-policy.json)

Set two GitHub Actions **repository variables** (not secrets):

- `AWS_ROLE_ARN`: exact IAM role ARN from the approved account
- `AWS_REGION`: same region as the ECR repositories and EKS cluster

The trust policy restricts assumption to a specific repository's `main` branch. Replace
`OWNER/REPOSITORY` in the IAM example before creating the role. Do not grant the role
permissions to alter IAM, EKS, RDS, or other infrastructure.

## Pipeline

The root workflow at `.github/workflows/ticketflow-ci.yml` runs:

1. The playbook verifier and all focused Python unit tests.
2. A pinned multi-stage image build and Trivy filesystem/image scans.
3. An immutable artifact upload so publishing reuses the exact scanned image.
4. On pushes to `main` only, AWS OIDC role assumption and push to each service's ECR
   repository with `sha-<full commit SHA>`.

Pull requests never receive an AWS token. A failed test or HIGH/CRITICAL Trivy finding
blocks the push job. Base images use the Phase 4 patch version; ECR immutable tag
settings prevent replacement of a deployed build.

## Verify the workflow without AWS

From the repository root:

```sh
set -Eeuo pipefail
dev-ops-book/scripts/verify_book.sh
for tests_dir in dev-ops-book/phases/*/tests; do
  phase_dir="${tests_dir%/tests}"
  (cd "$phase_dir" && PYTHONDONTWRITEBYTECODE=1 python3 -m unittest discover -s tests -v)
done
export GITHUB_SHA="$(git rev-parse HEAD)"
docker build \
  -t ticketflow/service:"$GITHUB_SHA" \
  -f dev-ops-book/phases/phase-04-docker-containerization/Dockerfile \
  dev-ops-book/phases/phase-04-docker-containerization
```

Expected:
the verifier exits `0`, all tests pass, and the image builds. The actual workflow uses
GitHub's immutable commit SHA environment value.

## AWS publish verification

After merging a passing change to `main`, inspect the `publish` job's OIDC role
assumption and ECR push logs. The tag is `sha-<full 40-character commit SHA>`; verify
each repository has that same tag:

```sh
for service in frontend gateway user event booking payment notification; do
  aws ecr describe-images \
    --repository-name "ticketflow-dev/$service" \
    --image-ids imageTag="sha-$GITHUB_SHA" \
    --query 'imageDetails[0].imageTags[0]' \
    --output text
done
```

Expected: seven lines containing the same commit-derived immutable tag. This command
requires the approved read-only ECR inspection profile.

## Rollback

Do not overwrite or delete a known-good immutable image. Redeploy a previously
verified commit tag using the Phase 8 deployment procedure, then inspect the rollout.
If an image fails scanning, fix and merge a new commit rather than bypassing the
required checks or retagging the rejected artifact.
