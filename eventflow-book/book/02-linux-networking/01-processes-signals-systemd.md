# Phase 02 • Page 2.1 — Processes, Signals & systemd

> **Goal:** Understand how Linux PID 1 supervises EventFlow services, restarts crashes automatically, and delivers signals for zero-downtime shutdowns and config reloads.

On a Linux host, `systemd` is the service manager that starts and watches long-running processes. A process ID (PID) identifies a running process; PID 1 is the system's first process and commonly runs `systemd`. A signal is a notification sent to a process to request an action, such as stopping. This page applies to EventFlow services running directly on a Linux VM or EC2 host; container and Kubernetes deployments use related process lifecycle concepts.

---

## Mental Model / Visual Diagram

```text
systemd (PID 1) ──fork/exec──▶ booking-api (:4000) ──SIGTERM (15)──▶ Drain checkouts ──▶ exit 0
       ▲                              │                                                      
       └── Restart=on-failure ────────┴── crash (exit != 0) or SIGKILL (9, exit 137)
```

![systemd Supervision and Graceful Signal Flow](../../assets/diagrams/phase-02/linux-process-signals-systemd.svg)

| Signal | Number | Catchable? | EventFlow Behavior |
| --- | --- | --- | --- |
| `SIGHUP` | `1` | Yes | NGINX (`web :3000`) reloads config without dropping connections |
| `SIGINT` | `2` | Yes | Sent by `Ctrl+C` in local terminal dev sessions |
| `SIGTERM` | `15` | Yes | Standard stop signal from `systemd`, Docker, and Kubernetes |
| `SIGKILL` | `9` | **No** | Kernel terminates immediately (`exit 137`); seat locks stay until Redis TTL |

`SIGTERM` gives an application a chance to finish work before it exits; `SIGKILL` does not. That distinction matters during checkout: graceful shutdown can let in-flight requests drain, while Redis seat locks still have their configured TTL if a process is killed abruptly.

---

## Hands-On Implementation

### 1. Create a Hardened `systemd` Unit for `booking-api`

The unit file is `systemd`'s description of how to start and supervise a service. This example is for a Linux VM or EC2 host running EventFlow outside containers; it also illustrates lifecycle controls that orchestration systems provide in a different way. The sections below separate startup context, process behavior, and baseline hardening.

```bash
sudo tee /etc/systemd/system/eventflow-api.service >/dev/null <<'EOF'
[Unit]
Description=EventFlow Booking API Service
Documentation=https://github.com/example/eventflow
After=network-online.target postgresql.service redis-server.service
Wants=network-online.target

[Service]
Type=simple
User=eventflow
Group=eventflow
WorkingDirectory=/opt/eventflow/apps/booking-api
EnvironmentFile=/etc/eventflow/booking-api.env
ExecStart=/usr/bin/node /opt/eventflow/apps/booking-api/dist/server.js
ExecReload=/bin/kill -HUP $MAINPID

# Graceful shutdown window (matches K8s terminationGracePeriodSeconds)
KillSignal=SIGTERM
TimeoutStopSec=25

# Automatic recovery without crash-loop thrashing
Restart=on-failure
RestartSec=3
StartLimitIntervalSec=60
StartLimitBurst=5

# Baseline hardening
NoNewPrivileges=true
PrivateTmp=true
ProtectSystem=strict
ProtectHome=true
ReadWritePaths=/var/log/eventflow

[Install]
WantedBy=multi-user.target
EOF
```

The unit orders startup after network and data services, runs Node directly as the `eventflow` user, and defines the environment and working directory. Its restart limits constrain repeated failures, while the hardening directives restrict the process's privileges and writable paths.

### 2. Graceful `SIGTERM` Handler Pattern for `booking-api` (Node.js 20)

The service manager can request shutdown, but the application must cooperate. This handler makes shutdown idempotent, starts a force-exit timer, closes the HTTP server, and then closes its database and Redis clients before reporting completion.

```javascript
// apps/booking-api/src/shutdown.js
export function registerGracefulShutdown(server, { pgPool, redisClient }) {
  let shuttingDown = false;

  const shutdown = async (signal) => {
    if (shuttingDown) return;
    shuttingDown = true;
    console.log(JSON.stringify({ level: 'info', msg: 'shutdown_start', signal }));

    const forceTimer = setTimeout(() => {
      console.error(JSON.stringify({ level: 'error', msg: 'shutdown_timeout' }));
      process.exit(1);
    }, 20_000);
    forceTimer.unref();

    server.close(async () => {
      try {
        await pgPool.end();
        await redisClient.quit();
        console.log(JSON.stringify({ level: 'info', msg: 'shutdown_complete' }));
        process.exit(0);
      } catch (err) {
        console.error(JSON.stringify({ level: 'error', msg: 'shutdown_error', err: err.message }));
        process.exit(1);
      }
    });
  };

  process.on('SIGTERM', () => shutdown('SIGTERM'));
  process.on('SIGINT', () => shutdown('SIGINT'));
}
```

The success log means the server callback ran and both client shutdown calls completed. If the timer fires or either client close fails, the handler reports an error and exits nonzero instead.

### 3. Manage & Inspect Live Units

After changing or installing a unit, tell `systemd` to reread unit files before enabling and starting this service. The remaining commands show its current state and recent service logs.

```bash
sudo systemctl daemon-reload
sudo systemctl enable --now eventflow-api.service
sudo systemctl status eventflow-api.service --no-pager
sudo journalctl -u eventflow-api.service -n 50 --no-pager
```

---

## Verification Checklist

Run these checks on the Linux host where the unit is installed. `systemd-analyze verify` checks the unit definition; `ps` shows the process and its parent; the final command checks that the main PID reported by `systemd` is still alive.

```bash
systemd-analyze verify /etc/systemd/system/eventflow-api.service
ps -eo pid,ppid,user,stat,pcpu,pmem,cmd | grep -E 'PID|booking-api'
kill -0 "$(systemctl show -p MainPID --value eventflow-api.service)" && echo "PID alive"
```

**Expected output:**

```text
  PID  PPID USER     STAT %CPU %MEM CMD
 1842     1 eventfl+ Ss    0.4  1.8 /usr/bin/node /opt/eventflow/apps/booking-api/dist/server.js
PID alive
```

*(No warnings from `systemd-analyze verify` indicates valid directives and paths.)*

Treat the example output as a shape to compare with your host, not as fixed PID values. A live PID and the expected Node command indicate that the service process is running; `systemctl status` and the journal provide the service-level context if it is not.

---

## Production Gotchas

1. **Running `node` via a shell wrapper (`sh -c "node server.js"`).**
   - *Symptom:* `SIGTERM` hits `/bin/sh`, which does **not** forward signals to Node; `systemd` or Kubernetes waits 25–30 seconds and sends `SIGKILL` (`exit 137`).
   - *Fix:* Use direct `ExecStart=/usr/bin/node ...` (or JSON exec form `CMD ["node", "server.js"]` in Docker).
2. **Zombie (`Z`) or uninterruptible (`D`) processes piling up.**
   - *Symptom:* `ps` shows `<defunct>` children or processes stuck in `D` state; host hits `pids.max` or hangs during disk/NFS stalls.
   - *Fix:* Run `ps -eo pid,ppid,stat,cmd | awk '$3 ~ /^[ZD]/'` to find the parent PID (`PPID`) not reaping children, or inspect `dmesg -T | tail -n 30` for storage I/O errors.
3. **Rapid crash loops flooding logs and burning CPU.**
   - *Symptom:* `booking-api` exits immediately on missing `DATABASE_URL`; `Restart=always` restarts it hundreds of times per minute.
   - *Fix:* Pair `Restart=on-failure` with `RestartSec=3`, `StartLimitIntervalSec=60`, and `StartLimitBurst=5`. Inspect `journalctl -u eventflow-api -p err -n 20`.

## Takeaways

- Use a direct process launch and an application-level shutdown handler so stop signals can reach the service and in-flight work can finish.
- Check the unit definition, live PID, service status, and journal together; each answers a different part of the lifecycle question.
- Continue with [Page 2.2](02-sockets-ports-ss-tcpdump.md) to inspect listeners and network reachability.