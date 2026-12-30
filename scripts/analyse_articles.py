#!/usr/bin/env python3
"""Run evidence-constrained article analysis through the OpenAI Responses API.

This stage never publishes. It writes one validated JSON file per article.
"""
from __future__ import annotations

import datetime as dt
import hashlib
import json
import os
import re
import sys
import urllib.error
import urllib.request
from pathlib import Path
from zoneinfo import ZoneInfo

sys.path.insert(0, str(Path(__file__).resolve().parent))
from validate_analysis import validate

TZ = ZoneInfo("Asia/Kathmandu")
API_URL = "https://api.openai.com/v1/responses"
DEFAULT_MODEL = "gpt-4.1"
MAX_ARTICLE_CHARS = 50000
TIMEOUT = 180


def eligible_for_analysis(article: dict) -> tuple[bool, str]:
    if article.get("source_identity_verified") is not True:
        return False, "original_article_identity_not_verified"
    if article.get("extraction_status") != "extracted":
        return False, "article_text_not_successfully_extracted"
    text = (article.get("text") or "").strip()
    if len(text) < 1000 or int(article.get("word_count") or 0) < 150:
        return False, "extracted_text_below_minimum_review_threshold"
    if not article.get("original_article_url"):
        return False, "verified_original_article_url_missing"
    return True, "eligible_for_ai_draft_not_publication"


def publisher_for_url(url: str) -> str:
    host = (url.split("/")[2].lower() if "://" in url else "").removeprefix("www.")
    if host == "gorkhapatraonline.com":
        return "Gorkhapatra Online"
    if host == "kathmandupost.com":
        return "The Kathmandu Post"
    return "Unknown publisher"


def slug(value: str) -> str:
    stem = re.sub(r"[^a-zA-Z0-9]+", "-", value).strip("-").lower()[:48] or "article"
    digest = hashlib.sha256(value.encode("utf-8")).hexdigest()[:10]
    return f"{stem}-{digest}"


def response_text(payload: dict) -> str:
    direct = payload.get("output_text")
    if isinstance(direct, str) and direct.strip():
        return direct
    chunks = []
    for item in payload.get("output", []):
        for part in item.get("content", []):
            if part.get("type") in {"output_text", "text"} and isinstance(part.get("text"), str):
                chunks.append(part["text"])
    if not chunks:
        raise ValueError("Responses API returned no output text")
    return "\\n".join(chunks)


def call_openai(api_key: str, model: str, instructions: str, input_data: dict) -> dict:
    body = {
        "model": model,
        "instructions": instructions,
        "input": json.dumps(input_data, ensure_ascii=False),
        "max_output_tokens": 12000,
        "text": {"format": {"type": "json_object"}},
    }
    request = urllib.request.Request(
        API_URL,
        data=json.dumps(body, ensure_ascii=False).encode("utf-8"),
        headers={
            "Authorization": f"Bearer {api_key}",
            "Content-Type": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=TIMEOUT) as response:
        payload = json.loads(response.read().decode("utf-8"))
    return json.loads(response_text(payload))


def blocked_record(article: dict, reason: str) -> dict:
    return {
        "schema_version": 1,
        "status": "blocked",
        "article": {
            "headline": article.get("title_from_feed") or article.get("page_title") or "Untitled article",
            "publisher": article.get("source_name") or article.get("publisher") or publisher_for_url(article.get("source_url") or ""),
            "publication_date": article.get("published_nepal_date"),
            "original_url": article.get("original_article_url") or article.get("source_url") or "https://example.invalid/unverified",
            "source_identity_verified": article.get("source_identity_verified") is True,
            "full_text_accessed": False,
        },
        "sections": [],
        "direct_syllabus_connections": [],
        "supplementary_context": [],
        "verification_log": [],
        "blockers": [reason],
    }


def main() -> int:
    if len(sys.argv) != 2:
        print("Usage: analyse_articles.py collection-output/extraction-YYYY-MM-DD.json", file=sys.stderr)
        return 2
    source_path = Path(sys.argv[1])
    if not source_path.is_file():
        print(f"Extraction report not found: {source_path}", file=sys.stderr)
        return 2

    extraction = json.loads(source_path.read_text(encoding="utf-8"))
    run_date = extraction.get("run_date_nepal") or dt.datetime.now(TZ).date().isoformat()
    report_dir = Path("analysis-output") / run_date
    report_dir.mkdir(parents=True, exist_ok=True)
    registry = json.loads(Path("config/syllabus_topics.json").read_text(encoding="utf-8"))
    contract = json.loads(Path("config/analysis_contract.json").read_text(encoding="utf-8"))
    instructions = Path("prompts/article_analysis.md").read_text(encoding="utf-8")
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    model = os.environ.get("OPENAI_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL

    rows = extraction.get("articles", [])
    output_rows = []
    api_calls = 0
    for index, article in enumerate(rows, start=1):
        allowed, reason = eligible_for_analysis(article)
        if not allowed:
            document = blocked_record(article, reason)
            output_rows.append({"file": None, "headline": document["article"]["headline"], "status": "blocked", "reason": reason})
            continue
        if not api_key:
            document = blocked_record(article, "OPENAI_API_KEY_not_configured; no paid API call was attempted")
            output_rows.append({"file": None, "headline": document["article"]["headline"], "status": "blocked", "reason": "missing_api_key"})
            continue

        input_data = {
            "article": {
                "headline": article.get("title_from_feed") or article.get("page_title"),
                "publisher": article.get("source_name") or article.get("publisher") or publisher_for_url(article.get("source_url") or ""),
                "publication_date": article.get("published_nepal_date"),
                "original_url": article.get("original_article_url"),
                "source_identity_verified": True,
                "full_text_accessed": True,
                "extracted_text": (article.get("text") or "")[:MAX_ARTICLE_CHARS],
                "extracted_word_count": article.get("word_count"),
                "extraction_quality": article.get("quality"),
                "canonical_url": article.get("canonical_url"),
                "canonical_url_status": article.get("canonical_url_status"),
            },
            "syllabus_registry": registry,
            "candidate_topics": article.get("candidate_topics", []),
            "analysis_contract": contract,
        }
        try:
            document = call_openai(api_key, model, instructions, input_data)
            errors = validate(document, registry)
            if errors:
                document["status"] = "blocked"
                document["sections"] = document.get("sections", []) if len(document.get("sections", [])) in {0, 14} else []
                document["blockers"] = list(document.get("blockers", [])) + ["schema_or_registry_validation_failed"] + errors
                errors_after = validate(document, registry)
                if errors_after:
                    document = blocked_record(article, "AI output failed structural validation: " + "; ".join(errors_after[:8]))
            api_calls += 1
        except (urllib.error.URLError, TimeoutError, OSError, ValueError, KeyError) as exc:
            document = blocked_record(article, f"AI analysis request or response failed: {type(exc).__name__}: {exc}")

        filename = f"{index:02d}-{slug(document.get('article', {}).get('headline', 'article'))}.json"
        path = report_dir / filename
        path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
        output_rows.append({
            "file": str(path),
            "headline": document.get("article", {}).get("headline"),
            "status": document.get("status"),
            "direct_syllabus_connections": len(document.get("direct_syllabus_connections", [])),
            "blockers": document.get("blockers", []),
        })

    summary = {
        "schema_version": 1,
        "stage": "ai_analysis_drafts_non_publishing",
        "created_at_nepal": dt.datetime.now(TZ).isoformat(),
        "model": model,
        "input_article_count": len(rows),
        "api_calls": api_calls,
        "analysis_records": output_rows,
        "ready_for_quality_review_count": sum(x["status"] == "ready_for_quality_review" for x in output_rows),
        "no_direct_syllabus_match_count": sum(x["status"] == "no_direct_syllabus_match" for x in output_rows),
        "blocked_count": sum(x["status"] == "blocked" for x in output_rows),
        "published": False,
        "limitations": [
            "AI output is a draft, not an approved or published edition.",
            "Generic HTML extraction remains heuristic; each article's text completeness needs a separate quality review.",
            "No external legal/source research is added automatically in this stage.",
            "No Notion or GitHub Pages publication is attempted.",
        ],
    }
    (report_dir / "analysis-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\\n", encoding="utf-8")
    print(json.dumps({
        "stage": summary["stage"],
        "input_article_count": len(rows),
        "api_calls": api_calls,
        "ready_for_quality_review_count": summary["ready_for_quality_review_count"],
        "blocked_count": summary["blocked_count"],
        "published": False,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
