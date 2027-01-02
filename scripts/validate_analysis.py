#!/usr/bin/env python3
"""Validate analysis JSON structure and exact syllabus registry references."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path
from urllib.parse import urlparse

EXPECTED_TITLES = [
    "News in focus",
    "Why is it in the news?",
    "Key Developments",
    "Background and Context",
    "Concepts and Important Terms",
    "Constitutional, Legal and Institutional Framework",
    "Evidence, Data and Verification",
    "Critical Analysis",
    "Public-administration Implications",
    "Way Forward",
    "Loksewa Syllabus Connections",
    "Examination Perspective and Quick Revision",
    "What to Remember",
    "Sources and Verification Log",
]


def validate(document: dict, registry: dict) -> list[str]:
    errors = []
    required = {
        "schema_version", "status", "article", "sections",
        "direct_syllabus_connections", "supplementary_context",
        "verification_log", "blockers",
    }
    missing = sorted(required - set(document))
    if missing:
        errors.append(f"Missing required top-level fields: {', '.join(missing)}")
        return errors
    if document["schema_version"] != 1:
        errors.append("Unsupported schema_version")
    if document["status"] not in {"ready_for_quality_review", "blocked", "no_direct_syllabus_match"}:
        errors.append("Invalid status")
    article = document["article"]
    for key in ("headline", "publisher", "original_url", "source_identity_verified", "full_text_accessed"):
        if key not in article:
            errors.append(f"Missing article.{key}")
    url = article.get("original_url", "")
    parsed = urlparse(url)
    if parsed.scheme not in {"http", "https"} or not parsed.netloc:
        errors.append("article.original_url must be an absolute HTTP(S) URL")
    if document["status"] == "ready_for_quality_review":
        if not article.get("source_identity_verified") or not article.get("full_text_accessed"):
            errors.append("Ready status requires verified source identity and full text access")
        if document.get("blockers"):
            errors.append("Ready status cannot contain blockers")

    sections = document.get("sections", [])
    if not isinstance(sections, list):
        errors.append("sections must be an array")
    elif document["status"] == "blocked":
        if len(sections) not in {0, 14}:
            errors.append("Blocked analysis may contain zero or 14 sections, not a partial set")
    elif document["status"] == "no_direct_syllabus_match":
        if sections:
            errors.append("no_direct_syllabus_match must not contain a full article analysis")
    elif len(sections) != 14:
        errors.append("Exactly 14 sections are required for a completed analysis")
    else:
        for index, (section, title) in enumerate(zip(sections, EXPECTED_TITLES), start=1):
            if section.get("number") != index:
                errors.append(f"Section position {index} has wrong number")
            if section.get("title") != title:
                errors.append(f"Section {index} title must be exactly: {title}")
            if not isinstance(section.get("content"), str) or not section["content"].strip():
                errors.append(f"Section {index} content is empty")

    if document.get("status") == "ready_for_quality_review" and isinstance(sections, list) and len(sections) == 14:
        terms_content = sections[4].get("content", "") if isinstance(sections[4], dict) else ""
        paragraphs = [p for p in re.split(r"\\n\\s*\\n", terms_content.strip()) if p.strip()]
        if not paragraphs:
            errors.append("Concepts and Important Terms must contain separate term entries")
        for index, paragraph in enumerate(paragraphs, start=1):
            lines = [line.strip() for line in paragraph.splitlines() if line.strip()]
            if len(lines) != 2:
                errors.append(f"Concepts and Important Terms entry {index} must have a term/definition line and a separate explanation line")
                continue
            if not re.fullmatch(r"\\*\\*.+?\\*\\* \\*\\(.+?\\)\\*", lines[0]):
                errors.append(f"Concepts and Important Terms entry {index} must put the term and italicised bracket definition on its first line")
            if lines[1].startswith("**"):
                errors.append(f"Concepts and Important Terms entry {index} must put its explanation on the next line, not another term")

    registry_by_code = {x["code"]: x for x in registry.get("topics", [])}
    for connection in document.get("direct_syllabus_connections", []):
        code = connection.get("code")
        topic = registry_by_code.get(code)
        if not topic:
            errors.append(f"Unknown syllabus code: {code}")
            continue
        for field, registry_field in (
            ("official_title", "title"), ("paper", "paper"), ("section", "section")
        ):
            if connection.get(field) != topic[registry_field]:
                errors.append(f"{code}: {field} does not exactly match registry")
        if not str(connection.get("why_relevant", "")).strip():
            errors.append(f"{code}: why_relevant is empty")
    if document["status"] == "no_direct_syllabus_match" and document["direct_syllabus_connections"]:
        errors.append("no_direct_syllabus_match cannot contain direct connections")
    if document["status"] == "ready_for_quality_review" and not document["direct_syllabus_connections"]:
        errors.append("ready_for_quality_review requires at least one genuine direct syllabus connection")
    if document["status"] == "blocked" and not document.get("blockers"):
        errors.append("blocked status requires at least one blocker")
    return errors


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: validate_analysis.py path/to/article-analysis.json", file=sys.stderr)
        return 2
    analysis_path = Path(sys.argv[1])
    contract_path = Path("config/analysis_contract.json")
    registry_path = Path("config/syllabus_topics.json")
    if not analysis_path.is_file():
        print(f"Analysis file not found: {analysis_path}", file=sys.stderr)
        return 2
    try:
        document = json.loads(analysis_path.read_text(encoding="utf-8"))
        json.loads(contract_path.read_text(encoding="utf-8"))
        registry = json.loads(registry_path.read_text(encoding="utf-8"))
    except (OSError, ValueError) as exc:
        print(f"Invalid or unreadable JSON: {exc}", file=sys.stderr)
        return 2
    errors = validate(document, registry)
    if errors:
        print(json.dumps({"valid": False, "errors": errors}, ensure_ascii=False, indent=2))
        return 1
    print(json.dumps({
        "valid": True,
        "headline": document["article"]["headline"],
        "status": document["status"],
        "sections": len(document["sections"]),
        "direct_syllabus_connections": len(document["direct_syllabus_connections"]),
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
