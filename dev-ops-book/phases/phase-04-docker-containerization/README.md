# Phase 04: Docker and Multi-Stage Containerization

## Outcome

Build one minimal TicketFlow HTTP service image and run the canonical seven service
names alongside local PostgreSQL, Redis, and RabbitMQ. The API scaffold demonstrates
process, image, and network boundaries; it is not a substitute for domain business
logic or production data services.

## Prerequisites

- Docker Engine 24+ with the Compose plugin
- OpenSSL for generating local-only credentials
- The Phase 1 service catalog

All host-published ports bind to `127.0.0.1`. The Compose stack is for development,
not a production deployment.

## Build and run

From this directory:

```sh
cd dev-ops-book/phases/phase-04-docker-containerization
umask 077
mkdir -p .secrets
openssl rand -hex 32 > .secrets/postgres_password
printf 'RABBITMQ_PASSWORD=%s\n' "$(openssl rand -hex 32)" > .env
docker compose config --quiet
docker compose up --build -d
```

`.env` and `.secrets/` are ignored by the included `.gitignore`. Generate fresh
credentials for each local checkout; never reuse these values in a shared or
production environment. RabbitMQ's local Compose password is injected as an
environment variable and is therefore visible to a local Docker administrator.

The application returns its service name from `/` and provides `/health/live` and
`/health/ready`. Only `frontend` and `gateway` publish HTTP ports on the host. A
local smoke check:

```sh
curl --fail http://127.0.0.1:3000/
curl --fail http://127.0.0.1:8080/health/ready
docker compose ps
```

Expected: `frontend` returns JSON with `"service":"frontend"`, the gateway readiness
endpoint returns HTTP 200, and all services plus the three data services report
`Up`/`healthy` in `docker compose ps`.

## Image design

- The build stage compiles the service source to bytecode; the final stage receives
  only that artifact.
- The runtime uses a fixed Python patch image, an unprivileged numeric UID, and no
  shell entrypoint.
- The app has a bounded request backlog and socket read/write timeout, closes
  connections after each response, and handles SIGTERM/SIGINT with graceful shutdown.
- The app returns JSON and provides independent liveness/readiness routes; readiness
  does not claim dependency checks until those dependencies are integrated.
- Responses set `nosniff`, a same-origin content policy, and a restrictive referrer
  policy; HSTS is sent when the trusted ALB reports HTTPS via `X-Forwarded-Proto`.
- Compose drops Linux capabilities, enables `no-new-privileges`, uses a read-only
  root filesystem, and sets memory/CPU limits on the app containers.
- Images and database state use named volumes; do not remove volumes unless you
  intend to delete local data.

## Verification

Run from this directory:

```sh
python3 -m unittest discover -s tests -v
python3 -m compileall -q app tests
docker compose config --quiet
docker compose up --build -d
curl --fail http://127.0.0.1:3000/health/ready
curl --fail http://127.0.0.1:8080/health/ready
docker compose ps
```

Expected: all unit tests pass; Compose accepts the configuration; both readiness
checks return HTTP 200; and all ten containers are running, with health checks passing.
The first build requires registry access and can take several minutes.

## Stop and clean up

Stop containers without deleting local database data:

```sh
docker compose down
```

To delete this disposable local environment, including PostgreSQL data and generated
credentials, first verify the current directory and then run:

```sh
pwd
docker compose down --volumes
rm -f .env .secrets/postgres_password
rmdir .secrets
```

Do not run the volume-removal command against a shared or valuable Compose project.
