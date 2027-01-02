# Phase 01 — Ruled-Notebook Visual Card Prompts

Ready-to-paste prompts for generating optional hand-drawn, top-down ruled-notebook study cards matching the EventFlow Visual Playbook style.

**Shared Style Suffix (append to any prompt below):**
> Top-down flat-lay photo of a clean ruled notebook page on warm cream paper (`#fffdf7`), subtle pale-blue horizontal lines and thin pink left margin line, neat dark-navy (`#1e3a8a`) technical pen handwriting and crisp rounded boxes, minimal pastel highlight accents (sky blue, mint green, soft amber), small pill badge in the top-left reading `PHASE 01 • FOUNDATIONS`, zero clutter, crisp legibility, A4 vertical composition.

---

## Card 1.1 — SDLC & DORA Metrics
Create a study-note diagram showing a 6-step horizontal EventFlow delivery loop (`Plan → Build → Release → Deploy → Observe → Recover`) with a dashed feedback arrow underneath. Below it, draw 4 neat rounded cards grouped into two pairs: **Throughput** (`Deployment Frequency`, `Lead Time for Changes`) in soft blue and **Stability** (`Change Failure Rate`, `Failed Deploy Recovery Time`) in soft coral, each with one crisp EventFlow target. Finish with a soft amber bottom banner: `Key Takeaway: Automation raises speed AND stability together.`

## Card 1.2 — EventFlow Architecture & Strict Port Matrix
Draw an architecture sheet divided by dashed vertical boundaries into **Public Edge** on the left and **Private Internal Network** on the right. Show `Browser` calling `web (:3000, /healthz)` via `/` and `booking-api (:4000, /api/healthz, /api/readyz)` via `/api/*`. On the private side, show `postgres (:5432)`, `redis (:6379)`, and `ticket-worker (:5000, /healthz)` connected by directional arrows labeled `SQL`, `LPUSH`, and `QR Job`. Add a small top-right amber stamp: `LOCKED: us-east-1`. Bottom banner: `Key Takeaway: Freeze ports and region once; never let environments drift.`

## Card 1.3 — Environments & 12-Factor Configuration
Draw a 3-column comparison sheet showing **one immutable artifact** (`booking-api:a1b2c3d`) feeding three environment boxes: `eventflow-dev`, `eventflow-staging`, and `eventflow-prod`. Show separate env-var sticky notes (`DATABASE_URL`, `REDIS_URL`, `LOG_LEVEL`, `LOCK_TTL_MS`) injecting config into the same build, with a small padlock icon showing secrets come from a secret manager, never Git. Bottom banner: `Key Takeaway: Build once, promote the exact SHA, vary only config.`

## Card 1.4 — Monorepo Scaffolding & Service Stubs
Draw a clean notebook folder-tree diagram of the `eventflow/` monorepo showing `apps/web/`, `apps/booking-api/`, `apps/ticket-worker/`, `infra/`, `k8s/`, and `.env.example`, plus 3 tiny callout cards pointing to the minimal health stub endpoints (`:3000/healthz`, `:4000/api/readyz`, `:5000/healthz`). Bottom banner: `Key Takeaway: Working health stubs beat empty folders on Day 1.`

## Card 1.5 — ADR-001 & Phase 01 Readiness Gate
Draw a structured 4-box decision sheet titled `ADR-001: EventFlow Baseline`: `Context` (ticket double-booking risk), `Decision` (5 services + `us-east-1` + 3 namespaces), `Alternatives` (monolith vs. 7+ microservices), and `Consequences` (clear boundaries, async QR generation, operational overhead). Underneath, draw a 5-item checkbox gate strip labeled `Ready for Phase 02`. Bottom banner: `Key Takeaway: Write down why before you write Terraform.`
