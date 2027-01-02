# Phase 03 • Page 3.5 — End-to-End Checkout Smoke Test

> **Goal:** Prove with one repeatable script that EventFlow accepts a valid booking (`201`), blocks a duplicate seat (`409`), and asynchronously issues a QR ticket via `ticket-worker`.

## What This Smoke Test Establishes

A smoke test checks a small, important path across the running system rather than trying to cover every behavior. This one checks API readiness, a successful booking, rejection of a second booking for the same seat, and eventual ticket issuance by the worker.

The script uses a timestamped seat to avoid reusing a previous test seat, and an exit trap attempts to remove its booking and lock. Read the script before running it: it sends requests to the configured API and executes cleanup commands against the named local containers.

---

## Mental Model / Visual Diagram

Each arrow is a check with an expected status or state transition. The first readiness response ensures the API can reach its dependencies; the final database poll waits for the asynchronous worker result before reporting success.

```text
Readyz (200) ──▶ Book seat A-12 (201) ──▶ Re-book A-12 (409) ──▶ Poll DB: status='issued' + QR ref ──▶ Cleanup
```

---

## Hands-On Implementation

Create the script in the EventFlow repository and mark it executable. Its assertions make unexpected HTTP status codes or a missing worker result fail the test instead of appearing successful.

### 1. Create `eventflow/scripts/smoke-checkout.sh`

The readiness request checks the API, the first booking expects `201`, and the duplicate attempt expects `409`. The polling loop then looks for an `issued` status and QR reference. The `EXIT` trap attempts database and Redis cleanup whether the script succeeds or fails.

```bash
cat <<'EOF' > eventflow/scripts/smoke-checkout.sh
#!/usr/bin/env bash
set -Eeuo pipefail

API_URL="${API_URL:-http://127.0.0.1:4000}"
PG_CONTAINER="${PG_CONTAINER:-ef-postgres}"
EVENT_ID="${EVENT_ID:-evt-conf-2026}"
SEAT_NO="SMOKE-$(date +%s)"
BUYER="smoke@eventflow.example"

cleanup() {
  docker exec "$PG_CONTAINER" psql -U eventflow -d eventflow -v ON_ERROR_STOP=1 \
    -c "DELETE FROM bookings WHERE seat_no = '${SEAT_NO}';" >/dev/null 2>&1 || true
  docker exec ef-redis redis-cli DEL "lock:${EVENT_ID}:${SEAT_NO}" >/dev/null 2>&1 || true
}
trap cleanup EXIT

echo "1) Checking /api/readyz..."
curl -fsS "${API_URL}/api/readyz" | jq -e '.status == "ready"' >/dev/null
echo "   PASS: API ready (Postgres + Redis)"

echo "2) Creating booking for seat ${SEAT_NO}..."
first_code="$(curl -sS -o /tmp/ef-first.json -w '%{http_code}' \
  -X POST "${API_URL}/api/bookings" \
  -H 'Content-Type: application/json' \
  -d "{\"event_id\":\"${EVENT_ID}\",\"seat_no\":\"${SEAT_NO}\",\"buyer_email\":\"${BUYER}\"}")"
[[ "$first_code" -eq 201 ]] || { echo "   FAIL: expected 201, got ${first_code}"; cat /tmp/ef-first.json; exit 1; }
booking_id="$(jq -r '.booking_id' /tmp/ef-first.json)"
echo "   PASS: booking_id=${booking_id} (HTTP 201)"

echo "3) Verifying duplicate seat guard..."
dup_code="$(curl -sS -o /tmp/ef-dup.json -w '%{http_code}' \
  -X POST "${API_URL}/api/bookings" \
  -H 'Content-Type: application/json' \
  -d "{\"event_id\":\"${EVENT_ID}\",\"seat_no\":\"${SEAT_NO}\",\"buyer_email\":\"other@eventflow.example\"}")"
[[ "$dup_code" -eq 409 ]] || { echo "   FAIL: expected 409, got ${dup_code}"; cat /tmp/ef-dup.json; exit 1; }
echo "   PASS: duplicate seat blocked (HTTP 409)"

echo "4) Waiting for ticket-worker to issue QR ticket..."
for _ in $(seq 1 15); do
  row="$(docker exec "$PG_CONTAINER" psql -U eventflow -d eventflow -t -A \
    -c "SELECT status || '|' || COALESCE(qr_code_ref, '') FROM bookings WHERE id = ${booking_id};")"
  if [[ "$row" == issued\|QR-* ]]; then
    echo "   PASS: ticket issued (${row#issued|})"
    rm -f /tmp/ef-first.json /tmp/ef-dup.json
    echo "SMOKE TEST PASSED — Phase 03 gate cleared."
    exit 0
  fi
  sleep 1
done

echo "   FAIL: booking ${booking_id} was not issued within 15s (last row: ${row:-empty})" >&2
exit 1
EOF
chmod +x eventflow/scripts/smoke-checkout.sh
```

---

## Verification Checklist

First check the script's Bash syntax, then run it against the local stack. The successful output indicates that this run passed its readiness, booking, duplicate-seat, and ticket-issuance assertions within the polling window.

```bash
bash -n eventflow/scripts/smoke-checkout.sh
./eventflow/scripts/smoke-checkout.sh
```

**Expected output:**

```text
1) Checking /api/readyz...
   PASS: API ready (Postgres + Redis)
2) Creating booking for seat SMOKE-1767003600...
   PASS: booking_id=1 (HTTP 201)
3) Verifying duplicate seat guard...
   PASS: duplicate seat blocked (HTTP 409)
4) Waiting for ticket-worker to issue QR ticket...
   PASS: ticket issued (QR-evt-conf-2026-SMOKE-1767003600-1)
SMOKE TEST PASSED — Phase 03 gate cleared.
```

---

## Production Gotchas

If the script fails, use the failing stage to narrow the problem: readiness points to service connectivity, booking status points to API/seat handling, and a timeout points to the asynchronous issuance path.

1. **Smoke test leaving garbage rows or locks behind.**
   - *Symptom:* Running the smoke test twice fails on the second run because seat `A-12` is already booked.
   - *Fix:* Use a unique timestamped seat (`SMOKE-$(date +%s)`) **and** clean up both Postgres and Redis inside `trap cleanup EXIT`.
2. **Only testing the happy path (`201`) and skipping the negative path (`409`).**
   - *Symptom:* A subtle Redis key typo breaks seat locking silently until a real ticket drop causes double-booking refunds.
   - *Fix:* Always assert the duplicate-seat `409 Conflict` in CI and local smoke tests.
3. **Never testing against the reverse proxy path (`web :3000/api/*`).**
   - *Symptom:* Direct calls to `:4000` pass, but production fails because NGINX strips or rewrites `/api` prefixes.
   - *Fix:* Re-run with `API_URL=http://127.0.0.1:3000 ./eventflow/scripts/smoke-checkout.sh` once Docker Compose wires NGINX in Phase 04.

---

## Takeaways

The test is a compact integration gate: it checks a successful booking, the duplicate-seat rejection, and the worker's asynchronous result. Passing this script verifies this tested path; it does not replace broader application or proxy testing.