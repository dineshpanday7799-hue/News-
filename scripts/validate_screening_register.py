#!/usr/bin/env python3
"""Fail-closed reconciliation of discovery, extraction and editorial screening."""
from __future__ import annotations

import json
import sys
from pathlib import Path
from urllib.parse import urlparse


def normalise_url(value: str) -> str:
    parsed = urlparse((value or "").strip())
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        return ""
    return (parsed.scheme.lower(), parsed.netloc.lower(), parsed.path.rstrip("/"))


def validate_coverage(collection: dict, extraction: dict, screening: dict,
                      summary: dict | None = None) -> tuple[list[str], dict]:
    issues: list[str] = []
    discovery = collection.get("website_discovery_coverage") or {}
    if collection.get("overall_status") != "passed":
        issues.append("source_collection_not_passed")
    if discovery.get("coverage_complete_for_declared_online_listing_scope") is not True:
        issues.append("website_listing_coverage_not_complete")
    if discovery.get("pages_failed", 0):
        issues.append("one_or_more_website_listing_pages_failed")
    if extraction.get("truncated") is True or extraction.get("not_attempted_due_to_limit", 0):
        issues.append("article_extraction_truncated_or_incomplete")

    extracted_rows = extraction.get("articles", [])
    discovered_count = extraction.get("candidate_count_today")
    if not isinstance(discovered_count, int):
        issues.append("extraction_candidate_count_missing")
        discovered_count = -1
    if discovered_count != len(extracted_rows) + int(extraction.get("not_attempted_due_to_limit", 0) or 0):
        issues.append("extraction_candidate_and_attempt_counts_do_not_reconcile")

    run_date = collection.get("run_date_nepal")
    collection_urls = set()
    website_rows = None
    for source in collection.get("sources", []):
        if source.get("status") != "ok":
            if source.get("required_today"):
                issues.append("required_collection_source_not_ok")
            continue
        if source.get("name") == "The Kathmandu Post — website listings":
            website_rows = source.get("items", [])
        for item in source.get("items", []):
            if item.get("published_nepal_date") == run_date:
                url = normalise_url(item.get("url") or "")
                if url:
                    collection_urls.add(url)
    if website_rows is None:
        issues.append("website_listing_source_missing_from_collection_register")
    else:
        website_urls = {
            normalise_url(item.get("url") or "")
            for item in website_rows
            if item.get("published_nepal_date") == run_date
        }
        website_urls.discard("")
        if discovery.get("article_count") != len(website_urls):
            issues.append("website_discovery_article_count_does_not_match_register")
    extracted_urls = []
    extraction_failures = 0
    for row in extracted_rows:
        url = normalise_url(row.get("source_url") or row.get("original_article_url") or "")
        if not url:
            issues.append("extracted_candidate_missing_valid_original_url")
        extracted_urls.append(url)
        if row.get("extraction_status") != "extracted" or row.get("source_identity_verified") is not True:
            extraction_failures += 1
    if len(extracted_urls) != len(set(extracted_urls)):
        issues.append("duplicate_article_urls_in_extraction_register")
    if collection_urls != set(extracted_urls):
        issues.append("extraction_urls_do_not_match_all_collected_source_urls")
    if extraction_failures:
        issues.append("one_or_more_candidates_lack_verified_full_text")

    candidates = screening.get("candidates", [])
    register_count = screening.get("candidate_count")
    if register_count != len(candidates):
        issues.append("screening_register_candidate_count_does_not_match_rows")
    if register_count != discovered_count:
        issues.append("screening_register_does_not_cover_every_discovered_candidate")

    decisions = []
    screening_urls = []
    allowed = {
        "selected_direct_analysed", "selected_direct_pending_analysis",
        "selected_supplementary_analysed", "selected_supplementary_pending_analysis",
        "selected_pending_analysis", "contextual_only", "rejected", "blocked",
    }
    for row in candidates:
        url = normalise_url(row.get("original_url") or row.get("url") or "")
        screening_urls.append(url)
        decision = str(row.get("decision") or "").strip()
        decisions.append(decision)
        if not url:
            issues.append("screening_candidate_missing_valid_original_url")
        if decision not in allowed:
            issues.append("screening_candidate_has_missing_or_unknown_decision")
        if not str(row.get("reason") or "").strip():
            issues.append("screening_candidate_missing_editorial_reason")
    if len(screening_urls) != len(set(screening_urls)):
        issues.append("duplicate_urls_in_screening_register")
    if set(screening_urls) != set(extracted_urls):
        issues.append("screening_register_urls_do_not_match_extraction_register")

    selected = sum(x.startswith("selected_") for x in decisions)
    analysed = sum(x.endswith("_analysed") for x in decisions)
    pending = sum(x.endswith("_pending_analysis") or x == "selected_pending_analysis" for x in decisions)
    contextual = decisions.count("contextual_only")
    rejected = decisions.count("rejected")
    blocked = decisions.count("blocked")
    metrics = {
        "discovered_candidates": discovered_count,
        "extracted_candidates": len(extracted_rows),
        "fully_extracted_and_identity_verified": len(extracted_rows) - extraction_failures,
        "screened_candidates": len(candidates),
        "selected_candidates": selected,
        "analysed_candidates": analysed,
        "pending_analysis_candidates": pending,
        "contextual_only_candidates": contextual,
        "rejected_candidates": rejected,
        "blocked_candidates": blocked,
        "screening_urls_match_extraction_urls": set(screening_urls) == set(extracted_urls),
        "collection_urls_match_extraction_urls": collection_urls == set(extracted_urls),
        "online_listing_coverage_complete": discovery.get("coverage_complete_for_declared_online_listing_scope") is True,
        "print_epaper_audited": discovery.get("print_epaper_audited") is True,
    }
    if summary is not None:
        comparisons = {
            "screened_count": len(candidates),
            "selected_count": selected,
            "analysed_count": analysed,
            "analysis_pending_count": pending,
            "contextual_only_count": contextual,
            "rejected_count": rejected,
            "blocked_count": blocked,
        }
        for field, expected in comparisons.items():
            if field in summary and summary.get(field) != expected:
                issues.append(f"analysis_summary_{field}_does_not_match_screening_register")
    return sorted(set(issues)), metrics


def main() -> int:
    if len(sys.argv) not in {4, 5}:
        print("Usage: validate_screening_register.py collection.json extraction.json screening-register.json [analysis-summary.json]", file=sys.stderr)
        return 2
    collection, extraction, screening = [
        json.loads(Path(p).read_text(encoding="utf-8")) for p in sys.argv[1:4]
    ]
    summary = json.loads(Path(sys.argv[4]).read_text(encoding="utf-8")) if len(sys.argv) == 5 else None
    issues, metrics = validate_coverage(collection, extraction, screening, summary)
    report = {"status": "passed" if not issues else "failed", "issues": issues, "metrics": metrics}
    print(json.dumps(report, ensure_ascii=False, indent=2))
    return 0 if not issues else 1


if __name__ == "__main__":
    raise SystemExit(main())
