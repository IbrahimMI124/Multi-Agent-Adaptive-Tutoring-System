"""Read bounded excerpts from public HTTPS pages returned by the teaching search."""

from html.parser import HTMLParser
from http.client import HTTPException, HTTPSConnection
from ipaddress import IPv4Address
import re
import socket
import ssl
from time import monotonic
from urllib.parse import urljoin, urlsplit

PAGE_TIMEOUT = 4.0
MAX_BYTES = 320_000
MAX_EXCERPT = 2400
TLS_CONTEXT = ssl.create_default_context()
SKIP = frozenset({"aside", "footer", "head", "nav", "noscript", "script", "style", "template", "svg"})
BLOCK = frozenset({"article", "blockquote", "dd", "div", "h1", "h2", "h3", "li", "main", "p", "pre", "section", "td"})
WORDS = re.compile(r"[a-z\d]{4,}")


class PageText(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.parts: list[str] = []
        self.blocks: list[str] = []
        self.skipped: list[str] = []

    def handle_starttag(self, tag, attrs):
        if tag in BLOCK or tag in SKIP:
            self.flush()
        if tag in SKIP:
            self.skipped.append(tag)

    def handle_endtag(self, tag):
        if tag in BLOCK:
            self.flush()
        if self.skipped and tag == self.skipped[-1]:
            self.skipped.pop()

    def handle_data(self, data):
        if not self.skipped:
            self.parts.append(data)

    def flush(self):
        block = " ".join("".join(self.parts).split())
        if len(block) >= 65:
            self.blocks.append(block[:720])
        self.parts.clear()

    def excerpt(self, topic: str) -> str | None:
        self.flush()
        terms = set(WORDS.findall(topic.lower()))
        ranked = []
        for index, block in enumerate(dict.fromkeys(self.blocks)):
            hits = len(terms.intersection(WORDS.findall(block.lower())))
            if hits:
                ranked.append((hits, index, block))
        ranked.sort(key=lambda entry: (-entry[0], entry[1]))
        return "\n\n".join(entry[2] for entry in sorted(ranked[:5], key=lambda entry: entry[1]))[:MAX_EXCERPT] or None


def _public_ipv4(host: str) -> str | None:
    # Pin the socket to an address checked here. A later DNS response cannot change its destination.
    records = socket.getaddrinfo(host, 443, socket.AF_INET, socket.SOCK_STREAM)
    addresses = [IPv4Address(record[4][0]) for record in records]
    if not addresses or any(not address.is_global or address.is_multicast for address in addresses):
        return None
    return str(addresses[0])


def read_public_excerpt(url: str, topic: str) -> str | None:
    deadline = monotonic() + PAGE_TIMEOUT
    try:
        for _ in range(3):
            parsed = urlsplit(url)
            host = parsed.hostname
            if (
                parsed.scheme != "https" or not host or parsed.port is not None
                or parsed.username is not None or parsed.password is not None
                or not re.fullmatch(r"[a-z0-9.-]+\.[a-z][a-z0-9-]*", host)
                or host.endswith((".local", ".internal", ".localhost"))
            ):
                return None
            address = _public_ipv4(host)
            if address is None or monotonic() >= deadline:
                return None
            connection = HTTPSConnection(host, timeout=deadline - monotonic(), context=TLS_CONTEXT)
            try:
                with socket.create_connection((address, 443), timeout=connection.timeout) as raw:
                    raw.settimeout(max(.001, deadline - monotonic()))
                    with TLS_CONTEXT.wrap_socket(raw, server_hostname=host) as secured:
                        secured.settimeout(max(.001, deadline - monotonic()))
                        connection.sock = secured
                        target = parsed.path or "/"
                        if parsed.query:
                            target += "?" + parsed.query
                        connection.request("GET", target, headers={
                            "Accept": "text/html", "Accept-Encoding": "identity",
                            "User-Agent": "AdaptiveTutoring/1.0 (public educational excerpts)",
                        })
                        response = connection.getresponse()
                        if response.status in (301, 302, 303, 307, 308) and response.getheader("Location"):
                            url = urljoin(url, response.getheader("Location"))
                            continue
                        content_type = response.headers.get_content_type()
                        if response.status != 200 or content_type != "text/html":
                            return None
                        if response.getheader("Content-Encoding", "identity").lower() != "identity":
                            return None
                        data = bytearray()
                        while len(data) < MAX_BYTES:
                            remaining = deadline - monotonic()
                            if remaining <= 0:
                                break
                            secured.settimeout(remaining)
                            chunk = response.read1(min(8192, MAX_BYTES - len(data)))
                            if not chunk:
                                break
                            data.extend(chunk)
                        parser = PageText()
                        parser.feed(data.decode(response.headers.get_content_charset() or "utf-8", errors="replace"))
                        return parser.excerpt(topic)
            finally:
                connection.close()
    except (OSError, HTTPException, UnicodeError, ValueError, LookupError):
        return None
    return None
