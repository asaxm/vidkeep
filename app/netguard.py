"""Server-side request forgery (SSRF) protection.

Two layers:
1. ``validate_user_url`` rejects obviously unsafe links before any work starts.
2. ``install_guard`` patches ``socket.getaddrinfo`` for the whole process so that *every*
   outbound connection made by Python code (yt-dlp extraction, media and fragment
   downloads, redirects, thumbnail fetches) can only reach public internet addresses.
   Because the check happens at connect-time resolution, DNS rebinding and redirects to
   localhost / private ranges / cloud metadata (169.254.169.254, fd00:ec2::254, ...) fail.

FFmpeg is never given a network URL (yt-dlp's native downloaders fetch everything), so the
guard covers all media traffic.
"""
from __future__ import annotations

import ipaddress
import socket
import threading
import urllib.parse

MAX_URL_LEN = 2048
_BLOCKED_SUFFIXES = (".localhost", ".local", ".internal", ".home.arpa", ".lan", ".intranet", ".corp")
_BLOCKED_HOSTS = {"localhost", "metadata", "metadata.google.internal", "instance-data"}


class BlockedAddressError(socket.gaierror):
    """Raised when a hostname resolves only to non-public addresses."""


class UrlRejected(ValueError):
    def __init__(self, code: str):
        super().__init__(code)
        self.code = code


def is_public_ip(value: str) -> bool:
    try:
        ip = ipaddress.ip_address(value.split("%", 1)[0])
    except ValueError:
        return False
    if isinstance(ip, ipaddress.IPv6Address):
        mapped = ip.ipv4_mapped or ip.sixtofour
        if mapped is not None:
            ip = mapped
        elif ip.teredo:
            return False
    return bool(ip.is_global) and not ip.is_multicast and not ip.is_reserved and not ip.is_unspecified


_orig_getaddrinfo = socket.getaddrinfo
_installed = False
_lock = threading.Lock()
_allowed_hosts: set[str] = set()


def _guarded_getaddrinfo(host, port, family=0, type=0, proto=0, flags=0):  # noqa: A002
    results = _orig_getaddrinfo(host, port, family, type, proto, flags)
    if host is None or (flags & socket.AI_PASSIVE):
        return results  # local bind, not an outbound connection
    name = host.decode() if isinstance(host, bytes) else str(host)
    if name.lower() in _allowed_hosts:
        return results
    safe = [r for r in results if is_public_ip(r[4][0])]
    if not safe:
        raise BlockedAddressError(socket.EAI_NONAME, "destination address is not allowed")
    return safe


def install_guard(allow_hosts: set[str] | None = None) -> None:
    """Patch the process resolver. ``allow_hosts`` exempts operator-configured hosts
    (for example a proxy given in PROXY_URL)."""
    global _installed
    with _lock:
        if allow_hosts:
            _allowed_hosts.update(h.lower() for h in allow_hosts if h)
        if not _installed:
            socket.getaddrinfo = _guarded_getaddrinfo
            _installed = True


def _resolve_all(host: str) -> list[str]:
    infos = _orig_getaddrinfo(host, 443, 0, socket.SOCK_STREAM)
    return [i[4][0] for i in infos]


def validate_user_url(raw: str, resolve: bool = True) -> str:
    """Return a normalised http(s) URL or raise UrlRejected with an error code."""
    if not isinstance(raw, str):
        raise UrlRejected("invalid_url")
    url = raw.strip()
    # Users often paste text around the link ("Check this out https://...")
    for token in url.split():
        if token.lower().startswith(("http://", "https://")):
            url = token
            break
    if not url or len(url) > MAX_URL_LEN or any(c in url for c in "\r\n\t\x00 "):
        raise UrlRejected("invalid_url")
    if "://" not in url:
        url = "https://" + url
    try:
        parts = urllib.parse.urlsplit(url)
    except ValueError as exc:
        raise UrlRejected("invalid_url") from exc
    if parts.scheme.lower() not in {"http", "https"}:
        raise UrlRejected("invalid_url")
    if parts.username or parts.password or "@" in parts.netloc:
        raise UrlRejected("invalid_url")
    host = (parts.hostname or "").strip(".").lower()
    if host in _BLOCKED_HOSTS or host.endswith(_BLOCKED_SUFFIXES):
        raise UrlRejected("blocked_destination")
    if not host or "." not in host and not _looks_like_ip(host) and not host.isdigit():
        raise UrlRejected("invalid_url")
    try:
        port = parts.port
    except ValueError as exc:
        raise UrlRejected("invalid_url") from exc
    if port not in (None, 80, 443):
        raise UrlRejected("blocked_destination")
    if host in _BLOCKED_HOSTS or host.endswith(_BLOCKED_SUFFIXES):
        raise UrlRejected("blocked_destination")
    if _looks_like_ip(host):
        if not is_public_ip(host):
            raise UrlRejected("blocked_destination")
    elif _is_numeric_trick(host):
        raise UrlRejected("blocked_destination")
    if resolve:
        try:
            addrs = _resolve_all(host)
        except OSError as exc:
            raise UrlRejected("dns_failed") from exc
        if not addrs or not any(is_public_ip(a) for a in addrs):
            raise UrlRejected("blocked_destination")
    return urllib.parse.urlunsplit((parts.scheme.lower(), parts.netloc.lower(), parts.path, parts.query, parts.fragment))


def _looks_like_ip(host: str) -> bool:
    try:
        ipaddress.ip_address(host.strip("[]"))
        return True
    except ValueError:
        return False


def _is_numeric_trick(host: str) -> bool:
    """Catch hosts like ``2130706433``, ``0x7f.1`` or ``127.1`` that C resolvers turn into IPs."""
    labels = host.split(".")
    if all(_numeric_label(lbl) for lbl in labels):
        return True
    return False


def _numeric_label(label: str) -> bool:
    if not label:
        return False
    low = label.lower()
    if low.startswith("0x"):
        return all(c in "0123456789abcdef" for c in low[2:]) and len(low) > 2
    return low.isdigit()
