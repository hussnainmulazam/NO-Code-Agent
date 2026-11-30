import ipaddress
import os
import socket
from typing import Any, Callable
from urllib.parse import urljoin, urlparse

import httpx

MAX_RESPONSE_BYTES = 512 * 1024  # 512 KB
DEFAULT_TIMEOUT_SECONDS = 10.0
MAX_REDIRECTS = 2


class HttpToolError(RuntimeError):
    pass


def get_allowed_domains(explicit_allowlist: list[str] | None = None) -> set[str]:
    if explicit_allowlist is not None:
        return {d.strip().lower() for d in explicit_allowlist if d.strip()}
    raw = os.getenv("HTTP_DOMAIN_ALLOWLIST", "")
    return {d.strip().lower() for d in raw.split(",") if d.strip()}


def _is_blocked_ip(ip_str: str) -> bool:
    ip = ipaddress.ip_address(ip_str)
    return (
        ip.is_private
        or ip.is_loopback
        or ip.is_link_local
        or ip.is_multicast
        or ip.is_reserved
        or ip.is_unspecified
    )


def validate_url_and_ssrf(
    url: str,
    allowlist: set[str],
    resolver: Callable[..., list] = socket.getaddrinfo,
) -> str:
    parsed = urlparse(url)
    if parsed.scheme not in ("https", "http"):
        raise HttpToolError("Only http and https URLs are allowed.")
    host = (parsed.hostname or "").lower()
    if not host:
        raise HttpToolError("URL is missing a hostname.")

    if not allowlist or host not in allowlist:
        raise HttpToolError(f"Domain '{host}' is not in the HTTP allowlist.")

    # Direct IP literal check
    try:
        if _is_blocked_ip(host):
            raise HttpToolError("Blocked internal or private IP address.")
    except ValueError:
        pass

    try:
        addr_info = resolver(host, parsed.port or (443 if parsed.scheme == "https" else 80))
    except socket.gaierror as exc:
        raise HttpToolError(f"Could not resolve hostname '{host}'.") from exc

    for entry in addr_info:
        ip_str = entry[4][0]
        if _is_blocked_ip(ip_str):
            raise HttpToolError("Blocked internal or private IP address.")

    return url


def execute_http_request(
    method: str,
    url: str,
    headers: dict[str, str] | None = None,
    body: dict[str, Any] | str | None = None,
    allowlist: list[str] | None = None,
    resolver: Callable[..., list] = socket.getaddrinfo,
    request_fn: Callable[..., httpx.Response] | None = None,
    timeout_seconds: float = DEFAULT_TIMEOUT_SECONDS,
    max_bytes: int = MAX_RESPONSE_BYTES,
) -> dict[str, Any]:
    allowed = get_allowed_domains(allowlist)
    current_url = validate_url_and_ssrf(url, allowed, resolver=resolver)

    def _default_req(m: str, u: str, **kw: Any) -> httpx.Response:
        return httpx.request(m, u, follow_redirects=False, **kw)

    do_req = request_fn or _default_req

    for _ in range(MAX_REDIRECTS + 1):
        kwargs: dict[str, Any] = {
            "headers": headers or {},
            "timeout": timeout_seconds,
        }
        if isinstance(body, dict):
            kwargs["json"] = body
        elif isinstance(body, str):
            kwargs["content"] = body

        resp = do_req(method, current_url, **kwargs)
        if resp.status_code in (301, 302, 303, 307, 308):
            location = resp.headers.get("location")
            if not location:
                raise HttpToolError("Redirect response missing Location header.")
            next_url = urljoin(current_url, location)
            current_url = validate_url_and_ssrf(next_url, allowed, resolver=resolver)
            continue

        raw_bytes = resp.content[: max_bytes + 1]
        if len(raw_bytes) > max_bytes:
            raise HttpToolError("HTTP response exceeded maximum allowed size.")

        return {
            "status_code": resp.status_code,
            "body": raw_bytes.decode("utf-8", errors="replace"),
        }

    raise HttpToolError("HTTP request exceeded maximum redirect limit.")
