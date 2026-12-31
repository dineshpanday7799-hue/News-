#!/usr/bin/env python3
"""Discover same-day Kathmandu Post articles across the public website.

This is broader than RSS, but deliberately does not claim to audit the print e-paper.
It records every page attempted and fails closed when a required listing page fails.
"""
from __future__ import annotations

import datetime as dt
import html
import json
import re
import urllib.error
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Kathmandu")
BASE = "https://kathmandupost.com"
USER_AGENT = "LoksewaNewspaperDiscovery/1.0 (+https://github.com/dineshpanday7799-hue/News-)"
TIMEOUT = 20
MAX_PAGE_BYTES = 8 * 1024 * 1024
MAX_PAGES_PER_SECTION = 4
SECTION_PATHS = (
    "national", "national/province-no-2", "national/province-no-5",
    "national/province-no-3", "national/national-security",
    "national/province-no-1", "national/gandaki-province",
    "national/karnali-province", "national/province-no-7",
    "politics", "valley", "valley/kathmandu", "valley/lalitpur",
    "valley/bhaktapur", "opinion", "opinion/columns", "opinion/as-it-is",
    "opinion/letters", "opinion/editorial", "opinion/cartoon", "money",
    "sports", "sports/cricket", "sports/football", "sports/international-sports",
    "art-culture", "art-culture/arts", "art-culture/brunch-with-the-post",
    "art-culture/movie-review", "art-culture/life--style", "art-culture/theater",
    "art-culture/art-entertainment", "art-culture/books", "art-culture/fashion",
    "health", "food", "food/recipes", "travel", "investigations",
    "climate-environment", "world", "science-technology", "interviews",
    "visual-stories", "features", "weather", "nepali-diaspora",
)
ARTICLE_PATH = re.compile(r"^/(?:[^/]+/)+20\d{2}/\d{1,2}/\d{1,2}/[^/]+/?$")


def article_date(url: str) -> str | None:
    path = urlparse(url).path
    match = re.search(r"/(20\d{2})/(\d{1,2})/(\d{1,2})/", path)
    if not match:
        return None
    try:
        return dt.date(*map(int, match.groups())).isoformat()
    except ValueError:
        return None


class LinkParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links: list[dict] = []
        self.controls: list[dict] = []
        self.script_sources: list[str] = []
        self.inline_scripts: list[str] = []
        self._inline_script_current: list[str] | None = None
        self._current: dict | None = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag.lower() == "script":
            if attrs.get("src"):
                self.script_sources.append(attrs["src"])
            else:
                self._inline_script_current = []
        class_text = str(attrs.get("class", ""))
        id_text = str(attrs.get("id", ""))
        aria_text = str(attrs.get("aria-label", ""))
        if "load" in (class_text + " " + id_text + " " + aria_text).casefold() or tag.lower() == "button":
            self.controls.append({
                "tag": tag.lower(),
                "attributes": {
                    k: str(v)[:500] for k, v in attrs.items()
                    if k in {"class", "id", "href", "rel", "onclick", "aria-label"}
                    or k.startswith("data-")
                },
            })
        if tag.lower() in {"a", "button"} and (
            attrs.get("href") or attrs.get("data-url") or attrs.get("data-href")
            or attrs.get("data-load-more-url") or attrs.get("onclick")
        ):
            self._current = {
                "href": attrs.get("href") or attrs.get("data-url") or attrs.get("data-href") or attrs.get("data-load-more-url") or "",
                "text": "",
                "rel": attrs.get("rel", ""),
                "aria_label": attrs.get("aria-label", ""),
                "onclick": attrs.get("onclick", ""),
            }

    def handle_data(self, data):
        if self._current is not None:
            self._current["text"] += data
        if self._inline_script_current is not None:
            self._inline_script_current.append(data)

    def handle_endtag(self, tag):
        if tag.lower() == "script" and self._inline_script_current is not None:
            self.inline_scripts.append("".join(self._inline_script_current))
            self._inline_script_current = None
        if tag.lower() in {"a", "button"} and self._current is not None:
            self._current["text"] = re.sub(r"\s+", " ", self._current["text"]).strip()
            if not self._current["text"]:
                self._current["text"] = self._current.get("aria_label", "")
            self.links.append(self._current)
            self._current = None


def fetch_page(url: str) -> tuple[str, int]:
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "text/html,application/xhtml+xml"}
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        body = response.read(MAX_PAGE_BYTES + 1)
        status = response.status
        final_url = response.geturl()
    if len(body) > MAX_PAGE_BYTES:
        raise ValueError("Listing page exceeded 8 MB safety limit")
    if (urlparse(final_url).hostname or "").removeprefix("www.") != "kathmandupost.com":
        raise ValueError(f"Listing page redirected outside publisher: {final_url}")
    return body.decode("utf-8", errors="replace"), status


def fetch_script_asset(url: str) -> str:
    parsed = urlparse(url)
    host = (parsed.hostname or "").lower()
    if host != "kathmandupost.com" and not host.endswith(".kathmandupost.com"):
        raise ValueError(f"Refusing non-publisher script host: {host}")
    request = urllib.request.Request(
        url, headers={"User-Agent": USER_AGENT, "Accept": "application/javascript,text/javascript,*/*"}
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        body = response.read(2 * 1024 * 1024 + 1)
        final_host = (urlparse(response.geturl()).hostname or "").lower()
    if len(body) > 2 * 1024 * 1024:
        raise ValueError("Publisher script exceeded 2 MB diagnostic limit")
    if final_host != "kathmandupost.com" and not final_host.endswith(".kathmandupost.com"):
        raise ValueError(f"Publisher script redirected outside publisher: {final_host}")
    return body.decode("utf-8", errors="replace")


def section_urls() -> list[tuple[str, str]]:
    return [("homepage", BASE + "/"), ("latest", BASE + "/latest"), ("headlines", BASE + "/headlines"), ("archive", BASE + "/archive")] + [
        (section, f"{BASE}/{section}") for section in SECTION_PATHS
    ]


def discover(today: dt.date) -> dict:
    pages = section_urls()
    page_results = []
    article_by_url: dict[str, dict] = {}
    queue = [(name, url, 0) for name, url in pages]
    visited: set[str] = set()
    script_sources: set[str] = set()

    while queue:
        name, url, depth = queue.pop(0)
        url = url.rstrip("/") if urlparse(url).path != "/" else url
        if url in visited:
            continue
        visited.add(url)
        try:
            source, status = fetch_page(url)
            parser = LinkParser()
            parser.feed(source)
            for script_src in parser.script_sources:
                script_sources.add(urljoin(url, script_src))
            pagination_controls = [
                link for link in parser.links
                if link.get("rel") == "load-more" or "load more" in link.get("text", "").casefold()
            ]
            load_more_visible = bool(re.search(r"\bload\s+more\b", source, re.I))
            page_results.append({
                "name": name, "url": url, "status": "ok",
                "http_status": status, "article_links_found": 0, "error": None,
                "pagination_control_detected": load_more_visible,
                "pagination_targets_found": len(pagination_controls),
                "pagination_unresolved": load_more_visible and not pagination_controls,
                "pagination_control_debug": parser.controls[:12],
                "script_sources": parser.script_sources[:20],
                "inline_load_more_snippets": [
                    script[max(0, match.start()-300):match.start()+3000]
                    for script in parser.inline_scripts
                    for match in list(re.finditer(r"loadMore", script, flags=re.I))[:2]
                ],
                "load_more_source_snippet": (
                    source[max(0, re.search(r"load\s+more", source, re.I).start()-350):
                           re.search(r"load\s+more", source, re.I).start()+350]
                    if re.search(r"load\s+more", source, re.I) else None
                ),
            })
            for link in parser.links:
                absolute = urljoin(url, html.unescape(link["href"]))
                parsed = urlparse(absolute)
                host = (parsed.hostname or "").removeprefix("www.")
                if host != "kathmandupost.com":
                    continue
                clean_url = absolute.split("#", 1)[0].rstrip("/")
                if ARTICLE_PATH.match(parsed.path):
                    published = article_date(clean_url)
                    if published != today.isoformat():
                        continue
                    title = html.unescape(link["text"]).strip()
                    if not title:
                        continue
                    row = article_by_url.setdefault(clean_url, {
                        "title": title, "url": clean_url,
                        "published_raw": None, "published_nepal_date": published,
                        "published_nepal_date_source": "article_url_date_path",
                        "summary": None, "discovery_sources": [],
                    })
                    if name not in row["discovery_sources"]:
                        row["discovery_sources"].append(name)
                    page_results[-1]["article_links_found"] += 1
                elif (
                    "load more" in link.get("text", "").casefold()
                    or link.get("rel") == "load-more"
                ):
                    if depth < MAX_PAGES_PER_SECTION:
                        queue.append((name + " (pagination)", absolute, depth + 1))
                    else:
                        page_results[-1]["pagination_unresolved"] = True
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            page_results.append({
                "name": name, "url": url, "status": "error",
                "http_status": None, "article_links_found": 0,
                "error": f"{type(exc).__name__}: {exc}",
            })

    load_more_script_evidence = []
    for script_url in sorted(script_sources):
        script_host = (urlparse(script_url).hostname or "").lower()
        if script_host != "kathmandupost.com" and not script_host.endswith(".kathmandupost.com"):
            continue
        try:
            js = fetch_script_asset(script_url)
            positions = [m.start() for m in re.finditer(r"loadMore", js, flags=re.I)]
            if positions:
                pos = positions[0]
                load_more_script_evidence.append({
                    "url": script_url,
                    "occurrence_count": len(positions),
                    "snippet": js[max(0, pos-700):pos+6000],
                })
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            load_more_script_evidence.append({
                "url": script_url, "error": f"{type(exc).__name__}: {exc}",
            })

    failed_pages = [p for p in page_results if p["status"] != "ok"]
    unresolved_pagination = [p for p in page_results if p.get("pagination_unresolved")]
    articles = sorted(article_by_url.values(), key=lambda x: (x["title"].casefold(), x["url"]))
    return {
        "name": "The Kathmandu Post — website listings",
        "feed_url": None,
        "required_today": True,
        "status": "ok" if not failed_pages and not unresolved_pagination and articles else "error",
        "http_status": None,
        "item_count": len(articles),
        "today_item_count": len(articles),
        "items": articles,
        "error": None if not failed_pages and not unresolved_pagination and articles else (
            f"{len(failed_pages)} required listing page(s) failed; "
            f"{len(unresolved_pagination)} page(s) have unresolved pagination; "
            f"{len(articles)} same-day article(s) discovered"
        ),
        "coverage": {
            "scope": "homepage_latest_and_primary_online_section_listing_pages",
            "print_epaper_audited": False,
            "pages_attempted": len(page_results),
            "pages_succeeded": len(page_results) - len(failed_pages),
            "pages_failed": len(failed_pages),
            "pages_with_more_content": sum(1 for p in page_results if p.get("pagination_control_detected")),
            "pagination_unresolved_pages": [p["url"] for p in unresolved_pagination],
            "pagination_script_sources": sorted(script_sources),
            "load_more_script_evidence": load_more_script_evidence,
            "article_count": len(articles),
            "coverage_complete_for_declared_online_listing_scope": not failed_pages and not unresolved_pagination and bool(articles),
            "pages": page_results,
        },
    }


def main() -> int:
    today = dt.datetime.now(TZ).date()
    report = discover(today)
    output = Path("collection-output")
    output.mkdir(parents=True, exist_ok=True)
    path = output / f"website-discovery-{today.isoformat()}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "report": str(path), "status": report["status"],
        "article_count": report["item_count"],
        "pages_attempted": report["coverage"]["pages_attempted"],
        "pages_succeeded": report["coverage"]["pages_succeeded"],
        "pages_failed": report["coverage"]["pages_failed"],
        "print_epaper_audited": False,
    }, ensure_ascii=False, indent=2))
    return 0 if report["status"] == "ok" else 1


if __name__ == "__main__":
    raise SystemExit(main())
