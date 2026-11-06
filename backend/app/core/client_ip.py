"""Working out the address a request really came from.

The direct peer is trusted. X-Forwarded-For is only read when the direct peer is one of the
configured TRUSTED_PROXIES, and then from the right: each proxy appends the address it saw, so
the first entry that isn't one of our own proxies is the client. Entries further left were
written by the client and could say anything.
"""

import ipaddress
from functools import lru_cache

from fastapi import Request

from app.core.config import get_settings

IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address


def parse_ip(value: str | None) -> IPAddress | None:
    if not value:
        return None
    try:
        ip = ipaddress.ip_address(value.strip().strip("[]"))
    except ValueError:
        return None
    if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped:  # ::ffff:1.2.3.4
        return ip.ipv4_mapped
    return ip


@lru_cache
def _trusted() -> tuple:
    return tuple(ipaddress.ip_network(p, strict=False) for p in get_settings().trusted_proxies)


def _is_proxy(ip: IPAddress) -> bool:
    return any(ip.version == n.version and ip in n for n in _trusted())


def client_ip(request: Request) -> IPAddress | None:
    peer = parse_ip(request.client.host if request.client else None)
    if peer is None or not _is_proxy(peer):
        return peer
    hops = [h for part in request.headers.getlist("x-forwarded-for") for h in part.split(",")]
    for hop in reversed(hops):
        ip = parse_ip(hop)
        if ip is None:
            return peer  # a garbled chain: fall back to what we can actually see
        if not _is_proxy(ip):
            return ip
    return peer
