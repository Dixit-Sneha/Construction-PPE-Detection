# SiteGuard Security Architecture, Hardening & Audit Report

This document covers the security architecture, configuration, deployment hardening, and audit findings for **SiteGuard – AI-Based Construction Site PPE Compliance and Spatial Safety Monitoring**.

For responsible vulnerability disclosure, see the root [SECURITY.md](../SECURITY.md) (upstream attribution and maintainer contact preserved).

---

## 1. Security Architecture Overview

SiteGuard enforces defense-in-depth across the FastAPI backend, SQLAlchemy data layer, computer-vision upload/streaming pipelines, and browser dashboard:

- **Authentication**: Stateless signed JWTs (`HS256` only, `iss`, `aud`, `jti`, `iat`, `exp`) paired with **Argon2id** (`argon2-cffi`, OWASP parameters `t=3, m=65536, p=4`) password hashes stored in SQLAlchemy (`users` table) and server-side token revocation (`revoked_tokens` table).
- **Session Transport & CSRF**: Login issues an `HttpOnly`, `SameSite=Lax` (and `Secure` in HTTPS/prod) cookie (`siteguard_session`) plus a `siteguard_csrf` double-submit token validated via `X-CSRF-Token` and `Origin` header checks on unsafe methods (`POST`, `PUT`, `PATCH`, `DELETE`). API clients may also authenticate via `Authorization: Bearer <token>`.
- **Server-Side RBAC & IDOR Protection**:
  - `admin`: full camera CRUD, user provisioning (`/api/v1/auth/users`), system telemetry, Prometheus metrics, and all supervisor/viewer operations.
  - `supervisor`: start/stop cameras, demo feed, manage safety zones, run image/video inference, resolve violations (server-attributed to authenticated `sub`).
  - `viewer`: read-only access to cameras, streams, analytics, violation logs, evidence frames, and CSV/PDF reports.
  - Camera-level scoping (`User.allowed_camera_ids` and `Camera.owner_id`) blocks horizontal access across unauthorized cameras.
- **Fail-Closed Production Startup**: `validate_security_config()` refuses startup when `APP_ENV` is `prod` or `staging` if `AUTH_ENABLED` is `false`, `JWT_SECRET_KEY` is weak/placeholder (`< 32` chars), `COOKIE_SECURE` is `false`, or wildcard CORS (`*`) is enabled.
- **SSRF & Upload Protections**: Camera RTSP URIs reject loopback, private RFC1918, link-local, cloud IMDS (`169.254.169.254`), and non-`rtsp`/`rtsps` schemes unless explicitly allowlisted; `file` sources are confined inside `ALLOWED_MEDIA_DIRS`. Uploaded images/videos require valid magic bytes, strict byte caps, and UUID server-side filenames, served exclusively behind authenticated routes with path-traversal confinement.

---

## 2. Local Development vs. Production Secret Setup

### Local Development
1. Copy `.env.example` to `.env` (never commit `.env`):
   ```bash
   cp .env.example .env
   ```
2. Provision local Argon2id user accounts in SQLite without storing plaintext passwords in `.env`:
   ```bash
   python scripts/create_user.py --username supervisor --role supervisor
   python scripts/create_user.py --username admin --role admin
   ```
3. To test full authentication locally, set in `.env`:
   ```env
   AUTH_ENABLED=true
   COOKIE_SECURE=false
   JWT_SECRET_KEY=<generate-with: python -c "import secrets; print(secrets.token_urlsafe(48))">
   ```

### Production Configuration
Set all secrets via environment variables or a deployment secret manager (AWS Secrets Manager, GCP Secret Manager, Vault):
```env
APP_ENV=prod
AUTH_ENABLED=true
COOKIE_SECURE=true
ENABLE_API_DOCS_IN_PROD=false
JWT_SECRET_KEY=<at-least-32-random-characters>
DATABASE_URL=postgresql+asyncpg://<least_priv_user>:<strong_password>@db:5432/ppe_detection
CORS_ALLOWED_ORIGINS=https://safety.yourdomain.com
TRUSTED_HOSTS=safety.yourdomain.com
```

---

## 3. HTTPS, Deployment & Camera Security Recommendations

- **HTTPS Termination**: Always deploy behind a TLS-terminating reverse proxy (Nginx, Caddy, Traefik, or cloud ALB) with `COOKIE_SECURE=true` and `HSTS` enabled (`APP_ENV=prod` sets `Strict-Transport-Security: max-age=31536000; includeSubDomains`).
- **Least-Privilege Database**: Create a dedicated PostgreSQL role limited to `SELECT, INSERT, UPDATE, DELETE` on `ppe_detection` tables (avoid `SUPERUSER` in runtime `DATABASE_URL`).
- **Docker Hardening**: `.dockerignore` prevents `.env`, `.git`, `.venv`, and local databases from entering image layers. The container runs as non-root `appuser` (`uid 1000`) with `cap_drop: ALL` and `no-new-privileges: true` in `docker-compose.yml`.
- **Secure Camera Feeds**:
  - Prefer `rtsps://` or VPN/VLAN-isolated RTSP cameras on a dedicated security VLAN.
  - Keep `ALLOW_PRIVATE_RTSP_HOSTS=false` by default; if connecting to specific LAN NVRs, whitelist exact hostnames/IPs via `ALLOWED_RTSP_HOSTS` rather than opening all private subnets.
  - RTSP credentials are masked (`rtsp://***:***@...`) in API responses and `RTSPSource` logs.

---

## 4. Security Testing & Scanning Commands

```bash
# Run full unit + integration + security test suite
pytest tests/ -v

# Run SAST (Bandit)
bandit -r app/ -ll

# Audit Python dependencies for known CVEs
pip-audit -r requirements/base.txt

# Check patch hygiene
git diff --check
```

Enable **GitHub Secret Scanning** and **Push Protection** in repository Settings → *Code security and analysis*, alongside the included `.github/dependabot.yml` and `.github/workflows/ci.yml` security jobs.

---

## 5. Security Audit Report

| Severity | Finding | Relevant File(s) | Impact | Fix Applied / Recommended | Verification | Residual Risk |
|---|---|---|---|---|---|---|
| **Critical** | Auth disabled by default & weak placeholder JWT secret allowed in production | `app/core/config.py`, `app/core/security.py`, `app/main.py` | Unauthenticated full access and forged JWT tokens if deployed with defaults | Added `validate_security_config()` fail-closed startup check for `prod`/`staging` (`AUTH_ENABLED=true`, 32+ char non-placeholder secret, `COOKIE_SECURE=true`, no `*` CORS); ephemeral dev-only runtime secret | `test_production_config_fails_closed` (`pytest`) | `dev` mode keeps `AUTH_ENABLED=false` unless toggled in `.env` |
| **Critical** | Read endpoints, streams, `/frames`, `/uploads`, and reports lacked server-side auth & RBAC | `app/api/routes/*.py`, `app/main.py`, `app/api/routes/files.py` | Unauthenticated access to live feeds, violation snapshots, analytics, and PDF reports | Applied `require_roles(...)` across all API, WS, stream, and file routes; replaced public `StaticFiles` mounts for `/frames` & `/uploads` with authenticated endpoints | `test_unauthenticated_blocked_across_sensitive_endpoints`, `test_rbac_enforcement_and_privilege_escalation` | Direct filesystem access on host remains governed by OS permissions |
| **High** | Plaintext password comparison, no DB `User` model, no token revocation, and `localStorage` JWTs | `app/db/models.py`, `app/core/security.py`, `app/api/routes/auth.py`, `app/static/app.js` | Stolen/logged-out tokens remained valid; `localStorage` exposed tokens to XSS | Added `User` (Argon2id hashes) & `RevokedToken` (`jti` revocation) tables, `/api/v1/auth/logout`, `HttpOnly` cookie + CSRF token, and removed `localStorage` usage | `test_argon2id_hashing_and_verification`, `test_logout_revokes_token_and_csrf_enforced_on_cookies` | Revocation table grows until expired JTIs are periodically pruned |
| **High** | Hardcoded demo credentials in `login.html` & missing `no-store` / BFCache logout handling | `app/static/login.html`, `app/static/app.js`, `app/main.py` | Exposed default passwords in frontend HTML; browser Back could display stale DOM | Removed hardcoded credentials/quick-fill buttons; added `Cache-Control: no-store` middleware, security headers, and `pageshow` BFCache revalidation | `test_security_headers_and_no_secrets_in_login_page` + live browser verification | Tailwind/Chart.js/Lucide still load from public CDNs (CSP-pinned by origin) |
| **High** | Camera `source_uri` vulnerable to SSRF and path traversal; RTSP credentials exposed in API/logs | `app/core/url_validator.py`, `app/api/routes/cameras.py`, `app/camera/rtsp_source.py` | Internal port probing, cloud IMDS (`169.254.169.254`) access, arbitrary file reads, credential leakage | Added `validate_camera_source()` blocking loopback/private/metadata IPs & non-RTSP schemes, media-dir confinement, and `redact_uri()` | `test_ssrf_and_uri_redaction`, `test_ssrf_blocked_and_rtsp_credentials_redacted` | DNS rebinding after creation time mitigated by re-validating on `/start`; IP-level egress firewall recommended in prod |
| **High** | Unrestricted CORS (`*` + credentials), unvalidated uploads, no rate limiting | `app/main.py`, `app/core/upload_validator.py`, `app/core/rate_limit.py`, `app/api/routes/inference.py` | Cross-origin credentialed abuse, brute-force logins, arbitrary file upload / OOM DoS | Configured explicit `CORS_ALLOWED_ORIGINS`, sliding-window rate limiter on login/inference/PDF, magic-byte & size checks, UUID filenames | `test_login_rate_limiting`, `test_upload_magic_bytes_and_size_limits` | In-memory rate limiter is per-worker; use Redis in multi-worker deployments |
| **Medium** | Missing `.dockerignore` and `.env` present in early Git commit history (`106cde5`) | `.dockerignore`, `.gitignore`, Git history (`106cde5`) | Potential leakage of local `.env`/DB into Docker layers; historical `.env` commit in repo history | Added `.dockerignore`, hardened `docker-compose.yml`; preserved Git history per user instruction | `git ls-files`, `.dockerignore` inspection | **Manual action**: rotate any real SMTP/email/webhook credentials if ever placed in early commits |
| **Low** | No resource-level camera scoping (IDOR) | `app/core/security.py`, `app/db/models.py`, `app/api/routes/*` | Authenticated low-privilege user could access cameras outside their site assignment | Added `User.allowed_camera_ids`, `Camera.owner_id`, and `check_camera_access()` across cameras, zones, violations, streams, and frames | `test_idor_camera_scope_protection` | Admin accounts retain global visibility across all cameras |
| **Informational** | `HOST=0.0.0.0` default flagged by Bandit (`B104`); Swagger `/docs` enabled in `prod` | `app/core/config.py`, `app/main.py` | Unintended LAN binding during local dev; API schema exposure in prod | Changed default `HOST` to `127.0.0.1`; disabled `/docs`/`/redoc` in `prod` by default | `bandit -r app/ -ll` (0 Medium/High findings) | Docker Compose explicitly binds container internal interface as configured |

---

## 6. Known Limitations & Residual Risks

- **Rate Limiting Scope**: The built-in sliding-window rate limiter stores counters in process memory. When running multiple Gunicorn/Uvicorn workers, deploy behind a reverse-proxy rate limiter (e.g., Nginx `limit_req`) or Redis-backed limiter.
- **CDN Assets**: The dashboard loads Tailwind CSS, Chart.js, Lucide icons, and Google Fonts from external CDNs allowed in `Content-Security-Policy`. Self-hosting these static assets removes third-party CDN reliance and eliminates `'unsafe-inline'` for `script-src`/`style-src`.
- **Single-Host SQLite in Dev**: Production deployments should use PostgreSQL (`docker-compose.yml`) with TLS and least-privilege credentials.
