# Phase 04 — Ruled-Notebook Visual Card Prompts

Ready-to-paste prompts for generating optional hand-drawn, top-down ruled-notebook study cards matching the EventFlow Visual Playbook style.

**Shared Style Suffix (append to any prompt below):**
> Top-down flat-lay photo of a clean ruled notebook page on warm cream paper (`#fffdf7`), subtle pale-blue horizontal lines and thin pink left margin line, neat dark-navy (`#1e3a8a`) technical pen handwriting and crisp rounded boxes, minimal pastel highlight accents (sky blue, mint green, soft amber), small pill badge in the top-left reading `PHASE 04 • DOCKER & CONTAINERS`, zero clutter, crisp legibility, A4 vertical composition.

---

## Card 4.1 — Container Internals & Image Layers
Draw a stacked layer-cake diagram showing read-only OCI image layers (`Base Alpine` → `Runtime Node 20` → `Dependencies` → `App Code`) topped by a thin writable container layer (copy-on-write). Next to it, draw two tiny shield tags representing Linux kernel primitives: `Namespaces (isolation)` and `Cgroups (CPU/RAM limits)`. Bottom banner: `Key Takeaway: Containers are isolated Linux processes, not lightweight VMs.`

## Card 4.2 — Multi-Stage Non-Root Dockerfiles
Draw a two-box build pipeline: left coral box labeled `Stage 1: Builder (discarded)` holding compilers and devDeps; arrow labeled `COPY --from=builder`; right mint box labeled `Stage 2: Runtime (USER 10001)` showing tiny EventFlow images (`web 48 MB`, `api 145 MB`, `worker 165 MB`). Bottom banner: `Key Takeaway: Ship only runtime artifacts as a non-root user.`

## Card 4.3 — Docker Compose Networks & Healthchecks
Draw two dashed network zones: `edge` holding `web (:3000)` and `booking-api (:4000)`, and `backend (internal: true)` holding `postgres (:5432)`, `redis (:6379)`, and `ticket-worker (:5000)`. Show green healthcheck badges (`pg_isready`, `redis-cli ping`, `/api/readyz`) enforcing startup order. Bottom banner: `Key Takeaway: Containers talk by service name, never localhost.`

## Card 4.4 — Image Optimization & Hardening
Draw a before/after security checklist comparing a bloated `node:latest` root container (red X marks: huge CVEs, `.git` leaked, no pin) against a hardened `node:20.18-alpine` image (green checks: pinned digest, `.dockerignore`, Trivy clean, `read_only: true`). Bottom banner: `Key Takeaway: Layer ordering + .dockerignore keep builds fast and clean.`

## Card 4.5 — Container Debugging & OOM Limits
Draw a quick-reference troubleshooting card with four corner boxes: `docker logs -f --tail 100`, `docker exec -it ... sh`, `docker stats` (live CPU/RAM bar), and `docker inspect` (showing `OOMKilled: true`, `ExitCode: 137`). Bottom banner: `Key Takeaway: Exit 137 almost always means cgroup memory limit killed your process.`