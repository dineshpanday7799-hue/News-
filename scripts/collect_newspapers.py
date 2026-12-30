#!/usr/bin/env python3
"""Collect recent article metadata from newspaper RSS/Atom feeds.

This is a discovery stage, not proof of full-paper coverage and not article analysis.
It deliberately stores metadata and feed excerpts only; it does not republish articles.
"""
from __future__ import annotations

import datetime as dt
import json
import os
import sys
import time
import urllib.error
import urllib.request
import xml.etree.ElementTree as ET
from email.utils import parsedate_to_datetime
from pathlib import Path
from zoneinfo import ZoneInfo

NEPAL = ZoneInfo("Asia/Kathmandu")
SOURCES = [
    {
        "id": "kathmandu_post",
        "name": "The Kathmandu Post",
        "url": "https://kathmandupost.com/rss",
        "required": True,
        "days": "daily",
    },
    {
        "id": "gorkhapatra",
        "name": "Gorkhapatra Online",
        "url": "https://gorkhapatraonline.com/rss",
        "required": False,
        "days": "wednesday_only",
    },
]
USER_AGENT = "LoksewaNewspaperCollector/0.1 (+https://github.com/dineshpanday7799-hue/News-)"
MAX_ITEMS_PER_FEED = 100
MAX_SUMMARY_CHARS = 1800


def local_now() -> dt.datetime:
    override = os.environ.get("COLLECTION_DATE")
    if override:
        return dt.datetime.fromisoformat(override).replace(tzinfo=NEPAL)
    return dt.datetime.now(NEPAL)


def text_of(parent: ET.Element, names: tuple[str, ...]) -> str:
    for child in list(parent):
        tag = child.tag.rsplit("}", 1)[-1].lower()
        if tag in names:
            value = "".join(child.itertext()).strip()
            if value:
                return value
    return ""


def parse_date(value: str) -> str | None:
    if not value:
        return None
    try:
        parsed = parsedate_to_datetime(value)
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed.astimezone(NEPAL).isoformat()
    except (TypeError, ValueError, OverflowError):
        pass
    try:
        parsed = dt.datetime.fromisoformat(value.replace("Z", "+00:00"))
        if parsed.tzinfo is None:
            parsed = parsed.replace(tzinfo=dt.timezone.utc)
        return parsed.astimezone(NEPAL).isoformat()
    except (TypeError, ValueError, OverflowError):
        return None


def atom_link(item: ET.Element) -> str:
    for child in list(item):
        if child.tag.rsplit("}", 1)[-1].lower() == "link":
            href = child.attrib.get("href", "").strip()
            rel = child.attrib.get("rel", "alternate")
            if href and rel in ("alternate", ""):
                return href
    return ""


def parse_feed(xml_bytes: bytes) -> tuple[list[dict], str]:
    root = ET.fromstring(xml_bytes)
    entries = []
    for item in root.iter():
        tag = item.tag.rsplit("}", 1)[-1].lower()
        if tag not in ("item", "entry"):
            continue
        title = text_of(item, ("title",))
        link = text_of(item, ("link",)) or atom_link(item)
        summary = text_of(item, ("description", "summary", "content", "encoded"))
        published = text_of(item, ("pubdate", "published", "updated", "date"))
        author = text_of(item, ("creator", "author"))
        if not title and not link:
            continue
        entries.append({
            "title": title,
            "url": link,
            "published_at": parse_date(published),
            "published_raw": published or None,
            "author": author or None,
            "summary": summary[:MAX_SUMMARY_CHARS] if summary else None,
        })
        if len(entries) >= MAX_ITEMS_PER_FEED:
            break
    return entries, root.tag.rsplit("}", 1)[-1]


def collect(source: dict, run_date: dt.datetime) -> dict:
    if source["days"] == "wednesday_only" and run_date.weekday() != 2:
        return {
            "id": source["id"], "name": source["name"], "url": source["url"],
            "required": source["required"], "status": "skipped_not_wednesday",
            "checked_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "item_count": 0, "items": [], "error": None,
        }

    req = urllib.request.Request(
        source["url"],
        headers={
            "User-Agent": USER_AGENT,
            "Accept": "application/rss+xml, application/atom+xml, application/xml, text/xml, */*",
        },
    )
    started = time.monotonic()
    try:
        with urllib.request.urlopen(req, timeout=25) as response:
            body = response.read(5_000_001)
            if len(body) > 5_000_000:
                raise ValueError("Feed exceeded the 5 MB safety limit")
            content_type = response.headers.get("Content-Type", "")
            status_code = response.status
        items, root_type = parse_feed(body)
        return {
            "id": source["id"], "name": source["name"], "url": source["url"],
            "required": source["required"], "status": "success",
            "http_status": status_code, "content_type": content_type,
            "feed_type": root_type, "checked_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "duration_seconds": round(time.monotonic() - started, 2),
            "item_count": len(items), "items": items, "error": None,
        }
    except (urllib.error.URLError, TimeoutError, ValueError, ET.ParseError, OSError) as exc:
        return {
            "id": source["id"], "name": source["name"], "url": source["url"],
            "required": source["required"], "status": "failed",
            "checked_at": dt.datetime.now(dt.timezone.utc).isoformat(),
            "duration_seconds": round(time.monotonic() - started, 2),
            "item_count": 0, "items": [], "error": f"{type(exc).__name__}: {exc}",
        }


def main() -> int:
    run_date = local_now()
    results = [collect(source, run_date) for source in SOURCES]
    required_failures = [
        source["id"] for source in results
        if source["required"] and source["status"] != "success"
    ]
    expected_gorkha = run_date.weekday() == 2
    gorkha = next(x for x in results if x["id"] == "gorkhapatra")
    if expected_gorkha and gorkha["status"] != "success":
        required_failures.append("gorkhapatra_wednesday_feed")

    report = {
        "schema_version": 1,
        "pipeline_stage": "source_collection",
        "run_date_nepal": run_date.date().isoformat(),
        "timezone": "Asia/Kathmandu",
        "generated_at_utc": dt.datetime.now(dt.timezone.utc).isoformat(),
        "status": "passed" if not required_failures else "failed",
        "scope_note": (
            "RSS/Atom discovery only. A feed may omit print-only stories or older items; "
            "this is not proof that every newspaper page or article was screened. "
            "No article relevance decisions, full-text analysis, or publication occur here."
        ),
        "required_failures": required_failures,
        "sources": results,
    }
    output = Path("collection-output")
    output.mkdir(parents=True, exist_ok=True)
    (output / "collection-report.json").write_text(
        json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    sys.exit(main())
