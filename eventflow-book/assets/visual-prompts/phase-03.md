# Phase 03 — Ruled-Notebook Visual Card Prompts

Ready-to-paste prompts for generating optional hand-drawn, top-down ruled-notebook study cards matching the EventFlow Visual Playbook style.

**Shared Style Suffix (append to any prompt below):**
> Top-down flat-lay photo of a clean ruled notebook page on warm cream paper (`#fffdf7`), subtle pale-blue horizontal lines and thin pink left margin line, neat dark-navy (`#1e3a8a`) technical pen handwriting and crisp rounded boxes, minimal pastel highlight accents (sky blue, mint green, soft amber), small pill badge in the top-left reading `PHASE 03 • GIT & LOCAL SETUP`, zero clutter, crisp legibility, A4 vertical composition.

---

## Card 3.1 — Trunk-Based Branching & PR Rules
Draw a clean horizontal git timeline labeled `main` with short-lived curved branch `feat/seat-lock-ttl (<2 days)` merging via squash commit into a tagged release `v0.4.0`. Below the rail, sketch 4 small shield cards: `Pre-commit`, `Required CI`, `CODEOWNERS`, and `No Force-Push`. Bottom banner: `Key Takeaway: Small daily PRs keep conflicts tiny and rollbacks trivial.`

## Card 3.2 — Pre-Commit Hooks & Gitleaks
Draw a developer laptop commit flow blocked by a red gate labeled `pre-commit`: a green commit passes through `gitleaks`, `shellcheck`, and `trailing-whitespace`, while a commit containing a `.env` credential gets stopped with a red `BLOCKED BEFORE PUSH` stamp. Add a side sticky note reminding `git history never forgets a leaked secret`. Bottom banner: `Key Takeaway: Catch secrets on your laptop before they ever reach GitHub.`

## Card 3.3 — Local PostgreSQL 16 & Redis 7
Draw a split study sheet: Left box shows `postgres (:5432)` with tables `events` and `bookings` and a gold key highlight on `UNIQUE(event_id, seat_no)`. Right box shows `redis (:6379)` with two strips: `SET lock:evt:seat NX EX 120` (seat lock) and `LIST ticket:jobs` (async queue). Bottom banner: `Key Takeaway: Redis handles speed; Postgres guarantees durable truth.`

## Card 3.4 — EventFlow Local Full-Stack Wiring
Draw a tidy 5-service local diagram showing `.env.local` feeding `web (:3000)`, `booking-api (:4000)`, and `ticket-worker (:5000)`, connected to `postgres (:5432)` and `redis (:6379)`. Highlight the `/api/*` proxy arrow and the `BRPOP ticket:jobs` async arrow. Bottom banner: `Key Takeaway: Run all 5 services locally before containerizing them.`

## Card 3.5 — E2E Checkout Smoke Test
Draw a 4-step numbered verification checklist card: `1. GET /api/readyz → 200`, `2. POST /api/bookings (A-12) → 201`, `3. Repeat same seat → 409 Conflict`, `4. Worker consumes ticket:jobs → status=issued`. Add a mint-green rubber stamp `LOCAL STACK VERIFIED`. Bottom banner: `Key Takeaway: Prove both the happy path and the duplicate-seat guard.`