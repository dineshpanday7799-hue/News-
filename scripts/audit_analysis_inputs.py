#!/usr/bin/env python3
"""Audit source evidence and eligibility before any paid AI analysis call."""
from __future__ import annotations

import json
import sys
from pathlib import Path

from analyse_articles import prepare_articles, eligible_for_analysis


def main() -> int:
    if len(sys.argv) < 2 or len(sys.argv) > 5:
        print("Usage: audit_analysis_inputs.py extraction.json [link-check.json] [syllabus-candidates.json] [gorkhapatra-loksewa.json]", file=sys.stderr)
        return 2
    reports = [json.loads(Path(arg).read_text(encoding="utf-8")) for arg in sys.argv[1:]]
    extraction = reports[0]
    link_report = reports[1] if len(reports) > 1 else None
    candidate_report = reports[2] if len(reports) > 2 else None
    gorkha_report = reports[3] if len(reports) > 3 else None
    rows = prepare_articles(extraction, link_report, candidate_report, gorkha_report)
    results = []
    for article in rows:
        allowed, reason = eligible_for_analysis(article)
        results.append({
            "headline": article.get("title_from_feed") or article.get("page_title"),
            "publisher": article.get("source_name") or article.get("publisher"),
            "source_kind": article.get("source_kind", "news_article"),
            "publication_date": article.get("published_nepal_date"),
            "source_identity_verified": article.get("source_identity_verified") is True,
            "source_identity_status": article.get("source_identity_status"),
            "link_check_status": article.get("link_check_status"),
            "extraction_status": article.get("extraction_status"),
            "word_count": article.get("word_count"),
            "text_characters": len(article.get("text") or ""),
            "candidate_topic_count": len(article.get("candidate_topics", [])),
            "eligible_for_ai_draft": allowed,
            "decision_reason": reason,
            "original_url": article.get("original_article_url") or "",
            "source_labels": article.get("source_labels", []),
            "additional_source_count": len(article.get("additional_source_verification", [])),
        })
    report = {
        "schema_version": 1,
        "stage": "pre_ai_analysis_source_evidence_audit",
        "article_count": len(results),
        "eligible_count": sum(x["eligible_for_ai_draft"] for x in results),
        "blocked_count": sum(not x["eligible_for_ai_draft"] for x in results),
        "unique_original_url_count": len({x["original_url"] for x in results if x["original_url"]}),
        "duplicate_feed_merge_count": sum(x["additional_source_count"] for x in results),
        "exam_materials_excluded_from_analysis": sum(
            any(kind in str(item.get("material_type") or "").casefold() for kind in ("objective", "subjective"))
            for item in (gorkha_report or {}).get("articles", [])
        ),
        "publisher_counts": {
            name: sum(x["publisher"] == name for x in results)
            for name in sorted({x["publisher"] for x in results if x["publisher"]})
        },
        "source_kind_counts": {
            name: sum(x["source_kind"] == name for x in results)
            for name in sorted({x["source_kind"] for x in results})
        },
        "results": results,
        "paid_api_calls": 0,
        "published": False,
    }
    output = Path("collection-output") / "analysis-input-audit.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "article_count": report["article_count"],
        "eligible_count": report["eligible_count"],
        "blocked_count": report["blocked_count"],
        "unique_original_url_count": report["unique_original_url_count"],
        "duplicate_feed_merge_count": report["duplicate_feed_merge_count"],
        "exam_materials_excluded_from_analysis": report["exam_materials_excluded_from_analysis"],
        "publisher_counts": report["publisher_counts"],
        "source_kind_counts": report["source_kind_counts"],
        "paid_api_calls": 0,
        "published": False,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
