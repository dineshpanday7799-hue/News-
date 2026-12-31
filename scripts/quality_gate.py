#!/usr/bin/env python3
"""Non-publishing quality gate for per-article AI analysis JSON files."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

from validate_analysis import validate


def inspect(document: dict, registry: dict) -> list[str]:
    issues = validate(document, registry)
    if document.get("status") == "blocked":
        return issues + ["analysis_status_is_blocked"]
    article = document.get("article", {})
    if article.get("source_identity_verified") is not True:
        issues.append("source_identity_not_verified")
    if article.get("full_text_accessed") is not True:
        issues.append("full_text_not_accessed")
    sections = document.get("sections", [])
    if len(sections) != 14:
        issues.append("exactly_14_sections_required")
        return issues
    key = sections[2].get("content", "")
    if len(key) < 1200:
        issues.append("key_developments_section_below_1200_characters")
    terminology = sections[4].get("content", "")
    has_inline_definition = bool(re.search(r"\*\*[^*]+\*\*\s*\*\([^*]{3,}\)\*", terminology))
    if not has_inline_definition and not re.search(r"no (?:specialised|specialized|technical) terms", terminology, re.I):
        issues.append("section_5_missing_immediate_italicised_bracket_definitions")
    mapping = sections[10].get("content", "")
    registry_by_code = {item["code"]: item for item in registry.get("topics", [])}
    for connection in document.get("direct_syllabus_connections", []):
        code = connection.get("code", "")
        topic = registry_by_code.get(code)
        if topic and (code not in mapping or topic["title"] not in mapping):
            issues.append(f"section_11_does_not_show_exact_code_and_title:{code}")
    original_url = article.get("original_url", "")
    log = document.get("verification_log", [])
    if not log:
        issues.append("verification_log_is_empty")
    elif not any(item.get("url") == original_url for item in log):
        issues.append("verification_log_does_not_include_original_article_url")
    elif not any(item.get("url") == original_url and "reachable" in str(item.get("access_status", "")).lower() for item in log):
        issues.append("verification_log_missing_deterministic_reachability_evidence")
    if not original_url:
        issues.append("original_article_url_missing")
    return issues


def classify(document: dict, registry: dict) -> tuple[str, list[str]]:
    if document.get("status") == "blocked":
        return "excluded_blocked", list(document.get("blockers", [])) or ["analysis_status_is_blocked"]
    if document.get("status") == "no_direct_syllabus_match":
        return "excluded_no_direct_syllabus_match", ["No defensible direct syllabus connection; not selected for the edition."]
    if document.get("status") != "ready_for_quality_review":
        return "failed", ["Unexpected analysis status."]
    issues = inspect(document, registry)
    return ("passed_nonpublishing_quality_checks", []) if not issues else ("failed", issues)


def resolve_analysis_files(folder: Path, summary: dict) -> tuple[list[Path], list[str]]:
    """Use the dated summary as the manifest; never sweep in stale JSON silently."""
    issues: list[str] = []
    raw = summary.get("analysis_files")
    if not isinstance(raw, list):
        records = summary.get("analysis_records")
        if isinstance(records, list):
            raw = [row.get("file") for row in records if isinstance(row, dict) and row.get("file")]
        else:
            raw = []
    if not raw:
        return [], ["analysis_summary_analysis_files_missing"]
    paths: list[Path] = []
    names: set[str] = set()
    for value in raw:
        name = Path(str(value)).name
        if not name.endswith(".json") or name in {"analysis-summary.json", "screening-register.json", "quality-gate.json", "publication-readiness.json"}:
            issues.append("analysis_summary_contains_invalid_analysis_file_entry")
            continue
        if name in names:
            issues.append("analysis_summary_contains_duplicate_analysis_file")
            continue
        names.add(name)
        path = folder / name
        if not path.is_file():
            issues.append(f"analysis_summary_references_missing_file:{name}")
            continue
        paths.append(path)
    reserved = {"analysis-summary.json", "screening-register.json", "quality-gate.json", "publication-readiness.json"}
    extras = sorted(p.name for p in folder.glob("*.json") if p.name not in reserved and p.name not in names)
    if extras:
        issues.append("unlisted_analysis_json_files_present:" + ",".join(extras))
    if isinstance(summary.get("analysed_count"), int) and summary.get("analysis_files") is not None:
        if summary["analysed_count"] != len(raw):
            issues.append("analysis_summary_analysed_count_does_not_match_analysis_files")
    return paths, issues


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: quality_gate.py analysis-output/YYYY-MM-DD", file=sys.stderr)
        return 2
    folder = Path(sys.argv[1])
    if not folder.is_dir():
        print(f"Analysis folder not found: {folder}", file=sys.stderr)
        return 2
    registry = json.loads(Path("config/syllabus_topics.json").read_text(encoding="utf-8"))
    results = []
    summary_path = folder / "analysis-summary.json"
    try:
        summary = json.loads(summary_path.read_text(encoding="utf-8"))
    except (OSError, ValueError, TypeError):
        summary = {}
    analysis_paths, manifest_issues = resolve_analysis_files(folder, summary)
    if manifest_issues:
        results.append({
            "file": str(summary_path),
            "headline": "Analysis file manifest",
            "status": "failed",
            "issues": manifest_issues,
        })
    for path in analysis_paths:
        try:
            document = json.loads(path.read_text(encoding="utf-8"))
            status, issues = classify(document, registry)
            results.append({
                "file": str(path),
                "headline": document.get("article", {}).get("headline"),
                "status": status,
                "issues": issues,
            })
        except (OSError, ValueError, TypeError) as exc:
            results.append({"file": str(path), "status": "failed", "issues": [f"unreadable_or_invalid_json:{type(exc).__name__}"]})
    report = {
        "schema_version": 1,
        "stage": "non_publishing_quality_gate",
        "analysis_file_count": len(results),
        "passed_count": sum(x["status"] == "passed_nonpublishing_quality_checks" for x in results),
        "failed_count": sum(x["status"] == "failed" for x in results),
        "excluded_blocked_count": sum(x["status"] == "excluded_blocked" for x in results),
        "excluded_no_direct_match_count": sum(x["status"] == "excluded_no_direct_syllabus_match" for x in results),
        "publication_authorized": False,
        "results": results,
        "limitations": [
            "Automated checks cannot prove factual accuracy, article completeness or the quality of reasoning.",
            "A pass is only permission for human editorial review, never automatic publication approval.",
        ],
    }
    output = folder / "quality-gate.json"
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "analysis_file_count": report["analysis_file_count"],
        "passed_count": report["passed_count"],
        "failed_count": report["failed_count"],
        "excluded_blocked_count": report["excluded_blocked_count"],
        "excluded_no_direct_match_count": report["excluded_no_direct_match_count"],
        "publication_authorized": False,
    }, ensure_ascii=False, indent=2))
    return 1 if report["failed_count"] else 0


if __name__ == "__main__":
    raise SystemExit(main())
