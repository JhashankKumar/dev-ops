# Phase 01 • Page 1.2 — EventFlow Architecture & Port Matrix

> **Goal:** Freeze EventFlow's five service names, port contract, network exposure, health endpoints, and AWS region (`us-east-1`) once so every later phase wires together with zero drift.

EventFlow separates the user interface, booking API, background ticket work, and two data stores. A **port** is the network endpoint a service listens on; **exposure** says which components should be reachable from outside that service. Locking these details now gives later local, container, and cloud configurations a shared contract.

The page moves from the request path, to the machine-readable contract, to a single booking flow that shows how the components work together.

---

## Mental Model / Visual Diagram

Read the arrows as the path of a booking: the browser reaches the public-facing services, the API coordinates data and queued work, and the private worker produces the ticket artifact.

```text
Browser (:443) ──▶ [web :3000] (/healthz)
              └──▶ [booking-api :4000] (/api/*, /api/healthz, /api/readyz)
                        ├──▶ [postgres :5432]   (events, seats, bookings)
                        └──▶ [redis :6379]      (seat_lock:* TTL + ticket:jobs)
                                   │
                                   ▼
                           [ticket-worker :5000] (/healthz) ──▶ QR Ticket Artifact
```

![EventFlow Five-Service Architecture and Strict Port Matrix](../../assets/diagrams/phase-01/eventflow-architecture-ports.svg)

---

## Hands-On Implementation

### 1. Canonical Service & Port Contract

Use this table as the human-readable reference for the five components. The runtime, port, exposure, and health endpoint columns help you check that a later deployment still matches the same design.

| Service | Runtime | Port | Exposure | Health Endpoint(s) | Primary Responsibility |
| --- | --- | :---: | --- | --- | --- |
| `web` | React + Vite + NGINX SPA | `:3000` | Public (`/`) | `/healthz` | Event catalog, seat picker, booking status UI |
| `booking-api` | Node.js 20 REST API | `:4000` | Public (`/api/*`) | `/api/healthz`, `/api/readyz` | Seat holds, idempotent booking orders, job producer |
| `ticket-worker` | Python 3.12 async worker | `:5000` | Private | `/healthz` | Consumes `ticket:jobs`, renders QR ticket payload |
| `postgres` | PostgreSQL 16 | `:5432` | Private | `pg_isready -U eventflow` | ACID source of truth for events, seats, bookings |
| `redis` | Redis 7 | `:6379` | Private | `redis-cli PING` | Distributed seat locks (`SET NX PX`) + async queue |

### 2. Lock Constants in `eventflow/docs/architecture-contract.yaml`

The YAML file is the machine-readable counterpart to the table. Saving the same ports, paths, region, and namespaces here gives later scripts, Terraform reviews, and PR checks a shared reference.

```bash
cat <<'EOF' > eventflow/docs/architecture-contract.yaml
project: eventflow
description: Online Event and Ticket Booking Platform
aws:
  region: us-east-1
kubernetes:
  namespaces:
    - eventflow-dev
    - eventflow-staging
    - eventflow-prod
services:
  web:
    runtime: react-vite-nginx
    port: 3000
    exposure: public
    ingress_path: /
    liveness: /healthz
    readiness: /healthz
  booking-api:
    runtime: node-20
    port: 4000
    exposure: public
    ingress_path: /api/*
    liveness: /api/healthz
    readiness: /api/readyz
  ticket-worker:
    runtime: python-3.12
    port: 5000
    exposure: private
    liveness: /healthz
    readiness: /healthz
datastores:
  postgres:
    engine: postgresql-16
    port: 5432
    exposure: private
  redis:
    engine: redis-7
    port: 6379
    exposure: private
    lock_key_pattern: "seat_lock:{event_id}:{seat_id}"
    queue_name: "ticket:jobs"
EOF
```

### 3. Critical Booking Flow (Why Two Datastores Exist)

Redis provides the fast, expiring seat lock and the queue; PostgreSQL stores the durable booking record. The sequence below follows one seat from selection through ticket generation:

1. The client selects Seat `A-12` in `web` (`:3000`) and calls `POST /api/bookings` on `booking-api` (`:4000`). This begins the booking request.
2. `booking-api` acquires an expiring lock in `redis` (`:6379`): `SET seat_lock:evt1:A12 <request_id> NX PX 300000`. The lock reduces contention while the booking is processed.
3. `booking-api` opens a transaction in `postgres` (`:5432`) with a `UNIQUE(event_id, seat_id)` constraint and inserts the confirmed booking + idempotency key. The database constraint is the durable protection against duplicate seat bookings.
4. `booking-api` pushes `{booking_id, event_id, seat_id}` onto Redis list `ticket:jobs` via `LPUSH`. This leaves ticket creation for background work instead of keeping the request open for it.
5. `ticket-worker` (`:5000`) pops the job via `BRPOP`, generates the QR ticket artifact, and updates the booking status in `postgres`.

---

## Verification Checklist

Check that the contract text contains the locked region, namespaces, ports, and health paths. This check verifies the listed strings are present; it does not parse YAML or start the services.

```bash
python3 - <<'PY'
from pathlib import Path
text = Path("eventflow/docs/architecture-contract.yaml").read_text()
required = [
    "region: us-east-1",
    "eventflow-dev", "eventflow-staging", "eventflow-prod",
    "port: 3000", "port: 4000", "port: 5000", "port: 5432", "port: 6379",
    "/api/healthz", "/api/readyz", "/healthz",
]
missing = [item for item in required if item not in text]
assert not missing, f"Missing contract items: {missing}"
print("PASS: EventFlow architecture contract verified (5 services, us-east-1, 3 namespaces)")
PY
```

**Expected output:**

```text
PASS: EventFlow architecture contract verified (5 services, us-east-1, 3 namespaces)
```

---

## Production Gotchas

1. **Relying solely on Redis locks to prevent double-booking.**
   - *Symptom:* If a Redis lock expires during a slow GC pause or failover, two users can simultaneously hold and pay for Seat `A-12`.
   - *Fix:* Treat Redis `SET NX PX` as a **fast contention guard**, and enforce absolute correctness in PostgreSQL with `UNIQUE(event_id, seat_id)` inside a transaction.
2. **Conflating `/api/healthz` (liveness) with `/api/readyz` (readiness).**
   - *Symptom:* When PostgreSQL restarts briefly, Kubernetes kills every `booking-api` pod because liveness checked the DB — turning a 3-second blip into a crash storm.
   - *Fix:* `/api/healthz` returns `200` if the Node.js event loop responds. `/api/readyz` pings `postgres` and `redis` and returns `503` to pull the pod from ALB traffic without restarting it.
3. **Drifting ports or region between Compose, Terraform, and EKS.**
   - *Symptom:* `booking-api` listens on `:8080` in Docker while Ingress targets `:4000`, causing silent `502 Bad Gateway` errors.
   - *Fix:* Enforce the `architecture-contract.yaml` values (`:3000`, `:4000`, `:5000`, `:5432`, `:6379`, `us-east-1`) in every PR review.

## Takeaways

- Redis helps coordinate fast-changing locks and asynchronous work; PostgreSQL remains the durable source for bookings.
- Keep service ports, exposure, and health paths aligned with the contract as the platform grows.

**Previous:** [1.1 — SDLC & DORA Metrics](01-sdlc-dora-metrics.md) · **Next:** [1.3 — Environments & 12-Factor Config](03-environments-12factor-config.md)
