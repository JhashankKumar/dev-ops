# Phase 12 — Ruled-Notebook Visual Card Prompts

Ready-to-paste prompts for generating optional hand-drawn, top-down ruled-notebook study cards matching the EventFlow Visual Playbook style.

**Shared Style Suffix (append to any prompt below):**
> Top-down flat-lay photo of a clean ruled notebook page on warm cream paper (`#fffdf7`), subtle pale-blue horizontal lines and thin pink left margin line, neat dark-navy (`#1e3a8a`) technical pen handwriting and crisp rounded boxes, minimal pastel highlight accents (sky blue, mint green, soft amber), small pill badge in the top-left reading `PHASE 12 • DEVSECOPS & SRE`, zero clutter, crisp legibility, A4 vertical composition.

---

## Card 12.1 — Supply-Chain Security Gate (Trivy + Syft + SonarQube)
Draw a 4-stage CI security conveyor belt: `Code Push` → `SonarQube Quality Gate` (bugs, smells, coverage ≥ 80%) → `Trivy FS/IaC Scan` (Terraform + Helm misconfigs) → `Docker Build + Trivy Image + Syft CycloneDX SBOM` → `Amazon ECR`. Draw a red STOP gate for `CRITICAL / HIGH fixable CVE` blocking push to `eventflow-prod`. Bottom amber banner: `Key Takeaway: Catch vulnerable packages and open SGs in PRs, never after prod deploy.`

## Card 12.2 — Least-Privilege RBAC & NetworkPolicy Allow Matrix
Draw a crisp zero-trust diagram of `eventflow-prod` wrapped in a red dashed ring labeled `default-deny-all`. Inside, show green arrows ONLY for `ingress → web:3000`, `ingress → booking-api:4000`, `booking-api/ticket-worker → postgres:5432 & redis:6379`, and `monitoring → :4000/:5000`. Draw bold red X marks blocking `web → postgres` and `internet → ticket-worker`. Add a small corner box for `Role: eventflow-readonly`. Bottom amber banner: `Key Takeaway: If a web pod is compromised, it cannot touch your database.`

## Card 12.3 — RDS Automated Backups & PITR Restore Drill
Draw a horizontal timeline of Amazon RDS PostgreSQL 16 in `us-east-1` with a `14-day` backup bar, daily snapshot dots, and continuous 5-minute WAL transaction log uploads to S3. Highlight a vertical red lightning bolt labeled `Accidental DELETE` and a curved green arrow jumping back to `T - 2 min` into a *separate* restore instance (`eventflow-pitr-drill`). Add badges: `RPO ≤ 5m`, `RTO ≤ 20m`. Bottom amber banner: `Key Takeaway: An untested backup is just a hope — drill PITR into a new instance.`

## Card 12.4 — k6 Load Testing & Chaos Pod-Kill Drill
Draw a split study sheet: left side shows a `k6` virtual-user ramp chart hitting `POST /api/bookings` on the same hot seat (`A-01`) with checkmarks (`1 HTTP 201`, `99 HTTP 409 Conflict`, `0 double-bookings`); right side shows a wrench icon deleting one `booking-api` pod mid-traffic while HPA scales replicas `2 → 5` with `0` failed checkouts. Bottom amber banner: `Key Takeaway: Prove seat uniqueness and HPA resilience before launch day.`

## Card 12.5 — SLOs, Error Budgets & Blameless Postmortems
Draw a horizontal 30-day battery bar labeled `99.9% SLO = 43.8m Error Budget` divided into green (`Ship Features`), amber (`Warn 3x burn`), and red (`Freeze Deploys 14.4x burn`). Beneath it, sketch a 4-box blameless postmortem card (`Timeline`, `Root Cause`, `Impact`, `Preventive Actions`). Bottom amber banner: `Key Takeaway: Error budgets replace arguments about risk with shared math.`
