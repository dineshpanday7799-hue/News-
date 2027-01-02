#!/usr/bin/env python3
"""Collect Gorkhapatra's official Loksewa category on Wednesdays.

The category page is the official online companion to the weekly Loksewa
preparation material. This script preserves Nepali text and dates verbatim.
It does not infer Gregorian dates from Bikram Sambat dates.
"""
from __future__ import annotations

import concurrent.futures
import datetime as dt
import html
import json
import re
import sys
import urllib.error
import urllib.request
from html.parser import HTMLParser
from pathlib import Path
from urllib.parse import urljoin, urlparse
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Kathmandu")
BASE = "https://gorkhapatraonline.com"
CATEGORY = BASE + "/categories/loksewa"
MAX_PAGES = 1
MAX_ARTICLES = 45
TIMEOUT = 20
MAX_BYTES = 2_000_000
UA = "LoksewaGorkhapatraCollector/1.0 (+https://github.com/dineshpanday7799-hue/News-)"


def clean(value: str) -> str:
    return re.sub(r"\s+", " ", html.unescape(value or "")).strip()


def classify_material_type(title: str) -> str:
    """Label the publisher's own objective/subjective wording without guessing."""
    if "वस्तुगत" in title:
        return "Gorkhapatra objective"
    if "विषयगत" in title:
        return "Gorkhapatra subjective"
    return "Unclassified — review required"


def extract_nepali_date(page: str) -> str | None:
    """Extract a visible Bikram Sambat date exactly as printed by the publisher."""
    visible = clean(re.sub(r"<[^>]+>", " ", html.unescape(page)))
    match = re.search(
        r"([०-९0-9]{1,2}\s+(?:बैशाख|वैशाख|जेठ|असार|साउन|श्रावण|भदौ|भाद्र|असोज|आश्विन|कात्तिक|कार्तिक|मङ्सिर|मंसिर|पुस|पौष|माघ|फागुन|फाल्गुन|चैत|चैत्र)\s+[०-९0-9]{4})",
        visible,
    )
    return match.group(1) if match else None


class ListingParser(HTMLParser):
    """Collect article links and visible listing text without losing Devanagari."""

    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.links = []
        self.current = None
        self.pending_entry = None
        self.last_seen_date = None
        self.recent_text = []
        self.skip = 0
        self.visible = []
        self.skip_tags = {"script", "style", "noscript", "svg", "nav", "header", "footer"}

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag in self.skip_tags:
            self.skip += 1
            return
        if self.skip:
            return
        href = attrs.get("href", "")
        if tag == "a" and href:
            # Some cards print the date before the title link; others print it
            # after. Support both layouts without carrying a date across cards.
            self.pending_entry = None
            resolved = urljoin(BASE, html.unescape(href))
            parsed = urlparse(resolved)
            same_publisher = (parsed.hostname or "").lower() in {"gorkhapatraonline.com", "www.gorkhapatraonline.com"}
            if same_publisher and re.match(r"^/(?:news|article)/", parsed.path):
                self.current = {
                    "url": resolved,
                    "parts": [],
                    "published_date_nepali": self.last_seen_date,
                }
                self.last_seen_date = None

    def handle_endtag(self, tag):
        if tag in self.skip_tags and self.skip:
            self.skip -= 1
            return
        if tag == "a" and self.current is not None:
            title = clean(" ".join(self.current["parts"]))
            if title:
                self.current["title"] = title
                if not self.current.get("published_date_nepali") and self.last_seen_date:
                    self.current["published_date_nepali"] = self.last_seen_date
                    self.last_seen_date = None
                self.links.append(self.current)
                self.pending_entry = self.current
            self.current = None

    def handle_data(self, data):
        if self.skip:
            return
        value = clean(data)
        if value:
            self.visible.append(value)
            if self.current is not None:
                self.current["parts"].append(value)
            else:
                # Dates can be split across nested spans in the live publisher HTML.
                self.recent_text.append(value)
                self.recent_text = self.recent_text[-12:]
                card_date = extract_nepali_date(" ".join(self.recent_text))
                if card_date:
                    if self.pending_entry is not None:
                        self.pending_entry["published_date_nepali"] = card_date
                        self.pending_entry = None
                    else:
                        self.last_seen_date = card_date
                    self.recent_text = []


def request_text(url: str) -> tuple[str, int, str]:
    req = urllib.request.Request(url, headers={"User-Agent": UA, "Accept": "text/html,application/xhtml+xml"})
    with urllib.request.urlopen(req, timeout=TIMEOUT) as response:
        content_type = response.headers.get("Content-Type", "")
        raw = response.read(MAX_BYTES + 1)
        if len(raw) > MAX_BYTES:
            raise ValueError("HTML page exceeded safety size limit")
        if "html" not in content_type.lower():
            raise ValueError(f"Expected HTML, received {content_type}")
        match = re.search(br"charset\s*=\s*['\"]?([\w.-]+)", raw[:4096], re.I)
        encoding = match.group(1).decode("ascii", "ignore") if match else "utf-8"
        try:
            return raw.decode(encoding, errors="replace"), response.status, response.geturl()
        except LookupError:
            return raw.decode("utf-8", errors="replace"), response.status, response.geturl()


def weekly_report_blockers(report: dict) -> list[str]:
    """Fail closed unless this is a dated, complete, extracted Loksewa special."""
    blockers = []
    if report.get("listing_status") != "ok":
        blockers.append("dedicated_listing_not_complete")
    if report.get("issue_date_anchor_verified") is not True:
        blockers.append("latest_listing_card_date_not_verified")
    if report.get("candidate_truncated") is True:
        blockers.append("dedicated_listing_candidate_limit_reached")
    articles = report.get("articles", [])
    if not articles:
        blockers.append("no_current_issue_loksewa_items")
    if report.get("needs_review_count", 0):
        blockers.append("one_or_more_loksewa_items_need_extraction_review")
    kinds = {str(item.get("material_type", "")).casefold() for item in articles}
    if not any("objective" in kind for kind in kinds):
        blockers.append("objective_loksewa_material_missing")
    if not any("subjective" in kind for kind in kinds):
        blockers.append("subjective_loksewa_material_missing")
    if any(item.get("extraction_status") != "extracted_candidate" for item in articles):
        blockers.append("not_all_loksewa_items_have_extracted_text")
    return sorted(set(blockers))


def select_current_issue_items(items: list[dict]) -> tuple[list[dict], str | None, int]:
    """Select only listing cards dated like the newest card, when that date exists."""
    issue_date = items[0].get("published_date_nepali") if items else None
    if not issue_date:
        return items, None, 0
    selected = [item for item in items if item.get("published_date_nepali") == issue_date]
    return selected, issue_date, len(items) - len(selected)


def fetch_article(item: dict) -> dict:
    result = {
        **item,
        "final_url": None,
        "page_title": None,
        "canonical_url": None,
        "published_date_nepali": item.get("published_date_nepali"),
        "article_page_header_date_nepali": None,
        "text": "",
        "word_count": 0,
        "extraction_status": "failed",
        "error": None,
    }
    try:
        page, status, final_url = request_text(item["url"])
        result["final_url"] = final_url
        # Preserve the publisher's Bikram Sambat date exactly; never guess a conversion.
        # The page header carries today's site date even on archived articles.
        # Keep it separate; the listing-card date is the issue-specific evidence.
        result["article_page_header_date_nepali"] = extract_nepali_date(page)
        title = re.search(r"<title[^>]*>(.*?)</title>", page, re.I | re.S)
        result["page_title"] = clean(re.sub(r"<[^>]+>", " ", title.group(1))) if title else None
        canonical = re.search(r'<link[^>]+rel=["\']canonical["\'][^>]+href=["\']([^"\']+)', page, re.I)
        if canonical:
            result["canonical_url"] = urljoin(final_url, html.unescape(canonical.group(1)))
        # Extract article/main text while retaining original Nepali Unicode.
        from extract_articles import ArticleParser
        parser = ArticleParser(final_url)
        parser.feed(page)
        parser.close()
        body = "\n\n".join(parser.blocks)
        result["text"] = body
        result["word_count"] = len(body.split())
        result["http_status"] = status
        result["extraction_status"] = "extracted_candidate" if len(body) >= 250 else "thin_or_blocked"
        if result["extraction_status"] != "extracted_candidate":
            result["error"] = "Too little article text; original page needs manual review"
    except Exception as exc:
        result["error"] = f"{type(exc).__name__}: {exc}"
    return result


def main() -> int:
    now = dt.datetime.now(TZ)
    outdir = Path("collection-output")
    outdir.mkdir(parents=True, exist_ok=True)
    report = {
        "schema_version": 1,
        "stage": "gorkhapatra_loksewa_wednesday_collection",
        "run_date_nepal": now.date().isoformat(),
        "created_at_nepal": now.isoformat(),
        "source_listing": CATEGORY,
        "pages_attempted": 0,
        "listing_status": "not_run",
        "articles": [],
        "limitations": [
            "This is the official online Loksewa category, not a page-by-page scan of the print newspaper.",
            "Bikram Sambat dates are preserved verbatim; no Gregorian conversion is guessed.",
            "Only the newest category listing page is scanned; older archive pages are not exhaustively screened.",
            "Issue filtering uses the date printed on each category listing card, not the site-wide page header date.",
            "If the newest listing card has no date, the collector leaves the list unfiltered and marks the date filter as not applied.",
            "Extracted text is a candidate and must be checked against the original page.",
        ],
    }
    if now.weekday() != 2:
        report["listing_status"] = "not_scheduled"
        report["reason"] = "Gorkhapatra Loksewa collection runs on Wednesdays only."
    else:
        collected, seen = [], set()
        errors = []
        for page_no in range(1, MAX_PAGES + 1):
            listing_url = CATEGORY if page_no == 1 else f"{CATEGORY}?page={page_no}"
            try:
                source, status, final_url = request_text(listing_url)
                report["pages_attempted"] += 1
                parser = ListingParser()
                parser.feed(source)
                for entry in parser.links:
                    url = entry["url"]
                    if url not in seen and entry.get("title"):
                        seen.add(url)
                        collected.append({
                            "source": "Gorkhapatra Online — Loksewa",
                            "title": entry["title"],
                            "material_type": classify_material_type(entry["title"]),
                            "url": url,
                            "listing_page": final_url,
                            "listing_http_status": status,
                            "published_date_nepali": entry.get("published_date_nepali"),
                            "date_note": (
                                "Copied from this article's listing card."
                                if entry.get("published_date_nepali")
                                else "Date not reliably extracted from this listing card; verify original article."
                            ),
                        })
                # Two consecutive empty pages indicate pagination may have ended.
                if not parser.links:
                    break
            except Exception as exc:
                errors.append({"page": page_no, "error": f"{type(exc).__name__}: {exc}"})
                break
        candidate_truncated = len(collected) > MAX_ARTICLES
        if candidate_truncated:
            errors.append({
                "page": "all",
                "error": f"Listing returned more than the {MAX_ARTICLES}-article safety limit; candidate register was truncated and cannot be treated as complete."
            })
        collected = collected[:MAX_ARTICLES]
        # Use dates attached to listing cards before downloading article pages.
        # This prevents old archive entries from inheriting the current site header date.
        issue_items, anchor_date, dated_excluded_count = select_current_issue_items(collected)
        if not anchor_date:
            errors.append({
                "page": 1,
                "error": "Newest listing card has no verifiable Bikram Sambat date; refusing to analyse undated or potentially older material."
            })
            issue_items = []
        # Keep ONLY the dedicated weekly Loksewa preparation material.
        # General news cards on the same listing page are excluded.
        loksewa_items = [item for item in issue_items
                         if classify_material_type(item.get("title", "")) in {
                             "Gorkhapatra objective", "Gorkhapatra subjective"
                         }]
        excluded_general = [item for item in issue_items if item not in loksewa_items]
        report["issue_date_anchor_nepali"] = anchor_date
        report["issue_date_anchor_verified"] = bool(anchor_date)
        report["older_or_unmatched_date_count"] = dated_excluded_count
        report["non_loksewa_items_excluded_count"] = len(excluded_general)
        report["non_loksewa_items_excluded"] = [
            {"title": item.get("title"), "url": item.get("url")}
            for item in excluded_general
        ]
        report["dedicated_section_filter"] = "publisher_labelled_objective_or_subjective_only"
        if not anchor_date:
            report["date_filter_status"] = "not_applied_latest_listing_item_undated"
        with concurrent.futures.ThreadPoolExecutor(max_workers=5) as pool:
            fetched = list(pool.map(fetch_article, loksewa_items))
        report["articles"] = fetched
        report["candidate_truncated"] = candidate_truncated
        report["listing_status"] = "ok" if collected and not errors else ("partial" if collected else "error")
        report["listing_errors"] = errors
        report["article_count"] = len(report["articles"])
        report["extracted_candidate_count"] = sum(a["extraction_status"] == "extracted_candidate" for a in report["articles"])
        report["needs_review_count"] = len(report["articles"]) - report["extracted_candidate_count"]
        if report["needs_review_count"]:
            report["listing_status"] = "partial"
            report["listing_errors"].append({
                "page": "article_extraction",
                "error": f"{report['needs_review_count']} Loksewa item(s) have thin, blocked or failed text extraction."
            })
    report["weekly_validation_blockers"] = weekly_report_blockers(report) if now.weekday() == 2 else []
    path = outdir / f"gorkhapatra-loksewa-{now.date().isoformat()}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")
    print(json.dumps({
        "report": str(path),
        "listing_status": report["listing_status"],
        "pages_attempted": report["pages_attempted"],
        "article_count": len(report["articles"]),
        "extracted_candidate_count": report.get("extracted_candidate_count", 0),
        "errors": report.get("listing_errors", []),
    }, ensure_ascii=False, indent=2))
    # A Wednesday listing failure must be visible in the workflow status.
    return 1 if report["weekly_validation_blockers"] else 0


if __name__ == "__main__":
    sys.exit(main())
