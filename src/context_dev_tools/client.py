"""Zero-dependency stdlib client, receipt tracker, and webhook verifier for Context.dev."""

from __future__ import annotations

import hashlib
import hmac
import json
import mimetypes
import os
import re
import stat
import tempfile
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any

from . import __version__

DEFAULT_API_BASE = "https://api.context.dev/v1"
DEFAULT_READER_BASE = "https://r.context.dev"
DEFAULT_SEARCH_BASE = "https://s.context.dev"
USER_AGENT = f"context-dev-tools/{__version__} (+https://github.com/ColdStack-dev/context-dev-tools)"

_ALLOWED_SCHEMES = {"http", "https"}
_SLUG_RE = re.compile(r"[^a-zA-Z0-9._-]+")
_SIG_TS_RE = re.compile(r"^[0-9]{1,12}$")
_SIG_HEX_RE = re.compile(r"^[a-fA-F0-9]{64}$")
_COUNTRY_CODE_RE = re.compile(r"\A[A-Z]{2}\Z")
COMPANY_SEARCH_QUERY_LIMITS = {"fast": 500, "ultra": 5000}


class ContextDevError(RuntimeError):
    """Structured error raised when a Context.dev HTTP or validation check fails."""

    def __init__(
        self,
        message: str,
        *,
        status: int | None = None,
        error_code: str | None = None,
        request_id: str | None = None,
        retry_after: float | None = None,
    ) -> None:
        super().__init__(message)
        self.status = status
        self.error_code = error_code
        self.request_id = request_id
        self.retry_after = retry_after


def _origin_tuple(url: str) -> tuple[str, str, int]:
    parsed = urllib.parse.urlsplit(url)
    scheme = parsed.scheme.lower()
    host = (parsed.hostname or "").lower()
    port = parsed.port or (443 if scheme == "https" else 80)
    return (scheme, host, port)


class _SameOriginAuthRedirectHandler(urllib.request.HTTPRedirectHandler):
    """Strip Authorization headers on cross-origin redirects and reject non-http(s) targets."""

    def redirect_request(  # type: ignore[override]
        self,
        req: urllib.request.Request,
        fp: Any,
        code: int,
        msg: str,
        headers: Any,
        newurl: str,
    ) -> urllib.request.Request | None:
        parsed_new = urllib.parse.urlsplit(newurl)
        if parsed_new.scheme.lower() not in _ALLOWED_SCHEMES:
            raise urllib.error.HTTPError(
                newurl,
                code,
                f"Refused redirect to unsupported scheme: {parsed_new.scheme!r}",
                headers,
                fp,
            )
        redirected = super().redirect_request(req, fp, code, msg, headers, newurl)
        if redirected is None:
            return None
        if _origin_tuple(req.full_url) != _origin_tuple(redirected.full_url):
            for hdr_name in list(redirected.headers.keys()):
                if hdr_name.lower() == "authorization":
                    del redirected.headers[hdr_name]
            for hdr_name in list(redirected.unredirected_hdrs.keys()):
                if hdr_name.lower() == "authorization":
                    del redirected.unredirected_hdrs[hdr_name]
        return redirected


_HTTP_OPENER = urllib.request.build_opener(_SameOriginAuthRedirectHandler())


def validate_public_url(url: str) -> str:
    """Validate that a user-supplied URL is well-formed http(s) without embedded credentials.

    Note: Network-level egress/SSRF checks for target URLs are enforced server-side by Context.dev.
    """
    cleaned = url.strip()
    try:
        parsed = urllib.parse.urlsplit(cleaned)
        _ = parsed.port
    except ValueError as exc:
        raise ContextDevError(f"Invalid http(s) URL: {url!r}") from exc
    if parsed.scheme.lower() not in _ALLOWED_SCHEMES or not parsed.hostname:
        raise ContextDevError(f"Invalid http(s) URL: {url!r}")
    if parsed.username is not None or parsed.password is not None:
        raise ContextDevError("URLs with embedded credentials are not allowed.")
    return cleaned


def validate_output_paths(
    *pairs: tuple[str, str | Path | None],
    input_pairs: tuple[tuple[str, str | Path | None], ...] = (),
) -> None:
    """Validate that output file paths are non-empty, do not collide with each other or inputs, nest, or traverse files."""
    resolved_inputs: list[tuple[str, Path]] = []
    for in_label, in_raw in input_pairs:
        if in_raw is None or str(in_raw) == "":
            continue
        p_in = Path(str(in_raw))
        if in_label == "--key-file":
            p_in = p_in.expanduser()
        resolved_inputs.append((in_label, p_in.resolve()))

    resolved_items: list[tuple[str, Path]] = []
    for label, raw in pairs:
        if raw is None:
            continue
        raw_str = str(raw)
        if not raw_str.strip():
            raise ContextDevError(f"{label} must not be empty.")
        if raw_str.endswith("/") or (os.sep != "/" and raw_str.endswith(os.sep)):
            raise ContextDevError(f"{label} must be a file path, not a directory path: {raw}")
        raw_path = Path(raw_str)
        # Walk uncollapsed path components first (following directory symlinks before `..` to match POSIX)
        # so `existing_file/../out.json` and symlinked `../dir/existing_file/../out.json` fail upfront
        # before Path.resolve() lexically collapses `existing_file/..`.
        cur = Path(raw_path.anchor) if raw_path.is_absolute() else Path.cwd()
        rel_parts = raw_path.parts[1:] if raw_path.is_absolute() else raw_path.parts
        for part in rel_parts[:-1]:
            if part in {"", "."}:
                continue
            if part == "..":
                if cur.exists():
                    if not cur.is_dir():
                        raise ContextDevError(f"{label} traverses a non-directory path component: {cur}")
                    cur = cur.resolve()
                cur = cur.parent
                continue
            cur = cur / part
            try:
                st = os.stat(cur)
            except FileNotFoundError:
                continue
            except NotADirectoryError as exc:
                raise ContextDevError(f"{label} traverses a non-directory path component: {cur}") from exc
            if not stat.S_ISDIR(st.st_mode):
                raise ContextDevError(f"{label} traverses a non-directory path component: {cur}")
        try:
            parent_st = os.stat(raw_path.parent)
            if not stat.S_ISDIR(parent_st.st_mode):
                raise ContextDevError(f"{label} has a non-directory parent path: {raw_path.parent}")
        except FileNotFoundError:
            pass
        except NotADirectoryError as exc:
            raise ContextDevError(f"{label} has a non-directory parent path: {raw_path.parent}") from exc
        p = raw_path.resolve()
        if p.exists() and p.is_dir():
            raise ContextDevError(f"{label} points to an existing directory, not a file: {raw}")
        for ancestor in p.parents:
            if ancestor.exists() and not ancestor.is_dir():
                raise ContextDevError(f"{label} has a non-directory parent path: {ancestor}")
        for in_label, in_path in resolved_inputs:
            if p == in_path:
                raise ContextDevError(f"{label} must not overwrite input path {in_label}: {raw}")
            if p.exists() and in_path.exists():
                try:
                    if os.path.samefile(p, in_path):
                        raise ContextDevError(f"{label} resolves to the same file (hard link) as input {in_label}: {raw}")
                except OSError:
                    pass
        for prev_label, prev_path in resolved_items:
            if p == prev_path:
                raise ContextDevError(f"{prev_label} and {label} must resolve to different file paths.")
            if p in prev_path.parents or prev_path in p.parents:
                raise ContextDevError(f"{prev_label} and {label} cannot nest one output file inside another.")
        resolved_items.append((label, p))


def atomic_write_bytes(dest: str | Path, payload: bytes) -> None:
    """Atomically write raw bytes to dest via temp file + os.replace."""
    target = Path(dest)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".ctx-tmp-", dir=str(target.parent))
    try:
        with os.fdopen(fd, "wb") as fh:
            fh.write(payload)
        os.replace(tmp_name, target)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def atomic_write_text(dest: str | Path, text: str) -> None:
    """Atomically write UTF-8 text to dest via temp file + os.replace."""
    target = Path(dest)
    target.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(prefix=".ctx-tmp-", dir=str(target.parent))
    try:
        with os.fdopen(fd, "w", encoding="utf-8") as fh:
            fh.write(text)
        os.replace(tmp_name, target)
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def safe_slug(value: str, fallback: str = "item", max_len: int = 80) -> str:
    """Turn arbitrary text or URL path into a safe single-segment filename stem."""
    text = _SLUG_RE.sub("-", value.strip()).strip("-.")
    if not text or text in {".", ".."}:
        text = fallback
    return text[:max_len]


def resolve_api_key(key_file: str | Path | None = None, *, required: bool = True) -> str | None:
    """Resolve CONTEXT_DEV_API_KEY from env or an explicit 0600 key file without printing it."""
    if key_file is not None:
        path = Path(key_file).expanduser()
        if not path.is_file():
            raise ContextDevError(f"API key file not found: {path}")
        if os.name == "posix":
            mode = stat.S_IMODE(path.stat().st_mode)
            if mode & 0o077:
                raise ContextDevError(
                    f"API key file {path.name} has overly broad permissions ({oct(mode)}); "
                    "restrict it with `chmod 600` first."
                )
        token = path.read_text(encoding="utf-8").strip()
        if not token and required:
            raise ContextDevError(f"API key file is empty: {path}")
        return token or None

    token = os.environ.get("CONTEXT_DEV_API_KEY", "").strip()
    if not token and required:
        raise ContextDevError(
            "CONTEXT_DEV_API_KEY is not set. Sign up for 1,000 free monthly credits at "
            "https://www.context.dev/signup, or try `ctx-tools quick-read` without a key."
        )
    return token or None


def verify_webhook_signature(
    raw_body: bytes,
    signature_header: str,
    signing_secret: str,
    *,
    now: float | None = None,
    tolerance_seconds: int = 300,
) -> bool:
    """Verify Context.dev X-Context-Signature header (`t=<unix>,v1=<hex>`).

    Follows https://docs.context.dev/webhooks.md#verify-signatures byte-for-byte.
    """
    if not signing_secret or not isinstance(raw_body, (bytes, bytearray)) or not signature_header:
        return False

    parts: dict[str, str] = {}
    for segment in signature_header.split(","):
        pair = segment.strip().split("=")
        if len(pair) != 2 or not pair[0] or pair[0] in parts:
            return False
        parts[pair[0]] = pair[1]

    ts_raw = parts.get("t", "")
    v1_hex = parts.get("v1", "")
    if not _SIG_TS_RE.match(ts_raw) or not _SIG_HEX_RE.match(v1_hex):
        return False

    ts = int(ts_raw)
    current = time.time() if now is None else now
    if abs(current - ts) > tolerance_seconds:
        return False

    expected = hmac.new(
        signing_secret.encode("utf-8"),
        f"{ts_raw}.".encode("utf-8") + bytes(raw_body),
        hashlib.sha256,
    ).digest()
    actual = bytes.fromhex(v1_hex)
    return len(actual) == len(expected) and hmac.compare_digest(actual, expected)


@dataclass
class CallReceipt:
    """Sanitized single-request receipt (never stores secrets or local host paths)."""

    method: str
    endpoint: str
    status: int
    credits_used: int
    elapsed_ms: int
    request_id: str | None = None
    zdr_confirmed: bool | None = None
    note: str | None = None

    def to_dict(self) -> dict[str, Any]:
        out: dict[str, Any] = {
            "method": self.method,
            "endpoint": self.endpoint,
            "status": self.status,
            "credits_used": self.credits_used,
            "elapsed_ms": self.elapsed_ms,
        }
        if self.request_id:
            out["request_id"] = self.request_id
        if self.zdr_confirmed is not None:
            out["zdr_confirmed"] = self.zdr_confirmed
        if self.note:
            out["note"] = self.note
        return out


@dataclass
class ReceiptLedger:
    """Aggregates sanitized request receipts for a tool run."""

    tool: str
    calls: list[CallReceipt] = field(default_factory=list)

    @property
    def total_credits(self) -> int:
        return sum(c.credits_used for c in self.calls)

    @property
    def total_elapsed_ms(self) -> int:
        return sum(c.elapsed_ms for c in self.calls)

    def to_dict(self) -> dict[str, Any]:
        return {
            "tool": self.tool,
            "total_calls": len(self.calls),
            "total_credits_used": self.total_credits,
            "total_elapsed_ms": self.total_elapsed_ms,
            "calls": [c.to_dict() for c in self.calls],
        }

    def save(self, path: str | Path) -> None:
        atomic_write_text(path, json.dumps(self.to_dict(), indent=2) + "\n")


class ContextDevClient:
    """Thin stdlib HTTP client for Context.dev REST APIs and r./s. URL shortcuts."""

    def __init__(
        self,
        *,
        api_key: str | None = None,
        api_base: str = DEFAULT_API_BASE,
        reader_base: str = DEFAULT_READER_BASE,
        search_base: str = DEFAULT_SEARCH_BASE,
        timeout: float = 60.0,
        delay_seconds: float = 0.5,
        tool_name: str = "ctx-tools",
    ) -> None:
        self._api_key = api_key
        self.api_base = api_base.rstrip("/")
        self.reader_base = reader_base.rstrip("/")
        self.search_base = search_base.rstrip("/")
        self.timeout = timeout
        self.delay_seconds = max(0.0, delay_seconds)
        self.ledger = ReceiptLedger(tool=tool_name)
        self._last_request_monotonic: float | None = None

    @property
    def has_api_key(self) -> bool:
        return bool(self._api_key)

    def _pace(self) -> None:
        if self.delay_seconds <= 0 or self._last_request_monotonic is None:
            return
        elapsed = time.monotonic() - self._last_request_monotonic
        if elapsed < self.delay_seconds:
            time.sleep(self.delay_seconds - elapsed)

    def _headers(self, *, extra: dict[str, str] | None = None, send_auth: bool = True) -> dict[str, str]:
        headers = {"User-Agent": USER_AGENT}
        if send_auth and self._api_key:
            headers["Authorization"] = f"Bearer {self._api_key}"
        if extra:
            headers.update(extra)
        return headers

    def _parse_error_body(self, raw: bytes) -> tuple[str, str | None, str | None]:
        text = raw.decode("utf-8", errors="replace").strip()
        try:
            obj = json.loads(text)
            if isinstance(obj, dict):
                msg = obj.get("message")
                if isinstance(msg, list):
                    msg = "; ".join(str(x) for x in msg)
                return (
                    str(msg or text[:240]),
                    obj.get("error_code"),
                    obj.get("request_id"),
                )
        except json.JSONDecodeError:
            pass
        return (text[:240] or "HTTP error", None, None)

    def request_json(
        self,
        method: str,
        path: str,
        *,
        query: dict[str, Any] | None = None,
        json_body: dict[str, Any] | None = None,
        raw_body: bytes | None = None,
        extra_headers: dict[str, str] | None = None,
        send_auth: bool = True,
        expect_zdr: bool = False,
        timeout_override: float | None = None,
        note: str | None = None,
    ) -> dict[str, Any]:
        """Send an HTTP request to api.context.dev and record its credit receipt."""
        self._pace()
        url = f"{self.api_base}{path}"
        if query:
            clean_q = {k: v for k, v in query.items() if v is not None}
            if clean_q:
                url = f"{url}?{urllib.parse.urlencode(clean_q, doseq=True)}"

        headers = self._headers(extra=extra_headers, send_auth=send_auth)
        data: bytes | None = None
        if json_body is not None:
            data = json.dumps(json_body).encode("utf-8")
            headers.setdefault("Content-Type", "application/json")
        elif raw_body is not None:
            data = raw_body

        req = urllib.request.Request(url, data=data, headers=headers, method=method.upper())
        effective_timeout = self.timeout if timeout_override is None else max(1.0, timeout_override)
        t0 = time.monotonic()
        try:
            with _HTTP_OPENER.open(req, timeout=effective_timeout) as resp:
                self._last_request_monotonic = time.monotonic()
                elapsed_ms = int((self._last_request_monotonic - t0) * 1000)
                status = resp.status
                raw = resp.read()
                resp_headers = {k.lower(): v for k, v in resp.headers.items()}
        except urllib.error.HTTPError as exc:
            self._last_request_monotonic = time.monotonic()
            raw_err = exc.read()
            msg, code, req_id = self._parse_error_body(raw_err)
            req_id = req_id or (exc.headers.get("X-Request-Id") if exc.headers else None)
            retry_after_raw = exc.headers.get("Retry-After") if exc.headers else None
            retry_after = float(retry_after_raw) if retry_after_raw and retry_after_raw.isdigit() else None
            raise ContextDevError(
                f"{method.upper()} {path} failed (HTTP {exc.code}, {code or 'ERROR'}): {msg}",
                status=exc.code,
                error_code=code,
                request_id=req_id,
                retry_after=retry_after,
            ) from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            self._last_request_monotonic = time.monotonic()
            reason = getattr(exc, "reason", str(exc) or "request timed out")
            raise ContextDevError(f"Network error calling {path}: {reason}", error_code="NETWORK_ERROR") from exc

        try:
            body = json.loads(raw.decode("utf-8"))
        except json.JSONDecodeError as exc:
            raise ContextDevError(f"Non-JSON response from {path}: {raw[:160]!r}") from exc

        credits_used = 0
        header_credits = resp_headers.get("x-credits-used")
        if header_credits and header_credits.isdigit():
            credits_used = int(header_credits)
        elif isinstance(body, dict):
            km = body.get("key_metadata") or {}
            consumed = km.get("credits_consumed")
            if isinstance(consumed, (int, float)):
                credits_used = int(consumed)

        request_id = resp_headers.get("x-request-id") or (
            body.get("request_id") if isinstance(body, dict) else None
        )
        zdr_hdr = resp_headers.get("x-context-zdr")
        zdr_confirmed: bool | None = None
        if expect_zdr:
            zdr_confirmed = str(zdr_hdr).lower() == "true"
            if not zdr_confirmed:
                raise ContextDevError(
                    f"ZDR was requested on {path}, but X-Context-ZDR: true header was not confirmed.",
                    status=status,
                    error_code="ZDR_UNCONFIRMED",
                    request_id=request_id,
                )

        self.ledger.calls.append(
            CallReceipt(
                method=method.upper(),
                endpoint=path,
                status=status,
                credits_used=credits_used,
                elapsed_ms=elapsed_ms,
                request_id=request_id,
                zdr_confirmed=zdr_confirmed,
                note=note,
            )
        )
        return body

    def shortcut_get(
        self,
        kind: str,
        target: str,
        *,
        return_format: str = "markdown",
        as_json: bool = False,
        sites: list[str] | None = None,
        num: int | None = None,
        keyless: bool = True,
    ) -> tuple[str | dict[str, Any], CallReceipt]:
        """Call r.context.dev (read) or s.context.dev (search), keyless by default (0 credits)."""
        self._pace()
        headers = self._headers(send_auth=not keyless)
        if as_json:
            headers["Accept"] = "application/json"

        if kind == "read":
            clean_url = validate_public_url(target)
            url = f"{self.reader_base}/{clean_url}"
            if return_format in {"markdown", "text", "html"}:
                headers["X-Return-Format"] = return_format
            endpoint_label = "r.context.dev"
        elif kind == "search":
            q_params: list[tuple[str, str]] = [("q", target)]
            if sites:
                for site in sites:
                    q_params.append(("site", site))
            if num is not None:
                q_params.append(("num", str(num)))
            url = f"{self.search_base}/?{urllib.parse.urlencode(q_params)}"
            endpoint_label = "s.context.dev"
        else:
            raise ContextDevError(f"Unsupported shortcut kind: {kind!r}")

        req = urllib.request.Request(url, headers=headers, method="GET")
        t0 = time.monotonic()
        try:
            with _HTTP_OPENER.open(req, timeout=self.timeout) as resp:
                self._last_request_monotonic = time.monotonic()
                elapsed_ms = int((self._last_request_monotonic - t0) * 1000)
                status = resp.status
                raw = resp.read().decode("utf-8", errors="replace")
                resp_headers = {k.lower(): v for k, v in resp.headers.items()}
        except urllib.error.HTTPError as exc:
            self._last_request_monotonic = time.monotonic()
            msg, code, req_id = self._parse_error_body(exc.read())
            raise ContextDevError(
                f"{endpoint_label} failed (HTTP {exc.code}, {code or 'ERROR'}): {msg}",
                status=exc.code,
                error_code=code,
                request_id=req_id,
            ) from exc
        except (urllib.error.URLError, TimeoutError) as exc:
            self._last_request_monotonic = time.monotonic()
            reason = getattr(exc, "reason", str(exc) or "request timed out")
            raise ContextDevError(f"Network error calling {endpoint_label}: {reason}", error_code="NETWORK_ERROR") from exc

        credits_used = 0
        note = "keyless"
        if not keyless:
            hc = resp_headers.get("x-credits-used")
            if hc and hc.isdigit():
                credits_used = int(hc)
                note = "keyed"
            else:
                note = "keyed (X-Credits-Used header absent)"

        receipt = CallReceipt(
            method="GET",
            endpoint=endpoint_label,
            status=status,
            credits_used=credits_used,
            elapsed_ms=elapsed_ms,
            request_id=resp_headers.get("x-request-id"),
            note=note,
        )
        self.ledger.calls.append(receipt)

        if as_json:
            try:
                return json.loads(raw), receipt
            except json.JSONDecodeError as exc:
                raise ContextDevError(f"Expected JSON from {endpoint_label}") from exc
        return raw, receipt

    def company_search(
        self,
        query: str,
        *,
        mode: str = "fast",
        countries: list[str] | None = None,
        employees_min: int | None = None,
        employees_max: int | None = None,
        cursor: str | None = None,
        zdr: bool = False,
        tags: list[str] | None = None,
    ) -> dict[str, Any]:
        """Find companies via POST /v1/company/search (2 cr fast, 10 cr ultra, 0 cr for an empty page)."""
        if mode not in COMPANY_SEARCH_QUERY_LIMITS:
            raise ContextDevError("mode must be 'fast' or 'ultra'.")
        clean_q = query.strip()
        max_len = COMPANY_SEARCH_QUERY_LIMITS[mode]
        if not clean_q or len(clean_q) > max_len:
            raise ContextDevError(f"query must be 1 to {max_len} characters in {mode} mode.")

        filters: dict[str, Any] = {}
        if countries:
            codes = [str(c).strip().upper() for c in countries]
            bad = [c for c in codes if not _COUNTRY_CODE_RE.match(c)]
            if bad:
                raise ContextDevError(f"Countries must be two-letter ISO codes such as US, got: {bad}")
            filters["countries"] = codes
        for label, val in (("employees_min", employees_min), ("employees_max", employees_max)):
            if val is None:
                continue
            if isinstance(val, bool) or not isinstance(val, int) or val < 0:
                raise ContextDevError(f"{label} must be a whole number of 0 or more.")
            filters[label] = val
        if employees_min is not None and employees_max is not None and employees_min > employees_max:
            raise ContextDevError("employees_min must not be larger than employees_max.")

        body: dict[str, Any] = {"query": clean_q, "mode": mode}
        if filters:
            body["filters"] = filters
        if cursor is not None:
            if not cursor or len(cursor) > 64:
                raise ContextDevError("cursor must be 1 to 64 characters.")
            body["cursor"] = cursor
        if zdr:
            body["zdr"] = "enabled"
        if tags:
            if len(tags) > 20 or any(not isinstance(t, str) or not 1 <= len(t) <= 50 for t in tags):
                raise ContextDevError("tags must be up to 20 labels of 1 to 50 characters each.")
            body["tags"] = list(tags)

        return self.request_json(
            "POST",
            "/company/search",
            json_body=body,
            expect_zdr=zdr,
            timeout_override=max(self.timeout, 45.0) if mode == "ultra" else None,
            note=f"company/search ({mode})",
        )

    def parse_file_bytes(
        self,
        file_path: str | Path,
        *,
        ocr: bool = False,
        start_page: int | None = None,
        end_page: int | None = None,
        numbered_pages: bool = False,
        zdr: bool = False,
    ) -> dict[str, Any]:
        """Upload raw local file bytes to POST /v1/parse."""
        path = Path(file_path)
        if not path.is_file():
            raise ContextDevError(f"File not found: {path}")
        ext = path.suffix.lstrip(".").lower()
        if not ext:
            raise ContextDevError(f"File must have an extension (e.g., .pdf, .docx, .xlsx): {path.name}")

        if start_page is not None and start_page < 1:
            raise ContextDevError("start_page must be >= 1")
        if end_page is not None and end_page < 1:
            raise ContextDevError("end_page must be >= 1")
        if start_page is not None and end_page is not None and end_page < start_page:
            raise ContextDevError("end_page must be >= start_page")

        query: dict[str, Any] = {"extension": ext}
        if ocr:
            query["ocr"] = "true"
        if numbered_pages:
            query["includeNumberedPages"] = "true"
        if start_page is not None or end_page is not None:
            pdf_range: dict[str, int] = {}
            if start_page is not None:
                pdf_range["start"] = start_page
            if end_page is not None:
                pdf_range["end"] = end_page
            query["pdf"] = json.dumps(pdf_range, separators=(",", ":"))
        if zdr:
            query["zdr"] = "enabled"

        content_type, _ = mimetypes.guess_type(path.name)
        if not content_type:
            content_type = "application/octet-stream"

        return self.request_json(
            "POST",
            "/parse",
            query=query,
            raw_body=path.read_bytes(),
            extra_headers={"Content-Type": content_type},
            expect_zdr=zdr,
            note=f"parse .{ext}" + (" +ocr" if ocr else ""),
        )
