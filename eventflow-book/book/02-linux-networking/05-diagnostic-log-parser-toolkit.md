# Phase 02 • Page 2.5 — Diagnostic Log Parser Toolkit

> **Goal:** Turn raw JSON logs from `booking-api` and `ticket-worker` into instant incident answers—top error routes, slowest endpoints, and correlated request IDs—using pure Linux CLI tools.

The toolkit expects newline-delimited JSON (one JSON object per line) with fields such as `status`, `path`, `latency_ms`, and `req_id`. `jq` extracts fields, then standard tools group or sort them. This makes the output useful for triage, while the original log entries remain the source for investigating an individual request.

---

## Mental Model / Visual Diagram

```text
JSON logs (stdout) ──▶ jq filter/project ──▶ awk aggregate ──▶ sort -rn | head ──▶ Incident triage summary
```

Every EventFlow service emits one JSON object per line to `stdout` (12-Factor logs):

```json
{"ts":"2026-12-29T10:15:02Z","service":"booking-api","level":"error","status":503,"path":"/api/bookings","latency_ms":412,"req_id":"req-9f31"}
```

The `req_id` field gives related events a shared identifier, while status, path, and latency support the summaries produced below. The example record illustrates the field names the parser reads.

---

## Hands-On Implementation

### 1. Create the Diagnostic Log Analyzer (`eventflow/scripts/parse-logs.sh`)

The script first validates that its input file is readable and that `jq` is available. It then builds four views: status counts, frequent server-error paths, slow requests with request IDs, and a latency summary.

```bash
mkdir -p eventflow/scripts
cat <<'EOF' > eventflow/scripts/parse-logs.sh
#!/usr/bin/env bash
set -Eeuo pipefail

log_file="${1:?usage: parse-logs.sh <path-to-jsonl-log>}"
if [[ ! -r "$log_file" ]]; then
  printf 'ERROR: log file not readable: %s\n' "$log_file" >&2
  exit 2
fi

if ! command -v jq >/dev/null 2>&1; then
  printf 'ERROR: jq is required (install via apt/brew)\n' >&2
  exit 127
fi

printf '=== 1. Status Code Distribution ===\n'
jq -r 'select(.status != null) | .status' "$log_file" \
  | sort | uniq -c | sort -rn

printf '\n=== 2. Top 5xx Error Paths ===\n'
jq -r 'select((.status // 0) >= 500) | "\(.path) (\(.status))"' "$log_file" \
  | sort | uniq -c | sort -rn | head -n 10

printf '\n=== 3. Slowest Requests (> 200ms) ===\n'
jq -r 'select((.latency_ms // 0) > 200) | "\(.latency_ms)\t\(.path)\t\(.req_id // "-")"' "$log_file" \
  | sort -t$'\t' -k1 -nr | head -n 10

printf '\n=== 4. Latency Summary (avg / p95 ms) ===\n'
jq -r 'select(.latency_ms != null) | .latency_ms' "$log_file" \
  | sort -n \
  | awk '
    { a[NR] = $1; sum += $1 }
    END {
      if (NR == 0) { print "no latency entries"; exit }
      idx = int((NR * 95 + 99) / 100)
      if (idx < 1) idx = 1
      if (idx > NR) idx = NR
      printf "count=%d avg=%.1fms p95=%dms max=%dms\n", NR, sum/NR, a[idx], a[NR]
    }'
EOF
chmod +x eventflow/scripts/parse-logs.sh
```

The `awk` stage calculates the average and selects the sorted value at the script's p95 index. Empty latency input is reported explicitly as `no latency entries`.

### 2. Generate Sample EventFlow Logs & Run the Toolkit

The following small JSON Lines file provides known inputs for the parser. Running the script against it lets you compare each summary with the five records before using the tool on an incident log.

```bash
cat <<'EOF' > /tmp/eventflow-sample.jsonl
{"ts":"2026-12-29T10:15:01Z","service":"booking-api","level":"info","status":200,"path":"/api/events","latency_ms":18,"req_id":"req-101"}
{"ts":"2026-12-29T10:15:02Z","service":"booking-api","level":"info","status":201,"path":"/api/bookings","latency_ms":64,"req_id":"req-102"}
{"ts":"2026-12-29T10:15:03Z","service":"booking-api","level":"error","status":503,"path":"/api/bookings","latency_ms":412,"req_id":"req-103"}
{"ts":"2026-12-29T10:15:04Z","service":"booking-api","level":"error","status":503,"path":"/api/bookings","latency_ms":390,"req_id":"req-104"}
{"ts":"2026-12-29T10:15:05Z","service":"booking-api","level":"info","status":200,"path":"/api/readyz","latency_ms":4,"req_id":"req-105"}
EOF

./eventflow/scripts/parse-logs.sh /tmp/eventflow-sample.jsonl
```

---

## Verification Checklist

Check Bash syntax and run the parser against the sample file:

```bash
bash -n eventflow/scripts/parse-logs.sh
./eventflow/scripts/parse-logs.sh /tmp/eventflow-sample.jsonl
```

**Expected output:**

```text
=== 1. Status Code Distribution ===
      2 503
      2 200
      1 201

=== 2. Top 5xx Error Paths ===
      2 /api/bookings (503)

=== 3. Slowest Requests (> 200ms) ===
412	/api/bookings	req-103
390	/api/bookings	req-104

=== 4. Latency Summary (avg / p95 ms) ===
count=5 avg=177.6ms p95=412ms max=412ms
```

Success means the four sections appear and their counts and latency values match the sample records. In this example, two requests are 5xx errors on `/api/bookings`, two requests exceed 200 ms, and the largest latency is 412 ms.

---

## Production Gotchas

1. **One non-JSON startup banner crashes `jq` mid-stream.**
   - *Symptom:* `parse error: Invalid numeric literal` aborts your incident triage when a dependency prints plain text.
   - *Fix:* Use `jq -R 'fromjson? | select(type == "object") | ...'` to silently skip non-JSON lines while parsing mixed `stdout`.
2. **Grepping logs without `req_id` correlation hides async worker failures.**
   - *Symptom:* Checkout returns `201` on `booking-api`, yet the user never gets a QR ticket from `ticket-worker`.
   - *Fix:* Propagate `req_id` inside the Redis `ticket:jobs` JSON payload so a single `jq 'select(.req_id == "req-103")'` traces the entire request across services.
3. **Logging full payment bodies or auth tokens to `stdout`.**
   - *Symptom:* Sensitive fields leak into Loki/CloudWatch logs.
   - *Fix:* Allowlist log fields (`req_id`, `path`, `status`, `latency_ms`, `event_id`) and redact `Authorization`, cookies, and emails before serialization.

## Takeaways

- Keep logs structured and include a request ID so events can be grouped across services.
- Use the summaries to identify patterns, then inspect individual records for incident context; avoid logging payment data or credentials.
- This completes Phase 02's progression from process and network diagnosis to repeatable checks and log triage.