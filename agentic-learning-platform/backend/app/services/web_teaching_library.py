"""Discover educational references through an operator-configured SearXNG instance."""

from hashlib import sha256
from html import unescape
import re
from urllib.parse import urlsplit

import httpx

from ..contracts.models import SourceReference
from .knowledge_service import Material, MaterialQuery, MaterialResult

ACADEMIC_SUFFIXES = (
    "edu", "edu.au", "ac.uk", "ac.jp", "ac.in", "ac.nz",
    "cambridge.org", "oup.com", "mitpress.mit.edu", "springer.com",
    "openstax.org", "open.umn.edu", "books.google.com",
)
SEARCH_TIMEOUT = 4.0
SEARCH_BUDGET = 2 * SEARCH_TIMEOUT
MAX_RESULTS = 10


def plain_text(value: object, limit: int) -> str:
    if not isinstance(value, str):
        return ""
    return " ".join(re.sub(r"<[^>]*>", " ", unescape(value)).split())[:limit]


def public_url(value: object) -> tuple[str, str] | None:
    if not isinstance(value, str) or any(character.isspace() for character in value):
        return None
    try:
        url = urlsplit(value)
        host = url.hostname
        if url.scheme not in {"http", "https"} or not host or url.username or url.password or url.port is not None:
            return None
    except ValueError:
        return None
    if not re.fullmatch(r"[a-z0-9.-]+\.[a-z][a-z0-9-]*", host) or host.endswith((".local", ".internal", ".localhost")):
        return None
    return url._replace(netloc=host, fragment="").geturl(), host


class WebTeachingLibrary:
    def __init__(self, endpoint: str):
        self.endpoint = endpoint

    def _results(self, text: str) -> list[dict] | None:
        try:
            response = httpx.get(
                self.endpoint, params={"q": text, "format": "json", "safesearch": 1}, timeout=SEARCH_TIMEOUT,
            )
            response.raise_for_status()
            payload = response.json()
        except (httpx.HTTPError, httpx.InvalidURL, ValueError):
            return None
        results = payload.get("results") if isinstance(payload, dict) else None
        if not isinstance(results, list) or (not results and payload.get("unresponsive_engines")):
            return None
        return [result for result in results[:40] if isinstance(result, dict)]

    def lookup(self, query: MaterialQuery) -> MaterialResult:
        topic = plain_text(query.topic, 300)
        if not topic:
            return MaterialResult(status="insufficient_coverage")
        pinned = {
            location[0]: reference
            for reference in query.source_references
            if reference.source_id in query.source_ids and (location := public_url(reference.url))
        }
        if query.source_ids and not pinned:
            return MaterialResult(status="insufficient_coverage")
        if pinned:
            hosts = list(dict.fromkeys(urlsplit(url).hostname for url in pinned))
            queries = [f"site:{host} {topic}" for host in hosts[:2]]
        else:
            queries = [f"{topic} university course lecture textbook", f"{topic} tutorial documentation"]

        found: dict[str, Material] = {}
        search_failed = False
        for text in queries:
            results = self._results(text)
            if results is None:
                search_failed = True
                continue
            for result in results:
                location = public_url(result.get("url"))
                snippet = plain_text(result.get("content"), 700)
                title = plain_text(result.get("title"), 250)
                if location is None or not snippet or not title:
                    continue
                url, host = location
                if url in found or (pinned and url not in pinned):
                    continue
                priority = 1 if any(host == domain or host.endswith("." + domain) for domain in ACADEMIC_SUFFIXES) else 2
                reference = pinned.get(url) or SourceReference(
                    source_id="web-" + sha256(url.encode()).hexdigest()[:24],
                    title=title, institution=host, url=url, locator="Search result excerpt",
                )
                found[url] = Material(
                    source=reference, coverage_summary=snippet,
                    source_priority=priority, material_kind="web_snippet",
                )

        if not found:
            return MaterialResult(status="unavailable" if search_failed else "insufficient_coverage")
        materials = sorted(found.values(), key=lambda item: item.source_priority)
        # Leave room for topic-specific documentation even when academic results fill the first page.
        selected = [item for item in materials if item.source_priority == 1][:6]
        return MaterialResult(status="found", materials=tuple(
            selected + [item for item in materials if item.source_priority == 2][:MAX_RESULTS - len(selected)],
        ))
