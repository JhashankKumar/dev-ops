# Phase 04 • Page 4.4 — Image Optimization & Security Hardening

> **Goal:** Shrink EventFlow build contexts and images with `.dockerignore`, pinned bases, minimal distroless/alpine variants, and automated Trivy CVE checks.

The build context is the set of files Docker can see while building an image. Keeping it small avoids sending irrelevant files and helps prevent secrets or local artifacts from entering an image. Pinning base versions makes rebuilds more predictable; reducing runtime contents and privileges limits unnecessary software and access.

---

## Mental Model / Visual Diagram

```text
Build Context (.dockerignore) ──▶ Pinned Base Image ──▶ Multi-Stage Copy ──▶ Trivy Scan (HIGH/CRIT = 0)
```

| Hardening Control | Why It Matters |
| --- | --- |
| `.dockerignore` | Stops `.git/`, `node_modules/`, and `.env*` from leaking into build layers |
| Pinned versions / SHA digests | Prevents silent upstream breakages across dev, CI, and prod |
| Alpine / Slim / Distroless | Cuts unused packages (fewer CVEs, faster EKS pod pulls) |
| Non-root + `cap_drop: [ALL]` | Limits blast radius if a dependency RCE hits `booking-api` |
| Trivy gate | Fails CI before vulnerable images reach Amazon ECR |

The flow narrows what enters the build, starts from a known base, copies the runtime artifacts from a multi-stage build, and scans the resulting images. The controls work together: a scan is useful, but it does not replace excluding secrets or choosing a runtime intentionally.

---

## Hands-On Implementation

### 1. Create Strict `.dockerignore` Files

The root ignore file excludes version-control data, local environment files, dependencies, generated artifacts, and infrastructure or documentation not needed by application builds. The loop copies the same rules into each app build context, where Docker will apply them. Keep the exception for `.env.example`; the patterns exclude actual `.env` files and key material.

```bash
cat <<'EOF' > eventflow/.dockerignore
# Version control & editor state
.git
.github
.vscode
*.md

# Secrets & local env (NEVER send to Docker daemon)
.env
.env.*
!.env.example
*.pem
*.key

# Build artifacts & dependencies (rebuilt inside builder stage)
**/node_modules
**/dist
**/__pycache__
**/.venv
**/*.pyc
**/.pytest_cache

# Infra & docs not needed in app images
infra
k8s
docs
scripts
EOF

for svc in web booking-api ticket-worker; do
  cp eventflow/.dockerignore "eventflow/apps/${svc}/.dockerignore"
done
```

After the copy, each app context should have its own `.dockerignore`. The verification command below checks that the booking API's file exists and includes an `.env` exclusion.

### 2. Optional Distroless Variant for `booking-api` (Ultra-Minimal Runtime)

Use this optional alternative when you want a runtime image with no shell or package manager. It installs production dependencies in a Node build stage, then copies the application into a distroless Node runtime. Because there is no shell or `wget`, the note recommends HTTP probes or a small Node health script instead of a shell-based Docker `HEALTHCHECK`.

```dockerfile
# apps/booking-api/Dockerfile.distroless
FROM node:20.18-alpine3.20 AS deps
WORKDIR /app
COPY package.json package-lock.json ./
RUN npm ci --omit=dev

FROM gcr.io/distroless/nodejs20-debian12:nonroot AS runtime
WORKDIR /app
ENV NODE_ENV=production PORT_API=4000
COPY --from=deps /app/node_modules ./node_modules
COPY package.json ./
COPY src ./src
USER nonroot
EXPOSE 4000
CMD ["src/server.js"]
```

*(Note: distroless has no `wget` or `sh`, so rely on Docker/K8s HTTP probes or a tiny Node health script instead of shell-based `HEALTHCHECK`.)*

### 3. Scan Images with Trivy & Inspect Layer Sizes

Run this after building the three Git-SHA-tagged images. Trivy reports HIGH and CRITICAL vulnerabilities, ignores findings without a fix, and returns exit code `1` when it finds a matching fixable vulnerability. The final command lists local image sizes so you can compare the resulting artifacts.

```bash
# Scan all three EventFlow images for HIGH/CRITICAL fixable CVEs
SHA="$(git -C eventflow rev-parse --short HEAD)"
for img in web booking-api ticket-worker; do
  trivy image --severity HIGH,CRITICAL --ignore-unfixed --exit-code 1 \
    "eventflow/${img}:${SHA}"
done

# Print final image sizes
docker images --format 'table {{.Repository}}:{{.Tag}}\t{{.Size}}' | grep eventflow/
```

---

## Verification Checklist

Use the image listing to confirm the tagged images are present, then use the test to verify that the booking API's ignore file exists and blocks `.env` files. The listed sizes are examples and vary with image contents and platform; the `PASS` line is the explicit check result.

```bash
docker images --format 'table {{.Repository}}:{{.Tag}}\t{{.Size}}' | grep -E 'REPOSITORY|eventflow/'
test -f eventflow/apps/booking-api/.dockerignore && grep -q '^\.env' eventflow/apps/booking-api/.dockerignore && echo "PASS: .dockerignore excludes .env"
```

**Expected output:**

```text
REPOSITORY:TAG                 SIZE
eventflow/web:a1b2c3d          48.2MB
eventflow/booking-api:a1b2c3d  145MB
eventflow/ticket-worker:a1b2c3d 165MB
PASS: .dockerignore excludes .env
```

---

## Production Gotchas

These checks target common ways an image can become unsafe, unpredictable, or unnecessarily difficult to build:

1. **Deleting a secret in a later `RUN rm` layer still exposes it forever.**
   - *Symptom:* Someone `COPY .env .` in stage 1 or runs `RUN rm .env` — Trivy and `docker history` still extract the file from the earlier layer.
   - *Fix:* Block `.env*` in `.dockerignore` and use BuildKit secrets (`--mount=type=secret`) for private package registries.
2. **Using `:latest` base tags in Dockerfiles.**
   - *Symptom:* Friday's rebuild silently pulls a new major Alpine/OpenSSL version and breaks native Python/Node wheels.
   - *Fix:* Pin exact tags (e.g., `node:20.18-alpine3.20`) and optionally pin `@sha256:...` digests updated via Renovate/Dependabot.
3. **Blindly choosing Alpine for Python C-extension packages.**
   - *Symptom:* `pip install` spends 6 minutes compiling C wheels on `musl` libc instead of downloading prebuilt `manylinux` wheels.
   - *Fix:* Keep `python:3.12.7-slim-bookworm` for Python workers; use `alpine` for Node/static NGINX.

## Takeaways

- Exclude secrets before Docker receives a build context; removing a secret in a later layer does not erase it from earlier layers.
- Pin base images and choose a runtime that fits the service's needs; the smallest-looking base is not always the best fit for Python dependencies.
- Treat a Trivy scan as a gate for the configured severity and fixability criteria, not as a substitute for safe build inputs or runtime hardening.