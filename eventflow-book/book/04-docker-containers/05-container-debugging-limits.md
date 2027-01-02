# Phase 04 • Page 4.5 — Container Debugging & Resource Limits

> **Goal:** Diagnose unhealthy, crashing, or OOM-killed EventFlow containers in seconds using `docker logs`, `stats`, `exec`, `inspect`, and exit-code triage.

Start with the container's observable state, then use logs and inspection to narrow the cause. Exit codes are clues, not complete diagnoses: for example, `137` means the process received `SIGKILL`, so check `OOMKilled` to distinguish a memory-limit kill from another forced stop.

---

## Mental Model / Visual Diagram

```text
Unhealthy container ──▶ docker ps (exit code) ──▶ logs --tail ──▶ inspect (OOMKilled/Health) ──▶ exec / stats
```

| Exit Code | Meaning | Most Common EventFlow Cause |
| --- | --- | --- |
| `0` | Clean exit | `SIGTERM` handled or one-shot script completed |
| `1` | Application error | Missing `DATABASE_URL`, syntax error, failed migration |
| `126` / `127` | Exec permission / not found | Missing binary, bad `ENTRYPOINT`, or CRLF line endings |
| `137` | `128 + 9` (`SIGKILL`) | **OOMKilled** (exceeded `mem_limit`) or forced stop timeout |
| `143` | `128 + 15` (`SIGTERM`) | Normal stop when container exits on `SIGTERM` |

The table maps common process exit statuses to likely causes. Use it to decide what to inspect next; the status alone does not prove why a container stopped.

---

## Hands-On Implementation

### 1. Live Resource & Log Triage Commands

Run these from the EventFlow checkout. First get a one-time snapshot of resource use across the services; then stream recent timestamped API and worker logs; finally inspect a container's state, exit code, OOM flag, and recent healthcheck results. Each view answers a different question: resource pressure, application output, or Docker's recorded state.

Because the log command follows output with `-f`, press Ctrl+C when you have enough context to return to the shell; this stops log-following, not the services.

```bash
cd eventflow

# Live CPU, memory %, network I/O, and PID count for all 5 services
docker stats --no-stream --format 'table {{.Name}}\t{{.CPUPerc}}\t{{.MemUsage}}\t{{.MemPerc}}\t{{.PIDs}}'

# Stream recent JSON logs with timestamps
docker compose logs -f --tail=100 --timestamps booking-api ticket-worker

# Inspect container state, exit code, OOMKilled flag, and last 3 healthcheck results
docker inspect eventflow-booking-api-1 \
  --format 'Status={{.State.Status}} Exit={{.State.ExitCode}} OOM={{.State.OOMKilled}} Health={{json .State.Health.Log}}'
```

Compare resource use with the service's configured limits, then correlate timestamps in the logs with the healthcheck and state details. If the container is still running, continue with the targeted checks below.

### 2. Debug Inside a Running Container (or Network Namespace)

Use `exec` when the image includes a shell; it lets you inspect the running container without rebuilding it. The environment filter prints only the listed non-secret contract variables. Distroless images have no shell, so the `netshoot` sidecar shares the target's network namespace and can inspect its listening sockets and readiness endpoint.

```bash
# Open a shell inside booking-api (if Alpine/Slim)
docker compose exec booking-api sh

# Check env contract without leaking secrets into shell history
docker compose exec booking-api sh -c 'env | sort | grep -E "^(APP_ENV|AWS_REGION|PORT_|TICKET_QUEUE_KEY)"'

# Debug a distroless container (no shell inside!) using a sidecar network namespace
docker run --rm -it --network "container:eventflow-booking-api-1" \
  nicolaka/netshoot sh -c 'ss -ltnp && curl -fsS http://127.0.0.1:4000/api/readyz'
```

### 3. Intentionally Reproduce OOM Exit Code `137`

This isolated demo applies a 32 MiB memory and swap limit to a short-lived Node container, then allocates memory until the limit is exceeded. The `|| true` allows the shell to continue after the expected nonzero container exit. Keep the container until its state has been inspected, then remove it.

```bash
# Cap Node at 32 MiB and allocate ~80 MiB to observe kernel OOM kill safely
docker run --name ef-oom-demo --memory=32m --memory-swap=32m node:20.18-alpine \
  node -e "const a = []; while (true) a.push(Buffer.alloc(1024 * 1024));" || true

docker inspect ef-oom-demo --format 'ExitCode={{.State.ExitCode}} OOMKilled={{.State.OOMKilled}}'
docker rm ef-oom-demo
```

---

## Verification Checklist

The demo block above already inspects the exit and OOM state before removing the container. This checklist repeats that inspection, so run it before the cleanup in that block (or recreate the demo) if you need to run it separately. The Compose listing should show all five services healthy before moving to Phase 05. Run the Compose command from the repository root because its file path begins with `eventflow/`.

```bash
docker inspect ef-oom-demo --format 'ExitCode={{.State.ExitCode}} OOMKilled={{.State.OOMKilled}}'
docker compose -f eventflow/docker-compose.yml ps
```

**Expected output (before removing `ef-oom-demo`):**

```text
ExitCode=137 OOMKilled=true
```

And all 5 Compose services show `(healthy)` before proceeding to Phase 05!

---

## Production Gotchas

Use Docker's recorded state before attributing a restart to an application bug:

1. **Guessing "the server crashed randomly" without checking `OOMKilled`.**
   - *Symptom:* `ticket-worker` restarts during large event ticket drops with zero Python traceback in logs.
   - *Fix:* Run `docker inspect <ctr> --format '{{.State.ExitCode}} {{.State.OOMKilled}}'`. Exit `137` + `OOMKilled=true` confirms the kernel killed it for exceeding `mem_limit`.
2. **Omitting memory/CPU limits in Compose or Kubernetes.**
   - *Symptom:* A single runaway QR job consumes all host RAM and triggers OOM kills across `postgres`.
   - *Fix:* Always declare `mem_limit` and `cpus` in Compose (already set in `docker-compose.yml`) and matching `resources.requests/limits` in Kubernetes (Phase 06).
3. **Forgetting to prune dangling build caches on developer laptops / CI runners.**
   - *Symptom:* Builds suddenly fail with `no space left on device`.
   - *Fix:* Audit with `docker system df` and reclaim safely with `docker builder prune --filter until=168h`.

## Takeaways

- Combine exit status, `OOMKilled`, healthcheck history, resource use, and logs; no single signal explains every failure.
- Use a shell only when the image provides one. For distroless containers, debug from a separate tool image attached to the target's network namespace.
- Set resource limits and prune build cache only after checking its age and impact; the documented prune command limits removal to cache older than 168 hours.