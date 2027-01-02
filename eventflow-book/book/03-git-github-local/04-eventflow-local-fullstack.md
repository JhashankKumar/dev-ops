# Phase 03 • Page 3.4 — EventFlow Local Full-Stack Wiring

> **Goal:** Connect `web`, `booking-api`, `ticket-worker`, `postgres`, and `redis` using one clean `.env.local` contract so every request flows identically to Kubernetes.

## How the Local Request Flows

The browser reaches the web app on port `3000`; the web app forwards `/api/*` requests to `booking-api` on port `4000`. The API reads and writes bookings in PostgreSQL and puts ticket jobs on Redis. The worker consumes those jobs and updates booking status. Keeping the service URLs and ports in one local environment file makes the wiring visible and consistent.

This page provides minimal example server wiring. It is a local learning setup; the next page exercises the complete booking and ticket-issuance path.

---

## Mental Model / Visual Diagram

Follow the arrows from the browser to the API, then to the data services. The worker is a separate process that consumes the queue rather than handling the browser request directly.

```text
Browser ──▶ web (:3000) ──/api/*──▶ booking-api (:4000) ──┬── postgres (:5432)
                                                          └── redis (:6379) ──ticket:jobs──▶ ticket-worker (:5000)
```

![EventFlow Local Full-Stack Checkout Flow](../../assets/diagrams/phase-03/local-fullstack-checkout-flow.svg)

---

## Hands-On Implementation

Configure the shared local values first, then wire the API and worker to those values before starting the processes.

### 1. Create the Local Env File (`eventflow/.env.local`, gitignored)

This file records the local ports, service URLs, queue key, lock TTL, and logging level in one place. It is marked gitignored because it contains local connection details; commit only the documented example configuration, not this local file.

```bash
cat <<'EOF' > eventflow/.env.local
APP_ENV=dev
AWS_REGION=us-east-1
PORT_WEB=3000
PORT_API=4000
PORT_WORKER=5000
DATABASE_URL=postgresql://eventflow:eventflow_local@127.0.0.1:5432/eventflow
REDIS_URL=redis://127.0.0.1:6379/0
TICKET_QUEUE_KEY=ticket:jobs
SEAT_LOCK_TTL_SEC=120
LOG_LEVEL=debug
EOF
```

### 2. Minimal `booking-api` Server Wiring (`apps/booking-api/src/server.js`)

The server reads its port, queue name, lock TTL, and connection URLs from the environment. Its routes separate liveness (`/api/healthz`) from dependency readiness (`/api/readyz`), list events, and create a booking while using Redis to lock a seat and queue ticket work.

```javascript
import http from 'node:http';
import { createClient } from 'redis';
import pg from 'pg';

const port = Number(process.env.PORT_API || 4000);
const queueKey = process.env.TICKET_QUEUE_KEY || 'ticket:jobs';
const lockTtlSec = Number(process.env.SEAT_LOCK_TTL_SEC || 120);

const pool = new pg.Pool({ connectionString: process.env.DATABASE_URL });
const redis = createClient({ url: process.env.REDIS_URL });
await redis.connect();

const json = (res, status, body) => {
  res.writeHead(status, { 'content-type': 'application/json' });
  res.end(JSON.stringify(body));
};

const readBody = (req) => new Promise((resolve, reject) => {
  let data = '';
  req.on('data', (chunk) => { data += chunk; });
  req.on('end', () => resolve(data ? JSON.parse(data) : {}));
  req.on('error', reject);
});

const server = http.createServer(async (req, res) => {
  try {
    if (req.url === '/api/healthz') {
      return json(res, 200, { status: 'ok', service: 'booking-api' });
    }
    if (req.url === '/api/readyz') {
      await pool.query('SELECT 1');
      await redis.ping();
      return json(res, 200, { status: 'ready', postgres: 'ok', redis: 'ok' });
    }
    if (req.method === 'GET' && req.url === '/api/events') {
      const { rows } = await pool.query('SELECT id, title, venue, total_seats FROM events ORDER BY starts_at');
      return json(res, 200, { events: rows });
    }
    if (req.method === 'POST' && req.url === '/api/bookings') {
      const { event_id, seat_no, buyer_email } = await readBody(req);
      if (!event_id || !seat_no || !buyer_email) {
        return json(res, 400, { error: 'event_id, seat_no, and buyer_email required' });
      }
      const lockKey = `lock:${event_id}:${seat_no}`;
      const locked = await redis.set(lockKey, buyer_email, { NX: true, EX: lockTtlSec });
      if (!locked) return json(res, 409, { error: 'seat temporarily locked', seat_no });

      const result = await pool.query(
        'INSERT INTO bookings (event_id, seat_no, buyer_email, status) VALUES ($1, $2, $3, $4) RETURNING id, status',
        [event_id, seat_no, buyer_email, 'pending']
      );
      const booking = result.rows[0];
      await redis.lPush(queueKey, JSON.stringify({ booking_id: booking.id, event_id, seat_no }));
      return json(res, 201, { booking_id: booking.id, event_id, seat_no, status: booking.status });
    }
    return json(res, 404, { error: 'not found' });
  } catch (err) {
    if (err?.code === '23505') return json(res, 409, { error: 'seat already booked' });
    console.error(JSON.stringify({ level: 'error', msg: err.message }));
    return json(res, 500, { error: 'internal error' });
  }
});

server.listen(port, '0.0.0.0', () => {
  console.log(JSON.stringify({ level: 'info', service: 'booking-api', port }));
});
```

### 3. Minimal `ticket-worker` Async Queue Loop (`apps/ticket-worker/worker.py`)

The worker exposes `/healthz` while a background thread waits for Redis jobs. For each job it updates the corresponding booking to `issued` and records a QR reference; the API and worker therefore communicate asynchronously through the shared queue.

```python
import json, os, threading, time
from http.server import BaseHTTPRequestHandler, HTTPServer
import psycopg, redis

REDIS_URL = os.environ["REDIS_URL"]
DATABASE_URL = os.environ["DATABASE_URL"]
QUEUE_KEY = os.getenv("TICKET_QUEUE_KEY", "ticket:jobs")
PORT = int(os.getenv("PORT_WORKER", "5000"))

class HealthHandler(BaseHTTPRequestHandler):
    def do_GET(self):
        if self.path == "/healthz":
            self.send_response(200)
            self.send_header("Content-Type", "application/json")
            self.end_headers()
            self.wfile.write(b'{"status":"ok","service":"ticket-worker"}')
            return
        self.send_response(404)
        self.end_headers()
    def log_message(self, *_args):
        pass

def consume_jobs():
    r = redis.from_url(REDIS_URL, decode_responses=True)
    with psycopg.connect(DATABASE_URL, autocommit=True) as conn:
        while True:
            item = r.brpop(QUEUE_KEY, timeout=5)
            if not item:
                continue
            _, raw = item
            job = json.loads(raw)
            qr_ref = f"QR-{job['event_id']}-{job['seat_no']}-{job['booking_id']}"
            with conn.cursor() as cur:
                cur.execute(
                    "UPDATE bookings SET status='issued', qr_code_ref=%s, updated_at=NOW() WHERE id=%s",
                    (qr_ref, job["booking_id"]),
                )
            print(json.dumps({"level": "info", "service": "ticket-worker", "issued": qr_ref}), flush=True)

if __name__ == "__main__":
    threading.Thread(target=consume_jobs, daemon=True).start()
    HTTPServer(("0.0.0.0", PORT), HealthHandler).serve_forever()
```

### 4. Start All Three App Processes

Export the values from `.env.local` into this shell, then start the API, worker, and web development server as background processes. Keep this terminal session available while running the verification commands.

```bash
set -a && source eventflow/.env.local && set +a
node eventflow/apps/booking-api/src/server.js &
python3 eventflow/apps/ticket-worker/worker.py &
npm --prefix eventflow/apps/web run dev -- --host 0.0.0.0 --port 3000 &
```

---

## Verification Checklist

The first three requests check each process endpoint; the API readiness check also verifies that the API can reach PostgreSQL and Redis. The final request confirms that the API can read the seeded event data. These checks establish service reachability, while the following page tests a complete booking and worker flow.

```bash
curl -fsS http://127.0.0.1:3000/healthz && echo ""
curl -fsS http://127.0.0.1:4000/api/readyz && echo ""
curl -fsS http://127.0.0.1:5000/healthz && echo ""
curl -fsS http://127.0.0.1:4000/api/events && echo ""
```

**Expected output:**

```text
ok
{"status":"ready","postgres":"ok","redis":"ok"}
{"status":"ok","service":"ticket-worker"}
{"events":[{"id":"evt-conf-2026","title":"CloudNative Summit 2026","venue":"Hall A, NYC","total_seats":500}]}
```

---

## Production Gotchas

Use endpoint results to distinguish a running process from one whose dependencies are ready, and keep local configuration out of version control.

1. **Forgetting to run `ticket-worker`'s `/healthz` listener on `0.0.0.0:5000`.**
   - *Symptom:* Background worker processes jobs locally, yet fails Kubernetes/Compose healthchecks.
   - *Fix:* Run the lightweight HTTP health thread alongside the `BRPOP` loop bound to `0.0.0.0:5000`.
2. **Checking only `/api/healthz` instead of `/api/readyz` during local startup.**
   - *Symptom:* `booking-api` reports healthy even when `DATABASE_URL` or `REDIS_URL` is misconfigured.
   - *Fix:* Reserve `/api/healthz` for process liveness and `/api/readyz` for live `SELECT 1` + `PING` checks.
3. **Committing `.env.local` by mistake.**
   - *Symptom:* Local URLs/passwords pollute Git history and break teammates' configs.
   - *Fix:* Ensure `.gitignore` contains `.env` and `.env.local` while committing only `.env.example`.

## Takeaways

Treat liveness and readiness as different questions: the process can be alive while its data services are unavailable. With all three app processes responding and the event visible, run the next page's end-to-end checkout smoke test.