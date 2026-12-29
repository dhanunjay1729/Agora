"""Small HTTPS crawler transport. Pin validated addresses and never follow redirects blindly."""

import ipaddress
import re
import socket
import time
from http.client import HTTPException, HTTPSConnection
from urllib.parse import urljoin, urlsplit
from urllib.robotparser import RobotFileParser

MAX_BYTES = 5_000_000
AGENT = "AgoraResearch"


def canonical(url):
    if len(url) > 4096 or re.search(r"[\s\\\x00-\x1f]", url):
        raise ValueError("Invalid URL")
    p = urlsplit(url)
    host = p.hostname or ""
    if (
        p.scheme not in ("http", "https")
        or p.username is not None
        or p.port not in (None, 443)
        or not re.fullmatch(r"[a-z0-9.-]+", host)
        or "." not in host
    ):
        raise ValueError("Expected public HTTPS site")
    return p._replace(scheme="https", netloc=host, path=p.path or "/", fragment="").geturl()


def address(host):
    for entry in socket.getaddrinfo(host, 443, type=socket.SOCK_STREAM):
        ip = ipaddress.ip_address(entry[4][0])
        if ip.is_global and not ip.is_multicast and not ip.is_reserved:
            return str(ip)
    raise ValueError("No public address")


def request(url):
    p = urlsplit(url)
    ip = address(p.hostname)
    conn = HTTPSConnection(p.hostname, timeout=20)
    # Keep TLS hostname verification and SNI while pinning the actual connection.
    conn._create_connection = lambda addr, timeout, source: socket.create_connection(
        (ip, 443), timeout
    )
    try:
        conn.request(
            "GET",
            p.path + ("?" + p.query if p.query else ""),
            headers={"User-Agent": AGENT, "Accept-Encoding": "identity"},
        )
        with conn.getresponse() as response:
            body = response.read(MAX_BYTES + 1)
            if len(body) > MAX_BYTES or response.length:
                raise ValueError("Oversized or incomplete response")
            return response.status, response.headers, body
    except HTTPException as exc:
        raise ValueError("HTTP failure") from exc
    finally:
        conn.close()


class Web:
    def __init__(self):
        self.rules = {}
        self.last = {}

    def __call__(self, url):
        host = urlsplit(url).netloc
        if host not in self.rules:
            status, _, raw = request(f"https://{host}/robots.txt")
            if status not in (200, 404):
                raise ValueError(f"robots.txt HTTP {status}")
            policy = RobotFileParser()
            policy.parse(raw.decode(errors="replace").splitlines() if status == 200 else [])
            self.rules[host] = policy
            self.last[host] = time.monotonic()
        rules = self.rules[host]
        for _ in range(4):
            if not rules.can_fetch(AGENT, url):
                raise ValueError("robots.txt denied")
            delay = rules.crawl_delay(AGENT) or 1
            if delay > 30:
                raise ValueError("Long crawl delay, defer host")
            time.sleep(max(0, self.last[host] + delay - time.monotonic()))
            self.last[host] = time.monotonic()
            status, headers, raw = request(url)
            if status in (301, 302, 303, 307, 308) and headers.get("Location"):
                url = canonical(urljoin(url, headers["Location"]))
                if urlsplit(url).netloc != host:
                    raise ValueError("Cross-host redirect")
                continue
            if status != 200:
                raise ValueError(f"HTTP {status}")
            return raw, headers.get("Content-Type", "")
        raise ValueError("Redirect limit")
