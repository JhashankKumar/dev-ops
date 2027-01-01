# Phase 11: GitOps Delivery with Argo CD and Helm

## Outcome

Package the seven TicketFlow services as one Helm chart and let Argo CD reconcile
desired state from Git. The dev Application auto-syncs; staging and production are
manually promoted by committing reviewed immutable image tags to Git.

## Prerequisites

- Phase 8 private EKS cluster and Phase 9 network access to its API
- Phase 6 ECR repositories and Phase 10 GitHub OIDC image publishing
- Helm 3.17.1 and `kubectl`
- Argo CD chart 7.7.12 (Argo CD 2.13.x) installed in namespace `argocd`
- A Git repository accessible to Argo CD; private-repository credentials must be
  added to Argo CD through the organization's secret manager

## Validate the chart

From this directory:

```sh
helm lint charts/ticketflow --values charts/ticketflow/tests/values.yaml
helm template ticketflow charts/ticketflow \
  --namespace ticketflow-dev \
  --values charts/ticketflow/tests/values.yaml
```

Expected: `helm lint` prints `1 chart(s) linted, 0 failed` and the template output
contains seven Deployments, seven ClusterIP Services, and seven PodDisruptionBudgets. The test
values use a synthetic ECR account and cannot be deployed.

The chart requires a versioned image tag and a per-service ECR URL. It rejects a
repository whose name does not match the service, uses non-root/read-only pods, disables
API service-account token mounts, and sets probes, resource requests/limits, topology
spread, and disruption budgets.

## Generate environment values from Phase 6 and Phase 10 outputs

Create a repository URL for this Git repository and obtain canonical ECR outputs:

```sh
terraform -chdir=../phase-06-terraform-infrastructure \
  output -json ecr_repository_urls > /tmp/ticketflow-ecr-repositories.json
python3 scripts/render_gitops.py \
  --repository-url "https://github.com/OWNER/REPOSITORY.git" \
  --repositories /tmp/ticketflow-ecr-repositories.json \
  --dev-tag "sha-$DEV_COMMIT" \
  --staging-tag "sha-$STAGING_COMMIT" \
  --prod-tag "sha-$PROD_COMMIT" \
  --output-dir gitops/generated
```

Replace `OWNER/REPOSITORY` with the actual GitHub path and set each `*_COMMIT` to a
full 40-character SHA whose image passed Phase 10 scans. The output contains the
restricted Argo CD Project, a root Application, and three environment Applications.
Review the generated image repository and tag values, then commit the generated YAML
with the promotion change. `gitops/generated/` is deliberately not ignored: it is
the desired state Argo CD consumes.

## Bootstrap Argo CD and apply the root Application

Install the pinned chart if Argo CD is not already present:

```sh
helm repo add argo https://argoproj.github.io/argo-helm
helm repo update argo
helm upgrade --install argocd argo/argo-cd \
  --version 7.7.12 \
  --namespace argocd \
  --create-namespace
kubectl -n argocd rollout status deployment/argocd-server --timeout=5m
kubectl apply -f gitops/generated/ticketflow-project.yaml
kubectl apply -f gitops/generated/root-application.yaml
kubectl -n argocd get applications
```

Expected: one root Application creates `ticketflow-dev`, `ticketflow-staging`, and
`ticketflow-prod` Applications. Only dev has automated sync; the other environments
require an explicit approved sync. Use the private Git credential mechanism for
private repos; never put tokens in the generated manifests or values.

## Promotion and rollout checks

1. Phase 10 publishes `sha-<commit>` only after tests and scans pass.
2. Update the dev Application to that tag and wait for `Synced`/`Healthy`.
3. Promote by committing the same immutable tag into the staging application config;
   review and manually sync staging.
4. Repeat for production only after the staging checks and change approval pass.

```sh
kubectl -n argocd get applications
for namespace in ticketflow-dev ticketflow-staging ticketflow-prod; do
  for service in frontend gateway user event booking payment notification; do
    kubectl -n "$namespace" rollout status "deployment/$service" --timeout=5m
  done
done
```

The dev rollout can be checked after automated reconciliation. Run staging and
production checks only after those applications have been explicitly synced.

## Rollback

Revert the Git commit that changed the affected environment's image tag, then wait
for Argo CD to reconcile the previous desired state. Do not edit live objects as the
rollback mechanism; Argo CD will restore the committed state.

## Verification

Helm lint and template commands validate the chart without AWS credentials or an EKS
cluster. Argo CD health and rollout checks require a connected private EKS context.
