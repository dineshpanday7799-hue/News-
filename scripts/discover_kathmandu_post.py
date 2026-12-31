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
# These section pages include a global "What's News" module before their own archive.
# Their own article URL prefixes differ from the section-page URL.
SECTION_ARTICLE_PREFIX_OVERRIDES = {
    "/opinion/as-it-is": "/as-it-is/",
    "/opinion/cartoon": "/cartoon/",
}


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
        self.load_more_link_index: int | None = None
        self.heading_markers: list[dict] = []
        self._heading_current: dict | None = None
        self._current: dict | None = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        class_text = str(attrs.get("class", ""))
        id_text = str(attrs.get("id", ""))
        aria_text = str(attrs.get("aria-label", ""))
        if "load-more" in class_text.casefold() or "load more" in aria_text.casefold():
            if self.load_more_link_index is None:
                self.load_more_link_index = len(self.links)
        if tag.lower() in {"h1", "h2", "h3", "h4"}:
            self._heading_current = {"tag": tag.lower(), "text": ""}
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
        if self._heading_current is not None:
            self._heading_current["text"] += data

    def handle_endtag(self, tag):
        if tag.lower() in {"h1", "h2", "h3", "h4"} and self._heading_current is not None:
            heading_text = re.sub(r"\s+", " ", self._heading_current["text"]).strip()
            self.heading_markers.append({"text": heading_text, "link_index": len(self.links)})
            self._heading_current = None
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


def section_urls() -> list[tuple[str, str]]:
    return [("homepage", BASE + "/"), ("latest", BASE + "/latest"), ("headlines", BASE + "/headlines"), ("archive", BASE + "/archive")] + [
        (section, f"{BASE}/{section}") for section in SECTION_PATHS
    ]


def discover(today: dt.date) -> dict:
    pages = section_urls()
    page_results = []
    article_by_url: dict[str, dict] = {}
    visited: set[str] = set()

    for name, url in pages:
        url = url.rstrip("/") if urlparse(url).path != "/" else url
        if url in visited:
            continue
        visited.add(url)
        try:
            source, status = fetch_page(url)
            parser = LinkParser()
            parser.feed(source)
            listing_end_index = parser.load_more_link_index if parser.load_more_link_index is not None else len(parser.links)
            page_path = urlparse(url).path.rstrip("/")
            section_article_prefix = SECTION_ARTICLE_PREFIX_OVERRIDES.get(page_path)
            listing_start_index = 0
            listing_links = parser.links[listing_start_index:listing_end_index]
            load_more_visible = (
                parser.load_more_link_index is not None
                or bool(re.search(r"\bload\s+more\b", source, re.I))
            )
            article_dates: list[str] = []
            article_url_sequence: list[str] = []
            same_day_urls: set[str] = set()
            for link_index, link in enumerate(parser.links):
                absolute = urljoin(url, html.unescape(link["href"]))
                parsed = urlparse(absolute)
                host = (parsed.hostname or "").removeprefix("www.")
                if host != "kathmandupost.com":
                    continue
                clean_url = absolute.split("#", 1)[0].rstrip("/")
                if not ARTICLE_PATH.match(parsed.path):
                    continue
                published = article_date(clean_url)
                if not published:
                    continue
                if listing_start_index <= link_index < listing_end_index:
                    if section_article_prefix is None or parsed.path.startswith(section_article_prefix):
                        article_dates.append(published)
                        article_url_sequence.append(clean_url)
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
                same_day_urls.add(clean_url)
            same_day_count = len(same_day_urls)

            dates_descending = all(
                article_dates[i] >= article_dates[i + 1]
                for i in range(len(article_dates) - 1)
            )
            oldest_visible_date = article_dates[-1] if article_dates else None
            pagination_resolved_by_date = bool(
                load_more_visible
                and dates_descending
                and oldest_visible_date
                and oldest_visible_date < today.isoformat()
            )
            pagination_unresolved = load_more_visible and not pagination_resolved_by_date
            page_results.append({
                "name": name, "url": url, "status": "ok",
                "http_status": status, "article_links_found": same_day_count, "error": None,
                "pagination_control_detected": load_more_visible,
                "pagination_targets_found": 0,
                "pagination_resolved_by_date_boundary": pagination_resolved_by_date,
                "pagination_unresolved": pagination_unresolved,
                "pagination_resolution_reason": (
                    "Visible article dates are descending and the oldest visible article predates the target date; later pages cannot contain target-date articles if the publisher's chronological ordering continues."
                    if pagination_resolved_by_date else (
                        "Load More exists but the visible listing does not reach a verified older-date boundary."
                        if pagination_unresolved else "No Load More control detected."
                    )
                ),
                "date_order_descending": dates_descending,
                "oldest_visible_article_date": oldest_visible_date,
                "visible_article_date_count": len(article_dates),
                "pagination_date_boundary_prefix": section_article_prefix,
                "visible_article_date_sequence": article_dates if pagination_unresolved else None,
                "visible_article_url_sequence": article_url_sequence if pagination_unresolved else None,
                "pagination_control_debug": parser.controls[:12],
            })
        except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
            page_results.append({
                "name": name, "url": url, "status": "error",
                "http_status": None, "article_links_found": 0,
                "error": f"{type(exc).__name__}: {exc}",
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
            "scope": "homepage_latest_archive_and_primary_online_section_listing_pages",
            "print_epaper_audited": False,
            "pagination_method": "date_boundary_on_chronologically_ordered_listing_pages",
            "pages_attempted": len(page_results),
            "pages_succeeded": len(page_results) - len(failed_pages),
            "pages_failed": len(failed_pages),
            "pages_with_more_content": sum(1 for p in page_results if p.get("pagination_control_detected")),
            "pagination_resolved_by_date_boundary": sum(1 for p in page_results if p.get("pagination_resolved_by_date_boundary")),
            "pagination_unresolved_pages": [p["url"] for p in unresolved_pagination],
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
