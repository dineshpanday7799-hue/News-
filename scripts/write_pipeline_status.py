#!/usr/bin/env python3
"""Create a minimal public status record for the newspaper app.

Only workflow state and aggregate counts are exposed. Article text, excerpts,
screening decisions, private previews and editorial drafts are never published.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path
from zoneinfo import ZoneInfo

TZ = ZoneInfo("Asia/Kathmandu")


def read_json(path: Path) -> dict:
    try:
        value = json.loads(path.read_text(encoding="utf-8"))
        return value if isinstance(value, dict) else {}
    except (OSError, ValueError):
        return {}


def create_status(date: str, run_id: str, run_url: str, outcomes: dict[str, str],
                  root: Path = Path(".")) -> dict:
    collection = read_json(root / "collection-output" / f"collection-{date}.json")
    extraction = read_json(root / "collection-output" / f"extraction-{date}.json")
    links = read_json(root / "collection-output" / f"link-check-{date}.json")
    coverage = collection.get("website_discovery_coverage", {})
    pages_attempted = coverage.get("pages_attempted", 0)
    pages_succeeded = coverage.get("pages_succeeded", 0)
    pages_failed = coverage.get("pages_failed", 0)
    discovered = coverage.get("article_count", collection.get("article_count", 0))
    required_steps = ("collection", "link_check", "extraction", "syllabus_candidates",
                      "input_audit", "historical_audit")
    failed_steps = [name for name in required_steps if outcomes.get(name) != "success"]
    coverage_complete = coverage.get("coverage_complete_for_declared_online_listing_scope") is True
    source_ok = (
        not failed_steps
        and collection.get("overall_status") == "passed"
        and coverage_complete
        and pages_attempted > 0
        and pages_succeeded == pages_attempted
        and pages_failed == 0
        and extraction.get("truncated") is False
        and extraction.get("candidate_count_today") == extraction.get("extracted_count")
        and links.get("truncated") is False
        and links.get("candidate_count_today") == links.get("checked_count")
        and links.get("checked_count") == extraction.get("candidate_count_today")
        and links.get("unreachable_count", 0) == 0
    )
    if outcomes.get("gorkhapatra_loksewa") == "failure":
        source_ok = False
        failed_steps.append("gorkhapatra_loksewa")

    already_published = (root / "editions" / f"{date}-complete.html").is_file()
    publication_record = read_json(root / "publication" / f"{date}-publication-record.json")
    editorial_state = "published" if already_published else (
        "awaiting_chatgpt_editorial" if source_ok else "blocked_by_source_collection"
    )
    status = {
        "schema_version": 1,
        "edition_date": date,
        "updated_at_nepal": dt.datetime.now(TZ).isoformat(),
        "workflow": {
            "name": "Newspaper - Daily Source Collection",
            "run_id": str(run_id),
            "run_url": run_url,
            "status": "passed" if source_ok else "blocked",
            "step_outcomes": outcomes,
            "failed_or_incomplete_steps": sorted(set(failed_steps)),
        },
        "coverage": {
            "scope": "The Kathmandu Post configured online homepage, latest, archive and primary news-section listing pages",
            "listing_pages_attempted": pages_attempted,
            "listing_pages_succeeded": pages_succeeded,
            "listing_pages_failed": pages_failed,
            "unique_same_day_articles_discovered": discovered,
            "articles_extracted": extraction.get("extracted_count", 0),
            "article_urls_checked": links.get("checked_count", 0),
            "reachable_article_urls": links.get("reachable_count", 0),
            "unreachable_article_urls": links.get("unreachable_count", 0),
            "online_listing_scope_complete": coverage_complete,
            "print_epaper_audited": False,
        },
        "editorial": {
            "status": editorial_state,
            "screening_complete": already_published,
            "analysis_complete": already_published,
            "quality_check_complete": already_published,
            "published": already_published,
            "published_article_count": publication_record.get("published_article_count") if already_published else None,
            "notion_archived": "not_reported",
        },
        "limitations": [
            "This status record reports source collection only unless a dated published edition already exists.",
            "The Kathmandu Post print e-paper was not audited.",
            "URL reachability does not itself prove article identity or full-text completeness.",
        ],
    }
    return status


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--date", required=True)
    parser.add_argument("--run-id", required=True)
    parser.add_argument("--run-url", required=True)
    parser.add_argument("--outcomes-json", required=True)
    parser.add_argument("--root", type=Path, default=Path("."))
    args = parser.parse_args()
    outcomes = json.loads(args.outcomes_json)
    status = create_status(args.date, args.run_id, args.run_url, outcomes, args.root)
    folder = args.root / "status"
    folder.mkdir(parents=True, exist_ok=True)
    payload = json.dumps(status, ensure_ascii=False, indent=2) + chr(10)
    (folder / f"{args.date}.json").write_text(payload, encoding="utf-8")
    (folder / "latest.json").write_text(payload, encoding="utf-8")
    print(json.dumps({
        "edition_date": args.date,
        "source_status": status["workflow"]["status"],
        "discovered": status["coverage"]["unique_same_day_articles_discovered"],
        "extracted": status["coverage"]["articles_extracted"],
        "editorial_status": status["editorial"]["status"],
        "failed_steps": status["workflow"]["failed_or_incomplete_steps"],
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
