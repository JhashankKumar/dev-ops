# TicketFlow Architecture Contract

This folder is the Phase 1 source of truth for service identity and responsibility.
The [service catalog](service-catalog.json) is machine-readable; architecture
decisions and operational constraints are described in the parent
[phase guide](../README.md).

## Request and event flows

- Ingress: client → Route 53 → ALB → `frontend` → `gateway`.
- Synchronous domain calls: `gateway` → `user`, `event`, `booking`, and `payment`.
- Asynchronous notification: `booking` → RabbitMQ → `notification`.
- Durable data: domain services → their own PostgreSQL schema in RDS.
- Cache: `gateway` → Redis; cache content can be reconstructed from authoritative
  data.

## Deployment boundaries

- Public: Route 53 record and ALB listeners.
- Private application tier: EKS workloads and cluster-internal service endpoints.
- Private data tier: RDS, Redis, and RabbitMQ; accept traffic only from explicitly
  authorized application identities/security groups.
- Management access uses short-lived identity-based credentials, not static keys.

## Contract changes

Changing a service name, port, owner, or data responsibility requires updating this
catalog and the affected phase examples in the same change. A service may consume
another service's API or event contract; it must not couple to another service's
database tables.
