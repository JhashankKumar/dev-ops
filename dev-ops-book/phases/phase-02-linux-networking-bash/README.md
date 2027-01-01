# Phase 02: Linux, Networking, and Bash Automation

## Outcome

Build a repeatable local workflow for inspecting a Linux host, validating the Phase 1
TicketFlow contract, and checking a single TCP listener on loopback. The exercises
are read-only except for the explicitly local HTTP-server lab.

## Prerequisites

- Linux, Bash 4+, Python 3.10+ (standard library only), and Git
- `hostname`, `uname`, `df`, and `free` (`procps` package on Debian/Ubuntu)

Start from this directory:

```sh
cd dev-ops-book/phases/phase-02-linux-networking-bash
```

## Linux essentials

Use the process and filesystem views before changing a host:

```sh
uname -a
df -hP /
free -h
ps -eo pid,ppid,stat,comm --sort=pid | head
ss -lnt
ip address
ip route
getent hosts localhost
```

`ss` shows listening sockets; `ip address` and `ip route` show local interfaces and
routes. `getent` asks the configured name-service stack, so its result reflects the
host's resolver configuration rather than a hard-coded DNS server.

## Host facts script

Run the read-only summary:

```sh
bash scripts/host_facts.sh
```

It reports the operating system/kernel, hostname, root filesystem capacity, and
memory. It does not need root privileges and fails clearly if a required tool is
missing.

## Validate the TicketFlow service contract

```sh
python3 scripts/validate_service_catalog.py \
  --catalog ../phase-01-foundations/architecture/service-catalog.json
```

Expected output:

```text
PASS: TicketFlow catalog has 7 services with unique valid ports
```

The validator rejects a malformed catalog, a missing/extra service, invalid or
duplicate ports, mismatched data ownership, and an incompatible platform contract.

## Check one local TCP port

The checker is deliberately restricted to `127.0.0.1`; it is not a network scanner.
To observe an open listener, start a temporary server in terminal 1:

```sh
python3 -m http.server 8080 --bind 127.0.0.1
```

In terminal 2:

```sh
python3 scripts/check_loopback_port.py 8080
```

Expected output:

```text
PASS: 127.0.0.1:8080 accepts TCP connections
```

Stop the temporary server with `Ctrl-C`. If no server listens on the selected port,
the checker reports a failure and exits nonzero. It cannot be pointed at a remote
host.

## Verification

Run from this directory:

```sh
python3 -m unittest discover -s tests -v
python3 scripts/validate_service_catalog.py \
  --catalog ../phase-01-foundations/architecture/service-catalog.json
bash scripts/host_facts.sh
```

Expected: all unit tests pass, catalog validation prints the `PASS` line above, and
the host script prints four labeled host facts. The host script's values vary by
machine.

## Operational notes

- Prefer explicit paths and quoted variables in shell scripts; use `set -Eeuo pipefail`
  so errors do not silently become success.
- Treat command exit status as part of the interface. A failed check must remain
  distinguishable from a successful one.
- Avoid running arbitrary scripts with `sudo`. These exercises need no elevated
  privileges.
- Do not use the loopback checker to probe systems you do not own; it intentionally
  accepts only a port number and always targets this machine.

## Cleanup

Stop the temporary HTTP server if you started it. No persistent files or cloud
resources are created by the labs.
