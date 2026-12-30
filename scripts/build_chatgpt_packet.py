#!/usr/bin/env python3
"""Build a zero-cost, ChatGPT-ready daily article packet from collection reports.

This script does not decide syllabus relevance, invent missing facts, call an AI
API, or publish an edition. It preserves source evidence and labels uncertainty.
"""
from __future__ import annotations

import argparse
import datetime as dt
import json
from pathlib import Path


def read_json(path: Path | None) -> dict:
    if path is None or not path.is_file():
        return {}
    return json.loads(path.read_text(encoding="utf-8"))


def index_by_url(report: dict, url_fields: tuple[str, ...]) -> dict[str, dict]:
    rows = report.get("articles", report.get("results", report.get("current_article_comparisons", [])))
    result = {}
    for row in rows:
        for field in url_fields:
            url = row.get(field)
            if url:
                result[url] = row
    return result


def build_packet(extraction: dict, audit: dict, candidates: dict,
                 historical: dict, gorkha: dict | None = None,
                 gorkha_epaper: dict | None = None) -> tuple[str, dict]:
    date = extraction.get("run_date_nepal") or dt.date.today().isoformat()
    audit_rows = index_by_url(audit, ("original_url", "source_url", "article_url"))
    candidate_rows = index_by_url(candidates, ("article_url", "source_url", "original_url"))
    history_rows = index_by_url(historical, ("current_url", "original_article_url", "source_url"))
    articles = []
    for row in extraction.get("articles", []):
        url = row.get("original_article_url") or row.get("source_url") or ""
        audit_row = audit_rows.get(url, {})
        candidate_row = candidate_rows.get(url, {})
        history_row = history_rows.get(url, {})
        articles.append({
            "title": row.get("title_from_feed") or row.get("page_title") or "Untitled candidate",
            "publisher": audit_row.get("publisher") or row.get("source_name") or row.get("publisher") or "Unknown publisher",
            "url": url,
            "source_identity_verified": row.get("source_identity_verified") is True,
            "source_identity_status": row.get("source_identity_status") or "not_verified",
            "link_check_status": audit_row.get("link_check_status") or "not_checked",
            "source_kind": audit_row.get("source_kind") or "unknown",
            "canonical_url": row.get("canonical_url") or "",
            "canonical_url_status": row.get("canonical_url_status") or "not_checked",
            "extraction_status": row.get("extraction_status") or "unknown",
            "word_count": row.get("word_count", 0),
            "text": row.get("text") or "",
            "source_evidence_ready": audit_row.get("eligible_for_ai_draft") is True,
            "source_evidence_reason": audit_row.get("decision_reason") or "No source-evidence decision found",
            "candidate_topics": candidate_row.get("candidate_topics", []),
            "historical_references": history_row.get("closest_historical_references", []),
            "limitations": [
                "Extracted text is heuristic and must be checked against the original article.",
                "Syllabus candidates are lexical discovery aids, not confirmed relevance.",
                "Historical matches are navigation aids, not evidence for today's facts.",
            ],
        })
    # Include Gorkhapatra material separately; do not mix exam questions into news analysis.
    special = []
    for item in (gorkha or {}).get("articles", []):
        special.append({
            "title": item.get("title") or item.get("page_title") or "Untitled Gorkhapatra item",
            "url": item.get("url") or item.get("source_url") or "",
            "material_type": item.get("material_type") or "unclassified",
            "text": item.get("text") or item.get("full_text") or "",
            "note": "Kept separate from news analysis. Verify the original item and classification.",
        })
    evidence_ready_count = sum(a["source_evidence_ready"] for a in articles)
    verified_count = sum(a["source_identity_verified"] for a in articles)
    extracted_count = sum(a["extraction_status"] == "extracted" for a in articles)
    packet = {
        "schema_version": 1,
        "date_nepal": date,
        "stage": "chatgpt_ready_packet_nonpublishing",
        "article_count": len(articles),
        "source_evidence_ready_count": evidence_ready_count,
        "source_identity_verified_count": verified_count,
        "text_extracted_count": extracted_count,
        "gorkhapatra_special_item_count": len(special),
        "gorkhapatra_epaper": {
            "issue_date_nepali": (gorkha_epaper or {}).get("issue_date_nepali"),
            "pdf_url": (gorkha_epaper or {}).get("pdf_url"),
            "pdf_download_url": (gorkha_epaper or {}).get("pdf_download_url"),
            "status": (gorkha_epaper or {}).get("status", "not_supplied"),
            "extraction_status": (gorkha_epaper or {}).get("extraction_status", "not_supplied"),
            "page_count": (gorkha_epaper or {}).get("page_count", 0),
            "text": (gorkha_epaper or {}).get("text", ""),
            "warnings": (gorkha_epaper or {}).get("warnings", []),
        },
        "articles": articles,
        "gorkhapatra_special_material": special,
        "historical_audit_summary": {
            "edition_count": historical.get("historical_edition_count", 0),
            "html_file_count": historical.get("historical_html_file_count", 0),
            "article_count": historical.get("historical_article_count", 0),
        },
        "publication_authorized": False,
        "published": False,
        "editorial_selection_performed": False,
        "syllabus_relevance_decided": False,
        "important_instruction": (
            "Do not treat this packet as a finished newspaper. Read each article; "
            "select only genuinely Loksewa-relevant items; never force syllabus links; "
            "use exact syllabus codes and complete official titles; explain terms "
            "immediately in italicised brackets; produce the user's 14-section format "
            "with Section 3 Key Developments as the most detailed section. Verify all "
            "facts, laws, figures and original URLs. Mark inaccessible or uncertain "
            "material rather than inventing it."
        ),
    }
    lines = [
        f"# Loksewa Daily ChatGPT Packet — {date}", "",
        "> Collection and preparation only. This is not an analysed or published edition.", "",
        "## Run overview",
        f"- Collected article candidates: **{len(articles)}**",
        f"- Source identity verified: **{verified_count}**",
        f"- Text extraction marked successful: **{extracted_count}**",
        f"- Passed source-evidence intake (NOT a syllabus or editorial selection): **{evidence_ready_count}**",
        f"- Separate Gorkhapatra items: **{len(special)}**",
        f"- Historical editions scanned: **{packet['historical_audit_summary']['edition_count']}**",
        "", "## Instructions for analysis", packet["important_instruction"], "",
        "## Article candidates",
    ]
    for i, article in enumerate(articles, 1):
        lines += [
            "", f"### {i}. {article['title']}",
            f"- Publisher: {article['publisher']}",
            f"- Original URL: {article['url'] or 'MISSING — do not invent'}",
            f"- Source identity: {'verified' if article['source_identity_verified'] else 'NOT VERIFIED'} ({article['source_identity_status']})",
            f"- Link check: {article['link_check_status']}; canonical URL status: {article['canonical_url_status']}",
            f"- Extraction: {article['extraction_status']} — {article['word_count']} words",
            f"- Source-evidence intake: {'passed' if article['source_evidence_ready'] else 'blocked'} — {article['source_evidence_reason']}",
            "- Syllabus candidates (unconfirmed):",
        ]
        if article["candidate_topics"]:
            for topic in article["candidate_topics"][:8]:
                lines.append(f"  - {topic.get('paper','')} / {topic.get('section','')} — {topic.get('syllabus_code','')} — {topic.get('official_title','')} (matched: {', '.join(topic.get('matched_terms', []))})")
        else:
            lines.append("  - None surfaced. Do not force a syllabus connection.")
        lines += ["", "**Extracted article text (heuristic; verify against source):**", article["text"] or "[No article text extracted.]"]
        if article["historical_references"]:
            lines += ["", "**Possible historical references (verify manually):**"]
            for ref in article["historical_references"][:3]:
                lines.append(f"- {ref.get('edition','')} — {ref.get('article_title','')} — similarity is only a navigation clue.")
    epaper = packet["gorkhapatra_epaper"]
    lines += [
        "",
        "## Gorkhapatra Wednesday print e-paper (separate full issue)",
        "",
        f"- Issue date as printed: {epaper['issue_date_nepali'] or 'not supplied'}",
        f"- Official PDF viewer: {epaper['pdf_url'] or 'not supplied'}",
        f"- Direct PDF download: {epaper['pdf_download_url'] or 'not supplied'}",
        f"- Download status: {epaper['status']}",
        f"- Text extraction: {epaper['extraction_status']} ({epaper['page_count']} pages)",
    ]
    if epaper["warnings"]:
        lines.extend(f"- Warning: {warning}" for warning in epaper["warnings"])
    lines += ["", "**Full extracted e-paper text:**", epaper["text"] or "[No e-paper text supplied; open the preserved original PDF and review pages manually.]"]
    lines += ["", "## Gorkhapatra online Loksewa special material (separate from news)", ""]
    if special:
        for item in special:
            lines += [f"### {item['title']}", f"- Type: {item['material_type']}", f"- URL: {item['url'] or 'MISSING'}", item["text"] or "[No text extracted.]", ""]
    else:
        lines.append("No separate Gorkhapatra special-material report was supplied for this run.")
    lines += ["", "## Verification cautions",
              "- HTTP reachability does not prove the URL is the original article page.",
              "- Generic extraction may omit paragraphs or include page furniture.",
              "- Candidate syllabus matches are not relevance decisions.",
              "- Source-evidence intake is a technical gate only; it does not mean the article is syllabus-relevant or selected for analysis.",
              "- This packet has not been fact-checked or approved for publication.",
              "- Never fill gaps with guesses; report missing evidence."]
    return "\n".join(lines).strip() + "\n", packet


def main() -> int:
    parser = argparse.ArgumentParser()
    parser.add_argument("--extraction", type=Path, required=True)
    parser.add_argument("--audit", type=Path, required=True)
    parser.add_argument("--candidates", type=Path, required=True)
    parser.add_argument("--historical", type=Path, required=True)
    parser.add_argument("--gorkhapatra", type=Path)
    parser.add_argument("--gorkhapatra-epaper", type=Path)
    args = parser.parse_args()
    extraction = read_json(args.extraction)
    audit = read_json(args.audit)
    candidates = read_json(args.candidates)
    historical = read_json(args.historical)
    gorkha = read_json(args.gorkhapatra) if args.gorkhapatra else None
    gorkha_epaper = read_json(args.gorkhapatra_epaper) if args.gorkhapatra_epaper else None
    markdown, packet = build_packet(extraction, audit, candidates, historical, gorkha, gorkha_epaper)
    out = Path("chatgpt-packets")
    out.mkdir(parents=True, exist_ok=True)
    date = packet["date_nepal"]
    (out / f"{date}.md").write_text(markdown, encoding="utf-8")
    (out / f"{date}.json").write_text(json.dumps(packet, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "markdown_packet": str(out / f"{date}.md"),
        "json_packet": str(out / f"{date}.json"),
        "article_count": packet["article_count"],
        "source_evidence_ready_count": packet["source_evidence_ready_count"],
        "published": False,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
