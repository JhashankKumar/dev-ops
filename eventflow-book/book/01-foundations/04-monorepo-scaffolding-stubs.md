# Phase 01 • Page 1.4 — Monorepo Scaffolding & Service Stubs

> **Goal:** Create the complete `eventflow/` monorepo skeleton with runnable health-check stubs for `web`, `booking-api`, and `ticket-worker` so later phases (Docker, CI, EKS, probes) work against real HTTP endpoints immediately.

This step creates the repository shape before the full services exist. A **stub** is a deliberately small implementation that stands in for a service while proving an important contract—in this case, the directory boundaries and HTTP health endpoints. The later phases can build on these paths and interfaces without having to invent them during deployment work.

The diagram previews the responsibilities assigned to each directory. Some paths point to later phases because those implementations are planned work, not files created by this page.

---

## Mental Model / Visual Diagram

```text
eventflow/
├── apps/
│   ├── web/               ──▶ React + Vite + NGINX SPA (:3000, /healthz)
│   ├── booking-api/       ──▶ Node.js 20 REST API      (:4000, /api/healthz, /api/readyz)
│   └── ticket-worker/     ──▶ Python 3.12 async worker (:5000, /healthz)
├── infra/
│   ├── terraform/         ──▶ Phase 06 modules/ + envs/ (us-east-1)
│   └── ansible/           ──▶ Phase 07 bastion & host roles
├── k8s/
│   ├── base/              ──▶ Phase 08 manifests
│   └── helm/              ──▶ Phase 10 umbrella chart
├── docs/                  ──▶ ADRs, DORA baseline, architecture contract
└── scripts/               ──▶ Automation & verification helpers
```

---

## Hands-On Implementation

### 1. Create the Monorepo Directory Tree & `.gitignore`

Create separate locations for each app, infrastructure layer, Kubernetes configuration, documentation, and helper scripts. The ignore rules keep local credentials, generated dependencies, and build/state files out of Git.

```bash
mkdir -p eventflow/{apps/web/public,apps/booking-api/src,apps/ticket-worker/src,infra/terraform/modules,infra/terraform/envs,infra/ansible,k8s/base,k8s/helm,docs/adr,scripts}

cat <<'EOF' > eventflow/.gitignore
.env
.env.local
node_modules/
__pycache__/
*.pyc
.venv/
dist/
*.tfstate
*.tfstate.*
.terraform/
*.pem
*.key
EOF
```

### 2. Minimal `web` Stub (`eventflow/apps/web/public/healthz` & `index.html`)

These two static files give the future NGINX-based `web` service a health response and a simple landing page. In Phase 04, NGINX serves them on `:3000` with zero extra runtime dependencies.

```bash
cat <<'EOF' > eventflow/apps/web/public/healthz
ok
EOF

cat <<'EOF' > eventflow/apps/web/index.html
<!doctype html>
<html lang="en">
  <head>
    <meta charset="UTF-8" />
    <meta name="viewport" content="width=device-width, initial-scale=1.0" />
    <title>EventFlow — Event &amp; Ticket Booking</title>
  </head>
  <body>
    <main>
      <h1>EventFlow</h1>
      <p>Phase 01 stub active. API base path: <code>/api</code></p>
    </main>
  </body>
</html>
EOF
```

### 3. Minimal `booking-api` Node.js 20 Stub (`eventflow/apps/booking-api/src/server.js`)

This built-in Node.js HTTP server avoids external npm dependencies while proving the port contract and the difference between liveness (`/api/healthz`) and readiness (`/api/readyz`). The readiness route checks database and Redis TCP reachability; the events route is a sample response, not a full booking implementation.

```bash
cat <<'EOF' > eventflow/apps/booking-api/package.json
{
  "name": "@eventflow/booking-api",
  "version": "0.1.0",
  "private": true,
  "engines": { "node": ">=20.0.0" },
  "scripts": { "start": "node src/server.js" }
}
EOF

cat <<'EOF' > eventflow/apps/booking-api/src/server.js
"use strict";

const http = require("node:http");
const net = require("node:net");

const PORT = Number(process.env.PORT || 4000);
const PG_HOST = process.env.POSTGRES_HOST || "127.0.0.1";
const PG_PORT = Number(process.env.POSTGRES_PORT || 5432);
const REDIS_HOST = process.env.REDIS_HOST || "127.0.0.1";
const REDIS_PORT = Number(process.env.REDIS_PORT || 6379);

function tcpCheck(host, port, timeoutMs = 800) {
  return new Promise((resolve) => {
    const socket = net.createConnection({ host, port });
    const done = (ok) => { socket.destroy(); resolve(ok); };
    socket.setTimeout(timeoutMs);
    socket.once("connect", () => done(true));
    socket.once("timeout", () => done(false));
    socket.once("error", () => done(false));
  });
}

function sendJson(res, status, payload) {
  res.writeHead(status, { "content-type": "application/json; charset=utf-8" });
  res.end(JSON.stringify(payload));
}

const server = http.createServer(async (req, res) => {
  if (req.url === "/api/healthz") {
    return sendJson(res, 200, { status: "ok", service: "booking-api", port: PORT });
  }
  if (req.url === "/api/readyz") {
    const [postgres, redis] = await Promise.all([
      tcpCheck(PG_HOST, PG_PORT),
      tcpCheck(REDIS_HOST, REDIS_PORT),
    ]);
    const ready = postgres && redis;
    return sendJson(res, ready ? 200 : 503, {
      status: ready ? "ready" : "not_ready",
      checks: { postgres, redis },
    });
  }
  if (req.url === "/api/events") {
    return sendJson(res, 200, {
      events: [{ id: "evt-1", name: "Cloud Native Summit", availableSeats: 120 }],
    });
  }
  return sendJson(res, 404, { error: "not_found" });
});

server.listen(PORT, "0.0.0.0", () => {
  console.log(JSON.stringify({ level: "info", service: "booking-api", port: PORT, msg: "listening" }));
});

for (const signal of ["SIGTERM", "SIGINT"]) {
  process.on(signal, () => {
    server.close(() => process.exit(0));
  });
}
EOF
```

### 4. Minimal `ticket-worker` Python 3.12 Stub (`eventflow/apps/ticket-worker/src/worker.py`)

This standard-library HTTP server exposes `/healthz` on `:5000`. The signal handlers let the process stop cleanly when it receives `SIGTERM` or `SIGINT`.

```bash
cat <<'EOF' > eventflow/apps/ticket-worker/src/worker.py
"""EventFlow ticket-worker Phase 01 stub (health server on :5000)."""
from __future__ import annotations

import json
import os
import signal
import sys
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer

PORT = int(os.environ.get("WORKER_HEALTH_PORT", "5000"))
QUEUE_NAME = os.environ.get("BOOKING_QUEUE_NAME", "ticket:jobs")


class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self) -> None:
        if self.path == "/healthz":
            body = json.dumps({"status": "ok", "service": "ticket-worker", "queue": QUEUE_NAME}).encode()
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.send_header("Content-Length", str(len(body)))
            self.end_headers()
            self.wfile.write(body)
            return
        self.send_response(404)
        self.end_headers()

    def log_message(self, format: str, *args: object) -> None:  # noqa: A002
        return


def main() -> None:
    server = ThreadingHTTPServer(("0.0.0.0", PORT), HealthHandler)

    def _shutdown(_signum: int, _frame: object) -> None:
        server.shutdown()
        sys.exit(0)

    signal.signal(signal.SIGTERM, _shutdown)
    signal.signal(signal.SIGINT, _shutdown)
    print(json.dumps({"level": "info", "service": "ticket-worker", "port": PORT, "msg": "listening"}), flush=True)
    server.serve_forever()


if __name__ == "__main__":
    main()
EOF
```

---

## Verification Checklist

Run from `eventflow/`. The compile and syntax checks catch errors without starting the apps. The smoke test then starts the worker, requests its health endpoint, and stops the process; the JSON response is the observable proof that the endpoint answered.

```bash
cd eventflow
python3 -m py_compile apps/ticket-worker/src/worker.py
node --check apps/booking-api/src/server.js

python3 apps/ticket-worker/src/worker.py &
worker_pid=$!
sleep 0.5
curl -fsS http://127.0.0.1:5000/healthz
echo
kill "$worker_pid"
wait "$worker_pid" 2>/dev/null || true
```

**Expected output:**

```text
{"level": "info", "service": "ticket-worker", "port": 5000, "msg": "listening"}
{"status": "ok", "service": "ticket-worker", "queue": "ticket:jobs"}
```

---

## Production Gotchas

1. **Ignoring `SIGTERM` inside containers.**
   - *Symptom:* Every Kubernetes rolling update takes 30 full seconds per pod and drops in-flight checkout requests (`502 Bad Gateway`).
   - *Fix:* Handle `SIGTERM` explicitly in both `server.js` and `worker.py` (as shown above) so the HTTP server stops accepting new requests and exits `0` cleanly.
2. **Binding to `127.0.0.1` instead of `0.0.0.0`.**
   - *Symptom:* Works on your laptop, fails with `Connection refused` inside Docker and Kubernetes when probed by `kubelet`.
   - *Fix:* Bind container listeners to `0.0.0.0` so health checks and Services can reach `:3000`, `:4000`, and `:5000`.
3. **One giant `package.json` coupling all services together.**
   - *Symptom:* Changing a UI icon forces a rebuild and redeploy of `booking-api`.
   - *Fix:* Keep each service isolated under `apps/<service>/` inside the monorepo so CI builds only the changed service path.

## Takeaways

- A small, runnable stub can establish service paths, ports, and health contracts before the full implementation.
- Keep each service's files within its own `apps/<service>/` boundary.

**Previous:** [1.3 — Environments & 12-Factor Config](03-environments-12factor-config.md) · **Next:** [1.5 — ADR-001 & Phase 01 Readiness Gate](05-adr-001-readiness-gate.md)
