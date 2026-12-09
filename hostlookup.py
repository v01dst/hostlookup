"""hostlookup — resolve names (hosts file first, then DNS) and reverse IPs."""

import argparse
import ipaddress
import json
import os
import socket
import sys
from dataclasses import dataclass, field
from pathlib import Path

__version__ = "0.2.0"
__all__ = [
    "LookupResult", "LookupFailed", "parse_hosts_text", "default_hosts_path",
    "load_hosts", "lookup_host", "reverse_lookup", "service_name", "main",
    "__version__",
]

COMMON_SERVICES = {
    21: "ftp", 22: "ssh", 23: "telnet", 25: "smtp", 53: "dns", 80: "http",
    110: "pop3", 143: "imap", 443: "https", 445: "smb", 3306: "mysql",
    3389: "rdp", 5432: "postgresql", 6379: "redis", 8080: "http-alt",
    8443: "https-alt", 27017: "mongodb",
}


def service_name(port):
    return COMMON_SERVICES.get(int(port), "")


class LookupFailed(ValueError):
    pass


@dataclass
class LookupResult:
    query: str
    addresses: list = field(default_factory=list)
    source: str = ""          # hosts | dns | reverse
    canonical: str = ""
    error: str = ""

    def to_dict(self):
        return {"query": self.query, "addresses": list(self.addresses),
                "source": self.source, "canonical": self.canonical, "error": self.error}


def parse_hosts_text(text):
    """Parse hosts-file content into {name: [ip, ...]} (names lowercased)."""
    mapping = {}
    for raw_line in text.splitlines():
        line = raw_line.split("#", 1)[0].strip()
        if not line:
            continue
        parts = line.split()
        if len(parts) < 2:
            continue
        ip_text = parts[0]
        try:
            ipaddress.ip_address(ip_text)
        except ValueError:
            continue
        for name in parts[1:]:
            mapping.setdefault(name.lower(), [])
            if ip_text not in mapping[name.lower()]:
                mapping[name.lower()].append(ip_text)
    return mapping


def default_hosts_path():
    windows_hosts = Path(os.environ.get("SystemRoot", r"C:\Windows")) / \
        "System32" / "drivers" / "etc" / "hosts"
    if windows_hosts.exists():
        return windows_hosts
    return Path("/etc/hosts")


def load_hosts(path=None):
    hosts_path = Path(path) if path else default_hosts_path()
    try:
        return parse_hosts_text(hosts_path.read_text(encoding="utf-8", errors="replace"))
    except OSError:
        return {}


def lookup_host(name, hosts=None):
    query = str(name).strip()
    key = query.rstrip(".").lower()
    if hosts is None:
        hosts = load_hosts()
    if key in hosts:
        return LookupResult(query, list(hosts[key]), source="hosts")
    try:
        infos = socket.getaddrinfo(query, None)
    except (socket.gaierror, UnicodeError) as exc:
        raise LookupFailed(f"cannot resolve {query!r}: {exc}") from exc
    addresses = []
    canonical = ""
    for family, _type, _proto, canon, sockaddr in infos:
        ip = sockaddr[0]
        if ip not in addresses:
            addresses.append(ip)
        if canon and not canonical:
            canonical = canon
    if not addresses:
        raise LookupFailed(f"cannot resolve {query!r}: no addresses")
    return LookupResult(query, addresses, source="dns", canonical=canonical)


def reverse_lookup(address):
    query = str(address).strip()
    try:
        ipaddress.ip_address(query)
    except ValueError:
        raise LookupFailed(f"not an IP address: {query!r}") from None
    try:
        hostname, aliases, ips = socket.gethostbyaddr(query)
    except (socket.herror, socket.gaierror, UnicodeError) as exc:
        raise LookupFailed(f"no reverse entry for {query!r}: {exc}") from exc
    return LookupResult(query, list(ips), source="reverse", canonical=hostname)


def _resolve_one(query, hosts, reverse):
    try:
        ipaddress.ip_address(query)
        is_ip = True
    except ValueError:
        is_ip = False
    if reverse or is_ip:
        return reverse_lookup(query)
    return lookup_host(query, hosts=hosts)


def main(argv=None):
    p = argparse.ArgumentParser(prog="hostlookup", description=__doc__)
    p.add_argument("queries", nargs="*", help="hostnames or IP addresses")
    p.add_argument("--file", action="append", default=[],
                   help="file with one hostname/IP per line (repeatable)")
    p.add_argument("--hosts", default=None, help="hosts file to consult first (default: system)")
    p.add_argument("--reverse", action="store_true", help="reverse-lookup every query as an IP")
    p.add_argument("--json", action="store_true", help="JSON output")
    args = p.parse_args(argv)
    queries = list(args.queries)
    for list_path in args.file or []:
        try:
            for raw_line in Path(list_path).read_text(
                    encoding="utf-8", errors="replace").splitlines():
                line = raw_line.split("#", 1)[0].strip()
                if line:
                    queries.append(line)
        except OSError as exc:
            print(f"error: cannot read {list_path}: {exc}", file=sys.stderr)
            return 2
    if not queries:
        p.error("give at least one hostname/IP or --file")

    hosts = load_hosts(args.hosts)
    results = []
    failed = 0
    for query in queries:
        try:
            result = _resolve_one(query, hosts, args.reverse)
        except LookupFailed as exc:
            failed += 1
            result = LookupResult(query, [], source="", error=str(exc))
        results.append(result)
        if not args.json:
            if result.error:
                print(f"{query}: error: {result.error}", file=sys.stderr)
            else:
                suffix = f" ({result.source})" if result.source else ""
                print(f"{query} -> {', '.join(result.addresses)}{suffix}")
    if args.json:
        print(json.dumps([r.to_dict() for r in results], indent=2))
    return 1 if failed else 0


if __name__ == "__main__":
    raise SystemExit(main())
