# Phase 02 • Page 2.4 — Bash Automation in Strict Mode

> **Goal:** Write safe, idempotent Bash automation for EventFlow health checks and release tasks that fails loudly instead of silently corrupting environments.

This page builds a read-only HTTP health-check script. It probes the `web`, `booking-api`, and `ticket-worker` endpoints; environment variables can override their local default URLs and the request timeout. Run it from a Bash environment with `curl`; the lint step also needs `shellcheck`.

---

## Mental Model / Visual Diagram

```text
#!/usr/bin/env bash ──▶ set -Eeuo pipefail ──▶ trap cleanup EXIT/ERR ──▶ validate inputs ──▶ atomic write
```

| Flag | What It Protects Against |
| --- | --- |
| `-E` | Propagates `ERR` trap into functions and subshells |
| `-e` | Exits immediately when any command returns non-zero |
| `-u` | Treats unset variables as fatal errors (stops `rm -rf "$UNSET/"`) |
| `-o pipefail` | Fails the pipeline if **any** stage fails, not just the last command |

These options make common failures more visible, but they do not replace explicit handling of expected failures. The script below handles missing dependencies and failed health probes so it can report all three service results before returning a failing status.

---

## Hands-On Implementation

### 1. EventFlow Multi-Service Health Check (`eventflow/scripts/check-services.sh`)

The script creates a private temporary directory for response bodies and removes it on exit. It checks for `curl`, probes each endpoint with a timeout, and counts failed probes so one unavailable service does not hide the results for the others.

```bash
mkdir -p eventflow/scripts
cat <<'EOF' > eventflow/scripts/check-services.sh
#!/usr/bin/env bash
set -Eeuo pipefail

readonly TIMEOUT_SEC="${TIMEOUT_SEC:-3}"
tmp_dir=""

cleanup() {
  local exit_code=$?
  if [[ -n "$tmp_dir" && -d "$tmp_dir" ]]; then
    rm -rf "$tmp_dir"
  fi
  return "$exit_code"
}

on_error() {
  local line_no="$1"
  printf 'ERROR: %s failed at line %s\n' "${BASH_SOURCE[0]}" "$line_no" >&2
}

trap cleanup EXIT
trap 'on_error $LINENO' ERR

require_cmd() {
  local cmd="$1"
  if ! command -v "$cmd" >/dev/null 2>&1; then
    printf 'ERROR: missing required command: %s\n' "$cmd" >&2
    exit 127
  fi
}

probe_http() {
  local name="$1"
  local url="$2"
  local body_file="${tmp_dir}/${name}.body"
  local code

  if code="$(curl -sS --max-time "$TIMEOUT_SEC" -o "$body_file" -w '%{http_code}' "$url")"; then
    if [[ "$code" -ge 200 && "$code" -lt 300 ]]; then
      printf 'PASS %-15s %s (HTTP %s)\n' "$name" "$url" "$code"
      return 0
    fi
    printf 'FAIL %-15s %s (HTTP %s)\n' "$name" "$url" "$code" >&2
    return 1
  fi

  printf 'FAIL %-15s %s (unreachable)\n' "$name" "$url" >&2
  return 1
}

main() {
  require_cmd curl
  tmp_dir="$(mktemp -d)"

  local base_web="${WEB_URL:-http://127.0.0.1:3000}"
  local base_api="${API_URL:-http://127.0.0.1:4000}"
  local base_worker="${WORKER_URL:-http://127.0.0.1:5000}"

  local failures=0
  probe_http "web" "${base_web}/healthz" || failures=$((failures + 1))
  probe_http "booking-api" "${base_api}/api/readyz" || failures=$((failures + 1))
  probe_http "ticket-worker" "${base_worker}/healthz" || failures=$((failures + 1))

  if [[ "$failures" -gt 0 ]]; then
    printf 'SUMMARY: %d EventFlow health check(s) failed.\n' "$failures" >&2
    exit 1
  fi

  printf 'SUMMARY: all 3 HTTP services healthy.\n'
}

main "$@"
EOF
chmod +x eventflow/scripts/check-services.sh
```

The `WEB_URL`, `API_URL`, and `WORKER_URL` variables let you point the same checks at another stack; if unset, the script uses localhost. A `PASS` line means the endpoint returned a 2xx HTTP status, while `FAIL` identifies a non-2xx or unreachable endpoint.

### 2. Lint with `shellcheck`

First, `bash -n` checks that the file parses as Bash without executing it. `shellcheck` then reports common shell pitfalls at warning severity.

```bash
bash -n eventflow/scripts/check-services.sh
shellcheck -S warning eventflow/scripts/check-services.sh
```

---

## Verification Checklist

Run the syntax check and linter, then execute the HTTP probes against your local EventFlow stack. The last command makes requests; it is a health check, not a dry run.

```bash
bash -n eventflow/scripts/check-services.sh
shellcheck -S warning eventflow/scripts/check-services.sh
./eventflow/scripts/check-services.sh
```

**Expected output (when all 3 services are running):**

```text
PASS web             http://127.0.0.1:3000/healthz (HTTP 200)
PASS booking-api     http://127.0.0.1:4000/api/readyz (HTTP 200)
PASS ticket-worker   http://127.0.0.1:5000/healthz (HTTP 200)
SUMMARY: all 3 HTTP services healthy.
```

The successful result has one `PASS` line for each endpoint and a summary reporting all three healthy. Any `FAIL` line or nonzero script exit means at least one check did not pass; use the URL and status in the output to choose the next diagnostic.

---

## Production Gotchas

1. **`set -e` does NOT fire inside `if cmd; then`, `cmd || ...`, or `local x=$(cmd)`.**
   - *Symptom:* `local token=$(failing_cmd)` masks the failure and exits `0` because `local` itself succeeded.
   - *Fix:* Always declare `local token` on one line and assign `token="$(failing_cmd)"` on the next line (caught automatically by `shellcheck` rule `SC2155`).
2. **Unquoted variables splitting on spaces or globbing filenames.**
   - *Symptom:* A path containing spaces or `*` deletes the wrong directory or passes corrupted arguments to `kubectl`/`docker`.
   - *Fix:* Double-quote every expansion (`"$var"`, `"${arr[@]}"`) and use `[[ ... ]]` instead of `[ ... ]`.
3. **Hardcoding `/tmp/my-script.tmp` instead of `mktemp`.**
   - *Symptom:* Concurrent CI runners overwrite each other's temp files and break checksums or manifests.
   - *Fix:* Create a private directory with `tmp_dir="$(mktemp -d)"` and remove it in a `trap cleanup EXIT` handler.

## Takeaways

- Strict-mode options help expose failures; explicit checks and cleanup make the script's behavior understandable and safe.
- Treat syntax validation, linting, and live endpoint probes as separate checks because each tests a different property.
- Continue with [Page 2.5](05-diagnostic-log-parser-toolkit.md) to summarize service logs after health checks identify an incident.