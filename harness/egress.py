"""The one gate to the network.

No other module in this package opens a connection (tests/test_source_rules.py reads every module's source and fails
when one imports a network library). In the private lane the gate accepts a URL only when its host is this machine,
written literally: `localhost`, an IPv4 address in 127.0.0.0/8, or `::1`. Everything else is refused before a socket
exists. There is no DNS lookup to trick: `localhost` is rewritten to 127.0.0.1, and any other name is refused.

The gate fails closed. A URL it cannot parse, a host form it does not recognise, a redirect, a proxy setting in the
environment: each ends in EgressRefused and nothing is sent.
"""

from __future__ import annotations

import ipaddress
import urllib.error
import urllib.request
from urllib.parse import urlsplit, urlunsplit

LOOPBACK_V4 = ipaddress.ip_network("127.0.0.0/8")
LOOPBACK_V6 = ipaddress.ip_address("::1")
MAX_REPLY_BYTES = 8 * 1024 * 1024


class EgressRefused(Exception):
    """Nothing was sent. The message is fixed words plus the host, never the request body."""


def is_loopback_host(host: str) -> bool:
    """True only for `localhost` or a literal loopback address. Names are never resolved."""
    if host == "localhost":
        return True
    try:
        addr = ipaddress.ip_address(host)
    except ValueError:
        return False
    if addr.version == 4:
        return addr in LOOPBACK_V4
    return addr == LOOPBACK_V6


def check_url(url: str, allow_schemes=("http",)) -> str:
    """Return the URL to connect to (with `localhost` made literal), or raise EgressRefused."""
    if not isinstance(url, str) or not url:
        raise EgressRefused("refused: empty or non-text URL")
    if any(ch <= " " or ch == "\\" or ch == "\x7f" for ch in url):
        raise EgressRefused("refused: URL holds a space, control character or backslash")
    try:
        parts = urlsplit(url)
        host = parts.hostname
        port = parts.port
    except ValueError:
        raise EgressRefused("refused: URL does not parse") from None
    if parts.scheme not in allow_schemes:
        raise EgressRefused(f"refused: scheme {parts.scheme!r} is not allowed")
    if "@" in parts.netloc:
        raise EgressRefused("refused: URL carries user information")
    if not host:
        raise EgressRefused("refused: URL has no host")
    if "%" in host or host.endswith("."):
        raise EgressRefused("refused: host is written in a form the gate does not accept")
    # The address part must be the host and an optional port, and nothing else. Some Python versions parse
    # `[::1].collector.example` as host `::1`; it connects to this machine, but it is not a form the gate knows.
    expected = f"[{host}]" if ":" in host else host
    if port is not None:
        expected = f"{expected}:{port}"
    if parts.netloc.rpartition("@")[2].lower() != expected:      # user information has its own check above
        raise EgressRefused("refused: the address holds more than a host and a port")
    if not is_loopback_host(host):
        raise EgressRefused(f"refused: host {host!r} is not this machine")
    literal = "127.0.0.1" if host == "localhost" else host
    netloc = f"[{literal}]" if ":" in literal else literal
    if port is not None:
        netloc = f"{netloc}:{port}"
    return urlunsplit((parts.scheme, netloc, parts.path or "/", parts.query, ""))


class _NoRedirect(urllib.request.HTTPRedirectHandler):
    def redirect_request(self, req, fp, code, msg, headers, newurl):
        raise EgressRefused("refused: the server answered with a redirect, which is never followed")


def _opener() -> urllib.request.OpenerDirector:
    # ProxyHandler({}) ignores HTTP_PROXY and friends: a loopback request must never leave through a proxy.
    return urllib.request.build_opener(urllib.request.ProxyHandler({}), _NoRedirect())


def post_json(url: str, body: bytes, timeout: float = 120.0, allow_schemes=("http",)) -> bytes:
    """POST `body` as JSON to a loopback URL and return the reply's bytes. Raises EgressRefused or OSError."""
    target = check_url(url, allow_schemes)
    req = urllib.request.Request(target, data=body, method="POST", headers={"Content-Type": "application/json"})
    try:
        with _opener().open(req, timeout=timeout) as resp:
            return resp.read(MAX_REPLY_BYTES)
    except urllib.error.HTTPError as err:
        raise OSError(f"local model server answered HTTP {err.code}") from None
