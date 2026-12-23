# Security policy

## Reporting a vulnerability
Do not publish exploit details, credentials, tokens, or private user data in a public issue. Use GitHub's private vulnerability reporting feature for this repository when available. If private reporting is unavailable, contact the repository maintainer privately through GitHub.

Include the affected component, impact, reproduction steps, and a suggested mitigation. Do not include real customer data or secrets.

## Controls in this repository
- JWT access tokens are signed with HS256; verification requires both `exp` and `sub`. Production rejects the development signing key, low-diversity keys, wildcard CORS, and non-HTTPS CORS origins.
- New passwords use PBKDF2-SHA256; existing bcrypt hashes are upgraded after successful authentication. Registration requires at least 12 characters.
- Login and API requests are rate limited. Public Render ingress uses Cloudflare's visitor IP header only with the Cloudflare edge marker; `X-Forwarded-For` is not trusted. Uvicorn proxy-header rewriting is disabled.
- File uploads have byte, archive expansion, page, and chunk limits. Uploaded files are parsed as untrusted input.
- Production API documentation endpoints are disabled. Responses include restrictive browser security headers and API responses are marked non-cacheable.
- Web result links must be HTTPS, have no embedded credentials, and cannot target literal non-public IP addresses.
- CI runs backend/frontend tests, dependency audits, container builds, CodeQL, and Gitleaks. Dependabot checks Python, npm, Docker, and GitHub Actions dependencies weekly.
- FastEmbed is pinned to 0.10.0 and installed without dependencies. A version-guarded text-only compatibility patch prevents eager image imports and removes the unused Pillow-only type alias. KnowFlow uses only `TextEmbedding`; ONNX/text runtime dependencies are declared and audited explicitly.

## Deployment requirements and known limitations
- Keep the Render service on its public Cloudflare-proxied ingress. Do not expose the same app through a direct/private path and assume the Cloudflare visitor header is trustworthy there.
- The current rate limiter is bounded, thread-safe, in-memory, and per process. It is appropriate only for the current single-instance deployment. Use a shared Redis-compatible store before adding multiple instances/workers; counters reset on restart.
- The browser currently stores bearer tokens in local storage. A successful same-origin script injection could read them. Keep the CSP strict, do not render untrusted HTML, and consider HttpOnly cookies plus CSRF protection before handling higher-risk data.
- MFA, email verification, account recovery, and durable security audit logs are not implemented.
