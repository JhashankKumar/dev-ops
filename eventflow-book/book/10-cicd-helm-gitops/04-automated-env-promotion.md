# Phase 10 • Page 10.4 — Automated Environment Promotion (`dev → staging → prod`)

> **Goal:** Promote the exact same immutable Docker image tag (`sha-<7chars>`) automatically through `dev` with smoke tests, open a staging promotion PR, and gate `prod` behind a protected GitHub Environment manual approval — never rebuilding binaries per environment.

Promotion changes the image references in Git; it does not rebuild the services. That distinction makes it possible to test the same artifact in successive environments and to identify the exact revision intended for deployment. A smoke test is a small runtime check (here, HTTP health/readiness requests) that looks for a basic sign of service health.

**Production promotion safety:** A protected GitHub Environment can require a reviewer before its job proceeds, while the ArgoCD configuration on the previous page still requires a manual production sync. These are separate gates. Check the actual job dependencies and branch protections before relying on a workflow as an ordering guarantee; the workflow shown below has a sequencing conflict called out after the examples.

## Mental Model / Visual Diagram

The intended sequence is: publish one image, deploy it to dev, verify it, request staging promotion for review, then require explicit production approval and sync. The artifact remains the same; only each environment's declared tag changes.

```text
CI Push ECR        Auto-Commit Git         Smoke Tests            Promotion PR             Manual Gate
sha-a1b2c3d  ──▶  values-dev.yaml   ──▶  curl dev/healthz   ──▶  values-staging.yaml ──▶  values-prod.yaml
(built once)      (ArgoCD auto-sync)     & dev/api/readyz        (staging smoke tests)    (Required Reviewer)
```

| Promotion Stage | Trigger | Artifact Change | Safety Gate |
| --- | --- | --- | --- |
| **`dev`** | Successful `CI — Test, Lint & Push to ECR` | Updates `values-dev.yaml` tags directly | Smoke tests on `dev.eventflow.example.com` |
| **`staging`** | `dev` smoke tests pass | Opens/updates PR modifying `values-staging.yaml` | Code review + staging integration tests |
| **`prod`** | `staging` merged & green | GitHub Environment `production` approval → PR/commit `values-prod.yaml` | Required reviewer + manual ArgoCD sync / canary |

## Hands-On Implementation

### 1. Configure GitHub Environment Protection (`production`)

Create a GitHub Environment named `production` and configure its protection rules in **Settings → Environments → New environment → `production`**. A required reviewer is a human approval gate for jobs that target that environment; restricting deployment branches narrows which branches may use it.

- Check **Required reviewers** and assign your Platform/SRE team.
- Restrict **Deployment branches** strictly to `main`.

### 2. GitOps Promotion Workflow (`.github/workflows/promote-gitops.yml`)

This workflow listens for completion of the named CI workflow on `main` and proceeds only when its conclusion is successful. It derives the image tag from that run's commit, then uses `yq` to update structured YAML rather than relying on fragile text substitutions. The `GITHUB_TOKEN` is a GitHub-provided token with the permissions declared below; do not replace it with a broadly scoped personal credential.

The intended job roles are: `promote-dev` updates the dev values and polls the service endpoints; `promote-staging-pr` proposes a reviewed staging values change; and `promote-prod-pr` proposes a production values change after the protected environment gate. Read the `needs` relationships in the YAML as the actual execution order, not just the job names.

```yaml
name: GitOps — Promote EventFlow (dev -> staging -> prod)

on:
  workflow_run:
    workflows: ["CI — Test, Lint & Push to ECR"]
    branches: [main]
    types: [completed]

permissions:
  contents: write
  pull-requests: write

env:
  HELM_DIR: deploy/helm/eventflow

jobs:
  promote-dev:
    name: Bump dev image tags & smoke test
    if: ${{ github.event.workflow_run.conclusion == 'success' }}
    runs-on: ubuntu-latest
    outputs:
      image_tag: ${{ steps.tag.outputs.image_tag }}
    steps:
      - name: Checkout main
        uses: actions/checkout@v4
        with:
          ref: main
          token: ${{ secrets.GITHUB_TOKEN }}

      - name: Compute promoted SHA tag
        id: tag
        run: |
          FULL_SHA="${{ github.event.workflow_run.head_sha }}"
          echo "image_tag=sha-${FULL_SHA::7}" >> "${GITHUB_OUTPUT}"

      - name: Install yq
        run: |
          curl -fsSL https://github.com/mikefarah/yq/releases/download/v4.44.6/yq_linux_amd64 \
            -o /usr/local/bin/yq
          chmod +x /usr/local/bin/yq

      - name: Update values-dev.yaml
        env:
          TAG: ${{ steps.tag.outputs.image_tag }}
        run: |
          yq -i '.services.web.tag = strenv(TAG) |
                 .services.booking-api.tag = strenv(TAG) |
                 .services.ticket-worker.tag = strenv(TAG)' \
            "${HELM_DIR}/values-dev.yaml"

      - name: Commit & push dev bump
        run: |
          git config user.name "eventflow-gitops-bot"
          git config user.email "gitops-bot@eventflow.example.com"
          if git diff --quiet; then
            echo "No changes to commit."
            exit 0
          fi
          git add "${HELM_DIR}/values-dev.yaml"
          git commit -m "chore(gitops): deploy ${{ steps.tag.outputs.image_tag }} to dev [skip ci]"
          git push origin main

      - name: Wait for ArgoCD sync & run dev smoke tests
        run: |
          set -euo pipefail
          for i in $(seq 1 20); do
            WEB=$(curl -s -o /dev/null -w "%{http_code}" https://dev.eventflow.example.com/healthz || true)
            API=$(curl -s -o /dev/null -w "%{http_code}" https://dev.eventflow.example.com/api/readyz || true)
            if [[ "$WEB" == "200" && "$API" == "200" ]]; then
              echo "dev smoke tests passed (web=200, api=200)"
              exit 0
            fi
            echo "Attempt $i/20: web=$WEB api=$API — retrying in 15s"
            sleep 15
          done
          echo "dev smoke tests timed out!"
          exit 1

  promote-staging-pr:
    name: Open Staging Promotion PR
    needs: promote-dev
    runs-on: ubuntu-latest
    steps:
      - name: Checkout main
        uses: actions/checkout@v4
        with:
          ref: main

      - name: Install yq
        run: |
          curl -fsSL https://github.com/mikefarah/yq/releases/download/v4.44.6/yq_linux_amd64 \
            -o /usr/local/bin/yq
          chmod +x /usr/local/bin/yq

      - name: Bump values-staging.yaml
        env:
          TAG: ${{ needs.promote-dev.outputs.image_tag }}
        run: |
          yq -i '.services.web.tag = strenv(TAG) |
                 .services.booking-api.tag = strenv(TAG) |
                 .services.ticket-worker.tag = strenv(TAG)' \
            "${HELM_DIR}/values-staging.yaml"

      - name: Create/Update Staging PR
        uses: peter-evans/create-pull-request@v7
        with:
          branch: promote/staging-${{ needs.promote-dev.outputs.image_tag }}
          title: "chore(staging): promote ${{ needs.promote-dev.outputs.image_tag }}"
          body: |
            Automated promotion after `dev` smoke tests passed.
            - Image Tag: `${{ needs.promote-dev.outputs.image_tag }}`
            - Target: `eventflow-staging`
          commit-message: "chore(gitops): promote ${{ needs.promote-dev.outputs.image_tag }} to staging"
          labels: gitops,staging

  promote-prod-pr:
    name: Open Production Promotion PR (Approval Required)
    needs: promote-dev
    runs-on: ubuntu-latest
    environment: production
    steps:
      - name: Checkout main
        uses: actions/checkout@v4
        with:
          ref: main

      - name: Install yq
        run: |
          curl -fsSL https://github.com/mikefarah/yq/releases/download/v4.44.6/yq_linux_amd64 \
            -o /usr/local/bin/yq
          chmod +x /usr/local/bin/yq

      - name: Bump values-prod.yaml
        env:
          TAG: ${{ needs.promote-dev.outputs.image_tag }}
        run: |
          yq -i '.services.web.tag = strenv(TAG) |
                 .services.booking-api.tag = strenv(TAG) |
                 .services.ticket-worker.tag = strenv(TAG)' \
            "${HELM_DIR}/values-prod.yaml"

      - name: Create Production PR
        uses: peter-evans/create-pull-request@v7
        with:
          branch: promote/prod-${{ needs.promote-dev.outputs.image_tag }}
          title: "chore(prod): promote ${{ needs.promote-dev.outputs.image_tag }}"
          body: |
            Production promotion approved via GitHub Environment gate.
            - Image Tag: `${{ needs.promote-dev.outputs.image_tag }}`
            - Target: `eventflow-prod` (run canary rollout & watch SLOs)
          commit-message: "chore(gitops): promote ${{ needs.promote-dev.outputs.image_tag }} to prod"
          labels: gitops,production
```

## Verification Checklist

The `grep` output confirms the three service tags in each environment values file. Matching tags show the files refer to one build, but do not prove that an environment successfully deployed or passed its smoke/integration checks. The Git log shows the recorded promotion commits and their order; compare it with the intended approval sequence before treating production as approved.

```bash
grep -E "tag:" deploy/helm/eventflow/values-dev.yaml deploy/helm/eventflow/values-staging.yaml deploy/helm/eventflow/values-prod.yaml
```
Expected output:
```text
deploy/helm/eventflow/values-dev.yaml:    tag: sha-a1b2c3d
deploy/helm/eventflow/values-dev.yaml:    tag: sha-a1b2c3d
deploy/helm/eventflow/values-dev.yaml:    tag: sha-a1b2c3d
deploy/helm/eventflow/values-staging.yaml:    tag: sha-a1b2c3d
deploy/helm/eventflow/values-staging.yaml:    tag: sha-a1b2c3d
deploy/helm/eventflow/values-staging.yaml:    tag: sha-a1b2c3d
deploy/helm/eventflow/values-prod.yaml:    tag: sha-a1b2c3d
deploy/helm/eventflow/values-prod.yaml:    tag: sha-a1b2c3d
deploy/helm/eventflow/values-prod.yaml:    tag: sha-a1b2c3d
```

```bash
git log -n 3 --oneline -- deploy/helm/eventflow/
```
Expected output:
```text
9f8e7d6 chore(gitops): promote sha-a1b2c3d to prod
5c4b3a2 chore(gitops): promote sha-a1b2c3d to staging
1a2b3c4 chore(gitops): deploy sha-a1b2c3d to dev [skip ci]
```

## Production Gotchas

These cases are important safety boundaries: distinguish an image being available from a version being verified in an environment, and distinguish a proposed production change from an applied production deployment.

1. **Infinite CI commit loop after `git push origin main`**
   - **Cause:** The GitOps bot commit triggers the CI workflow again on `main`, which re-runs promotion endlessly.
   - **Fix/Debug:** Include `[skip ci]` in the bot commit message AND restrict CI `paths-ignore: ['deploy/helm/eventflow/values-*.yaml']` for image-build jobs.
2. **Smoke test checks `/healthz` before ArgoCD finishes rolling the new pod**
   - **Cause:** `curl` immediately gets `200 OK` from the *old* healthy pod!
   - **Fix/Debug:** Expose the running `GIT_SHA` in `/api/healthz` JSON (e.g., `{"status":"ok","version":"sha-a1b2c3d"}`) and assert the response matches `${TAG}` inside the smoke test loop.
3. **Branch protection rejects `GITHUB_TOKEN` pushing directly to `main`**
   - **Cause:** Protected `main` branches block direct pushes even from GitHub Actions bots.
   - **Fix/Debug:** Use a scoped GitHub App token or open a PR for `dev` too with auto-merge enabled after required checks pass.

## Takeaways and unresolved workflow question

The safe promotion model is to move a tested, immutable image forward through reviewable Git changes, with separate runtime checks and production approvals. **Technical question to resolve before relying on this workflow:** `promote-prod-pr` has `needs: promote-dev`, not `needs: promote-staging-pr`, and its job does not check that the staging PR was merged or that staging checks passed. As written, after the dev job succeeds and the `production` environment approval is granted, it can open the production PR without waiting for staging promotion. This conflicts with the table's stated production trigger (“`staging` merged & green”); the workflow is left unchanged here rather than guessing the intended gate.

The next page covers progressive production rollout and the paired rollback actions needed when a release is unhealthy.
