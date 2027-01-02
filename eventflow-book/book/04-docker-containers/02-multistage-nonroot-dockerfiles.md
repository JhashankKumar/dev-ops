# Phase 04 • Page 4.2 — Multi-Stage, Non-Root Dockerfiles

> **Goal:** Containerize `web`, `booking-api`, and `ticket-worker` with production-grade, pinned, multi-stage Dockerfiles that run as non-root users and handle `SIGTERM` cleanly.

Each Dockerfile separates build-time tools and dependencies from the final runtime image where practical. This keeps the shipped image focused on running the service. The `USER` instruction drops root privileges, and JSON-form `CMD` starts the application directly so it can receive container stop signals.

---

## Mental Model / Visual Diagram

```text
Stage 1 (builder): compilers + devDeps ──COPY --from=builder──▶ Stage 2 (runtime): minimal + USER 10001
```

![Docker Multi-Stage Non-Root Build Pipeline](../../assets/diagrams/phase-04/docker-multistage-flow.svg)

---

## Hands-On Implementation

### 1. `eventflow/apps/web/Dockerfile` & `nginx.conf` (React + Vite + NGINX on `:3000`)

The NGINX configuration serves the built single-page app, answers `/healthz`, and forwards `/api/` requests to `booking-api` using the Compose service name. The Dockerfile first installs the web dependencies and builds the static files, then copies only those files into an unprivileged NGINX runtime. Port `3000` matches the EventFlow contract; the healthcheck asks NGINX whether that service is responding.

```bash
cat <<'EOF' > eventflow/apps/web/nginx.conf
server {
  listen 3000;
  server_name _;

  root /usr/share/nginx/html;
  index index.html;

  location = /healthz {
    access_log off;
    add_header Content-Type text/plain;
    return 200 "ok\n";
  }

  location /api/ {
    proxy_pass http://booking-api:4000;
    proxy_http_version 1.1;
    proxy_set_header Host $host;
    proxy_set_header X-Forwarded-For $proxy_add_x_forwarded_for;
    proxy_set_header X-Forwarded-Proto $scheme;
    proxy_read_timeout 15s;
  }

  location / {
    try_files $uri $uri/ /index.html;
  }
}
EOF

cat <<'EOF' > eventflow/apps/web/Dockerfile
# syntax=docker/dockerfile:1.7
FROM node:20.18-alpine3.20 AS builder
WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci

COPY . .
RUN npm run build

FROM nginxinc/nginx-unprivileged:1.27-alpine3.20 AS runtime
COPY --chown=101:101 nginx.conf /etc/nginx/conf.d/default.conf
COPY --from=builder --chown=101:101 /app/dist /usr/share/nginx/html

USER 101
EXPOSE 3000

HEALTHCHECK --interval=10s --timeout=3s --start-period=5s --retries=3 \
  CMD wget -qO- http://127.0.0.1:3000/healthz >/dev/null || exit 1

CMD ["nginx", "-g", "daemon off;"]
EOF
```

The two heredocs create the NGINX config and its Dockerfile at the listed paths. A successful build later confirms that Vite produced `dist` and that both files are available in the build context.

### 2. `eventflow/apps/booking-api/Dockerfile` (Node.js 20 API on `:4000`)

This image installs production dependencies in the `deps` stage, then copies those dependencies and the API source into the runtime stage. The dedicated UID/GID and `USER 10001` prevent the service from running as root. `NODE_ENV` and `PORT_API` set the runtime mode and contract port; the healthcheck checks the API's health endpoint.

```bash
cat <<'EOF' > eventflow/apps/booking-api/Dockerfile
# syntax=docker/dockerfile:1.7
FROM node:20.18-alpine3.20 AS deps
WORKDIR /app

COPY package.json package-lock.json ./
RUN npm ci --omit=dev && npm cache clean --force

FROM node:20.18-alpine3.20 AS runtime
ENV NODE_ENV=production \
    PORT_API=4000

WORKDIR /app
RUN addgroup -g 10001 -S eventflow && adduser -u 10001 -S eventflow -G eventflow

COPY --from=deps --chown=10001:10001 /app/node_modules ./node_modules
COPY --chown=10001:10001 package.json ./
COPY --chown=10001:10001 src ./src

USER 10001
EXPOSE 4000

HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=3 \
  CMD wget -qO- http://127.0.0.1:4000/api/healthz >/dev/null || exit 1

CMD ["node", "src/server.js"]
EOF
```

### 3. `eventflow/apps/ticket-worker/Dockerfile` (Python 3.12 Async QR Worker on `:5000`)

The builder stage turns the pinned Python requirements into wheels, so the runtime can install from those local artifacts without carrying the builder tooling forward. The runtime sets Python logging and bytecode behavior, creates a non-root account, and checks the worker's `/healthz` endpoint. The declared port and `PORT_WORKER` retain the EventFlow service contract.

```bash
cat <<'EOF' > eventflow/apps/ticket-worker/Dockerfile
# syntax=docker/dockerfile:1.7
FROM python:3.12.7-slim-bookworm AS builder
WORKDIR /wheels

ENV PIP_NO_CACHE_DIR=1 \
    PIP_DISABLE_PIP_VERSION_CHECK=1

COPY requirements.txt .
RUN pip wheel --wheel-dir=/wheels -r requirements.txt

FROM python:3.12.7-slim-bookworm AS runtime
ENV PYTHONDONTWRITEBYTECODE=1 \
    PYTHONUNBUFFERED=1 \
    PORT_WORKER=5000

WORKDIR /app
RUN groupadd -g 10001 eventflow && useradd -u 10001 -g eventflow -M -s /usr/sbin/nologin eventflow

COPY --from=builder /wheels /wheels
COPY requirements.txt .
RUN pip install --no-cache-dir --no-index --find-links=/wheels -r requirements.txt \
    && rm -rf /wheels

COPY --chown=10001:10001 worker.py ./

USER 10001
EXPOSE 5000

HEALTHCHECK --interval=10s --timeout=3s --start-period=10s --retries=3 \
  CMD python -c "import urllib.request; urllib.request.urlopen('http://127.0.0.1:5000/healthz', timeout=2)" || exit 1

CMD ["python", "worker.py"]
EOF
```

For all three services, the image build uses the final runtime stage by default. The non-root `USER` and healthcheck instructions are part of the image configuration, so Docker can apply them when it runs a container.

---

## Verification Checklist

Run these commands from the repository root, with the EventFlow checkout at `eventflow`. They tag the images with the current short Git SHA, build each service from its own context, then override the normal entrypoint to query each image's numeric user ID. The target result is a nonzero UID for every image and the exact IDs shown below.

```bash
SHA="$(git -C eventflow rev-parse --short HEAD)"
docker build -t "eventflow/web:${SHA}" eventflow/apps/web
docker build -t "eventflow/booking-api:${SHA}" eventflow/apps/booking-api
docker build -t "eventflow/ticket-worker:${SHA}" eventflow/apps/ticket-worker

for img in web booking-api ticket-worker; do
  uid="$(docker run --rm --entrypoint id "eventflow/${img}:${SHA}" -u)"
  printf '%-15s uid=%s\n' "$img" "$uid"
done
```

If a build fails, check that the corresponding app files and lockfiles are present in the checkout; if the UID differs, inspect that Dockerfile's final-stage `USER` instruction.

**Expected output:**

```text
web             uid=101
booking-api     uid=10001
ticket-worker   uid=10001
```

---

## Production Gotchas

Use the symptom to narrow the diagnosis before changing the Dockerfile:

1. **NGINX failing to bind port `80` when running non-root.**
   - *Symptom:* `bind() to 0.0.0.0:80 failed (13: Permission denied)` after dropping root privileges.
   - *Fix:* Use `nginxinc/nginx-unprivileged` and listen on an unprivileged port (`3000`, already locked in our EventFlow port matrix).
2. **Python stdout buffering hiding `ticket-worker` logs.**
   - *Symptom:* `docker logs ef-worker` stays blank even while jobs are processed.
   - *Fix:* Always set `PYTHONUNBUFFERED=1` in the runtime stage so JSON logs stream immediately.
3. **Using shell form `CMD node src/server.js` instead of exec form.**
   - *Symptom:* `docker stop` hangs for 10 seconds and kills Node with `SIGKILL` (`137`).
   - *Fix:* Always use JSON exec form (`CMD ["node", "src/server.js"]`) so `SIGTERM` hits your app directly.

## Takeaways

- Keep compilers and development dependencies out of the runtime stage when they are not needed to run the service.
- Use a non-root runtime user and an unprivileged listening port; match each service's locked port and health endpoint.
- Use exec-form `CMD` so the application receives `SIGTERM` directly during a normal container stop.