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
from urllib.parse import urlparse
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
    if article.get("link_check_status") != "reachable":
        return False, "original_article_url_not_confirmed_reachable"
    return True, "eligible_for_ai_draft_not_publication"


def normalise_title(value: str) -> str:
    return " ".join(re.sub(r"[^\w]+", " ", (value or "").casefold(), flags=re.UNICODE).split())


def host(url: str) -> str:
    return (urlparse(url).hostname or "").lower().removeprefix("www.")


def prepare_articles(extraction: dict, link_report: dict | None, candidate_report: dict | None, gorkha_report: dict | None) -> list[dict]:
    link_by_url = {item.get("url"): item for item in (link_report or {}).get("checks", []) if item.get("url")}
    candidates_by_url = {item.get("article_url"): item.get("candidate_topics", []) for item in (candidate_report or {}).get("articles", []) if item.get("article_url")}
    prepared_by_url = {}
    for original in extraction.get("articles", []):
        article = dict(original)
        url = article.get("original_article_url") or article.get("source_url") or ""
        article["source_name"] = article.get("source_name") or publisher_for_url(url)
        article["source_kind"] = article.get("source_kind") or "news_article"
        link = link_by_url.get(url) or link_by_url.get(article.get("source_url"))
        article["link_check_status"] = (link or {}).get("status", "not_checked")
        article["link_check_http_status"] = (link or {}).get("http_status")
        article["candidate_topics"] = candidates_by_url.get(url, [])
        article["source_verification"] = {
            "original_url": url,
            "publisher_host": host(url),
            "source_identity_status": article.get("source_identity_status"),
            "link_check_status": article["link_check_status"],
            "link_check_http_status": article["link_check_http_status"],
            "link_check_final_url": (link or {}).get("final_url"),
            "canonical_url_status": article.get("canonical_url_status"),
        }
        if url:
            article["source_labels"] = [article["source_name"]]
            prepared_by_url[url] = article

    for original in (gorkha_report or {}).get("articles", []):
        article = dict(original)
        url = article.get("url") or ""
        final_url = article.get("final_url") or ""
        title_match = bool(normalise_title(article.get("title", ""))) and normalise_title(article.get("title", "")) == normalise_title(article.get("page_title", ""))
        same_publisher = host(url) == "gorkhapatraonline.com" and host(final_url) == "gorkhapatraonline.com"
        date_match = bool(article.get("published_date_nepali")) and article.get("published_date_nepali") == article.get("article_page_header_date_nepali")
        identity_verified = bool(same_publisher and title_match and date_match and article.get("http_status") == 200)
        article.update({
            "title_from_feed": article.get("title"),
            "source_url": url,
            "original_article_url": url if identity_verified else "",
            "source_name": "Gorkhapatra Online — Loksewa",
            "published_nepal_date": article.get("published_date_nepali"),
            "source_identity_verified": identity_verified,
            "source_identity_status": "publisher_host_title_and_issue_date_match" if identity_verified else "publisher_title_or_issue_date_check_failed",
            "extraction_status": "extracted" if article.get("extraction_status") in {"extracted", "extracted_candidate"} else article.get("extraction_status"),
            "word_count": article.get("word_count") or len((article.get("text") or "").split()),
            "quality": "heuristic_review_required",
            "link_check_status": "reachable" if article.get("http_status") == 200 and final_url else "not_reachable",
            "candidate_topics": candidates_by_url.get(url, []),
            "source_kind": "gorkhapatra_loksewa_objective" if "objective" in (article.get("material_type") or "").casefold() else "gorkhapatra_loksewa_subjective" if "subjective" in (article.get("material_type") or "").casefold() else "gorkhapatra_loksewa_news_candidate",
            "material_type": article.get("material_type"),
            "source_verification": {
                "original_url": url,
                "publisher_host": host(url),
                "final_url": final_url,
                "http_status": article.get("http_status"),
                "title_match": title_match,
                "issue_date_match": date_match,
                "listing_http_status": article.get("listing_http_status"),
                "identity_verified": identity_verified,
                "source_kind": article.get("material_type") or "Gorkhapatra Loksewa article",
                "original_nepali_text_preserved": True,
            },
        })
        if article["source_kind"] in {"gorkhapatra_loksewa_objective", "gorkhapatra_loksewa_subjective"}:
            # Exam question collections are preserved for the separate Nepali special, not analysed as news.
            continue
        existing = prepared_by_url.get(url)
        if existing:
            existing.setdefault("source_labels", []).append(article["source_name"])
            existing.setdefault("additional_source_verification", []).append(article["source_verification"])
            if not existing.get("candidate_topics"):
                existing["candidate_topics"] = article.get("candidate_topics", [])
        else:
            article["source_labels"] = [article["source_name"]]
            prepared_by_url[url] = article
    return list(prepared_by_url.values())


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
    return "\n".join(chunks)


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
            "original_url": article.get("original_article_url") or article.get("source_url") or "",
            "source_identity_verified": article.get("source_identity_verified") is True,
            "full_text_accessed": article.get("extraction_status") == "extracted" and bool((article.get("text") or "").strip()),
        },
        "sections": [],
        "direct_syllabus_connections": [],
        "supplementary_context": [],
        "verification_log": [],
        "blockers": [reason],
    }


def main() -> int:
    if len(sys.argv) < 2 or len(sys.argv) > 6:
        print("Usage: analyse_articles.py extraction.json [link-check.json] [syllabus-candidates.json] [gorkhapatra-loksewa.json|-] [historical-reference-audit.json|-]", file=sys.stderr)
        return 2
    source_path = Path(sys.argv[1])
    if not source_path.is_file():
        print(f"Extraction report not found: {source_path}", file=sys.stderr)
        return 2

    extraction = json.loads(source_path.read_text(encoding="utf-8"))
    optional_reports = [None if arg == "-" else json.loads(Path(arg).read_text(encoding="utf-8")) for arg in sys.argv[2:]]
    link_report = optional_reports[0] if len(optional_reports) > 0 else None
    candidate_report = optional_reports[1] if len(optional_reports) > 1 else None
    gorkha_report = optional_reports[2] if len(optional_reports) > 2 else None
    historical_report = optional_reports[3] if len(optional_reports) > 3 else None
    historical_by_url = {
        item.get("current_url"): item
        for item in (historical_report or {}).get("current_article_comparisons", [])
        if item.get("current_url")
    }
    run_date = extraction.get("run_date_nepal") or dt.datetime.now(TZ).date().isoformat()
    report_dir = Path("analysis-output") / run_date
    report_dir.mkdir(parents=True, exist_ok=True)
    registry = json.loads(Path("config/syllabus_topics.json").read_text(encoding="utf-8"))
    contract = json.loads(Path("config/analysis_contract.json").read_text(encoding="utf-8"))
    instructions = Path("prompts/article_analysis.md").read_text(encoding="utf-8")
    api_key = os.environ.get("OPENAI_API_KEY", "").strip()
    model = os.environ.get("OPENAI_MODEL", DEFAULT_MODEL).strip() or DEFAULT_MODEL

    rows = prepare_articles(extraction, link_report, candidate_report, gorkha_report)
    output_rows = []
    api_calls = 0
    for index, article in enumerate(rows, start=1):
        allowed, reason = eligible_for_analysis(article)
        document = None
        if not allowed:
            document = blocked_record(article, reason)
        elif not api_key:
            document = blocked_record(article, "OPENAI_API_KEY_not_configured; no paid API call was attempted")
            reason = "missing_api_key"
        else:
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
                    "source_verification": article.get("source_verification", {}),
                    "source_kind": article.get("source_kind", "news_article"),
                    "material_type": article.get("material_type"),
                },
                "source_verification": article.get("source_verification", {}),
                "syllabus_registry": registry,
                "candidate_topics": article.get("candidate_topics", []),
                "historical_presentation_audit": historical_by_url.get(article.get("original_article_url") or article.get("source_url"), {
                    "historical_articles_compared": 0,
                    "closest_historical_references": [],
                    "audit_rule": "No historical reference record was supplied; do not invent one.",
                }),
                "analysis_contract": contract,
            }
            try:
                document = call_openai(api_key, model, instructions, input_data)
                verification = article.get("source_verification", {})
                original_url = article.get("original_article_url")
                if original_url:
                    log = document.setdefault("verification_log", [])
                    if not any(item.get("url") == original_url and "reachable" in str(item.get("access_status", "")).lower() for item in log):
                        log.append({
                            "source": article.get("source_name") or publisher_for_url(original_url),
                            "url": original_url,
                            "access_status": f"reachable; HTTP {verification.get('link_check_http_status') or verification.get('http_status') or 200}",
                            "supports": "Publisher host, headline and original article URL identity were checked by the collection workflow; full text was extracted. Automated extraction remains heuristic.",
                        })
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
        path.write_text(json.dumps(document, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        output_rows.append({
            "file": str(path),
            "headline": document.get("article", {}).get("headline"),
            "status": document.get("status"),
            "direct_syllabus_connections": len(document.get("direct_syllabus_connections", [])),
            "blockers": document.get("blockers", []),
            "reason": reason if not allowed or not api_key else None,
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
    (report_dir / "analysis-summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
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
