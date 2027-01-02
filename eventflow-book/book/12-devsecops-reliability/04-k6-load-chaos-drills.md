# Phase 12 • Page 12.4 — k6 Load Testing & Chaos Drills

> **Goal:** Prove EventFlow prevents double-booked seats under concurrent checkout bursts, triggers HPA autoscaling cleanly, and survives mid-flight `booking-api` pod kills without dropping confirmed orders.

## At a glance

**Load testing** sends planned traffic to measure behavior under demand. In k6, a **virtual user (VU)** is a simulated user running the test flow; RPS is requests per second, and `p95` is the response-time value at or below which 95% of measured requests finish. A **chaos drill** deliberately interrupts a component to observe recovery.

These tests create booking requests and delete running pods. Run them against staging first, with an approved test event and known test data; confirm the test account, namespace, base URL, and database before starting. Do not run the booking race or pod-kill script against production as routine verification. Production traffic testing requires explicit approval, on-call coordination, and a safe test plan.

The script's checks and thresholds report the request outcomes and latency it observes. They do not by themselves prove the database invariant across all records, HPA behavior unless scaling is observed, or absence of lost orders during a restart. The SQL invariant check is a separate, scoped check.

---

## Mental Model / Visual Diagram

```text
k6 Runner (100 VUs) ──POST /api/bookings (hot seat A-01)──▶ ALB / Ingress ──▶ booking-api (HPA 2 ──▶ 5)
                                                                                     │
   Mid-test Chaos: kubectl delete pod booking-api-xxxx  ◀────────────────────────────┤
                                                                                     ▼
   Expected Invariant: 1× HTTP 201 (or 202), 99× HTTP 409 Conflict, 0× HTTP 5xx, 0 double-bookings
```

| Test Scenario | Load Profile | Pass Threshold | Proves What |
| --- | --- | --- | --- |
| Hot-seat contention | 100 VUs hitting `event_id=evt-launch`, `seat_id=A-01` | Exactly `1` created, `99` `409 Conflict`, `0` duplicates | Redis `SET NX` + PG `UNIQUE` lock works |
| Checkout ramp | 0 → 80 RPS over 4 min | `p95 < 500ms`, `http_req_failed < 1%` | HPA scales `booking-api` & `ticket-worker` |
| Chaos pod kill | Delete 1 `booking-api` pod every 45s | `0` confirmed booking loss, readiness drains cleanly | Graceful `SIGTERM` + PodDisruptionBudget |

The scenarios exercise separate behaviors: hot-seat requests contend for one seat, while the ramp scenario browses and submits requests for generated seat IDs. The table describes an intended load profile; compare it carefully with the concrete script and sample results before treating those results as evidence for a target workload.

---

## Hands-On Implementation

### 1. Complete `k6` Booking Load & Seat-Uniqueness Script (`tests/load/eventflow-booking.js`)

```javascript
import http from 'k6/http';
import { check, sleep } from 'k6';
import { Counter } from 'k6/metrics';

const BASE_URL = __ENV.BASE_URL || 'https://staging.eventflow.example.com';
const bookingsCreated = new Counter('eventflow_bookings_created');
const seatConflicts = new Counter('eventflow_seat_conflicts');

export const options = {
  scenarios: {
    hot_seat_race: {
      executor: 'per-vu-iterations',
      vus: 50,
      iterations: 1,
      exec: 'bookSameHotSeat',
    },
    steady_checkout_ramp: {
      executor: 'ramping-vus',
      startVUs: 0,
      startTime: '5s',
      stages: [
        { duration: '1m', target: 40 },
        { duration: '2m', target: 80 },
        { duration: '1m', target: 0 },
      ],
      exec: 'browseAndBookUniqueSeat',
    },
  },
  thresholds: {
    http_req_duration: ['p(95)<500'],
    http_req_failed: ['rate<0.01'],
    eventflow_bookings_created: ['count>=1'],
  },
};

export function bookSameHotSeat() {
  const payload = JSON.stringify({
    event_id: __ENV.EVENT_ID || 'evt-launch-2026',
    seat_id: 'A-01',
    user_id: `race-user-${__VU}`,
  });

  const res = http.post(`${BASE_URL}/api/bookings`, payload, {
    headers: { 'Content-Type': 'application/json' },
    expectedStatuses: [201, 202, 409],
  });

  if (res.status === 201 || res.status === 202) {
    bookingsCreated.add(1);
  } else if (res.status === 409) {
    seatConflicts.add(1);
  }

  check(res, {
    'hot-seat returns 201/202 or 409': (r) => [201, 202, 409].includes(r.status),
  });
}

export function browseAndBookUniqueSeat() {
  const listRes = http.get(`${BASE_URL}/api/events`);
  check(listRes, { 'GET /api/events 200': (r) => r.status === 200 });

  const payload = JSON.stringify({
    event_id: __ENV.EVENT_ID || 'evt-launch-2026',
    seat_id: `R-${__VU}-${__ITER}`,
    user_id: `user-${__VU}`,
  });

  const res = http.post(`${BASE_URL}/api/bookings`, payload, {
    headers: { 'Content-Type': 'application/json' },
    expectedStatuses: [201, 202, 409],
  });
  check(res, {
    'checkout responds < 500ms': (r) => r.timings.duration < 500,
    'checkout status valid': (r) => [201, 202, 409].includes(r.status),
  });
  sleep(0.5);
}
```

### 2. Chaos Drill Script: Pod Kill + Latency Check (`scripts/chaos-pod-kill.sh`)

Run this against **`eventflow-staging` first** while `k6` is executing in another terminal:

This script repeatedly chooses a running pod, requests its deletion with a 15-second grace period, waits for the deployment rollout, and prints the HPA state. Pod deletion is disruptive even when Kubernetes replaces the pod. Confirm that the deployment has enough healthy replicas and that the namespace is staging before running it. Stop if error rates rise, the rollout stalls, or the test affects non-test users.

```bash
#!/usr/bin/env bash
set -Eeuo pipefail

NS="${1:-eventflow-staging}"
APP="${2:-booking-api}"

echo "Starting chaos pod-kill drill on ${APP} in ${NS}..."
for round in 1 2 3; do
  TARGET_POD="$(kubectl get pods -n "${NS}" -l "app.kubernetes.io/name=${APP}" \
    --field-selector=status.phase=Running -o jsonpath='{.items[0].metadata.name}')"
  echo "[Round ${round}] Deleting pod ${TARGET_POD}"
  kubectl delete pod -n "${NS}" "${TARGET_POD}" --grace-period=15
  kubectl rollout status "deploy/${APP}" -n "${NS}" --timeout=120s
  kubectl get hpa -n "${NS}" "${APP}" --no-headers
  sleep 20
done
echo "Chaos drill complete."
```

### 3. Verify `PodDisruptionBudget` Protects `booking-api` (`k8s/security/pdb-prod.yaml`)

The PDB manifest below specifies a minimum number of available pods for supported voluntary disruptions. A direct `kubectl delete pod` is not the same as a disruption routed through the Eviction API, so the PDB should not be treated as a guarantee that this particular deletion script will preserve that minimum.

```yaml
apiVersion: policy/v1
kind: PodDisruptionBudget
metadata:
  name: booking-api-pdb
  namespace: eventflow-prod
spec:
  minAvailable: 2
  selector:
    matchLabels:
      app.kubernetes.io/name: booking-api
```

---

## Verification Checklist

Run the load and chaos commands only after confirming their staging targets. The first terminal sends mutating booking traffic; the second terminates pods. The post-test SQL query checks for duplicate confirmed/ready bookings for `A-01` in the database named by `STAGING_DATABASE_URL`. It does not prove that no order was lost or that every request completed correctly.

```bash
# Terminal 1: run k6 against staging
BASE_URL="https://staging.eventflow.example.com" k6 run tests/load/eventflow-booking.js

# Terminal 2 (concurrently): run pod-kill chaos drill
bash scripts/chaos-pod-kill.sh eventflow-staging booking-api

# Post-test DB invariant check: MUST return 0
psql "$STAGING_DATABASE_URL" -c "SELECT count(*) AS double_bookings FROM (SELECT event_id, seat_id FROM bookings WHERE seat_id='A-01' AND status IN ('confirmed','ready') GROUP BY 1,2 HAVING count(*) > 1) t;"
```

**Expected output:**

```text
✓ hot-seat returns 201/202 or 409
✓ GET /api/events 200
✓ checkout responds < 500ms
eventflow_bookings_created...: 1
eventflow_seat_conflicts.....: 49
http_req_duration............: p(95)=214.3ms
http_req_failed..............: 0.00%
double_bookings
-----------------
               0
(1 row)
```

Use the k6 summary and server-side metrics together. A passing threshold means only that the configured threshold was met for this run. Check the HPA's current and desired replicas, deployment readiness, pod restarts, and application logs during the drill. If requests fail, separate expected conflicts from timeouts and server errors, then inspect ingress, pod readiness, database/Redis health, and the k6 output. Do not rerun a mutating test against a populated event without understanding the existing test data.

---

## Production Gotchas

1. **`k6` counting intentional `409 Conflict` as test failures.**
   - *Symptom:* `http_req_failed` shows `98%` during the hot-seat contention test even though the platform worked perfectly.
   - *Fix:* Pass `expectedStatuses: [201, 202, 409]` on the request (already set above) so only real errors (`5xx`, timeouts) fail the SLO threshold.
2. **Pod kill causing `502 Bad Gateway` for in-flight buyers.**
   - *Symptom:* Deleting a `booking-api` pod produces brief spikes of 502s at the ALB/NGINX ingress.
   - *Fix:* Add a `preStop: { exec: { command: ["sh", "-c", "sleep 5"] } }` hook and graceful `SIGTERM` HTTP drain so EndpointSlices finish removing the terminating pod IP before Node.js exits.
3. **Running load tests directly against `eventflow-prod` without notifying on-call.**
   - *Symptom:* PagerDuty wakes up the team because synthetic k6 bursts breach the p95 burn-rate alert.
   - *Fix:* Run destructive chaos and hot-seat stress tests in `eventflow-staging` first; if running read-only smoke traffic in prod, announce a maintenance window and silence synthetic alert tags.

## Takeaways

- Load and chaos tests deliberately change application and cluster state; use staging and controlled test data.
- Pair client-side test results with server-side, autoscaling, and database checks.
- A PDB, successful rollout, or passing threshold is not proof by itself that every booking survived.
