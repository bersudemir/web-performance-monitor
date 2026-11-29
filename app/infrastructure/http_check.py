"""HTTP checks with DNS pinned to publicly routable addresses."""

import ipaddress
import socket
from time import perf_counter

import httpx
from httpcore._backends.sync import SyncBackend

MAX_REDIRECTS = 5
TIMEOUT_SECONDS = 10


class UnsafeAddress(ValueError):
    pass


def is_public_ip(address: ipaddress.IPv4Address | ipaddress.IPv6Address) -> bool:
    if isinstance(address, ipaddress.IPv6Address):
        if address.is_site_local or address.scope_id is not None:
            return False
        address = address.ipv4_mapped or address
    return address.is_global and not address.is_multicast and not address.is_reserved


def public_addresses(host: str, port: int) -> list[str]:
    hostname = host.lower().rstrip(".")
    if not hostname or hostname == "localhost" or hostname.endswith(".local"):
        raise UnsafeAddress("Yerel adres engellendi")
    try:
        records = socket.getaddrinfo(host, port, type=socket.SOCK_STREAM)
    except socket.gaierror as error:
        raise UnsafeAddress("DNS çözümlenemedi") from error
    addresses = list(dict.fromkeys(record[4][0] for record in records))
    if not addresses or any(not is_public_ip(ipaddress.ip_address(address)) for address in addresses):
        raise UnsafeAddress("Genel erişime açık olmayan IP engellendi")
    return addresses


class PinnedBackend(SyncBackend):
    def connect_tcp(self, host, port, timeout=None, local_address=None, socket_options=None):
        # Denetlenen IP'ye doğrudan bağlan. TLS doğrulaması özgün alan adını kullanır.
        address = public_addresses(host, port)[0]
        return super().connect_tcp(address, port, timeout, local_address, socket_options)


def check_url(url: str) -> tuple[bool, int | None, int | None, str | None]:
    started = perf_counter()
    try:
        current = httpx.URL(url)
        for hop in range(MAX_REDIRECTS + 1):
            if current.scheme not in ("http", "https") or not current.host or current.userinfo:
                raise UnsafeAddress("HTTP/HTTPS dışı veya kimlik bilgili adres engellendi")
            transport = httpx.HTTPTransport(trust_env=False, retries=0)
            # HTTPX 0.28.1 ve httpcore 1.0.9 havuzunun bağlantı katmanı.
            transport._pool._network_backend = PinnedBackend()
            with httpx.Client(transport=transport, trust_env=False, follow_redirects=False,
                              timeout=httpx.Timeout(TIMEOUT_SECONDS)) as client:
                with client.stream("GET", current) as response:
                    status = response.status_code
                    location = response.headers.get("location")
            if 300 <= status < 400 and location:
                if hop == MAX_REDIRECTS:
                    raise UnsafeAddress("Yönlendirme sınırı aşıldı")
                current = current.join(location)
                continue
            elapsed = max(0, round((perf_counter() - started) * 1000))
            error = None
            if 400 <= status < 600:
                reason = response.reason_phrase or "Yanıt hatası"
                error = f"HTTP {status}: {reason}"[:500]
            return 200 <= status < 400, status, elapsed, error
    except (UnsafeAddress, httpx.HTTPError, httpx.InvalidURL, ValueError) as error:
        return False, None, None, f"{type(error).__name__}: {error}"[:500]
