# Phase 04 • Page 4.1 — Container Internals & Image Layers

> **Goal:** Build a clear mental model of how Linux namespaces, cgroups, and copy-on-write OCI layers work under `docker run`, so container bugs are easier to diagnose.

An image is a reusable, read-only template; a running container adds a thin writable layer on top. Linux namespaces give the process a view of resources such as processes and networking, while cgroups apply resource limits. These pieces isolate an application without giving it a separate kernel, as a virtual machine would.

---

## Mental Model / Visual Diagram

```text
┌─────────────────────────────────────────────┐
│ Thin Writable Container Layer (ephemeral)   │  ◀── destroyed on container rm
├─────────────────────────────────────────────┤
│ Layer 4: COPY src/        (changes often)   │  ◀── bottom-to-top cache invalidation
│ Layer 3: npm ci --omit=dev (rarely changes) │
│ Layer 2: package.json + lockfile            │
│ Layer 1: node:20.18-alpine (shared base)    │
└─────────────────────────────────────────────┘
   Linux Kernel: Namespaces (PID/NET/MNT) + Cgroups v2 (CPU/RAM limits)
```

| Primitive | What It Isolates / Enforces | EventFlow Impact |
| --- | --- | --- |
| `pid` namespace | Process IDs (app sees itself as PID 1) | `node`/`python` must handle `SIGTERM` directly |
| `net` namespace | Virtual NIC, IP, ports, routing table | `localhost` inside container != host laptop |
| `mnt` namespace | Root filesystem via OverlayFS | Writes vanish on restart unless on a volume |
| `cgroups v2` | Hard CPU/memory ceilings | Exceeding memory limit triggers `OOMKilled` (`137`) |

The diagram shows why image layers can be reused between builds, but changes to an earlier layer invalidate later cached layers. It also distinguishes durable image content from the container's temporary writable layer.

---

## Hands-On Implementation

### 1. Inspect image layers and build-cache order

First download the EventFlow base images, then inspect the Node image's recorded build steps. `docker history` makes the image's layer sequence visible; it does not show the writable layer of a running container.

```bash
# Compare layer sizes of the official EventFlow base images
docker pull postgres:16.4-alpine
docker pull redis:7.4-alpine
docker pull node:20.18-alpine

docker history --no-trunc=false node:20.18-alpine
```

The pulls should complete before `docker history` runs. Its output shows recorded build steps and layer sizes; shared base layers can be reused, while a changed earlier input can invalidate later cached steps.

### 2. Prove writable-layer ephemerality and process isolation

The first command starts a disposable container and lists its processes to show the container's process view. The next commands write and read a file, remove that container, then check from a new container whether the file remains. Because the file was written only to the old container's writable layer, it should not.

```bash
# Start a throwaway container and confirm it sees itself as PID 1
docker run --rm node:20.18-alpine sh -c 'ps -eo pid,user,args'

# Write a file inside a container, remove it, and prove it does not persist
docker run --name ef-ephemeral node:20.18-alpine sh -c 'echo hello > /tmp/test.txt && cat /tmp/test.txt'
docker rm ef-ephemeral
docker run --rm node:20.18-alpine sh -c 'ls -l /tmp/test.txt || echo "Gone: container layer is ephemeral"'
```

For the final command, success is the message `Gone: container layer is ephemeral`. The initial process listing should show the container's own process as PID 1.

### 3. Inspect the cgroup memory limit

This command applies a 128 MiB limit and reads the kernel's cgroup file from inside the container. The first path is used by cgroups v2; the fallback covers the older cgroup path. A numeric limit confirms that the container can see the configured ceiling.

```bash
docker run --rm --memory=128m node:20.18-alpine \
  sh -c 'cat /sys/fs/cgroup/memory.max 2>/dev/null || cat /sys/fs/cgroup/memory/memory.limit_in_bytes'
```

---

## Verification Checklist

Use these two read-only commands to check the client/server versions and the daemon's cgroup and storage setup. The formatted output should contain the fields shown below; Docker versions may differ as noted.

```bash
docker version --format 'Client={{.Client.Version}} Server={{.Server.Version}}'
docker info --format 'CgroupDriver={{.CgroupDriver}} CgroupVersion={{.CgroupVersion}} Storage={{.Driver}}'
```

**Expected output:**

```text
Client=27.3.1 Server=27.3.1
CgroupDriver=systemd CgroupVersion=2 Storage=overlay2
```

*(Exact Docker version numbers may vary slightly on your machine.)*

---

## Production Gotchas

When a symptom points to one of these issues, use the corresponding fix rather than changing unrelated container settings:

1. **Copying `src/` before `package.json` destroys Docker layer caching.**
   - *Symptom:* Every 1-line edit to `booking-api` triggers a full 45-second `npm ci` rebuild in CI.
   - *Fix:* Always copy `package*.json` and run `npm ci` **before** `COPY src/ ./src/`.
2. **Storing uploaded QR PNGs or Postgres files inside the container layer.**
   - *Symptom:* Deploying a new image silently wipes all data because OverlayFS writable layers disappear on container replacement.
   - *Fix:* Use named volumes locally (`ef_pgdata`) and managed storage (RDS / S3) in AWS `us-east-1`.
3. **Treating containers like mini-VMs with `sshd` or `cron` inside.**
   - *Symptom:* Multi-process images break healthchecks, hide crash logs, and confuse PID 1 signal forwarding.
   - *Fix:* Run **one primary process per container**; use Kubernetes Jobs/CronJobs for scheduled tasks.

## Takeaways

- Namespaces isolate what a process can see; cgroups constrain the CPU and memory it can use.
- Image layers are reusable, but a container's writable layer is temporary. Put data that must survive container replacement in a volume or managed storage.
- Keep dependency installation in an earlier Dockerfile layer than frequently changing application source to retain build-cache reuse.