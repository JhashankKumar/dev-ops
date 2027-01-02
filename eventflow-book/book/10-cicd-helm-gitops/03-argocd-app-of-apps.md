# Phase 10 • Page 10.3 — ArgoCD Installation & App-of-Apps GitOps Pattern

> **Goal:** Install ArgoCD in `eventflow-eks` and bootstrap the declarative **App-of-Apps** pattern so a single root `Application` continuously reconciles `eventflow-dev`, `eventflow-staging`, and `eventflow-prod` directly from Git.

GitOps means Git stores the desired configuration and a controller works to make the cluster match it. ArgoCD is that controller here. An `Application` tells ArgoCD which repository path and revision to read and which cluster namespace to reconcile. The App-of-Apps pattern uses one root Application to discover and manage the three environment Applications.

**Production and credential safety:** The production Application intentionally has no automated sync policy, so production changes require an explicit sync; its prune behavior is also kept off. The root Application has a cascading-delete finalizer, so deleting it can remove child Applications and their workloads. Protect its deletion and review any production sync or deletion carefully. Treat the initial admin password as a credential: retrieve it only in a controlled terminal, do not paste it into logs or Git, and rotate it or configure SSO immediately after bootstrap. For private repositories, use the read-only credential approach described in the gotchas, not a broad personal token.

## Mental Model / Visual Diagram

The table summarizes the different reconciliation policies: automatic sync applies Git changes, self-heal corrects manual drift, and prune deletes resources removed from the source. Production's manual sync and disabled pruning favor deliberate review over automatic change.

```text
Git Repo (main branch)
└── deploy/argocd/
      ├── root-app.yaml          ──▶ ArgoCD Root Application ("eventflow-root")
      └── apps/
            ├── eventflow-dev.yaml     ──▶ Syncs values-dev.yaml     ──▶ ns: eventflow-dev     (auto-sync + prune)
            ├── eventflow-staging.yaml ──▶ Syncs values-staging.yaml ──▶ ns: eventflow-staging (auto-sync + PR)
            └── eventflow-prod.yaml    ──▶ Syncs values-prod.yaml    ──▶ ns: eventflow-prod    (manual sync gate)
```

| Environment App | Auto-Sync | Self-Heal | Prune | Why |
| --- | :---: | :---: | :---: | --- |
| `eventflow-dev` | On | On | On | Fast feedback loop on every merge to `main` |
| `eventflow-staging` | On | On | On | Mirrors prod behavior automatically once staging PR merges |
| `eventflow-prod` | **Manual** | On | Off (review) | Human approval gate before syncing; protects against accidental deletions |

## Hands-On Implementation

### 1. Install ArgoCD via Helm

This installs a pinned ArgoCD chart version into its own `argocd` namespace. The replica settings and `--wait` make the installation wait for the requested components; the `--insecure` server option is part of this example's configuration and should be understood in the context of how the server is exposed. The command does not create environment namespaces.

```bash
helm repo add argo https://argoproj.github.io/argo-helm
helm repo update

helm upgrade --install argocd argo/argo-cd \
  --namespace argocd \
  --create-namespace \
  --version 7.7.16 \
  --set server.extraArgs[0]="--insecure" \
  --set configs.params."application\.namespaces"="eventflow-*" \
  --set controller.replicas=1 \
  --set server.replicas=2 \
  --set repoServer.replicas=2 \
  --wait
```

Retrieve the initial admin password for the initial login (rotate it or configure SSO immediately after bootstrap). Keep the value private:

```bash
kubectl -n argocd get secret argocd-initial-admin-secret \
  -o jsonpath="{.data.password}" | base64 -d; echo
```

### 2. Root App-of-Apps Manifest (`deploy/argocd/root-app.yaml`)

This root resource points ArgoCD at the directory of child Application manifests. Its finalizer enables cascading deletion, so the safeguard against accidental root deletion is especially important. `prune: false` means removing a child manifest from Git does not automatically delete the corresponding child Application.

```yaml
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: eventflow-root
  namespace: argocd
  finalizers:
    - resources-finalizer.argocd.argoproj.io
spec:
  project: default
  source:
    repoURL: https://github.com/ORG/eventflow.git
    targetRevision: main
    path: deploy/argocd/apps
  destination:
    server: https://kubernetes.default.svc
    namespace: argocd
  syncPolicy:
    automated:
      prune: false
      selfHeal: true
```

### 3. Per-Environment Child Applications (`deploy/argocd/apps/`)

Each child selects the same Helm chart but a different values file and destination namespace. Dev and staging automatically sync, self-heal, and prune; production has no automated sync and ignores replica differences so the HPA can control replica count without creating persistent drift. `CreateNamespace=false` means those destination namespaces must already exist.

`deploy/argocd/apps/eventflow-dev.yaml`:

```yaml
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: eventflow-dev
  namespace: argocd
  labels:
    environment: dev
spec:
  project: default
  source:
    repoURL: https://github.com/ORG/eventflow.git
    targetRevision: main
    path: deploy/helm/eventflow
    helm:
      releaseName: eventflow
      valueFiles:
        - values.yaml
        - values-dev.yaml
  destination:
    server: https://kubernetes.default.svc
    namespace: eventflow-dev
  syncPolicy:
    automated:
      prune: true
      selfHeal: true
    syncOptions:
      - CreateNamespace=false
      - ServerSideApply=true
    retry:
      limit: 3
      backoff:
        duration: 10s
        factor: 2
        maxDuration: 2m
```

`deploy/argocd/apps/eventflow-staging.yaml`:

```yaml
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: eventflow-staging
  namespace: argocd
  labels:
    environment: staging
spec:
  project: default
  source:
    repoURL: https://github.com/ORG/eventflow.git
    targetRevision: main
    path: deploy/helm/eventflow
    helm:
      releaseName: eventflow
      valueFiles:
        - values.yaml
        - values-staging.yaml
  destination:
    server: https://kubernetes.default.svc
    namespace: eventflow-staging
  syncPolicy:
    automated:
      prune: true
      selfHeal: true
    syncOptions:
      - CreateNamespace=false
      - ServerSideApply=true
```

`deploy/argocd/apps/eventflow-prod.yaml`:

```yaml
apiVersion: argoproj.io/v1alpha1
kind: Application
metadata:
  name: eventflow-prod
  namespace: argocd
  labels:
    environment: prod
spec:
  project: default
  source:
    repoURL: https://github.com/ORG/eventflow.git
    targetRevision: main
    path: deploy/helm/eventflow
    helm:
      releaseName: eventflow
      valueFiles:
        - values.yaml
        - values-prod.yaml
  destination:
    server: https://kubernetes.default.svc
    namespace: eventflow-prod
  syncPolicy:
    syncOptions:
      - CreateNamespace=false
      - ServerSideApply=true
      - RespectIgnoreDifferences=true
  ignoreDifferences:
    - group: apps
      kind: Deployment
      jsonPointers:
        - /spec/replicas
```

### 4. Bootstrap Everything with One Command

Applying the root manifest is the bootstrap action: ArgoCD then reads the child Application manifests from Git and begins reconciling the environments according to their individual policies.

```bash
kubectl apply -f deploy/argocd/root-app.yaml
```

## Verification Checklist

The first command checks whether the Applications were discovered and whether their resources are synchronized and healthy. `Synced` means the observed configuration matches the desired Git configuration; `Healthy` is ArgoCD's resource-health assessment. The port-forward provides a local path to the UI, and the CLI list is a second view of application health and source repository/revision. A healthy status is not a substitute for application-level smoke tests.

```bash
kubectl get applications -n argocd
```
Expected output:
```text
NAME                SYNC STATUS   HEALTH STATUS
eventflow-dev       Synced        Healthy
eventflow-prod      Synced        Healthy
eventflow-root      Synced        Healthy
eventflow-staging   Synced        Healthy
```

```bash
kubectl port-forward svc/argocd-server -n argocd 8080:443
# Open https://localhost:8080 or check with CLI:
argocd app list
```
Expected output shows all four apps `Healthy` and pointing to `https://github.com/ORG/eventflow.git` on branch `main`.

## Production Gotchas

The safeguards below matter most when Git history, controller policy, and live cluster state differ.

1. **`OutOfSync` forever on `eventflow-prod` Deployments**
   - **Cause:** HPA updates `/spec/replicas`, and ArgoCD detects it as drift from Git.
   - **Fix/Debug:** Include the `ignoreDifferences` block on `/spec/replicas` and `RespectIgnoreDifferences=true` (shown in `eventflow-prod.yaml`).
2. **Deleting `eventflow-root` wipes all child apps and prod workloads**
   - **Cause:** Having `resources-finalizer.argocd.argoproj.io` triggers cascading deletes if the root app is accidentally removed.
   - **Fix/Debug:** Restrict ArgoCD RBAC so only cluster admins can delete `eventflow-root`, and keep `prune: false` on `eventflow-root` and `eventflow-prod`.
3. **ArgoCD cannot clone a private GitHub repo**
   - **Cause:** Repository credentials or GitHub App installation not registered in ArgoCD.
   - **Fix/Debug:** Use a read-only GitHub App or deploy key stored in AWS Secrets Manager + ESO (`argocd.argoproj.io/secret-type: repository` label). Test via `kubectl logs -n argocd -l app.kubernetes.io/name=argocd-repo-server --tail=30`.

## Takeaways

ArgoCD makes Git the ongoing record of desired state, but its sync and deletion policies determine how much change is automatic. The next page describes how image tags move between environment values and where review gates are intended to apply.
