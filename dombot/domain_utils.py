"""URL → clean domain canonicalization. No external dependencies."""

from urllib.parse import urlsplit

_MULTI_PART_SUFFIXES = {
    "co.uk", "org.uk", "gov.uk", "ac.uk", "net.uk",
    "co.jp", "or.jp", "ne.jp", "ac.jp",
    "com.au", "net.au", "org.au",
    "co.nz", "net.nz", "org.nz",
    "co.kr", "or.kr",
    "co.in", "net.in", "org.in",
    "com.br", "net.br", "org.br",
    "co.za",
    "com.mx",
    "co.il",
    "com.sg",
    "com.hk",
    "com.tw",
    "co.th",
}


def _extract_host(raw: str) -> str:
    raw = raw.strip().lower()
    parsed = urlsplit(raw)
    if parsed.hostname:
        return parsed.hostname
    parsed = urlsplit("https://" + raw)
    if parsed.hostname:
        return parsed.hostname
    part = raw.split("/")[0].split(":")[0]
    return part


def _is_ip_address(host: str) -> bool:
    if host.startswith("["):
        return True
    parts = host.split(".")
    if len(parts) != 4:
        return False
    return all(p.isdigit() and 0 <= int(p) <= 255 for p in parts)


def _registrable_domain(host: str) -> str:
    if _is_ip_address(host) or host == "localhost":
        return host
    if host.startswith("www."):
        host = host[4:]
    labels = host.split(".")
    if len(labels) <= 1:
        return host
    suffix = f"{labels[-2]}.{labels[-1]}"
    if suffix in _MULTI_PART_SUFFIXES and len(labels) >= 3:
        return ".".join(labels[-3:])
    return ".".join(labels[-2:])


def canonicalize_domain(domain_or_url: str) -> str:
    if not domain_or_url or not domain_or_url.strip():
        return ""
    host = _extract_host(domain_or_url)
    if not host:
        return ""
    return _registrable_domain(host)
