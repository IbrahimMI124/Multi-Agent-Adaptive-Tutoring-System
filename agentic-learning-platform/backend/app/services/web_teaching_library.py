"""Discover educational references through an operator-configured SearXNG instance."""

from concurrent.futures import ThreadPoolExecutor
from hashlib import sha256
from html import unescape
from itertools import zip_longest
import re
from urllib.parse import urlsplit

import httpx

from ..contracts.models import SourceReference
from .knowledge_service import Material, MaterialQuery, MaterialResult
from .public_page import PAGE_TIMEOUT, read_public_excerpt

ACADEMIC_SUFFIXES = (
    "edu", "edu.au", "ac.uk", "ac.jp", "ac.in", "ac.nz",
    "cambridge.org", "oup.com", "mitpress.mit.edu", "springer.com",
    "openstax.org", "open.umn.edu", "books.google.com",
)
SEARCH_TIMEOUT = 4.0
SEARCH_BUDGET = SEARCH_TIMEOUT + PAGE_TIMEOUT
MAX_RESULTS = 16
MAX_PAGES = 6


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
            queries = [f"site:{host} {topic}" for host in hosts[:3]]
            page_reads = self._read_pages({url: topic for url in pinned})
        else:
            milestones = list(dict.fromkeys(plain_text(value, 130) for value in query.related_topics))
            queries = [f"{topic} university course lecture textbook", f"{topic} tutorial documentation"]
            queries.extend(f"{milestone} lecture open textbook" for milestone in milestones[:5] if milestone)
            page_reads = {}
        found: dict[str, Material] = {
            url: Material(source=pinned[url], coverage_summary=excerpt, material_kind="web_page")
            for url, excerpt in page_reads.items()
        }
        if pinned and len(found) == len(pinned):
            return MaterialResult(status="found", materials=tuple(found.values()))

        with ThreadPoolExecutor(max_workers=len(queries)) as pool:
            batches = list(pool.map(self._results, queries))
        search_failed = None in batches
        source_topics: dict[str, str] = {}
        ranked = [
            [(result, text) for result in batch or []]
            for text, batch in zip(queries, batches)
        ]
        # Take results from every milestone before descending further through a broad query.
        for row in zip_longest(*ranked):
            for hit in row:
                if hit is None:
                    continue
                result, text = hit
                location = public_url(result.get("url"))
                snippet = plain_text(result.get("content"), 700)
                title = plain_text(result.get("title"), 250)
                if location is None or not title:
                    continue
                url, host = location
                if url in found or (pinned and url not in pinned):
                    continue
                source_topics[url] = text
                priority = 1 if any(host == domain or host.endswith("." + domain) for domain in ACADEMIC_SUFFIXES) else 2
                reference = pinned.get(url) or SourceReference(
                    source_id="web-" + sha256(url.encode()).hexdigest()[:24],
                    title=title, institution=host, url=url, locator="Search result excerpt",
                )
                found[url] = Material(
                    source=reference, coverage_summary=snippet,
                    source_priority=priority, material_kind="web_snippet",
                )

        materials = sorted(found.values(), key=lambda item: (item.material_kind != "web_page", item.source_priority))
        if not pinned:
            academic = [item for item in materials if item.source_priority == 1]
            other = [item for item in materials if item.source_priority == 2]
            selected = academic[:12] + other[:MAX_RESULTS - min(len(academic), 12)]
            page_reads = self._read_pages({
                item.source.url: source_topics[item.source.url]
                for item in (*academic[:4], *other[:2], *selected)
            })
            materials = [
                item.model_copy(update={
                    "coverage_summary": page_reads[item.source.url], "material_kind": "web_page",
                    "source": item.source.model_copy(update={"locator": "Public page excerpt"}),
                })
                if item.source.url in page_reads else item
                for item in selected
            ]
        usable = tuple(item for item in materials if item.coverage_summary)
        if not usable:
            return MaterialResult(status="unavailable" if search_failed else "insufficient_coverage")
        return MaterialResult(status="found", materials=usable)

    @staticmethod
    def _read_pages(candidates: dict[str, str]) -> dict[str, str]:
        urls = tuple(candidates)[:MAX_PAGES]
        if not urls:
            return {}
        with ThreadPoolExecutor(max_workers=len(urls)) as pool:
            excerpts = pool.map(read_public_excerpt, urls, (candidates[url] for url in urls))
            return {url: excerpt for url, excerpt in zip(urls, excerpts) if excerpt}
