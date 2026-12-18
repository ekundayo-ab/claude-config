---
triggers:
  - '\b(auth\w*|log ?in|sign ?in|session|cookie|passkey|oidc|oauth|password|admin|role|permission)\b'
  - '\b(upload|payment|checkout|webhook|stripe|wallet|refund)\b'
  - '\b(security|secure|vuln\w*|csrf|xss|cors|ssrf|injection|redirect|harden\w*|leak\w*|cve|ghsa)\b'
  - '\b(govulncheck|gosec|osv-scanner|gitleaks|trivy|security-review)\b'
  - '\b(pin|hash\w*|argon\w*|bcrypt|scrypt|encrypt\w*|crypto\w*|owasp)\b'
---
[rule:security-baseline] Risky code (login, sessions, money, uploads, admin, webhooks, anything a stranger can send) ships only with these.

SCAN: `make security` runs `scripts/security.sh` (copy from `~/.claude/playbook/security/`): govulncheck, osv-scanner, gitleaks over full history, trivy on Dockerfiles + OpenTofu. Turn on `gosec` in `.golangci.yml` so `make lint` covers risky Go code. Fix a finding with a version bump or a code change. Accept one only in that tool's own ignore file (`osv-scanner.toml`, `.gitleaksignore`, `.trivyignore.yaml`, `//nolint:gosec // <why>`), and always write the reason.

GO DEFAULTS: CSP (script-src 'self' plus the sha256 of each inline `<script>` in the embedded index.html, computed at start-up, so no 'unsafe-inline') + nosniff + frame DENY + Referrer-Policy on every response; `http.MaxBytesReader` on every body; server ReadHeader/Read/Idle timeouts; cross-site writes refused (`http.CrossOriginProtection` or `guard.SameOrigin`); session = random token, only its hash stored, cookie `HttpOnly; Secure; SameSite=Lax`; passkeys or SSO before passwords (argon2id if passwords); sqlc only, never string-built SQL; range-check any client number before casting it to a Postgres int4 (`if v < 1 || v > math.MaxInt32` → 400), because int64→int32 wraps silently (2^32+2 becomes 2); redirects only to own paths; outbound fetches only to an allowlist (SSRF); logs never carry tokens, cookies or keys.

OWASP FLOOR: OWASP's cheat sheets (cheatsheetseries.owasp.org) are the lowest setting allowed, never a target to trade for speed. Passwords and PINs: argon2id at m=19 MiB, t=2, p=1 or stronger (Password Storage cheat sheet). Sessions, crypto and input follow their sheets too. Too slow → find the time elsewhere, never weaken the setting. Lock it with a test that fails when a setting drops below the sheet.

ACCESS: deny by default. Every handler that takes an id checks the caller owns that row (or Postgres row-level security does). Lock it with one table test: for every route that takes an id, user B and the same person at another tenant get 404 on user A's id, and afterwards A's data is unchanged. Prove the test bites: drop the owner filter from one query and watch it fail.

REACT: no `dangerouslySetInnerHTML`; no secret in a `VITE_*` variable (it ships to the browser); no tokens in localStorage.

REVIEW: after a feature that touches login, money, uploads or admin, run `/security-review` once on that diff before calling it done — not on every commit.
