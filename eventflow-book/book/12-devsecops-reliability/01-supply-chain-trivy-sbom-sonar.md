# Phase 12 • Page 12.1 — Supply-Chain Security: Trivy, SBOM & SonarQube

> **Goal:** Add blocking supply-chain security gates to GitHub Actions covering SonarQube code quality, Trivy IaC + container CVE scanning, and CycloneDX SBOM generation via Syft before pushing EventFlow images to ECR (`us-east-1`).

## At a glance

Use these checks before promoting a build: they look for known problems in source code, infrastructure configuration, and the software packages inside an image. A **supply chain** is the path from source code and dependencies through a built image to the artifact that is deployed. A **CVE** is a publicly cataloged software vulnerability; an **SBOM** is an inventory of the components found in a build.

The scans are evidence, not a guarantee that an application is secure. SonarQube reports issues covered by its rules and configured analysis; Trivy finds known vulnerabilities and configuration problems in the material it scans; an SBOM records detected components. None proves that unreported code is safe, that every dependency was identified, or that the deployed image is the scanned image unless the build and promotion process ties them together.

The workflow below is a gate example. It scans and uploads SBOM artifacts; it does not show AWS authentication or an ECR push. Do not interpret the diagram's final ECR step as implemented by this workflow.

---

## Mental Model / Visual Diagram

```text
PR / Push to main
      │
      ▼
SonarQube Gate ──▶ Trivy Config (IaC) ──▶ Build Image ──▶ Trivy Image CVE ──▶ Syft SBOM ──▶ ECR Push
 (coverage/bugs)    (TF + Helm + K8s)      (immutable)     (FAIL on HIGH/CRIT)  (CycloneDX)   (artifact)
```

| Tool | Scans What | Gate Policy | Output Artifact |
| --- | --- | --- | --- |
| SonarQube | JS (`booking-api`), Python (`ticket-worker`), React (`web`) | Block on quality-gate failure, 0 new vulnerabilities | Sonar report + PR decoration |
| Trivy (`config`) | `infra/` Terraform + `k8s/` manifests & Helm charts | Fail on `HIGH,CRITICAL` misconfigurations | SARIF uploaded to GitHub Security |
| Trivy (`image`) | Built container images (`web`, `booking-api`, `ticket-worker`) | Fail on `CRITICAL,HIGH` with `--ignore-unfixed` | SARIF + table summary |
| Syft | Final container image layers & OS/app packages | Always generate before ECR push | `sbom-<service>-<sha>.cdx.json` |

SonarQube's **quality gate** is the configured pass/fail decision for its analysis; it is not a penetration test. Trivy's `config` mode checks supported IaC and Kubernetes configuration rules, while `image` mode checks detected OS and application packages against vulnerability data. `--ignore-unfixed` suppresses findings without a known fix; it does not make those vulnerabilities harmless. SARIF is a standard format for publishing scan findings in GitHub Security. Syft's CycloneDX file is an inventory, not a vulnerability verdict.

The local commands scan the paths and image explicitly named. In CI, the IaC action scans `.` and the image job builds each matrix service from `apps/<service>`. A passing run means those configured checks did not cross their failure thresholds at scan time; it does not certify the whole repository or runtime.

---

## Hands-On Implementation

### 1. Local Pre-Push Security Scan Commands

Run these from the repository root before promotion. The Docker build and SBOM command create local artifacts; they do not publish an image or SBOM.

```bash
# 1. Scan Terraform & Kubernetes manifests for misconfigurations
trivy config --severity HIGH,CRITICAL --exit-code 1 infra/ k8s/

# 2. Build and scan booking-api image for fixable HIGH/CRITICAL CVEs
docker build -t eventflow/booking-api:local apps/booking-api
trivy image --severity HIGH,CRITICAL --ignore-unfixed --exit-code 1 eventflow/booking-api:local

# 3. Generate CycloneDX SBOM JSON for compliance and audit trails
syft eventflow/booking-api:local -o cyclonedx-json=sbom-booking-api.cdx.json
```

### 2. GitHub Actions DevSecOps Gate (`.github/workflows/security-gate.yml`)

```yaml
name: EventFlow Security & Supply-Chain Gate

on:
  pull_request:
    branches: [main]
  push:
    branches: [main]

permissions:
  contents: read
  security-events: write

env:
  AWS_REGION: us-east-1
  SERVICE: booking-api

jobs:
  sonarqube:
    name: SonarQube Quality Gate
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4
        with:
          fetch-depth: 0

      - name: Run SonarQube Scan
        uses: SonarSource/sonarqube-scan-action@v3
        env:
          SONAR_TOKEN: ${{ secrets.SONAR_TOKEN }}
          SONAR_HOST_URL: ${{ secrets.SONAR_HOST_URL }}
        with:
          args: >
            -Dsonar.projectKey=eventflow-platform
            -Dsonar.sources=apps/web/src,apps/booking-api/src,apps/ticket-worker/src
            -Dsonar.qualitygate.wait=true

  trivy-iac:
    name: Trivy IaC & K8s Misconfig Scan
    runs-on: ubuntu-latest
    steps:
      - uses: actions/checkout@v4

      - name: Scan Terraform and Kubernetes YAML
        uses: aquasecurity/trivy-action@0.28.0
        with:
          scan-type: config
          scan-ref: .
          skip-dirs: node_modules,.venv
          format: sarif
          output: trivy-iac.sarif
          severity: HIGH,CRITICAL
          exit-code: "1"

      - name: Upload IaC SARIF to GitHub Security
        if: always()
        uses: github/codeql-action/upload-sarif@v3
        with:
          sarif_file: trivy-iac.sarif

  image-cve-and-sbom:
    name: Image Scan & CycloneDX SBOM
    runs-on: ubuntu-latest
    needs: [sonarqube, trivy-iac]
    strategy:
      matrix:
        service: [web, booking-api, ticket-worker]
    steps:
      - uses: actions/checkout@v4

      - name: Build immutable candidate image
        run: docker build -t eventflow/${{ matrix.service }}:${{ github.sha }} apps/${{ matrix.service }}

      - name: Trivy container vulnerability scan
        uses: aquasecurity/trivy-action@0.28.0
        with:
          image-ref: eventflow/${{ matrix.service }}:${{ github.sha }}
          format: table
          ignore-unfixed: true
          vuln-type: os,library
          severity: HIGH,CRITICAL
          exit-code: "1"

      - name: Generate CycloneDX SBOM with Syft
        uses: anchore/sbom-action@v0.17.7
        with:
          image: eventflow/${{ matrix.service }}:${{ github.sha }}
          format: cyclonedx-json
          output-file: sbom-${{ matrix.service }}-${{ github.sha }}.cdx.json

      - name: Upload SBOM artifact
        uses: actions/upload-artifact@v4
        with:
          name: sbom-${{ matrix.service }}-${{ github.sha }}
          path: sbom-${{ matrix.service }}-${{ github.sha }}.cdx.json
          retention-days: 90
```

### 3. Controlled Vulnerability Exception File (`.trivyignore`)

Only ignore verified non-applicable CVEs with an expiry comment and owner:

```text
# .trivyignore
# CVE-2024-XXXX: dev-only test helper unreachable in production distroless image
# Review date: 2027-01-31 | Owner: platform-security
```

### 4. `sonar-project.properties` (Repo Root)

```properties
sonar.projectKey=eventflow-platform
sonar.projectName=EventFlow
sonar.sourceEncoding=UTF-8
sonar.exclusions=**/node_modules/**,**/.venv/**,**/dist/**,**/*.svg
sonar.javascript.lcov.reportPaths=apps/booking-api/coverage/lcov.info
sonar.python.coverage.reportPaths=apps/ticket-worker/coverage.xml
```

---

## Verification Checklist

The version commands identify the scanners in use; they do not validate a scan. The Trivy result checks the specified IaC paths against the configured severities. The `jq` command confirms that the generated file parses as JSON and reports its format, specification version, and component count. A zero-finding result is limited to Trivy's rules and database at that time; an SBOM component count is not a security score. The sample versions and counts below are illustrative expected output, not guaranteed values for every repository revision.

```bash
trivy --version
syft version
trivy config --severity HIGH,CRITICAL infra/ k8s/
jq '{bomFormat, specVersion, components: (.components | length)}' sbom-booking-api.cdx.json
```

**Expected output:**

```text
Version: 0.58.1
syft 1.18.1
Total: 0 (HIGH: 0, CRITICAL: 0)
{
  "bomFormat": "CycloneDX",
  "specVersion": "1.6",
  "components": 184
}
```

If a command fails, first confirm you are at the repository root, that the paths and local image exist, and that Trivy/Syft can access current vulnerability and package data. For a CI failure, inspect that job's scan output and the uploaded SARIF; distinguish a failed threshold from a scanner setup or upload failure before changing policy.

---

## Production Gotchas

1. **Ignoring unfixed noise vs. shipping real risk.**
   - *Symptom:* Teams disable Trivy completely because base Alpine/Debian images report 40 upstream unfixed `LOW`/`MEDIUM` CVEs.
   - *Fix:* Gate CI on `severity: HIGH,CRITICAL` with `--ignore-unfixed` and migrate runtimes to slim/distroless images (`node:20-alpine`, `python:3.12-slim`) with weekly rebuilds.
2. **Shallow git clones breaking SonarQube PR diffs.**
   - *Symptom:* SonarQube flags old untouched lines as "new code" and fails every PR.
   - *Fix:* Always set `fetch-depth: 0` on `actions/checkout@v4` in the SonarQube job.
3. **Stale SBOMs detached from immutable SHA.**
   - *Symptom:* During an incident (e.g., new zero-day CVE), nobody knows which library version runs in `eventflow-prod`.
   - *Fix:* Name every SBOM `sbom-<service>-<git-sha>.cdx.json` and retain for 90+ days (or attach directly to ECR via `cosign attest`).

## Takeaways

- Treat scan results as bounded evidence: understand the scanned inputs, severity threshold, and exclusions.
- Keep the SBOM associated with the immutable image SHA so incident responders can identify its recorded components.
- A passing scan and an SBOM do not by themselves prove an image was pushed, deployed, or is free of vulnerabilities.
