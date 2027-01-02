# Phase 02 • Page 2.2 — Sockets, Ports, `ss` & `tcpdump`

> **Goal:** Quickly prove whether an EventFlow connectivity failure is caused by a stopped process, a localhost-only bind address, or a firewall silently dropping packets on the wire.

Start at the transport layer: a listening socket is a process endpoint waiting for connections on an address and port. A successful TCP connection proves that a listener answered, but it does not by itself prove the application endpoint is healthy. The service table below preserves the distinction between public and private exposure.

---

## Mental Model / Visual Diagram

```text
Client ──DNS──▶ TCP SYN ──┬── Port closed / no listener ──▶ RST packet   (Connection refused)
                          ├── Firewall / SG DROP         ──▶ Silence      (Connection timed out)
                          └── Process bound to 0.0.0.0   ──▶ SYN-ACK/ACK  (Established)
```

![Bottom-Up Network Debugging Stack](../../assets/diagrams/phase-02/network-debugging-stack.svg)

| Service | Port | Expected Bind (Local / Container) | Exposure |
| --- | --- | --- | --- |
| `web` | `3000` | `0.0.0.0:3000` | Public (`/`, `/healthz`) |
| `booking-api` | `4000` | `0.0.0.0:4000` | Public (`/api/*`, `/api/healthz`, `/api/readyz`) |
| `ticket-worker` | `5000` | `0.0.0.0:5000` | Private (`/healthz`) |
| `postgres` | `5432` | `0.0.0.0:5432` (private net) | Private only |
| `redis` | `6379` | `0.0.0.0:6379` (private net) | Private only |

The diagram summarizes common TCP outcomes: a reset usually means the destination was reachable but no listener accepted that port; silence suggests packets are being dropped; a completed handshake means TCP setup succeeded. It does not identify the precise firewall or process cause by itself, so use the socket and packet checks together.

---

## Hands-On Implementation

### 1. Audit Every Listening Socket & Owning Process

`ss` reports socket state and, with sufficient privileges, the owning process. First inspect all listeners, then filter for EventFlow's ports; the final command counts TCP states so you can notice unusually large `TIME_WAIT` or `CLOSE_WAIT` populations.

```bash
# List TCP/UDP listeners with numeric ports and owning PIDs
sudo ss -tulpn

# Filter specifically to EventFlow ports
sudo ss -ltnp | awk 'NR==1 || /:(3000|4000|5000|5432|6379)\b/'

# Inspect active TCP state counts (spot TIME_WAIT or CLOSE_WAIT leaks)
ss -tan | awk 'NR>1 {count[$1]++} END {for (s in count) print count[s], s}' | sort -nr
```

### 2. Probe TCP Reachability Across Hosts or Containers

Use a TCP probe when you need to distinguish a reachable port from one that cannot be connected to. The loop reports one result per host/port pair and gives each attempt up to two seconds.

```bash
# Fast TCP port probe with a 2-second timeout (no HTTP payload required)
for target in "127.0.0.1 3000" "127.0.0.1 4000" "127.0.0.1 5000" "127.0.0.1 5432" "127.0.0.1 6379"; do
  host="${target% *}"
  port="${target#* }"
  if nc -zv -w 2 "$host" "$port" 2>&1; then
    printf 'OK   %s:%s\n' "$host" "$port"
  else
    printf 'FAIL %s:%s\n' "$host" "$port"
  fi
done
```

### 3. Capture Live TCP Handshakes with `tcpdump`

When the socket listing or probe does not explain the failure, packet capture shows whether SYN, SYN-ACK, or reset flags cross the observed interface. The first command watches a bounded number of packets; the second writes a bounded capture for later inspection.

```bash
# Watch SYN/ACK/RST flags for booking-api (:4000) without slow DNS lookups
sudo tcpdump -nn -i any 'tcp port 4000' -c 20

# Capture a rotating pcap file for deeper Wireshark analysis during an outage
sudo tcpdump -nn -i any 'tcp port 5432 or tcp port 6379' -w /tmp/eventflow-db.pcap -c 200
```

Interpret the captured flags as evidence about the connection attempt:
- `[S]` followed by `[R.]` → **Connection refused** (host reachable, process down or wrong port).
- `[S]` repeated with zero reply → **Silent drop** (Security Group, iptables, or K8s NetworkPolicy).
- `[S]`, `[S.]`, `[.]` → **TCP handshake succeeded**; escalate to TLS/HTTP (Page 2.3).

---

## Verification Checklist

Check that the expected EventFlow ports have listeners and that a local TCP connection to `booking-api` succeeds:

```bash
sudo ss -ltnp | grep -E ':(3000|4000|5000|5432|6379)\b'
nc -zv -w 2 127.0.0.1 4000
```

**Expected output:**

```text
LISTEN 0      511          0.0.0.0:3000       0.0.0.0:*    users:(("nginx",pid=912,fd=6))
LISTEN 0      511          0.0.0.0:4000       0.0.0.0:*    users:(("node",pid=1044,fd=18))
LISTEN 0      128          0.0.0.0:5000       0.0.0.0:*    users:(("python3",pid=1102,fd=5))
LISTEN 0      244          0.0.0.0:5432       0.0.0.0:*    users:(("postgres",pid=845,fd=6))
LISTEN 0      511          0.0.0.0:6379       0.0.0.0:*    users:(("redis-server",pid=889,fd=6))
Connection to 127.0.0.1 4000 port [tcp/*] succeeded!
```

The `LISTEN` rows identify the address, port, and owning process. A successful `nc` result proves local TCP reachability to port `4000`; it does not check an HTTP route or application readiness. For those checks, use the HTTP and TLS tools on [Page 2.3](03-dns-http-tls-debugging.md).

---

## Production Gotchas

1. **Service bound to `127.0.0.1` instead of `0.0.0.0` inside Docker or K8s.**
   - *Symptom:* `curl localhost:3000` works inside the container, but Docker port publishing and Load Balancers return `Empty reply from server` or `502 Bad Gateway`.
   - *Fix:* Bind servers explicitly to `HOST=0.0.0.0` and confirm with `ss -ltn | grep 3000` (must show `0.0.0.0:3000` or `*:3000`, never `127.0.0.1:3000`).
2. **Rising `CLOSE_WAIT` sockets exhausting file descriptors.**
   - *Symptom:* `booking-api` stops accepting new checkouts with `EMFILE: too many open files`.
   - *Fix:* `CLOSE_WAIT` means the remote peer closed the socket, but **our app** forgot to close its end. Audit `ss -tan state close-wait -p` and ensure HTTP keep-alive / Redis clients close properly on error.
3. **Ephemeral port exhaustion under heavy checkout bursts.**
   - *Symptom:* Outbound calls to `postgres :5432` fail intermittently with `EADDRNOTAVAIL`.
   - *Fix:* Check `ss -tan state time-wait | wc -l` and `sysctl net.ipv4.ip_local_port_range`. Use connection pooling (`pg.Pool`) instead of opening a fresh TCP socket per request.

## Takeaways

- Confirm the process's listening address before blaming a firewall; a localhost-only listener is not reachable through the host's external interface.
- Treat packet flags as clues about where TCP setup stopped, then verify the next layer separately.
- Continue with [Page 2.3](03-dns-http-tls-debugging.md) when TCP succeeds but DNS, TLS, or HTTP behavior is still failing.