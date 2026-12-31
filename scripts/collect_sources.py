#!/usr/bin/env python3
"""Collect recent newspaper feed entries into a dated, auditable JSON report.

This stage discovers articles only. It does not select Loksewa relevance,
download full article text, call an AI model, modify editions, or publish.
"""
from __future__ import annotations

import datetime as dt
import email.utils
import json
import os
import sys
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from pathlib import Path
from zoneinfo import ZoneInfo

from discover_kathmandu_post import discover as discover_kathmandu_post

TZ = ZoneInfo("Asia/Kathmandu")
SOURCES = [
    {
        "name": "The Kathmandu Post",
        "url": "https://kathmandupost.com/rss",
        "required_daily": True,
        "schedule": "daily",
    },
]
OUT = Path("collection-output")
MAX_BYTES = 8 * 1024 * 1024
MAX_ITEMS = 150


def local_date(value: str | None) -> str | None:
    if not value:
        return None
    try:
        parsed = email.utils.parsedate_to_datetime(value)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed.astimezone(TZ).date().isoformat()
    except (TypeError, ValueError, OverflowError):
        try:
            parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
            if parsed.tzinfo is None:
                parsed = parsed.replace(tzinfo=dt.timezone.utc)
            return parsed.astimezone(TZ).date().isoformat()
        except (TypeError, ValueError, OverflowError):
            return None


def url_publication_date(value: str | None) -> str | None:
    """Use the date segment in Kathmandu Post article URLs when RSS omits pubDate."""
    if not value:
        return None
    parsed = __import__("urllib.parse", fromlist=["urlparse"]).urlparse(value)
    if not (parsed.hostname or "").endswith("kathmandupost.com"):
        return None
    match = __import__("re").search(r"/(20\d{2})/(0?[1-9]|1[0-2])/(0?[1-9]|[12]\d|3[01])/", parsed.path)
    if not match:
        return None
    try:
        return dt.date(int(match.group(1)), int(match.group(2)), int(match.group(3))).isoformat()
    except ValueError:
        return None


def child_text(element: ET.Element, names: tuple[str, ...]) -> str | None:
    for child in list(element):
        tag = child.tag.rsplit("}", 1)[-1].lower()
        if tag in names:
            value = "".join(child.itertext()).strip()
            if value:
                return value
    return None


def parse_feed(data: bytes) -> list[dict]:
    root = ET.fromstring(data)
    entries: list[ET.Element] = []
    if root.tag.rsplit("}", 1)[-1].lower() == "feed":
        entries = [e for e in list(root) if e.tag.rsplit("}", 1)[-1].lower() == "entry"]
    else:
        for node in root.iter():
            if node.tag.rsplit("}", 1)[-1].lower() == "item":
                entries.append(node)

    output = []
    for item in entries[:MAX_ITEMS]:
        title = child_text(item, ("title",))
        link = child_text(item, ("link",))
        if not link:
            for child in list(item):
                if child.tag.rsplit("}", 1)[-1].lower() == "link":
                    href = child.attrib.get("href")
                    rel = child.attrib.get("rel", "alternate")
                    if href and rel == "alternate":
                        link = href
                        break
        published = child_text(item, ("pubdate", "published", "updated", "date"))
        summary = child_text(item, ("description", "summary", "encoded", "content"))
        if title and link:
            output.append({
                "title": title,
                "url": link,
                "published_raw": published,
                "published_nepal_date": local_date(published) or url_publication_date(link),
                "published_nepal_date_source": "feed_timestamp" if local_date(published) else ("article_url_date_path" if url_publication_date(link) else "unknown"),
                "summary": summary,
            })
    return output


def fetch_source(source: dict, today: dt.date, is_wednesday: bool) -> dict:
    result = {
        "name": source["name"],
        "feed_url": source["url"],
        "required_today": source["required_daily"] or (
            source["name"] == "Gorkhapatra Online" and is_wednesday
        ),
        "status": "not_scheduled",
        "http_status": None,
        "item_count": 0,
        "items": [],
        "error": None,
    }
    request = urllib.request.Request(
        source["url"],
        headers={
            "User-Agent": "LoksewaNewspaperCollector/1.0 (+https://github.com/dineshpanday7799-hue/News-)",
            "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*",
        },
    )
    try:
        with urllib.request.urlopen(request, timeout=30) as response:
            result["http_status"] = response.status
            data = response.read(MAX_BYTES + 1)
        if len(data) > MAX_BYTES:
            raise ValueError(f"Feed exceeded {MAX_BYTES} byte safety limit")
        items = parse_feed(data)
        if not items:
            raise ValueError("Feed returned no parseable entries with both title and original link")
        result["items"] = items
        result["item_count"] = len(items)
        result["today_item_count"] = sum(
            1 for item in items if item["published_nepal_date"] == today.isoformat()
        )
        result["status"] = "ok"
    except (urllib.error.URLError, TimeoutError, OSError, ValueError, ET.ParseError) as exc:
        result["status"] = "error"
        result["error"] = f"{type(exc).__name__}: {exc}"
    return result


def main() -> int:
    now = dt.datetime.now(TZ)
    today = now.date()
    is_wednesday = today.weekday() == 2
    OUT.mkdir(parents=True, exist_ok=True)

    sources = [fetch_source(source, today, is_wednesday) for source in SOURCES]
    # RSS is retained as one discovery input, but it is no longer treated as
    # the whole newspaper. Crawl the homepage, latest page and primary sections.
    website_discovery = discover_kathmandu_post(today)
    sources.append(website_discovery)
    required_failures = [
        source["name"] for source in sources
        if source["required_today"] and source["status"] != "ok"
    ]
    report = {
        "schema_version": 1,
        "stage": "source_collection_only",
        "run_date_nepal": today.isoformat(),
        "collected_at_nepal": now.isoformat(),
        "timezone": "Asia/Kathmandu",
        "weekday": today.strftime("%A"),
        "gorkhapatra_scheduled_today": is_wednesday,
        "gorkhapatra_scope": "dedicated_loksewa_section_only" if is_wednesday else "not_scheduled",
        "overall_status": "passed" if not required_failures else "failed",
        "required_source_failures": required_failures,
        "sources": sources,
        "website_discovery_coverage": website_discovery.get("coverage", {}),
        "limitations": [
            "The Kathmandu Post is discovered through RSS plus homepage, latest and primary online section listings. This is not a full print e-paper audit.",
            "Website listing completeness is measured against the declared set of online pages; missing pages fail the required discovery stage.",
            "The print e-paper is not audited by this collector and must not be described as fully reviewed.",
            "General Gorkhapatra RSS is intentionally excluded. On Wednesdays, only the separate dedicated Loksewa-section collector is permitted.",
            "Feed entries are candidates, not Loksewa relevance decisions.",
            "Full article text, facts, original-link reachability, and syllabus mapping are not verified at this stage.",
            "No AI analysis, Notion update, GitHub Pages deployment, or edition publication occurs.",
        ],
    }
    path = OUT / f"collection-{today.isoformat()}.json"
    path.write_text(json.dumps(report, ensure_ascii=False, indent=2), encoding="utf-8")

    summary = Path(os.environ.get("GITHUB_STEP_SUMMARY", "collection-output/summary.md"))
    lines = [
        f"# Newspaper source collection — {today.isoformat()}",
        "",
        f"**Overall status:** {report['overall_status']}",
        f"**Nepal time:** {now.isoformat()}",
        f"**Gorkhapatra special:** {'Dedicated Loksewa section only (separate collector)' if is_wednesday else 'Not scheduled'}",
        "",
        "| Source | Status | Items found | Published today (Nepal date) |",
        "|---|---:|---:|---:|",
    ]
    for source in sources:
        lines.append(
            f"| {source['name']} | {source['status']} | {source['item_count']} | "
            f"{source.get('today_item_count', '—')} |"
        )
    if required_failures:
        lines += ["", "**Required source failures:** " + ", ".join(required_failures)]
    lines += ["", "**Scope:** Collection only. No article selection, analysis, or publishing."]
    summary.parent.mkdir(parents=True, exist_ok=True)
    summary.write_text("\n".join(lines) + "\n", encoding="utf-8")
    print(json.dumps({
        "report": str(path),
        "overall_status": report["overall_status"],
        "required_source_failures": required_failures,
        "source_counts": {s["name"]: s["item_count"] for s in sources},
    }, ensure_ascii=False, indent=2))
    return 1 if required_failures else 0


if __name__ == "__main__":
    sys.exit(main())
