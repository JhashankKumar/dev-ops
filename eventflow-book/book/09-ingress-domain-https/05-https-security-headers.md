# Phase 09 • Page 9.5 — HTTPS Redirects & Security Headers Verification

> **Goal:** Enforce unconditional HTTP→HTTPS redirection at the ALB, inject strict browser security headers (HSTS, CSP, `X-Frame-Options`, `X-Content-Type-Options`) inside EventFlow's NGINX `web` container, and verify TLS posture with `curl` and `openssl`.

## Before You Begin

This assumes the public ALB, DNS name, and certificate are configured by the earlier Phase 09 pages. **HTTPS** is HTTP carried inside an encrypted TLS connection. The ALB can redirect plain HTTP to HTTPS and negotiate TLS; the NGINX container adds response headers that tell browsers how to handle the page and its resources.

HSTS asks browsers to use HTTPS for a remembered period. A **Content Security Policy (CSP)** limits where a page may load scripts, images, and connections. `X-Frame-Options` and CSP's `frame-ancestors` control framing, while `X-Content-Type-Options` helps prevent MIME-type guessing.

**Safety:** Header changes can break checkout API calls, images, or embedded content. HSTS with `includeSubDomains` affects every subdomain after a browser receives it; the `preload` token is not itself submission to the preload list, but submitting a domain has broad consequences. Test changes against dev/staging and validate every subdomain before any preload-list submission. CSP changes can be trialed with report-only policy before enforcement.

## Mental Model / Visual Diagram

The ALB handles the network redirect and TLS connection. NGINX sends browser policy headers with application responses. These are complementary layers: the ALB's HTTPS redirect does not add the NGINX response headers.

```text
HTTP  :80  ──▶ AWS ALB ──▶ 301 Moved Permanently (Location: https://eventflow.example.com/...)
HTTPS :443 ──▶ AWS ALB (TLS 1.2/1.3 only) ──▶ web NGINX (:3000) ──▶ Adds Defense-in-Depth Headers:
                                                                    ├── Strict-Transport-Security (HSTS)
                                                                    ├── Content-Security-Policy (CSP)
                                                                    ├── X-Frame-Options: DENY
                                                                    ├── X-Content-Type-Options: nosniff
                                                                    └── Referrer-Policy: strict-origin-when-cross-origin
```

| Security Header | Value | Attack Mitigated |
| --- | --- | --- |
| `Strict-Transport-Security` | `max-age=31536000; includeSubDomains; preload` | SSL-stripping / downgrade attacks |
| `Content-Security-Policy` | `default-src 'self'; ...` | Cross-Site Scripting (XSS) & data exfiltration |
| `X-Frame-Options` | `DENY` | Clickjacking via hidden `<iframe>` overlays |
| `X-Content-Type-Options` | `nosniff` | MIME-type confusion execution |
| `Referrer-Policy` | `strict-origin-when-cross-origin` | Leaking ticket IDs / query tokens to third parties |
| `Permissions-Policy` | `camera=(), microphone=(), geolocation=()` | Unwanted browser sensor access |

## Hands-On Implementation

### 1. ALB HTTPS Redirect & Modern TLS Policy (Already in Page 9.2)

Confirm the public Ingress listens on both ports, redirects HTTP to HTTPS, and uses the intended TLS policy. This redirect protects requests before they reach the web app; the certificate itself is configured on the ALB in Page 9.2.

```yaml
metadata:
  annotations:
    alb.ingress.kubernetes.io/listen-ports: '[{"HTTP":80},{"HTTPS":443}]'
    alb.ingress.kubernetes.io/ssl-redirect: "443"
    alb.ingress.kubernetes.io/ssl-policy: ELBSecurityPolicy-TLS13-1-2-2021-06
```

### 2. Hardened NGINX Config for `web` (`:3000`)

The server listens on EventFlow's web port and serves the built SPA. The exact `/healthz` route matches the Kubernetes and ALB health checks; `/` falls back to `index.html` so client-side React routes load. NGINX's header inheritance behavior matters here: when a `location {}` defines an `add_header`, server-level `add_header` directives are not inherited into that location. The example repeats headers in those locations. Save as `apps/web/nginx/default.conf`:

```nginx
server {
    listen 3000;
    server_name _;
    server_tokens off;

    root /usr/share/nginx/html;
    index index.html;

    # Defense-in-depth HTTP security headers
    add_header Strict-Transport-Security "max-age=31536000; includeSubDomains; preload" always;
    add_header Content-Security-Policy "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: https:; connect-src 'self' https://eventflow.example.com; frame-ancestors 'none'; base-uri 'self'; form-action 'self'" always;
    add_header X-Frame-Options "DENY" always;
    add_header X-Content-Type-Options "nosniff" always;
    add_header Referrer-Policy "strict-origin-when-cross-origin" always;
    add_header Permissions-Policy "camera=(), microphone=(), geolocation=()" always;

    # Health check endpoint (must match K8s probes and ALB target group)
    location = /healthz {
        access_log off;
        default_type application/json;
        return 200 '{"status":"ok"}';
    }

    # Immutable hashed Vite assets (cache 1 year, preserve security headers!)
    location /assets/ {
        expires 1y;
        add_header Cache-Control "public, immutable" always;
        add_header Strict-Transport-Security "max-age=31536000; includeSubDomains; preload" always;
        add_header X-Content-Type-Options "nosniff" always;
        add_header X-Frame-Options "DENY" always;
    }

    # React SPA history fallback (never cache index.html)
    location / {
        try_files $uri $uri/ /index.html;
        add_header Cache-Control "no-store, no-cache, must-revalidate" always;
        add_header Strict-Transport-Security "max-age=31536000; includeSubDomains; preload" always;
        add_header Content-Security-Policy "default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: https:; connect-src 'self' https://eventflow.example.com; frame-ancestors 'none'; base-uri 'self'; form-action 'self'" always;
        add_header X-Frame-Options "DENY" always;
        add_header X-Content-Type-Options "nosniff" always;
        add_header Referrer-Policy "strict-origin-when-cross-origin" always;
        add_header Permissions-Policy "camera=(), microphone=(), geolocation=()" always;
    }
}
```

### 3. Automated Smoke Script for CI / Release Verification

The script checks the redirect, prints selected security headers, and reports certificate subject, issuer, and dates. It is a smoke check, not a complete policy audit: it does not validate every header value or browser behavior. Run it only against the intended public hostname after DNS and TLS are ready.

Save as `scripts/verify-tls-headers.sh`:

```bash
#!/usr/bin/env bash
set -euo pipefail

DOMAIN="${1:-eventflow.example.com}"

echo "==> Checking HTTP -> HTTPS 301 redirect"
REDIRECT=$(curl -sS -o /dev/null -w "%{http_code} %{redirect_url}" "http://${DOMAIN}/")
echo "    ${REDIRECT}"
echo "${REDIRECT}" | grep -q "^301 https://${DOMAIN}/"

echo "==> Checking HTTPS security headers"
HEADERS=$(curl -sSI "https://${DOMAIN}/")
echo "${HEADERS}" | grep -iE "strict-transport-security|content-security-policy|x-frame-options|x-content-type-options|referrer-policy"

echo "==> Checking TLS certificate expiry & protocol"
echo | openssl s_client -servername "${DOMAIN}" -connect "${DOMAIN}:443" 2>/dev/null \
  | openssl x509 -noout -subject -issuer -dates
```

## Verification Checklist

The first check proves that plain HTTP receives the expected redirect. The second checks the response headers from the HTTPS endpoint. The final command asks OpenSSL to negotiate TLS 1.3 and reports the negotiated protocol, cipher, and certificate verification result. If the response differs, compare the live Ingress annotations and NGINX response at each layer before changing configuration.

```bash
curl -sS -o /dev/null -w "HTTP=%{http_code} LOCATION=%{redirect_url}\n" http://eventflow.example.com/
```
Expected output:
```text
HTTP=301 LOCATION=https://eventflow.example.com/
```

```bash
curl -sSI https://eventflow.example.com/ | grep -iE "^(HTTP/|strict-transport|content-security|x-frame|x-content-type|referrer-policy)"
```
Expected output:
```text
HTTP/2 200
strict-transport-security: max-age=31536000; includeSubDomains; preload
content-security-policy: default-src 'self'; script-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data: https:; connect-src 'self' https://eventflow.example.com; frame-ancestors 'none'; base-uri 'self'; form-action 'self'
x-frame-options: DENY
x-content-type-options: nosniff
referrer-policy: strict-origin-when-cross-origin
```

```bash
echo | openssl s_client -servername eventflow.example.com -connect eventflow.example.com:443 -tls1_3 2>/dev/null | grep -E "Protocol|Cipher|Verify return code"
```
Expected output:
```text
    Protocol  : TLSv1.3
    Cipher    : TLS_AES_128_GCM_SHA256
    Verify return code: 0 (ok)
```

## Production Gotchas

1. **Security headers silently disappear on `/assets/` and `/`**
   - **Cause:** NGINX discards *all* server-level `add_header` rules whenever a child `location` block defines even one `add_header` (such as `Cache-Control`).
   - **Fix/Debug:** Compare headers from the root and an actual asset with `curl -sSI`; if only one location is missing them, repeat the headers in that location or load them via `include /etc/nginx/conf.d/security-headers.conf;`.
2. **CSP blocks checkout API calls or QR images in the browser**
   - **Cause:** `connect-src` or `img-src` omits data URIs (for inline SVG/PNG QR codes) or external payment/CDN origins.
   - **Fix/Debug:** Reproduce the affected flow and inspect Chrome DevTools → Console for `Refused to load ... violates Content Security Policy`. Identify the exact blocked origin/resource before changing a directive. Roll out risky CSP edits using `Content-Security-Policy-Report-Only` first.
3. **Preloading HSTS on `dev` breaks local testing**
   - **Cause:** Browsers permanently refuse plain HTTP once they observe `includeSubDomains; preload` on the apex domain.
   - **Fix/Debug:** Before any preload-list submission, inventory every subdomain (`dev`, `staging`, internal tools) and confirm each serves valid HTTPS. Test non-production subdomains before sending an HSTS policy with `includeSubDomains`.

## Takeaways

- The ALB redirect, TLS certificate, and NGINX browser-policy headers solve different problems; verify each layer separately.
- Test CSP and HSTS changes outside production first, especially when subdomains are in scope.
- Check the root page and static assets because NGINX header inheritance differs by location.
