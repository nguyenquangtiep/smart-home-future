"""Gateway endpoint policy: URL, host/port allowlist, address checks and TLS (ADR 0009, S2-05).

This module validates configuration and defines the contract S2-06 must use to connect; it opens
no socket and sends nothing.

* ``EndpointPolicy.validate_url`` turns a stored base URL (``https://ha.lan:8123``) into a
  ``ValidatedEndpoint``: scheme, host, effective port, the WebSocket URL to use and whether TLS
  is required. It refuses embedded credentials, query, fragment, non-root paths, hosts or ports
  that are not explicitly allowlisted, and plaintext outside the local/test loopback exception.
* ``EndpointPolicy.check_addresses`` validates the IP addresses a host resolved to. Every address
  must fall inside an allowlisted network and none may be unspecified, multicast, link-local
  (this includes cloud metadata 169.254.169.254) or reserved.
* ``EndpointPolicy.resolve_pinned`` resolves with an injectable resolver and returns a
  ``PinnedEndpoint``. **Contract for S2-06:** connect only to ``PinnedEndpoint.addresses`` and
  pass ``server_hostname=endpoint.host`` so TLS still verifies the certificate against the
  configured name. DNS-rebinding protection is only real once that connection path exists and
  uses the pinned addresses; S2-05 does not claim it.
* ``EndpointPolicy.tls_context`` builds a verifying ``ssl.SSLContext`` (CERT_REQUIRED, hostname
  check, optional operator CA file). There is no option to disable verification.
"""

import asyncio
import ipaddress
import socket
import ssl
from collections.abc import Awaitable, Callable, Iterable, Sequence
from dataclasses import dataclass
from pathlib import Path
from urllib.parse import urlsplit

IPAddress = ipaddress.IPv4Address | ipaddress.IPv6Address
IPNetwork = ipaddress.IPv4Network | ipaddress.IPv6Network
Resolver = Callable[[str, int], Awaitable[Sequence[str]]]

_DEFAULT_PORTS = {"http": 80, "https": 443}
_WS_SCHEMES = {"http": "ws", "https": "wss"}
WEBSOCKET_PATH = "/api/websocket"


class EndpointPolicyError(ValueError):
    """The endpoint is not allowed. ``code`` is fixed; the message never contains credentials."""

    def __init__(self, code: str, message: str) -> None:
        self.code = code
        self.detail = message
        super().__init__(f"{code}: {message}")


@dataclass(frozen=True)
class ValidatedEndpoint:
    scheme: str  # "https" or, for the local/test loopback exception only, "http"
    host: str  # lower-case ASCII host name or IP literal (no brackets)
    port: int
    tls: bool

    @property
    def websocket_url(self) -> str:
        host = f"[{self.host}]" if ":" in self.host else self.host
        return f"{_WS_SCHEMES[self.scheme]}://{host}:{self.port}{WEBSOCKET_PATH}"


@dataclass(frozen=True)
class PinnedEndpoint:
    endpoint: ValidatedEndpoint
    addresses: tuple[IPAddress, ...]

    @property
    def server_hostname(self) -> str | None:
        """Name TLS must verify (the configured host, never the pinned IP)."""
        return self.endpoint.host if self.endpoint.tls else None


def _literal_ip(host: str) -> IPAddress | None:
    try:
        return ipaddress.ip_address(host)
    except ValueError:
        return None


def is_loopback_host(host: str) -> bool:
    ip = _literal_ip(host)
    return host == "localhost" if ip is None else ip.is_loopback


def _forbidden(ip: IPAddress) -> bool:
    return ip.is_unspecified or ip.is_multicast or ip.is_link_local or ip.is_reserved


def parse_host_port(entry: str) -> tuple[str, int]:
    """``host:port`` or ``[v6]:port`` from the allowlist; the port is mandatory."""
    text = entry.strip()
    if text.startswith("["):
        host, sep, port = text[1:].partition("]:")
    else:
        host, sep, port = text.rpartition(":")
    if not sep or not host or not port.isdigit():
        raise EndpointPolicyError("ALLOWLIST_INVALID", f"{entry!r} must be host:port")
    number = int(port)
    if not 1 <= number <= 65535:
        raise EndpointPolicyError("ALLOWLIST_INVALID", f"{entry!r} has an invalid port")
    return _normal_host(host, "ALLOWLIST_INVALID"), number


def _normal_host(host: str, code: str) -> str:
    if not host.isascii() or any(c.isspace() or c in "/\\@?#" for c in host):
        raise EndpointPolicyError(code, "host must be a plain ASCII name or IP literal")
    ip = _literal_ip(host)
    return str(ip) if ip is not None else host.lower().rstrip(".")


def parse_network(entry: str) -> IPNetwork:
    try:
        network = ipaddress.ip_network(entry.strip(), strict=True)
    except ValueError:
        raise EndpointPolicyError("NETWORK_INVALID", f"{entry!r} is not a CIDR network") from None
    if network.prefixlen == 0:
        raise EndpointPolicyError("NETWORK_TOO_BROAD", f"{entry!r} would allow every address")
    first, last = network.network_address, network.broadcast_address
    if _forbidden(first) or _forbidden(last):
        raise EndpointPolicyError(
            "NETWORK_FORBIDDEN", f"{entry!r} covers link-local, multicast or reserved addresses"
        )
    return network


class EndpointPolicy:
    def __init__(
        self,
        allowed_hosts: Iterable[str] = (),
        allowed_networks: Iterable[str] = (),
        *,
        allow_insecure_local: bool = False,
        permissive: bool = False,
        ca_file: str | None = None,
    ) -> None:
        if allow_insecure_local and not permissive:
            raise EndpointPolicyError(
                "INSECURE_NOT_ALLOWED", "plaintext gateways are only allowed in local/test"
            )
        self.allowed_hosts = frozenset(parse_host_port(h) for h in allowed_hosts)
        self.allowed_networks = tuple(parse_network(n) for n in allowed_networks)
        self.allow_insecure_local = allow_insecure_local
        self.ca_file = ca_file

    @classmethod
    def from_settings(cls, settings: object) -> "EndpointPolicy":
        return cls(
            getattr(settings, "ha_allowed_hosts", ()),
            getattr(settings, "ha_allowed_networks", ()),
            allow_insecure_local=getattr(settings, "ha_allow_insecure_local", False),
            permissive=bool(getattr(settings, "permissive", False)),
            ca_file=getattr(settings, "ha_ca_file", None),
        )

    def validate_url(self, url: str | None) -> ValidatedEndpoint:
        if not url or any(c.isspace() for c in url):
            raise EndpointPolicyError("URL_INVALID", "the gateway URL is missing or malformed")
        try:
            parts = urlsplit(url)
            port = parts.port
        except ValueError:
            raise EndpointPolicyError("URL_INVALID", "the gateway URL cannot be parsed") from None
        scheme = parts.scheme.lower()
        if scheme not in _DEFAULT_PORTS:
            raise EndpointPolicyError("URL_SCHEME", "only http:// or https:// base URLs")
        if "@" in parts.netloc or parts.username is not None or parts.password is not None:
            raise EndpointPolicyError("URL_CREDENTIALS", "credentials must not be in the URL")
        if parts.query or parts.fragment or "?" in url or "#" in url:
            raise EndpointPolicyError("URL_QUERY", "query and fragment are not allowed")
        if parts.path not in ("", "/"):
            raise EndpointPolicyError("URL_PATH", "only the root URL of the gateway is allowed")
        if not parts.hostname:
            raise EndpointPolicyError("URL_INVALID", "the gateway URL has no host")
        host = _normal_host(parts.hostname, "URL_INVALID")
        effective = port if port is not None else _DEFAULT_PORTS[scheme]
        if (host, effective) not in self.allowed_hosts:
            raise EndpointPolicyError(
                "HOST_NOT_ALLOWED", "the gateway host:port is not in SMARTHOME_HA_ALLOWED_HOSTS"
            )
        tls = scheme == "https"
        if not tls and not (self.allow_insecure_local and is_loopback_host(host)):
            raise EndpointPolicyError(
                "TLS_REQUIRED",
                "https/wss is required; plaintext is only for an allowlisted loopback host "
                "with SMARTHOME_HA_ALLOW_INSECURE_LOCAL=true in local/test",
            )
        return ValidatedEndpoint(scheme=scheme, host=host, port=effective, tls=tls)

    def check_addresses(
        self, endpoint: ValidatedEndpoint, addresses: Iterable[str]
    ) -> tuple[IPAddress, ...]:
        checked: list[IPAddress] = []
        for raw in addresses:
            ip = _literal_ip(raw.split("%", 1)[0])
            if ip is None:
                raise EndpointPolicyError("ADDRESS_INVALID", "resolver returned a non-IP value")
            if isinstance(ip, ipaddress.IPv6Address) and ip.ipv4_mapped is not None:
                ip = ip.ipv4_mapped
            if _forbidden(ip):
                raise EndpointPolicyError(
                    "ADDRESS_FORBIDDEN", "the host resolves to a forbidden address class"
                )
            loopback_ok = ip.is_loopback and not endpoint.tls and self.allow_insecure_local
            if not loopback_ok and not any(ip in net for net in self.allowed_networks):
                raise EndpointPolicyError(
                    "ADDRESS_NOT_ALLOWED",
                    "the host resolves outside SMARTHOME_HA_ALLOWED_NETWORKS",
                )
            checked.append(ip)
        if not checked:
            raise EndpointPolicyError("ADDRESS_NONE", "the host did not resolve")
        return tuple(dict.fromkeys(checked))

    async def resolve_pinned(
        self, endpoint: ValidatedEndpoint, resolver: Resolver | None = None
    ) -> PinnedEndpoint:
        """Resolve and validate every address. Call again for every new connection attempt."""
        literal = _literal_ip(endpoint.host)
        if literal is not None:
            addresses: Sequence[str] = [str(literal)]
        else:
            addresses = await (resolver or _system_resolver)(endpoint.host, endpoint.port)
        return PinnedEndpoint(endpoint, self.check_addresses(endpoint, addresses))

    def tls_context(self) -> ssl.SSLContext:
        """A verifying client context. A configured CA file must exist and load."""
        cafile = self.ca_file
        if cafile is not None and not Path(cafile).is_file():
            raise EndpointPolicyError("CA_FILE_MISSING", "SMARTHOME_HA_CA_FILE does not exist")
        try:
            context = ssl.create_default_context(cafile=cafile)
        except (OSError, ssl.SSLError):
            raise EndpointPolicyError(
                "CA_FILE_INVALID", "SMARTHOME_HA_CA_FILE is unusable"
            ) from None
        context.check_hostname = True
        context.verify_mode = ssl.CERT_REQUIRED
        return context


async def _system_resolver(host: str, port: int) -> Sequence[str]:
    loop = asyncio.get_running_loop()
    infos = await loop.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    return [str(info[4][0]) for info in infos]
