# Security Policy

## Reporting a Vulnerability
Please report security issues privately by opening a GitHub Security Advisory on `ColdStack-dev/context-dev-tools`.

## Built-In Safety Practices
- API keys are read from `CONTEXT_DEV_API_KEY` or an explicit `0600` `--key-file` and are never written to receipts or logs.
- Cross-origin HTTP redirects automatically strip the `Authorization` header.
- Webhook verification uses constant-time HMAC-SHA256 comparison (`hmac.compare_digest`) over raw bytes with a 5-minute replay window and supports `CONTEXT_WEBHOOK_SECRET` / `--secret-file` so secrets stay out of process arguments.
