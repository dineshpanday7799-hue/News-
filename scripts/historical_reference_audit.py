#!/usr/bin/env python3
"""Compare every current article with every article in prior published HTML editions.

Similarity results are navigation aids only. They do not establish syllabus relevance
or factual continuity, and they must never be used as evidence for current claims.
"""
from __future__ import annotations

import difflib
import json
import re
import sys
from collections import Counter
from html.parser import HTMLParser
from pathlib import Path


STOPWORDS = {
    "the", "and", "for", "with", "from", "that", "this", "was", "were", "has",
    "have", "had", "into", "after", "before", "about", "their", "they", "its",
    "are", "been", "will", "would", "could", "should", "over", "under", "said",
    "says", "according", "while", "where", "when", "what", "which", "who",
}


class EditionParser(HTMLParser):
    def __init__(self):
        super().__init__(convert_charrefs=True)
        self.articles = []
        self.current = None
        self.heading_tag = None
        self.heading_text = []
        self.link_text = []
        self.link_url = None
        self.in_link = False

    def handle_starttag(self, tag, attrs):
        attrs = dict(attrs)
        if tag == "article" and self.current is None:
            self.current = {"id": attrs.get("id"), "headings": [], "text_parts": [], "links": []}
        elif self.current is not None and tag in {"h2", "h3"}:
            self.heading_tag = tag
            self.heading_text = []
        elif self.current is not None and tag == "a":
            href = attrs.get("href", "")
            if href.startswith("http"):
                self.link_url = href
                self.link_text = []
                self.in_link = True

    def handle_data(self, data):
        if self.current is None:
            return
        self.current["text_parts"].append(data)
        if self.heading_tag:
            self.heading_text.append(data)
        if self.in_link:
            self.link_text.append(data)

    def handle_endtag(self, tag):
        if self.current is None:
            return
        if self.heading_tag == tag and tag in {"h2", "h3"}:
            value = " ".join(" ".join(self.heading_text).split())
            if value:
                self.current["headings"].append({"level": tag, "text": value})
            self.heading_tag = None
            self.heading_text = []
        if tag == "a" and self.in_link:
            label = " ".join(" ".join(self.link_text).split())
            self.current["links"].append({"url": self.link_url, "label": label})
            self.in_link = False
            self.link_url = None
            self.link_text = []
        if tag == "article":
            text = " ".join(" ".join(self.current["text_parts"]).split())
            headings = self.current["headings"]
            title = next((x["text"] for x in headings if x["level"] == "h2"), "")
            if title:
                self.articles.append({
                    "article_id": self.current.get("id"),
                    "title": title,
                    "headings": headings,
                    "text": text,
                    "links": self.current["links"],
                })
            self.current = None
            self.heading_tag = None
            self.heading_text = []


def tokens(value: str) -> set[str]:
    return {
        word for word in re.findall(r"[^\W_]+", (value or "").casefold(), flags=re.UNICODE)
        if len(word) > 2 and word not in STOPWORDS
    }


def similarity(current: str, previous: str) -> tuple[float, float]:
    a, b = tokens(current), tokens(previous)
    overlap = len(a & b) / len(a | b) if a or b else 0.0
    title_ratio = difflib.SequenceMatcher(None, current.casefold(), previous.casefold()).ratio()
    return round(overlap, 4), round(title_ratio, 4)


def load_historical_editions(root: Path) -> tuple[list[dict], list[dict]]:
    files = []
    for folder in ("archive", "editions"):
        files.extend(sorted((root / folder).glob("*.html")))
    files.extend(sorted(root.glob("loksewa-daily-edition*.html")))
    historical = []
    edition_summaries = []
    seen_articles = set()
    for path in sorted(set(files)):
        parser = EditionParser()
        parser.feed(path.read_text(encoding="utf-8", errors="replace"))
        date_match = re.search(r"\d{4}-\d{2}-\d{2}", path.stem)
        date_label = date_match.group(0) if date_match else path.stem
        edition_summaries.append({
            "file": str(path),
            "edition": date_label,
            "article_count": len(parser.articles),
            "heading_patterns": [x["headings"] for x in parser.articles],
        })
        for article in parser.articles:
            source_url = next((x["url"] for x in article["links"] if x.get("url")), None)
            unique_key = (article["title"].casefold(), source_url or article["text"][:500])
            if unique_key in seen_articles:
                continue
            seen_articles.add(unique_key)
            historical.append({
                **article,
                "edition": date_label,
                "source_file": str(path),
                "source_url": source_url,
            })
    return historical, edition_summaries


def main() -> int:
    if len(sys.argv) not in {3, 4}:
        print("Usage: historical_reference_audit.py current-extraction.json repository-root [gorkhapatra-loksewa.json]", file=sys.stderr)
        return 2
    current_report = json.loads(Path(sys.argv[1]).read_text(encoding="utf-8"))
    root = Path(sys.argv[2])
    historical, editions = load_historical_editions(root)
    current_rows = list(current_report.get("articles", []))
    if len(sys.argv) == 4:
        gorkha_report = json.loads(Path(sys.argv[3]).read_text(encoding="utf-8"))
        current_rows.extend({
            "title_from_feed": item.get("title"),
            "page_title": item.get("page_title"),
            "source_url": item.get("url"),
            "text": item.get("text") or "",
            "material_type": item.get("material_type"),
        } for item in gorkha_report.get("articles", [])
          if "objective" not in (item.get("material_type") or "").casefold()
          and "subjective" not in (item.get("material_type") or "").casefold())
    results = []
    seen_current_urls = set()
    deduplicated_current_rows = []
    for article in current_rows:
        current_url = article.get("original_article_url") or article.get("source_url")
        if current_url and current_url in seen_current_urls:
            continue
        if current_url:
            seen_current_urls.add(current_url)
        deduplicated_current_rows.append(article)
    current_rows = deduplicated_current_rows
    for article in current_rows:
        current_title = article.get("title_from_feed") or article.get("page_title") or ""
        current_text = article.get("text") or ""
        ranked = []
        for previous in historical:
            overlap, title_ratio = similarity(current_title + " " + current_text, previous["title"] + " " + previous["text"])
            ranked.append({
                "edition": previous["edition"],
                "article_title": previous["title"],
                "source_file": previous["source_file"],
                "reference_url": previous["source_url"],
                "heading_sequence": previous["headings"],
                "text_overlap": overlap,
                "title_similarity": title_ratio,
                "potential_continuity": overlap >= 0.08 or title_ratio >= 0.30,
            })
        ranked.sort(key=lambda x: (x["text_overlap"], x["title_similarity"]), reverse=True)
        results.append({
            "current_headline": current_title,
            "current_url": article.get("original_article_url") or article.get("source_url"),
            "historical_articles_compared": len(historical),
            "closest_historical_references": ranked[:3],
            "potential_continuity_count": sum(x["potential_continuity"] for x in ranked),
            "audit_rule": "Similarity shortlist only. Check every candidate manually; no historical fact may be copied into the current analysis.",
        })
    report = {
        "schema_version": 1,
        "stage": "historical_edition_presentation_reference_audit",
        "historical_edition_count": len({item["edition"] for item in editions}),
        "historical_html_file_count": len(editions),
        "historical_article_count": len(historical),
        "current_article_count": len(results),
        "editions": editions,
        "current_article_comparisons": results,
        "presentation_rule": "Use prior editions only to compare layout, heading order, depth and visual presentation. Do not use them as factual evidence for today's news.",
        "limitations": [
            "Similarity scores are lexical and cannot decide whether two events are substantively related.",
            "The report identifies candidate references; editorial or AI review must confirm whether a prior pattern is relevant.",
            "The audit scans all available archive and edition HTML files in this repository, not unpublished Notion drafts.",
        ],
    }
    output = Path("collection-output") / "historical-reference-audit.json"
    output.parent.mkdir(parents=True, exist_ok=True)
    output.write_text(json.dumps(report, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print(json.dumps({
        "historical_edition_count": report["historical_edition_count"],
        "historical_html_file_count": report["historical_html_file_count"],
        "historical_article_count": report["historical_article_count"],
        "current_article_count": report["current_article_count"],
        "articles_compared_against_every_historical_article": len(results),
        "published": False,
    }, ensure_ascii=False, indent=2))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
