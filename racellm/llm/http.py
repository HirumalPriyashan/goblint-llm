"""JSON over HTTPS with retries on rate limits, server errors and dropped connections."""

from __future__ import annotations

import json
import os
import random
import socket
import ssl
import time
import urllib.error
import urllib.request
from typing import Optional

from racellm.llm.errors import LLMError
from racellm.llm.settings import Endpoint

USER_AGENT = "racellm/0.1 (course project harness)"
RETRY_STATUS = {408, 409, 425, 429, 500, 502, 503, 504}


def _ssl_context() -> ssl.SSLContext:
    """python.org macOS builds ship without CA certificates; fall back to certifi or a system bundle."""
    ctx = ssl.create_default_context()
    if ctx.cert_store_stats().get("x509_ca"):
        return ctx
    try:
        import certifi
        return ssl.create_default_context(cafile=certifi.where())
    except ImportError:
        pass
    for bundle in ("/etc/ssl/cert.pem", "/etc/ssl/certs/ca-certificates.crt", "/etc/pki/tls/certs/ca-bundle.crt"):
        if os.path.exists(bundle):
            return ssl.create_default_context(cafile=bundle)
    return ctx


SSL_CONTEXT = _ssl_context()


def _redact(text: str, ep: Endpoint) -> str:
    return text.replace(ep.api_key, "***") if ep.api_key else text


def _backoff(attempt: int, retry_after: Optional[str]) -> float:
    if retry_after and retry_after.isdigit():
        return min(float(retry_after), 60.0)
    return min(2.0 ** attempt + random.random(), 60.0)


def request_json(ep: Endpoint, method: str, path: str, payload: Optional[dict] = None) -> dict:
    ep.check()
    url = ep.url(path)
    data = json.dumps(payload).encode() if payload is not None else None
    headers = {"Authorization": f"Bearer {ep.api_key}", "Accept": "application/json", "User-Agent": USER_AGENT}
    if data is not None:
        headers["Content-Type"] = "application/json"
    last = ""
    for attempt in range(ep.retries + 1):
        request = urllib.request.Request(url, data=data, method=method, headers=headers)
        try:
            with urllib.request.urlopen(request, timeout=ep.timeout, context=SSL_CONTEXT) as response:
                return json.load(response)
        except urllib.error.HTTPError as exc:
            body = exc.read().decode("utf-8", "replace")[:500]
            last = f"HTTP {exc.code} from {url}: {body}"
            if exc.code not in RETRY_STATUS:
                break
            wait = _backoff(attempt, exc.headers.get("Retry-After"))
        except (urllib.error.URLError, socket.timeout, ConnectionError, TimeoutError) as exc:
            last = f"can't reach {url}: {getattr(exc, 'reason', exc)}"
            wait = _backoff(attempt, None)
        except json.JSONDecodeError:
            last = f"non-JSON reply from {url}"
            wait = _backoff(attempt, None)
        if attempt < ep.retries:
            time.sleep(wait)
    raise LLMError(_redact(last, ep))
