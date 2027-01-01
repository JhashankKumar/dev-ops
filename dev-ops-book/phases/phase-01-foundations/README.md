# Phase 01: TicketFlow Foundations and Architecture

## Outcome

Establish the system boundary, deployment shape, service ownership, and architectural
constraints that every later phase must preserve. This phase produces a reviewable
architecture contract, not a running cloud environment.

## Prerequisites

- Git
- Python 3.10 or later (standard library only)

No AWS account or cloud resources are required in this phase.

## System overview

```mermaid
flowchart LR
    Client[Browser or API client] --> DNS[Route 53]
    DNS --> ALB[Application Load Balancer]
    ALB --> FE[frontend]
    FE --> GW[gateway]
    GW --> US[user]
    GW --> EV[event]
    GW --> BK[booking]
    GW --> PY[payment]
    GW --> NT[notification]
    US --> RDS[(RDS PostgreSQL)]
    EV --> RDS
    BK --> RDS
    PY --> RDS
    NT --> RDS
    GW --> Redis[(Redis cache)]
    BK --> RabbitMQ[(RabbitMQ)]
    RabbitMQ --> NT
    subgraph EKS[Amazon EKS]
        FE
        GW
        US
        EV
        BK
        PY
        NT
    end
```

The browser reaches `frontend` through Route 53 and the ALB. `frontend` calls
`gateway`; the gateway authenticates and routes synchronous requests to domain
services. `booking` publishes asynchronous work to RabbitMQ, and `notification`
consumes it. Services use RDS PostgreSQL for durable domain data; Redis is an
evictable cache, never the source of truth. All seven services run as separate
workloads in EKS.

## Service and port contract

The canonical service names, internal HTTP ports, responsibilities, and data ownership
are recorded in [`architecture/service-catalog.json`](architecture/service-catalog.json).
Keep these names stable in Compose, Kubernetes, Helm, Terraform outputs, and CI/CD.
Ports are container/listener ports, not public internet exposure. Only the ALB-facing
entry point is externally reachable; internal service endpoints remain private.

Each domain service owns its schema and migrations. The initial system uses one
PostgreSQL cluster with separately permissioned schemas/roles; services must not read
or write another service's tables. This reduces initial operational overhead without
making shared tables an API. A future split into separate database instances is an
explicit migration, not an assumption hidden in application code.

## Key design decisions

1. **Domain services behind a gateway.** The gateway is the client-facing API
   boundary; domain services own business behavior. Do not let the gateway become the
   owner of domain data or business workflows.
2. **Asynchronous notifications.** Booking completion emits a versioned event;
   notification delivery is retriable and idempotent. A transactional outbox and
   dead-letter handling are required before production traffic (implemented in later
   phases).
3. **RDS is durable; Redis is disposable.** Cache loss must not lose bookings,
   payments, or user data. Cache keys need bounded lifetimes and explicit invalidation.
4. **EKS is the target runtime, not a prerequisite for local work.** Development and
   validation should remain possible locally; cloud infrastructure is provisioned in
   later phases.
5. **Payment is a trust boundary.** Store provider references and transaction status,
   not raw card data. Payment-provider credentials must come from a secret manager and
   never from source control or container images.

## Cross-phase invariants

- Use the exact service names in the catalog and keep inter-service endpoints
  configurable.
- Use TLS at public boundaries and authenticated, least-privilege service access
  internally.
- Make write operations idempotent where retries can occur; propagate correlation IDs.
- Define readiness and liveness independently. A dependency outage must not cause
  restart loops for otherwise healthy processes.
- Make database migrations backward-compatible with the previous deployed version.
- Record resource requests/limits, health checks, and shutdown behavior for each
  deployable workload before production rollout.
- Keep secrets, Terraform state, and customer data out of Git and build artifacts.

## Verification

Run from the repository root:

```sh
python3 -m json.tool dev-ops-book/phases/phase-01-foundations/architecture/service-catalog.json
python3 -c 'import json; p="dev-ops-book/phases/phase-01-foundations/architecture/service-catalog.json"; d=json.load(open(p)); expected={"frontend":3000,"gateway":8080,"user":8081,"event":8082,"booking":8083,"payment":8084,"notification":8085}; actual={s["name"]:s["port"] for s in d["services"]}; assert actual == expected, actual; print("PASS: seven canonical services and ports")'
```

Expected: the first command prints valid, formatted JSON and exits `0`; the second
prints `PASS: seven canonical services and ports`.

## Completion checklist

- [x] Architecture flow and service boundary documented.
- [x] Machine-readable service names and ports defined.
- [x] Database, cache, messaging, and payment trust boundaries recorded.
- [x] Later-phase invariants and verification commands included.

## Cleanup

This phase creates no cloud resources or local state to clean up.
