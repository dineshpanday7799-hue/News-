#!/usr/bin/env python3
"""Create a truthful, non-publishing publication-readiness manifest.

This stage never deploys to GitHub Pages or writes to Notion. It records which
production prerequisites are met and whether every automated publication prerequisite has passed. A fully
green quality gate plus complete coverage, screening and link verification
allows a human-reviewed, date-specific editorial authorization to proceed to the separate publication workflow.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path
from urllib.parse import urlparse
from zoneinfo import ZoneInfo

from validate_screening_register import normalise_url, validate_coverage

TZ = ZoneInfo("Asia/Kathmandu")


def load_json(path: Path) -> dict | None:
    if not path.is_file():
        return None
    return json.loads(path.read_text(encoding="utf-8"))


def assess(folder: Path, gorkha_path: Path | None = None,
           historical_path: Path | None = None, preview_path: Path | None = None,
           collection_path: Path | None = None, extraction_path: Path | None = None,
           link_check_path: Path | None = None) -> dict:
    blockers: list[str] = []
    gate = load_json(folder / "quality-gate.json")
    summary = load_json(folder / "analysis-summary.json")
    screening = load_json(folder / "screening-register.json")
    collection_path = collection_path or Path("collection-output") / f"collection-{folder.name}.json"
    extraction_path = extraction_path or Path("collection-output") / f"extraction-{folder.name}.json"
    link_check_path = link_check_path or Path("collection-output") / f"link-check-{folder.name}.json"
    collection = load_json(collection_path)
    extraction = load_json(extraction_path)
    link_check = load_json(link_check_path)

    if gate is None:
        blockers.append("quality_gate_report_missing")
    if summary is None:
        blockers.append("analysis_summary_missing")
    if screening is None:
        blockers.append("screening_register_missing")
    if collection is None:
        blockers.append("dated_source_collection_report_missing")
    if extraction is None:
        blockers.append("dated_article_extraction_report_missing")
    if link_check is None:
        blockers.append("dated_article_link_check_report_missing")
    coverage_metrics = {}
    if collection is not None and extraction is not None and screening is not None:
        coverage_issues, coverage_metrics = validate_coverage(collection, extraction, screening, summary)
        blockers.extend(f"coverage:{issue}" for issue in coverage_issues)
    if link_check is not None and extraction is not None:
        extracted_urls = {
            normalise_url(row.get("source_url") or row.get("original_article_url") or "")
            for row in extraction.get("articles", [])
        }
        checked_rows = link_check.get("checks", [])
        checked_urls = {normalise_url(row.get("url") or "") for row in checked_rows}
        link_metrics = {
            "link_candidates": link_check.get("candidate_count_today"),
            "links_checked": link_check.get("checked_count"),
            "links_reachable": link_check.get("reachable_count"),
            "links_unreachable": link_check.get("unreachable_count"),
            "links_not_checked": link_check.get("not_checked_due_to_limit"),
            "link_check_truncated": link_check.get("truncated"),
            "link_check_urls_match_extraction_urls": checked_urls == extracted_urls,
        }
        coverage_metrics["link_check"] = link_metrics
        if link_check.get("truncated") is True or link_check.get("not_checked_due_to_limit", 0):
            blockers.append("article_link_check_incomplete_or_truncated")
        if link_check.get("candidate_count_today") != link_check.get("checked_count"):
            blockers.append("article_link_check_candidate_count_mismatch")
        if link_check.get("reachable_count") != link_check.get("checked_count") or link_check.get("unreachable_count", 0):
            blockers.append("one_or_more_original_article_urls_not_reachable")
        if checked_urls != extracted_urls:
            blockers.append("link_check_urls_do_not_match_extraction_urls")
    if gate is not None:
        if gate.get("publication_authorized") is not False:
            blockers.append("quality_gate_must_explicitly_remain_non_publishing")
        if gate.get("failed_count", 0):
            blockers.append("one_or_more_analysis_records_failed_quality_checks")
        if gate.get("passed_count", 0) < 1:
            blockers.append("no_article_passed_non_publishing_quality_checks")
        if gate.get("analysis_file_count", 0) != (
            gate.get("passed_count", 0) + gate.get("failed_count", 0)
            + gate.get("excluded_blocked_count", 0)
            + gate.get("excluded_no_direct_match_count", 0)
        ):
            blockers.append("quality_gate_counts_do_not_reconcile")
        for row in gate.get("results", []):
            if row.get("status") == "passed_nonpublishing_quality_checks":
                if not row.get("file") or not Path(row["file"]).is_file():
                    blockers.append("quality_gate_references_missing_analysis_file")
                    break

    if summary is not None and summary.get("published") is not False:
        blockers.append("analysis_summary_must_confirm_not_published")
    if summary is not None and gate is not None:
        selected = summary.get("selected_count", 0)
        analysed = summary.get("analysed_count", 0)
        pending = summary.get("analysis_pending_count", 0)
        if selected != analysed + pending:
            blockers.append("selected_analysis_counts_do_not_reconcile")
        if pending:
            blockers.append("selected_articles_still_pending_analysis")
        if analysed != gate.get("analysis_file_count", 0):
            blockers.append("analysis_summary_count_does_not_match_quality_gate")

    if preview_path is None:
        preview_path = Path("preview-output") / f"{folder.name}.html"
    if not preview_path.is_file():
        blockers.append("private_html_preview_missing")

    if historical_path is None or not historical_path.is_file():
        blockers.append("historical_reference_audit_missing")

    special_count = 0
    if gorkha_path is not None:
        gorkha = load_json(gorkha_path)
        if gorkha is None:
            blockers.append("gorkhapatra_special_source_report_missing")
        else:
            special_count = sum(
                1 for item in gorkha.get("articles", [])
                if any(kind in (item.get("material_type") or "").casefold()
                       for kind in ("objective", "subjective"))
            )

    passed_rows = [
        row for row in (gate or {}).get("results", [])
        if row.get("status") == "passed_nonpublishing_quality_checks"
    ]
    source_urls: list[str] = []
    for row in passed_rows:
        try:
            doc = load_json(Path(row["file"]))
        except (KeyError, OSError, ValueError):
            doc = None
        article = (doc or {}).get("article", {})
        url = article.get("original_url", "")
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            blockers.append("quality_passed_article_has_invalid_original_url")
            continue
        if article.get("source_identity_verified") is not True or article.get("full_text_accessed") is not True:
            blockers.append("quality_passed_article_lacks_source_or_full_text_verification")
        source_urls.append(url)
    if len(source_urls) != len(set(source_urls)):
        blockers.append("duplicate_original_article_urls_in_approved_candidate_set")

    return {
        "schema_version": 1,
        "stage": "publication_readiness_preflight",
        "created_at_nepal": dt.datetime.now(TZ).isoformat(),
        "edition_date": folder.name,
        "analysis_records": (gate or {}).get("analysis_file_count", 0),
        "quality_passed_articles": len(passed_rows),
        "gorkhapatra_exam_material_items_preserved": special_count,
        "private_preview_exists": preview_path.is_file(),
        "historical_audit_exists": bool(historical_path and historical_path.is_file()),
        "unique_original_article_urls": len(set(source_urls)),
        "coverage_metrics": coverage_metrics,
        "blockers": sorted(set(blockers)),
        "publication_authorized": False,
        "github_pages_published": False,
        "notion_published": False,
        "decision": (
            "ready_for_editorial_authorization"
            if not blockers
            else "not_ready"
        ),
        "note": "Editorial authorization may proceed only after a fully green article-quality gate, reconciled source coverage, complete candidate screening, verified original links, a rendered preview and a human review. This readiness report never authorizes or publishes. Notion archiving is a separate post-publication operation and cannot block Pages publication.",
    }


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("analysis_folder", type=Path)
    parser.add_argument("--gorkhapatra", type=Path)
    parser.add_argument("--historical", type=Path)
    parser.add_argument("--preview", type=Path)
    args = parser.parse_args()
    report = assess(args.analysis_folder, args.gorkhapatra, args.historical, args.preview)
    output = args.analysis_folder / "publication-readiness.json"
    args.analysis_folder.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({k: report[k] for k in (
        "edition_date", "quality_passed_articles", "decision", "publication_authorized",
        "github_pages_published", "notion_published", "blockers"
    )}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
