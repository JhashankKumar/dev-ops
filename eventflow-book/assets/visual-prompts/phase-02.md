# Phase 02 — Ruled-Notebook Visual Card Prompts

Ready-to-paste prompts for generating optional hand-drawn, top-down ruled-notebook study cards matching the EventFlow Visual Playbook style.

**Shared Style Suffix (append to any prompt below):**
> Top-down flat-lay photo of a clean ruled notebook page on warm cream paper (`#fffdf7`), subtle pale-blue horizontal lines and thin pink left margin line, neat dark-navy (`#1e3a8a`) technical pen handwriting and crisp rounded boxes, minimal pastel highlight accents (sky blue, mint green, soft amber), small pill badge in the top-left reading `PHASE 02 • LINUX & NETWORKING`, zero clutter, crisp legibility, A4 vertical composition.

---

## Card 2.1 — Processes, Signals & systemd
Draw a study diagram with `systemd (PID 1)` on the left supervising `booking-api (:4000)` in the center. Show three outgoing colored arrows labeled `SIGTERM (15) — Graceful drain`, `SIGHUP (1) — Reload config`, and `SIGKILL (9) — Force exit 137`. Add a dashed red return arrow labeled `exit != 0 → Restart=on-failure`. Bottom banner: `Key Takeaway: Always handle SIGTERM so deploys never drop active seat locks.`

## Card 2.2 — Sockets, Ports, `ss` & `tcpdump`
Draw a two-column socket troubleshooting sheet. Left column: `Listening Sockets (ss -tulpn)` showing the 5 EventFlow ports (`:3000`, `:4000`, `:5000`, `:5432`, `:6379`) and calling out the `0.0.0.0` vs `127.0.0.1` trap. Right column: a 3-way TCP handshake (`SYN → SYN-ACK → ACK`) vs two red failure stamps (`RST = Connection Refused`, `Silence = Firewall Timeout`). Bottom banner: `Key Takeaway: Refused means process/bind; timeout means firewall/routing.`

## Card 2.3 — DNS, HTTP Timing & TLS Debugging
Draw a horizontal 4-stage timing bar representing `curl -w` phases for `https://api.eventflow.local/api/readyz`: `DNS Lookup (dig)` → `TCP Connect (nc)` → `TLS Handshake (openssl)` → `TTFB / HTTP Status`. Beneath each segment, write one crisp failure code (`NXDOMAIN`, `ETIMEDOUT`, `CERT_EXPIRED`, `502/503`). Bottom banner: `Key Takeaway: Measure each phase before blaming application latency.`

## Card 2.4 — Bash Automation in Strict Mode
Draw a neat notebook anatomy card of a production Bash script showing a header box (`#!/usr/bin/env bash` + `set -Eeuo pipefail`), a trap box (`trap cleanup ERR EXIT`), a parameter guard (`${VAR:?missing}`), and a temp-file safety pattern (`mktemp`). Add a tiny red warning stamp: `Always pass shellcheck`. Bottom banner: `Key Takeaway: Fail loudly on the first broken command, never silently.`

## Card 2.5 — Diagnostic Log Parser Toolkit
Draw a pipeline sketch showing noisy NGINX/JSON logs from `web (:3000)` and `booking-api (:4000)` entering a funnel of CLI tools (`jq`, `awk`, `sort`, `uniq -c`, `head`) and exiting as a tidy 3-line summary table: `Top 5XX Routes`, `p95 Latency`, and `Errors by Request ID`. Bottom banner: `Key Takeaway: Parse structured JSON logs with jq in seconds during incidents.`