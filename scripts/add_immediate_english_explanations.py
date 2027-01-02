#!/usr/bin/env python3
"""Add immediate, plain-English explanations to published Key Developments sections."""
from __future__ import annotations

import json
import re
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
CONFIG = ROOT / "config" / "section3_english_clarity_annotations.json"
DATES = ("2026-12-30", "2026-12-31", "2027-01-01", "2027-01-02")


def annotate(text: str, annotations: list[list[str]]) -> tuple[str, list[str], list[str]]:
    """Explain the first occurrence of each exact term; preserve the original term."""
    applied: list[str] = []
    missing: list[str] = []
    for term, explanation in sorted(annotations, key=lambda item: len(item[0]), reverse=True):
        pattern = re.compile(r"(?<![A-Za-z0-9_])(" + re.escape(term) + r")(?![A-Za-z0-9_])", re.IGNORECASE)
        match = pattern.search(text)
        if not match:
            missing.append(term)
            continue
        # Idempotency: don't add a second definition if the term is already explained.
        following = text[match.end():match.end() + 180]
        if re.match(r"\s*\(\s*\*", following):
            applied.append(term + " (already explained)")
            continue
        replacement = match.group(1) + " (*" + explanation + "*)"
        text = text[:match.start()] + replacement + text[match.end():]
        applied.append(term)
    return text, applied, missing


def update_date(date: str, annotations: dict[str, list[list[str]]]) -> dict:
    folder = ROOT / "analysis-output" / date
    summary_path = folder / "analysis-summary.json"
    edition_path = ROOT / "editions" / f"{date}-complete.html"
    summary = json.loads(summary_path.read_text(encoding="utf-8"))
    # Published HTML is the authoritative article set for retrospective edits.
    # Some early editions predate the later analysis-summary schema and contain
    # more articles than the summary's selected-file list.
    files = sorted(
        path.name for path in folder.glob("*.json")
        if path.name not in {"analysis-summary.json", "screening-register.json"}
        and path.name not in {"quality-gate.json", "historical-reference-audit.json"}
    )
    if not files:
        raise RuntimeError(f"{date}: no article analysis JSON files were found")
    ordered_docs = []
    report = []
    for name in files:
        path = folder / name
        if not path.is_file():
            raise RuntimeError(f"{date}: missing analysis file {path}")
        doc = json.loads(path.read_text(encoding="utf-8"))
        section = next((item for item in doc.get("sections", []) if item.get("number") == 3), None)
        if section is None:
            raise RuntimeError(f"{path}: Section 3 is missing")
        key = f"{date}/{name}"
        section_annotations = annotations.get(key, [])
        updated, applied, missing = annotate(section["content"], section_annotations)
        section["content"] = updated
        path.write_text(json.dumps(doc, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        ordered_docs.append((name, updated))
        report.append({"file": key, "annotations_requested": len(section_annotations),
                       "annotations_applied_or_already_present": len(applied),
                       "missing_terms": missing, "terms": applied})
    if not edition_path.is_file():
        raise RuntimeError(f"{date}: published edition HTML is missing")
    from render_edition_preview import markdown_to_html
    html_doc = edition_path.read_text(encoding="utf-8")
    article_blocks = list(re.finditer(r"<article id=\"a(\d+)\">.*?</article>", html_doc, re.DOTALL))
    if len(article_blocks) != len(ordered_docs):
        raise RuntimeError(f"{date}: HTML article count {len(article_blocks)} does not match analysis count {len(ordered_docs)}")
    # Replace in reverse order so offsets remain valid.
    for index in range(len(article_blocks) - 1, -1, -1):
        block_match = article_blocks[index]
        block = block_match.group(0)
        section_pattern = re.compile(
            r'(<h2 class="section-title">3\. Key Developments</h2>).*?(?=<h2 class="section-title">4\.)',
            re.DOTALL,
        )
        new_block, count = section_pattern.subn(
            lambda match: match.group(1) + markdown_to_html(ordered_docs[index][1]),
            block,
            count=1,
        )
        if count != 1:
            raise RuntimeError(f"{date}: could not locate Section 3 in HTML article {index + 1}")
        html_doc = html_doc[:block_match.start()] + new_block + html_doc[block_match.end():]
    edition_path.write_text(html_doc, encoding="utf-8")
    return {"date": date, "articles": len(ordered_docs), "annotated": report}


def main() -> int:
    config = json.loads(CONFIG.read_text(encoding="utf-8"))
    annotations = config["annotations"]
    reports = [update_date(date, annotations) for date in DATES]
    total_requested = sum(item["annotations_requested"] for date in reports for item in date["annotated"])
    total_applied = sum(item["annotations_applied_or_already_present"] for date in reports for item in date["annotated"])
    missing = [{"file": item["file"], "terms": item["missing_terms"]}
               for date in reports for item in date["annotated"] if item["missing_terms"]]
    print(json.dumps({"dates": reports, "total_requested": total_requested,
                      "total_applied_or_already_present": total_applied,
                      "missing_count": sum(len(x["terms"]) for x in missing),
                      "missing_terms": missing}, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
