# Phase 02 • Page 2.3 — DNS, HTTP & TLS Debugging

> **Goal:** Pinpoint exactly where an EventFlow HTTPS request stalls or fails across DNS resolution, TCP setup, TLS negotiation, and HTTP response timing.

An HTTPS request depends on several layers working in sequence: the name must resolve, a TCP connection must open, TLS must establish the encrypted connection and verify the server identity, and then HTTP must return a response. Check the earliest failing layer first; later timing or status information cannot explain a connection that never reached it.

---

## Mental Model / Visual Diagram

```text
dig (DNS) ──▶ TCP connect ──▶ openssl s_client (TLS) ──▶ curl -w (HTTP status + TTFB)
  NXDOMAIN      TIMEOUT         CERT_EXPIRED / SAN         502 / 503 / 504 / slow DB
```

| Metric (`curl -w`) | What It Measures | Healthy EventFlow Target |
| --- | --- | --- |
| `time_namelookup` | DNS lookup latency | `< 10 ms` (cached) |
| `time_connect` | TCP 3-way handshake | `< 5 ms` intra-VPC (`us-east-1`) |
| `time_appconnect` | TLS handshake completion | `< 40 ms` |
| `time_starttransfer` | Time to First Byte (TTFB) | `< 120 ms` for `/api/readyz` |
| `time_total` | Full response received | `< 200 ms` |

The table gives the playbook's healthy targets for comparison, not a guarantee that every network path will have the same timings. The flow diagram and measurements help separate name resolution, connection setup, TLS negotiation, and time spent waiting for an HTTP response.

---

## Hands-On Implementation

### 1. Debug DNS Resolution (`dig` + `getent`)

Compare the DNS answer with the host's normal name-service lookup. `dig` can query a DNS server directly, while `getent` uses the configured system name-service path; `/etc/resolv.conf` shows resolver configuration relevant to that host or pod.

```bash
# Compare raw DNS query vs the OS resolver (/etc/hosts + NSS + CoreDNS)
dig +noall +answer api.eventflow.example
dig +short api.eventflow.example @1.1.1.1
getent hosts postgres

# Inspect configured search domains (critical in Kubernetes!)
cat /etc/resolv.conf
```

### 2. Time Every Layer of an HTTP Request with `curl`

The `-w` format reports timings and response metadata after the request. Saving the format makes repeated incident checks consistent; the following request uses it against the local readiness endpoint.

```bash
cat <<'EOF' > /tmp/curl-format.txt
dns_lookup:    %{time_namelookup}s
tcp_connect:   %{time_connect}s
tls_handshake: %{time_appconnect}s
ttfb:          %{time_starttransfer}s
total_time:    %{time_total}s
http_code:     %{http_code}
remote_ip:     %{remote_ip}:%{remote_port}
EOF

curl -sS -o /dev/null -w "@/tmp/curl-format.txt" \
  http://localhost:4000/api/readyz
```

To test the named HTTPS virtual host against a chosen IP before updating public DNS records, use `--resolve`. This routes the request to the supplied address while retaining the requested hostname.

```bash
curl -sS -i --resolve api.eventflow.example:443:127.0.0.1 \
  https://api.eventflow.example/api/healthz
```

### 3. Inspect TLS Certificates, Chains & Expiration (`openssl`)

Use SNI (the requested hostname sent during TLS setup) to ask the server for the certificate intended for `api.eventflow.example`. The first command prints identity and validity details; the second checks whether the certificate remains valid for at least the stated 14-day interval.

```bash
# Verify certificate chain, SNI hostname, SANs, and expiry dates
echo | openssl s_client -connect api.eventflow.example:443 \
  -servername api.eventflow.example 2>/dev/null \
  | openssl x509 -noout -subject -issuer -dates -ext subjectAltName

# Fail CI or monitoring if cert expires in fewer than 14 days (1209600 seconds)
echo | openssl s_client -connect api.eventflow.example:443 \
  -servername api.eventflow.example 2>/dev/null \
  | openssl x509 -noout -checkend 1209600
```

---

## Verification Checklist

Run the timing check against the local readiness endpoint. The `-f` option makes an HTTP error response fail the command; the printed code and timings show what happened to the request.

```bash
curl -sS -f -o /dev/null -w "code=%{http_code} dns=%{time_namelookup}s tcp=%{time_connect}s ttfb=%{time_starttransfer}s total=%{time_total}s\n" \
  http://127.0.0.1:4000/api/readyz
```

**Expected output:**

```text
code=200 dns=0.000120s tcp=0.000380s ttfb=0.004210s total=0.004350s
```

*(For HTTPS endpoints, `openssl x509 -noout -checkend 1209600` prints `Certificate will not expire` and exits `0`.)*

For this HTTP check, success is an HTTP `200` and a zero exit status; the example timings are illustrative values, not exact thresholds for every machine. Use the timing table above to compare observed latency with the stated targets.

---

## Production Gotchas

1. **Missing intermediate certificate breaks Node.js/Python clients even when browsers work.**
   - *Symptom:* Chrome loads `web` fine (caches intermediates), but `ticket-worker` or `curl` fails with `unable to verify the first certificate`.
   - *Fix:* Always serve the **fullchain** certificate bundle (leaf + intermediate, never root) and verify with `openssl s_client -showcerts`.
2. **Stale negative DNS caching (`NXDOMAIN`) after deploying a new service.**
   - *Symptom:* Service exists in Route 53 or CoreDNS, yet one `booking-api` pod fails with `ENOTFOUND`.
   - *Fix:* Query directly with `dig +trace` and check `SOA` minimum TTL. In Node.js/JVM services, ensure DNS TTL caching is bounded and test inside the pod with `getent hosts <svc>`.
3. **`502` vs `504` confusion behind NGINX (`web`) or ALB.**
   - *Symptom:* Users see intermittent HTTP 5xx errors during ticket drops.
   - *Fix:* `502 Bad Gateway` means upstream (`booking-api :4000`) closed/reset or refused the socket. `504 Gateway Timeout` means upstream accepted the request but exceeded proxy read timeout (check slow Postgres locks).

## Takeaways

- Diagnose in order: name resolution, TCP connection, TLS certificate and identity, then HTTP status and response time.
- Compare the output with the layer-specific target; a successful TCP connection does not establish that TLS or the HTTP endpoint is healthy.
- Continue with [Page 2.4](04-bash-automation-strict-mode.md) to automate repeatable service checks.