# Phase 04 • Page 4.3 — Docker Compose Networking & Healthchecks

> **Goal:** Run all five EventFlow services with one command, isolated bridge networks, persistent volumes, and healthcheck-gated startup order.

Compose starts and connects the five containers, while service names provide stable DNS names on their shared network. The `edge` network connects the web/API path; the `internal` backend network connects the API and worker to Postgres and Redis without exposing those data services through host-published ports. Named volumes keep Postgres and Redis data across container replacement.

---

## Mental Model / Visual Diagram

```text
Host (127.0.0.1:3000) ──▶ [ edge ] web (:3000) ──▶ booking-api (:4000)
                                                        │
                                                 [ backend (internal) ]
                                                        ├──▶ postgres (:5432)
                                                        ├──▶ redis (:6379)
                                                        └──◀ ticket-worker (:5000)
```

![EventFlow Docker Compose Bridge Networks](../../assets/diagrams/phase-04/compose-bridge-network.svg)

The diagram follows a request from the host through `web` to `booking-api`, then shows the backend services and worker. A container must share a network with another service to resolve its Compose service name.

---

## Hands-On Implementation

### 1. Complete `eventflow/docker-compose.yml`

This file declares the services, their runtime settings, networks, healthchecks, resource limits, and persistent data. Healthchecks let Compose wait for dependencies to be usable, rather than treating a started container as a ready service. The API and worker depend on healthy Postgres and Redis; the web service depends on a healthy API.

```bash
cat <<'EOF' > eventflow/docker-compose.yml
name: eventflow

services:
  postgres:
    image: postgres:16.4-alpine
    restart: unless-stopped
    environment:
      POSTGRES_DB: ${POSTGRES_DB:-eventflow}
      POSTGRES_USER: ${POSTGRES_USER:-eventflow}
      POSTGRES_PASSWORD: ${POSTGRES_PASSWORD:-eventflow_local}
    volumes:
      - ef_pgdata:/var/lib/postgresql/data
      - ./db/001-init.sql:/docker-entrypoint-initdb.d/001-init.sql:ro
    networks:
      - backend
    healthcheck:
      test: ["CMD-SHELL", "pg_isready -U ${POSTGRES_USER:-eventflow} -d ${POSTGRES_DB:-eventflow}"]
      interval: 5s
      timeout: 3s
      retries: 10
      start_period: 10s
    mem_limit: 512m
    cpus: "0.75"

  redis:
    image: redis:7.4-alpine
    restart: unless-stopped
    command: ["redis-server", "--appendonly", "yes"]
    volumes:
      - ef_redisdata:/data
    networks:
      - backend
    healthcheck:
      test: ["CMD", "redis-cli", "ping"]
      interval: 5s
      timeout: 3s
      retries: 10
    mem_limit: 256m
    cpus: "0.50"

  booking-api:
    build:
      context: ./apps/booking-api
    restart: unless-stopped
    environment:
      APP_ENV: dev
      AWS_REGION: us-east-1
      PORT_API: "4000"
      DATABASE_URL: postgresql://${POSTGRES_USER:-eventflow}:${POSTGRES_PASSWORD:-eventflow_local}@postgres:5432/${POSTGRES_DB:-eventflow}
      REDIS_URL: redis://redis:6379/0
      TICKET_QUEUE_KEY: ticket:jobs
      SEAT_LOCK_TTL_SEC: "120"
    ports:
      - "127.0.0.1:4000:4000"
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_healthy
    networks:
      - edge
      - backend
    healthcheck:
      test: ["CMD-SHELL", "wget -qO- http://127.0.0.1:4000/api/readyz >/dev/null || exit 1"]
      interval: 10s
      timeout: 3s
      retries: 5
      start_period: 10s
    read_only: true
    tmpfs:
      - /tmp
    security_opt:
      - no-new-privileges:true
    cap_drop:
      - ALL
    mem_limit: 256m
    cpus: "0.50"

  ticket-worker:
    build:
      context: ./apps/ticket-worker
    restart: unless-stopped
    environment:
      APP_ENV: dev
      AWS_REGION: us-east-1
      PORT_WORKER: "5000"
      DATABASE_URL: postgresql://${POSTGRES_USER:-eventflow}:${POSTGRES_PASSWORD:-eventflow_local}@postgres:5432/${POSTGRES_DB:-eventflow}
      REDIS_URL: redis://redis:6379/0
      TICKET_QUEUE_KEY: ticket:jobs
    depends_on:
      postgres:
        condition: service_healthy
      redis:
        condition: service_healthy
    networks:
      - backend
    healthcheck:
      test: ["CMD-SHELL", "python -c \"import urllib.request; urllib.request.urlopen('http://127.0.0.1:5000/healthz', timeout=2)\""]
      interval: 10s
      timeout: 3s
      retries: 5
      start_period: 10s
    read_only: true
    tmpfs:
      - /tmp
    security_opt:
      - no-new-privileges:true
    cap_drop:
      - ALL
    mem_limit: 256m
    cpus: "0.50"

  web:
    build:
      context: ./apps/web
    restart: unless-stopped
    ports:
      - "127.0.0.1:3000:3000"
    depends_on:
      booking-api:
        condition: service_healthy
    networks:
      - edge
    healthcheck:
      test: ["CMD-SHELL", "wget -qO- http://127.0.0.1:3000/healthz >/dev/null || exit 1"]
      interval: 10s
      timeout: 3s
      retries: 5
      start_period: 5s
    read_only: true
    tmpfs:
      - /tmp
      - /var/cache/nginx
      - /var/run
    security_opt:
      - no-new-privileges:true
    cap_drop:
      - ALL
    mem_limit: 128m
    cpus: "0.25"

networks:
  edge:
    driver: bridge
  backend:
    driver: bridge
    internal: true

volumes:
  ef_pgdata:
  ef_redisdata:
EOF
```

The heredoc writes the Compose file. The default database credentials are for this local lab configuration; preserve the existing environment-variable overrides when adapting the setup.

### 2. Validate, Start & Smoke-Test via `web` Proxy

Run this block from the repository root; its `cd eventflow` selects the project directory. Validate the Compose model before starting containers. Then build and start the services in the background, inspect their health states, and run the checkout smoke test through the public web endpoint. A successful validation prints no error; the services should become healthy before the smoke test can exercise the flow.

```bash
cd eventflow
docker compose config --quiet
docker compose up -d --build
docker compose ps
API_URL=http://127.0.0.1:3000 ./scripts/smoke-checkout.sh
```

---

## Verification Checklist

Run this block separately from the repository root; its `cd eventflow` selects the project directory. These commands recheck Compose health and make requests through the host-published `web` port. The first request should return `ok`; the readiness endpoint should return the JSON shown below, demonstrating that the API can reach both Postgres and Redis. A healthy status for all five services confirms their configured checks pass.

```bash
cd eventflow
docker compose ps --format 'table {{.Service}}\t{{.Status}}\t{{.Ports}}'
curl -fsS http://127.0.0.1:3000/healthz
curl -fsS http://127.0.0.1:3000/api/readyz
```

**Expected output:**

```text
SERVICE         STATUS                    PORTS
booking-api     Up 18 seconds (healthy)   127.0.0.1:4000->4000/tcp
postgres        Up 24 seconds (healthy)   5432/tcp
redis           Up 24 seconds (healthy)   6379/tcp
ticket-worker   Up 18 seconds (healthy)   5000/tcp
web             Up 12 seconds (healthy)   127.0.0.1:3000->3000/tcp
ok
{"status":"ready","postgres":"ok","redis":"ok"}
```

---

## Production Gotchas

When startup or connectivity fails, compare the observed symptom with the relevant network or readiness assumption:

1. **Using `depends_on: [postgres]` without `condition: service_healthy`.**
   - *Symptom:* Compose starts `booking-api` the millisecond Postgres container boots, causing `ECONNREFUSED` crashes before DB init finishes.
   - *Fix:* Always pair `depends_on` with `condition: service_healthy` and a real `pg_isready` / `redis-cli ping` healthcheck.
2. **Writing `127.0.0.1:5432` inside `DATABASE_URL` for a Compose service.**
   - *Symptom:* `booking-api` fails to connect to Postgres because `127.0.0.1` points to the `booking-api` container itself.
   - *Fix:* Use Docker Compose DNS service names (`@postgres:5432`, `redis://redis:6379/0`).
3. **`read_only: true` crashing NGINX on startup.**
   - *Symptom:* NGINX exits with `mkdir() "/var/cache/nginx/client_temp" failed (30: Read-only file system)`.
   - *Fix:* Mount writable `tmpfs` directories for `/tmp`, `/var/cache/nginx`, and `/var/run`.

## Takeaways

- Compose service names are the container-to-container hostnames; `127.0.0.1` inside a container refers to that same container.
- Health-based dependencies distinguish “container started” from “service ready.”
- Use separate networks to limit which services can communicate, and named volumes for data that must survive container replacement.