# Phase 03 • Page 3.3 — Local PostgreSQL 16 & Redis 7 Setup

> **Goal:** Provision durable PostgreSQL 16 tables with a double-booking constraint and a Redis 7 instance ready for atomic seat locks and the `ticket:jobs` queue.

## Why Two Data Services?

PostgreSQL stores the durable event and booking records. Redis handles fast, temporary seat locks and the asynchronous ticket-job queue. They have different responsibilities: the Redis lock coordinates attempts to claim a seat, while PostgreSQL's unique constraint remains the durable guard against duplicate bookings if a lock expires.

The commands here run both services as pinned local containers and bind their host ports to loopback. Keep these settings for local development, not as a production deployment pattern.

---

## Mental Model / Visual Diagram

The booking API uses Redis for the short-lived lock and queue operation, and PostgreSQL for the booking record. `NX` asks Redis to set a lock only when the key does not already exist; `EX` gives that lock a bounded lifetime.

```text
booking-api (:4000) ──┬── Redis 7 (:6379)      ──▶ SET lock:evt:seat NX EX 120   (fast lock)
                      │                        ──▶ LPUSH ticket:jobs {json}      (async queue)
                      └── PostgreSQL 16 (:5432)──▶ INSERT bookings (UNIQUE seat) (source of truth)
```

---

## Hands-On Implementation

Create the schema first, start the two local services, and then apply the migration. This order ensures the database is available when the SQL is run and the sample event is in place for later local tests.

### 1. Create Schema Migration (`eventflow/db/001-init.sql`)

The migration defines events and bookings, including the foreign key, allowed booking statuses, and unique `(event_id, seat_no)` constraint. It also creates the status index and inserts the sample event unless that event already exists.

```bash
mkdir -p eventflow/db
cat <<'EOF' > eventflow/db/001-init.sql
CREATE TABLE IF NOT EXISTS events (
  id          TEXT PRIMARY KEY,
  title       TEXT NOT NULL,
  venue       TEXT NOT NULL,
  starts_at   TIMESTAMPTZ NOT NULL,
  total_seats INTEGER NOT NULL CHECK (total_seats > 0),
  created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW()
);

CREATE TABLE IF NOT EXISTS bookings (
  id          BIGSERIAL PRIMARY KEY,
  event_id    TEXT NOT NULL REFERENCES events(id) ON DELETE CASCADE,
  seat_no     TEXT NOT NULL,
  buyer_email TEXT NOT NULL,
  status      TEXT NOT NULL DEFAULT 'pending' CHECK (status IN ('pending', 'issued', 'cancelled')),
  qr_code_ref TEXT,
  created_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  updated_at  TIMESTAMPTZ NOT NULL DEFAULT NOW(),
  -- Database-level guard against double-booking even if Redis lock expires
  CONSTRAINT uq_event_seat UNIQUE (event_id, seat_no)
);

CREATE INDEX IF NOT EXISTS idx_bookings_status ON bookings(status);

INSERT INTO events (id, title, venue, starts_at, total_seats)
VALUES ('evt-conf-2026', 'CloudNative Summit 2026', 'Hall A, NYC', '2026-11-12T09:00:00Z', 500)
ON CONFLICT (id) DO NOTHING;
EOF
```

### 2. Start PostgreSQL 16 & Redis 7 Locally (Pinned Versions)

These container commands use PostgreSQL 16.4 and Redis 7.4, persist PostgreSQL data in a named volume, enable Redis append-only persistence, and publish each port only on `127.0.0.1`. The local database password is for this development setup.

```bash
# Quick local containers (Phase 04 upgrades this to full docker-compose.yml)
docker network create eventflow-local || true

docker run -d --name ef-postgres --network eventflow-local \
  -e POSTGRES_DB=eventflow \
  -e POSTGRES_USER=eventflow \
  -e POSTGRES_PASSWORD=eventflow_local \
  -p 127.0.0.1:5432:5432 \
  -v ef_pgdata:/var/lib/postgresql/data \
  postgres:16.4-alpine

docker run -d --name ef-redis --network eventflow-local \
  -p 127.0.0.1:6379:6379 \
  redis:7.4-alpine redis-server --appendonly yes
```

### 3. Apply the Initial Migration

Apply the SQL file to the running PostgreSQL container. This creates the tables and sample event the following checks query.

```bash
docker exec -i ef-postgres psql -U eventflow -d eventflow < eventflow/db/001-init.sql
```

---

## Verification Checklist

Run the commands in order. The first two check database readiness and retrieve the sample event; `PING` checks Redis responsiveness. The two lock attempts use the same key to demonstrate that only the first request acquires the temporary lock, and `DEL` removes it afterward.

```bash
docker exec ef-postgres pg_isready -U eventflow -d eventflow
docker exec ef-postgres psql -U eventflow -d eventflow -c "SELECT id, title, total_seats FROM events;"
docker exec ef-redis redis-cli PING
docker exec ef-redis redis-cli SET lock:evt-conf-2026:A-12 req-1 NX EX 30
docker exec ef-redis redis-cli SET lock:evt-conf-2026:A-12 req-2 NX EX 30
docker exec ef-redis redis-cli DEL lock:evt-conf-2026:A-12
```

**Expected output:**

```text
/var/run/postgresql:5432 - accepting connections
      id       |          title          | total_seats
---------------+-------------------------+-------------
 evt-conf-2026 | CloudNative Summit 2026 |         500
(1 row)

PONG
OK
(nil)
(integer) 1
```

The expected output shows PostgreSQL accepting connections and returning the sample row, Redis responding with `PONG`, and the first lock attempt succeeding while the second returns `(nil)`. That result demonstrates the behavior of this Redis lock key; the PostgreSQL unique constraint is still needed as the durable double-booking guard. The final integer confirms the lock key was deleted.

---

## Production Gotchas

Treat Redis locking as a coordination aid, not as the database's integrity guarantee. Also keep host exposure and image versions deliberate when reproducing this setup.

1. **Publishing local Postgres/Redis on `0.0.0.0:5432` instead of `127.0.0.1:5432`.**
   - *Symptom:* Laptops on coffee-shop/office Wi-Fi accidentally expose weak local DB passwords to the LAN.
   - *Fix:* Always bind host dev ports to loopback (`-p 127.0.0.1:5432:5432` and `-p 127.0.0.1:6379:6379`).
2. **Assuming Redis locks alone guarantee zero double-bookings.**
   - *Symptom:* Under GC pauses or slow DB commits, lock TTL expires and two transactions sell seat `A-12`.
   - *Fix:* Keep `UNIQUE (event_id, seat_no)` in PostgreSQL and translate Postgres error code `23505` into HTTP `409 Conflict`.
3. **Running `latest` instead of pinned major/minor versions.**
   - *Symptom:* One developer gets Postgres 17 while CI runs Postgres 16, causing subtle SQL/dump incompatibilities.
   - *Fix:* Pin `postgres:16.4-alpine` and `redis:7.4-alpine` consistently across local, Compose, and CI.

## Takeaways

PostgreSQL is the source of truth for bookings; Redis provides fast locks and the ticket queue. Keep the unique constraint and loopback-only local port bindings. The next page connects the application processes to these services.