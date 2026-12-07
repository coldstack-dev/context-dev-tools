# Contributing to `context-dev-tools`

Contributions, bug reports, and new Context.dev tool ideas are welcome!

## Principles
- **Zero external runtime dependencies:** Keep all tools on Python 3.10+ stdlib so anyone can run them cleanly anywhere.
- **Honest credit receipts:** Every new tool must print or record exact `X-Credits-Used` usage without ever logging API keys or secrets.
- **Offline tests required:** Add deterministic offline unit tests under `tests/` (zero live network calls in CI).

## Local Checks
```bash
python3 -m unittest discover -s tests -v
```
