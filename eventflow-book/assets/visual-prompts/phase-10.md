# Phase 10 Visual Prompts — CI/CD, Helm + GitOps

Five ruled-notebook editorial illustration prompts for **Phase 10: CI/CD, Helm + GitOps** in the *EventFlow DevOps Engineering Visual Playbook*. Style: warm cream ruled notebook paper (`#fffdf7`), crisp navy ink outlines (`#1e3a8a`), blue, purple, teal, green, and amber highlighter fills, clean engineering diagram layout.

---

### Prompt 10.1 — GitHub Actions CI + OIDC to Amazon ECR
> Hand-drawn technical pipeline page on warm cream ruled notebook paper (`#fffdf7`) with navy borders. Top-left pill badge: "PHASE 10 • CI + ECR". Show a five-step horizontal assembly line: (1) `git push main` (`sha-a1b2c3d`) → (2) Lint & Unit Tests (`web`, `booking-api`, `ticket-worker`, `helm lint`) → (3) Docker Buildx multi-stage build → (4) OIDC Token exchange with AWS STS (`AssumeRoleWithWebIdentity` — green badge "NO AWS Access Keys in GitHub!") → (5) Immutable push to Amazon ECR (`us-east-1`, crossed-out `:latest` tag). Bottom amber banner: "Build once, tag by Git SHA, scan before pushing."

### Prompt 10.2 — EventFlow Umbrella Helm Chart Structure
> Crisp editorial diagram on warm cream ruled paper (`#fffdf7`) styled like an exploded notebook blueprint. In the center draw `Chart.yaml` and `templates/` (`deployment.yaml`, `service.yaml`, `ingress.yaml`, `_helpers.tpl`). On the left draw three stacked values override sheets fanning in: `values.yaml` (base defaults) + `values-dev.yaml` (blue, 1 replica, StatefulSet DB) / `values-staging.yaml` (yellow, 2 replicas) / `values-prod.yaml` (green, 3+ replicas, HPA, RDS). On the right show the rendered Kubernetes YAML manifest stack. Navy pen linework, clean labels, amber takeaway bar: "One template, three environment value files — zero copy-paste YAML drift."

### Prompt 10.3 — ArgoCD App-of-Apps GitOps Control Loop
> Hand-drawn sketchnote on warm cream ruled paper (`#fffdf7`), navy outlines, teal and purple markers. Draw a Git repository cloud icon at top center feeding into a single root ArgoCD `Application` named `eventflow-root` (App-of-Apps). Three clean fan-out arrows point down to child `Application` cards for `eventflow-dev` (auto-sync + prune), `eventflow-staging` (auto-sync via PR), and `eventflow-prod` (manual sync approval gate). Draw a circular refresh arrow labeled "Reconcile loop — drifts self-heal!". Bottom amber note: "Git is the single source of truth; CI never holds prod kubeconfig."

### Prompt 10.4 — Automated Environment Promotion Pipeline
> Clean DevOps playbook flowchart on warm cream ruled paper (`#fffdf7`). Show one immutable Docker tag (`a1b2c3d`) traveling like a stamped shipping parcel through three environment stations: `DEV` (auto-bump commit + curl smoke tests on `/healthz` and `/api/readyz`) → `STAGING` (automated PR merge + integration/load check) → `PROD` (protected GitHub Environment manual approval gate with reviewer checkmark icon). Include a small green badge repeating the exact same tag `a1b2c3d` at every station to emphasize "promote the artifact, never rebuild." Bottom amber sticky-note takeaway.

### Prompt 10.5 — Argo Rollouts Canary & Instant Rollback
> Editorial engineering diagram on warm cream ruled notebook paper (`#fffdf7`) with navy borders, green progression arrows, and a red emergency abort path. Top track shows traffic weights shifting smoothly across four boxes: `10%` → `25%` → `50%` → `100%` (Healthy Prod). Below the progression draw a gold Prometheus `AnalysisTemplate` gate checking `error_rate < 1%` and `p95 < 400ms`. A bold red downward arrow branches from a failed gate into an alert box: "AUTO-ABORT → 100% back to stable ReplicaSet (< 30s) + git revert." Bottom amber takeaway banner: "Canaries cap blast radius; always revert Git after aborting."
