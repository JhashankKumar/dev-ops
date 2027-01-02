# Phase 01 • Page 1.3 — Environments & 12-Factor Config

> **Goal:** Build one immutable artifact per service and inject all environment-specific behavior and secrets at runtime so what passes in `eventflow-staging` is the exact binary running in `eventflow-prod`.

An **environment** is a place where the same application runs with different settings, such as local development, staging, or production. The 12-Factor approach used here keeps those settings—including secret values—outside the built image and supplies them at runtime. That lets one immutable image move through environments instead of rebuilding different application binaries for each one.

The matrix shows which values vary; the `.env.example` file documents the shared key names with safe defaults; the validator checks that required keys are present and that the AWS region remains locked.

---

## Mental Model / Visual Diagram

The same Git-SHA-tagged image moves between namespaces. Runtime configuration changes by environment, while secrets are provided separately rather than baked into that image.

```text
                         ┌──▶ [eventflow-dev]     (LOG_LEVEL=debug,  1 replica,  small DB)
[Immutable SHA Image] ───┼──▶ [eventflow-staging] (LOG_LEVEL=info,   2 replicas, RDS test)
 (booking-api:a1b2c3d)   └──▶ [eventflow-prod]    (LOG_LEVEL=warn,   3+ replicas, Multi-AZ RDS)
                               ▲
                               └── ConfigMaps + AWS Secrets Manager (NEVER baked into image)
```

![EventFlow 13-Phase Progression Roadmap](../../assets/diagrams/phase-01/phase-01-progression-roadmap.svg)

---

## Hands-On Implementation

### 1. Environment Matrix

Compare the columns from local through production to see which settings and backing services change. The key contract is that these differences are supplied at runtime, not by rebuilding the application image for every environment.

| Setting | `local` | `eventflow-dev` | `eventflow-staging` | `eventflow-prod` |
| --- | --- | --- | --- | --- |
| AWS Region | N/A | `us-east-1` | `us-east-1` | `us-east-1` |
| `NODE_ENV` | `development` | `development` | `staging` | `production` |
| `LOG_LEVEL` | `debug` | `debug` | `info` | `info` |
| `POSTGRES_HOST` | `127.0.0.1` | `postgres` (cluster/RDS) | RDS staging endpoint | RDS Multi-AZ prod endpoint |
| `REDIS_HOST` | `127.0.0.1` | `redis` | ElastiCache staging | ElastiCache Multi-AZ prod |
| `SEAT_LOCK_TTL_MS` | `300000` | `300000` | `300000` | `180000` |
| Secret Source | `.env` (gitignored) | External Secrets / AWS SM | External Secrets / AWS SM | External Secrets / AWS SM |

### 2. Create the Shared `.env.example` Contract (`eventflow/.env.example`)

This file documents the environment-variable names and safe, non-secret defaults that help a developer set up a local environment. Real credentials are not stored here; use an untracked `.env` locally or the configured secret source in deployed environments.

```bash
cat <<'EOF' > eventflow/.env.example
# === EventFlow Global ===
APP_ENV=local
AWS_REGION=us-east-1
LOG_LEVEL=debug
LOG_FORMAT=json

# === Service Ports (Locked Contract) ===
WEB_PORT=3000
BOOKING_API_PORT=4000
TICKET_WORKER_PORT=5000

# === web (React + Vite + NGINX) ===
VITE_API_BASE_URL=/api

# === booking-api (Node.js 20) ===
NODE_ENV=development
PORT=4000
SEAT_LOCK_TTL_MS=300000
BOOKING_QUEUE_NAME=ticket:jobs
CORS_ALLOWED_ORIGIN=http://localhost:3000

# === ticket-worker (Python 3.12) ===
WORKER_HEALTH_PORT=5000
WORKER_POLL_TIMEOUT_SEC=5
TICKET_OUTPUT_DIR=/tmp/eventflow-tickets

# === postgres (PostgreSQL 16) ===
POSTGRES_HOST=127.0.0.1
POSTGRES_PORT=5432
POSTGRES_DB=eventflow
POSTGRES_USER=eventflow
# Set POSTGRES_PASSWORD only in untracked .env or AWS Secrets Manager
DATABASE_URL=postgresql://eventflow@127.0.0.1:5432/eventflow

# === redis (Redis 7) ===
REDIS_HOST=127.0.0.1
REDIS_PORT=6379
REDIS_URL=redis://127.0.0.1:6379/0
EOF
```

### 3. Add a Strict Config-Key Validator (`eventflow/scripts/check-env-contract.sh`)

The validator checks that each required key has a non-empty value and rejects a value other than the locked `us-east-1` region. Run it before deploying so missing configuration is caught early.

```bash
cat <<'EOF' > eventflow/scripts/check-env-contract.sh
#!/usr/bin/env bash
set -Eeuo pipefail

env_file="${1:-.env.example}"
if [[ ! -f "$env_file" ]]; then
  printf 'ERROR: env file not found: %s\n' "$env_file" >&2
  exit 1
fi

required_keys=(
  AWS_REGION
  WEB_PORT
  BOOKING_API_PORT
  TICKET_WORKER_PORT
  POSTGRES_HOST
  POSTGRES_PORT
  POSTGRES_DB
  REDIS_HOST
  REDIS_PORT
  BOOKING_QUEUE_NAME
)

missing=0
for key in "${required_keys[@]}"; do
  if ! grep -Eq "^${key}=.+" "$env_file"; then
    printf 'MISSING OR EMPTY: %s in %s\n' "$key" "$env_file" >&2
    missing=1
  fi
done

if ((missing != 0)); then
  exit 1
fi

region="$(grep -E '^AWS_REGION=' "$env_file" | cut -d= -f2-)"
if [[ "$region" != "us-east-1" ]]; then
  printf 'ERROR: AWS_REGION drifted to %s (locked contract is us-east-1)\n' "$region" >&2
  exit 1
fi

printf 'PASS: %s satisfies all %d required EventFlow config keys (region=%s)\n' \
  "$env_file" "${#required_keys[@]}" "$region"
EOF
chmod +x eventflow/scripts/check-env-contract.sh
```

---

## Verification Checklist

Run from `eventflow/`. The syntax check catches shell errors; the validator's PASS line confirms all ten listed keys have values and the region matches the contract. It does not validate secret correctness or connect to the configured services.

```bash
cd eventflow
bash -n scripts/check-env-contract.sh
./scripts/check-env-contract.sh .env.example
```

**Expected output:**

```text
PASS: .env.example satisfies all 10 required EventFlow config keys (region=us-east-1)
```

---

## Production Gotchas

1. **Baking `VITE_API_BASE_URL` differently per environment and rebuilding images.**
   - *Symptom:* Vite inlines `VITE_*` variables at *build time*, so building a separate `web` image for prod risks shipping untested JavaScript.
   - *Fix:* Always use a **relative** API path (`VITE_API_BASE_URL=/api`) and let Ingress/NGINX route `/api/*` to `booking-api` (`:4000`). One `web:<sha>` image works in every environment.
2. **Committing `.env` with real database passwords to Git.**
   - *Symptom:* Even after deleting `.env` in a later commit, the secret remains permanently in Git history and gets scraped by bots.
   - *Fix:* Commit only `.env.example` (no secrets), add `.env` to `.gitignore`, enable `gitleaks` in Phase 03, and rotate any leaked credential immediately.
3. **Silent defaults hiding misconfiguration.**
   - *Symptom:* `const redisUrl = process.env.REDIS_URL || 'redis://localhost:6379'` causes pods in `eventflow-prod` to crash against localhost instead of reporting a missing env var.
   - *Fix:* Throw on startup if required 12-Factor variables (`DATABASE_URL`, `REDIS_URL`) are unset in `staging` or `production`.

## Takeaways

- Keep the built artifact the same as it moves between environments; supply configuration and secrets at runtime.
- Use `.env.example` to document safe defaults, and keep actual credentials out of Git.

**Previous:** [1.2 — EventFlow Architecture & Port Matrix](02-eventflow-architecture-ports.md) · **Next:** [1.4 — Monorepo Scaffolding & Service Stubs](04-monorepo-scaffolding-stubs.md)
