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
    "valley/bhaktapur", "opinion", "opinion/columns",
    "opinion/letters", "opinion/editorial", "money",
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
        self.load_more_link_index: int | None = None
        self._current: dict | None = None

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        class_text = str(attrs.get("class", ""))
        id_text = str(attrs.get("id", ""))
        aria_text = str(attrs.get("aria-label", ""))
        if "load-more" in class_text.casefold() or "load more" in aria_text.casefold():
            if self.load_more_link_index is None:
                self.load_more_link_index = len(self.links)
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

    def handle_endtag(self, tag):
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
    # Kathmandu Post exposes Load More as /section/2, /section/3, etc.
    # Page batches are not chronologically monotonic; crawl until Load More disappears.
    max_listing_pages = 25

    for name, base_url in pages:
        base_url = base_url.rstrip("/") if urlparse(base_url).path != "/" else base_url
        for page_number in range(1, max_listing_pages + 1):
            url = base_url if page_number == 1 else f"{base_url}/{page_number}"
            if url in visited:
                break
            visited.add(url)
            try:
                source, status = fetch_page(url)
                parser = LinkParser()
                parser.feed(source)
                parser.close()
                listing_end_index = parser.load_more_link_index if parser.load_more_link_index is not None else len(parser.links)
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
                    if host != "kathmandupost.com" or not ARTICLE_PATH.match(parsed.path):
                        continue
                    clean_url = absolute.split("#", 1)[0].rstrip("/")
                    published = article_date(clean_url)
                    if not published:
                        continue
                    if link_index < listing_end_index:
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

                page_results.append({
                    "name": name, "url": url, "base_url": base_url,
                    "page_number": page_number, "status": "ok",
                    "http_status": status, "article_links_found": len(same_day_urls),
                    "error": None,
                    "pagination_control_detected": load_more_visible,
                    "pagination_method": "numbered_section_path" if page_number > 1 else ("numbered_section_path_pending" if load_more_visible else "none"),
                    "pagination_resolved_by_date_boundary": False,
                    "pagination_unresolved": False,
                    "pagination_resolution_reason": (
                        "Numbered publisher listing pages were followed until the Load More control disappeared."
                        if page_number > 1 and not load_more_visible else (
                            "Publisher listing has another page; the next numbered section path will be fetched."
                            if load_more_visible else "No Load More control detected; this listing is exhausted."
                        )
                    ),
                    "date_order_descending": all(article_dates[i] >= article_dates[i + 1] for i in range(len(article_dates)-1)),
                    "oldest_visible_article_date": article_dates[-1] if article_dates else None,
                    "visible_article_date_count": len(article_dates),
                })
                if not load_more_visible:
                    # Absence of a Load More control is not, by itself, proof that
                    # pagination ended: markup can change or controls can fail to render.
                    # Probe the next numbered URL and accept only an explicit HTTP 404
                    # as positive evidence that this section has no further page.
                    next_url = f"{base_url}/{page_number + 1}"
                    try:
                        fetch_page(next_url)
                    except urllib.error.HTTPError as probe_error:
                        if probe_error.code == 404:
                            page_results[-1]["pagination_end_verified_by_next_page_404"] = True
                            page_results[-1]["pagination_resolution_reason"] = (
                                f"No Load More control was present and the next numbered page returned HTTP 404 ({next_url})."
                            )
                        else:
                            page_results[-1]["pagination_unresolved"] = True
                            page_results[-1]["pagination_resolution_reason"] = (
                                f"No Load More control was present, but the next numbered page probe returned HTTP {probe_error.code}; exhaustion is unverified."
                            )
                    except (urllib.error.URLError, TimeoutError, OSError, ValueError) as probe_error:
                        page_results[-1]["pagination_unresolved"] = True
                        page_results[-1]["pagination_resolution_reason"] = (
                            f"No Load More control was present, but the next numbered page probe failed: {type(probe_error).__name__}: {probe_error}"
                        )
                    else:
                        page_results[-1]["pagination_unresolved"] = True
                        page_results[-1]["pagination_resolution_reason"] = (
                            f"No Load More control was present, but the next numbered page returned HTTP 200 ({next_url}); pagination exhaustion is unverified."
                        )
                    break
                if page_number == max_listing_pages:
                    page_results[-1]["pagination_unresolved"] = True
                    page_results[-1]["pagination_resolution_reason"] = f"Safety limit of {max_listing_pages} numbered listing pages reached while Load More remained visible."
            except (urllib.error.URLError, TimeoutError, OSError, ValueError) as exc:
                page_results.append({
                    "name": name, "url": url, "base_url": base_url,
                    "page_number": page_number, "status": "error",
                    "http_status": None, "article_links_found": 0,
                    "error": f"{type(exc).__name__}: {exc}",
                    "pagination_control_detected": False,
                    "pagination_unresolved": page_number > 1,
                    "pagination_resolution_reason": "A numbered page required by the publisher's Load More control could not be fetched." if page_number > 1 else None,
                })
                break

    failed_pages = [p for p in page_results if p["status"] != "ok"]
    unresolved_pagination = [p for p in page_results if p.get("pagination_unresolved")]
    articles = sorted(article_by_url.values(), key=lambda x: (x["title"].casefold(), x["url"]))
    complete = not failed_pages and not unresolved_pagination and bool(articles)
    return {
        "name": "The Kathmandu Post — website listings",
        "feed_url": None, "required_today": True,
        "status": "ok" if complete else "error",
        "http_status": None, "item_count": len(articles),
        "today_item_count": len(articles), "items": articles,
        "error": None if complete else (
            f"{len(failed_pages)} required listing page(s) failed; "
            f"{len(unresolved_pagination)} page(s) have unresolved pagination; "
            f"{len(articles)} same-day article(s) discovered"
        ),
        "coverage": {
            "scope": "homepage_latest_archive_and_primary_news_section_listing_pages",
            "excluded_listing_pages": [
                "https://kathmandupost.com/opinion/as-it-is",
                "https://kathmandupost.com/opinion/cartoon",
            ],
            "excluded_listing_reason": "Dedicated personal-essay and cartoon archive pages are non-news-format collections; any same-day items appearing in RSS, homepage or other covered listings remain discoverable.",
            "print_epaper_audited": False,
            "pagination_method": "follow_numbered_section_paths_until_load_more_disappears",
            "max_listing_pages_per_section": max_listing_pages,
            "pages_attempted": len(page_results),
            "pages_succeeded": len(page_results) - len(failed_pages),
            "pages_failed": len(failed_pages),
            "pages_with_more_content": sum(1 for p in page_results if p.get("pagination_control_detected")),
            "pagination_resolved_by_date_boundary": 0,\n            "pagination_resolved_by_explicit_404": sum(1 for p in page_results if p.get("pagination_end_verified_by_next_page_404") is True),
            "pagination_unresolved_pages": [p["url"] for p in unresolved_pagination],
            "article_count": len(articles),
            "coverage_complete_for_declared_online_listing_scope": complete,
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
